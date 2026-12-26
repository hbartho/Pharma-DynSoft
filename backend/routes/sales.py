"""
Routes - PostgreSQL Implementation
"""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone, timedelta
import uuid
import os

from auth import require_role, get_current_user, require_open_shift
from models.sale import SaleCreate

DATABASE_TYPE = os.environ.get("DATABASE_TYPE", "postgresql")

router = APIRouter(prefix="/sales", tags=["Sales"])

DEBT_METHODS = {"debt", "credit"}  # le mode « Crédit » des modes de paiement = vente à crédit (dette)


def generate_sale_number(tenant_id: str = None) -> str:
    """Générer un numéro de vente unique et lisible (ex: VNT-966AAFB0)
    Utilise les 8 premiers caractères de l'UUID pour garantir l'unicité
    """
    unique_id = str(uuid.uuid4()).replace('-', '')[:8].upper()
    return f"VNT-{unique_id}"

if DATABASE_TYPE == "postgresql":
    # ============ PostgreSQL Implementation ============
    from database.repositories_extended import SaleRepository
    from database.repositories import SettingsRepository, UserRepository
    from database.config import db_manager
    from database.tenant_context import get_current_tenant
    from database.models_tenant import DiscountHistory, DiscountSource, Product, Sale, Customer, Debt, DebtStatus, PromoCode, PromoCodeUsage, StockMovement, StockMovementType, InsuredMember, InsuredDependent, InsuranceClaim
    from services import insurance as insurance_svc
    from services.lots import product_lots
    from services.quantities import fmt_qty, to_qty
    from sqlalchemy import func, select
    
    STAFF_DISCOUNT_MAX_RATE = 0.05   # pharmacien / vendeur / caissier : 5 % du prix de vente au plus
    STAFF_DISCOUNTS_PER_DAY = 1      # et une seule vente avec remise par jour et par employé

    def check_staff_discount(session, employee_code, subtotal, staff_discount):
        """Remise accordée par un employé non administrateur : plafonnée et limitée à une par jour."""
        if staff_discount <= 0:
            return
        if staff_discount > subtotal * STAFF_DISCOUNT_MAX_RATE + 1:
            raise HTTPException(status_code=400, detail="Remise limitée à 5 % du prix de vente. Au-delà, la vente doit être faite par l'administrateur.")
        day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        used = session.query(func.count(func.distinct(DiscountHistory.sale_id))).filter(
            DiscountHistory.agent_code == employee_code,
            DiscountHistory.discount_source.in_([DiscountSource.MANUAL, DiscountSource.PRODUCT]),
            DiscountHistory.created_at >= day_start).scalar() or 0
        if used >= STAFF_DISCOUNTS_PER_DAY:
            raise HTTPException(status_code=400, detail="Vous avez déjà accordé une remise aujourd'hui (1 par jour). Retirez la remise ou demandez à l'administrateur.")

    def check_promo_code(session, sale_data, subtotal, promo_discount):
        """Code promo revérifié à la vente (dates, statut, limites), verrouillé pour compter ses utilisations sans dépassement."""
        from routes.discounts import promo_discount_for
        if promo_discount <= 0:
            return None
        promo = session.query(PromoCode).filter(PromoCode.code == str(sale_data.promo_code or '').upper().strip()).with_for_update().first()
        if not promo:
            raise HTTPException(status_code=400, detail="Code promo invalide")
        if promo_discount > promo_discount_for(session, promo, subtotal, sale_data.customer_id) + 1:
            raise HTTPException(status_code=400, detail="Le panier a changé depuis la saisie du code promo : retirez le code, puis saisissez-le à nouveau")
        return promo

    def check_automatic_discounts(session, sale_data, subtotal, auto_discount):
        """Rabais automatiques : le montant envoyé ne peut pas dépasser ce que l'administrateur a configuré."""
        from routes.discounts import _calculate_discount
        from database.models_tenant import DiscountRule
        if auto_discount <= 0:
            return
        now = datetime.now(timezone.utc)
        allowed = 0.0
        for auto in (sale_data.automatic_discounts or []):
            try:
                rule = session.query(DiscountRule).filter(DiscountRule.id == uuid.UUID(str(auto.get('rule_id')))).first()
            except (ValueError, AttributeError):
                rule = None
            if rule and rule.is_active and not (rule.start_date and now < rule.start_date) and not (rule.end_date and now > rule.end_date):
                allowed += min(float(auto.get('discount_amount') or 0), _calculate_discount(rule, subtotal))
        if auto_discount > allowed + 1:
            raise HTTPException(status_code=400, detail="Le rabais automatique ne correspond à aucune règle active")

    def settle_payment(sale_data, due):
        """(payé, dette) pour un montant dû par le client. Règle : payé + dette = montant dû, à 1 unité près (arrondis)."""
        def amount(value):
            value = float(value or 0)
            if not value >= 0 or value == float('inf'):
                raise HTTPException(status_code=400, detail="Montant de paiement invalide")
            return value

        if sale_data.is_split_payment and sale_data.split_payments:
            paid = debt = 0.0
            for payment in sale_data.split_payments:
                if payment.get('method') in DEBT_METHODS:
                    debt += amount(payment.get('amount'))
                else:
                    paid += amount(payment.get('amount'))
            if debt == 0 and paid < due - 1:
                debt = due - paid  # reste non réglé : dette du client
        elif sale_data.payment_method in DEBT_METHODS:
            debt = amount(sale_data.debt_amount) or due
            paid = due - debt if debt >= due - 1 else amount(sale_data.amount_paid)
        else:
            debt = amount(sale_data.debt_amount)
            paid = due - debt if sale_data.amount_paid is None else amount(sale_data.amount_paid)
        if abs(paid + debt - due) > 1 or paid < -1:
            raise HTTPException(status_code=400, detail=f"Le paiement ne correspond pas au montant de la vente : {paid:,.0f} payé et {debt:,.0f} en dette pour {due:,.0f} à régler. Actualisez la page et refaites la vente.")
        debt = round(min(debt, due), 2)
        return round(due - debt, 2), debt

    def allocate_discounts(items, global_discount):
        """Part de la remise globale portée par chaque ligne : final_subtotal = montant réellement facturé de la ligne."""
        base = sum(i['subtotal'] - i['discount_amount'] for i in items)
        left, left_base = global_discount, base
        for i in items:
            net = i['subtotal'] - i['discount_amount']
            share = round(left * net / left_base, 2) if left_base > 0 else 0.0
            i['final_subtotal'] = round(net - share, 2)
            left, left_base = left - share, left_base - net

    def record_discount_history(session, sale_id, sale_number, sale_data, customer, employee_code, user_name, promo=None):
        """Ajoute les rabais d'une vente à l'historique (dans la transaction de la vente)."""
        if True:
            if True:
                # 1. Rabais par produit (items)
                if hasattr(sale_data, 'items') and sale_data.items:
                    for item in sale_data.items:
                        item_discount = item.get('discount_amount', 0) if isinstance(item, dict) else getattr(item, 'discount_amount', 0)
                        if item_discount and item_discount > 0:
                            history = DiscountHistory(
                                sale_id=sale_id,
                                sale_number=sale_number,
                                discount_source=DiscountSource.PRODUCT,
                                product_id=item.get('product_id') if isinstance(item, dict) else item.product_id,
                                product_name=item.get('product_name') if isinstance(item, dict) else getattr(item, 'product_name', None),
                                customer_id=sale_data.customer_id if sale_data.customer_id else None,
                                customer_name=customer.name if customer else None,
                                discount_type=item.get('discount_type', 'amount') if isinstance(item, dict) else getattr(item, 'discount_type', 'amount'),
                                discount_value=item.get('discount_value', 0) if isinstance(item, dict) else getattr(item, 'discount_value', 0),
                                discount_amount=item_discount,
                                reason=item.get('discount_reason') if isinstance(item, dict) else getattr(item, 'discount_reason', None),
                                agent_code=employee_code,
                                agent_name=user_name
                            )
                            session.add(history)
                
                # 2. Code promo
                promo_discount = getattr(sale_data, 'promo_discount_amount', 0) or 0
                if promo_discount > 0:
                    history = DiscountHistory(
                        sale_id=sale_id,
                        sale_number=sale_number,
                        discount_source=DiscountSource.PROMO_CODE,
                        promo_code_id=promo.id if promo else None,
                        promo_code=promo.code if promo else getattr(sale_data, 'promo_code', None),
                        customer_id=sale_data.customer_id if sale_data.customer_id else None,
                        customer_name=customer.name if customer else None,
                        discount_type='amount',
                        discount_value=promo_discount,
                        discount_amount=promo_discount,
                        agent_code=employee_code,
                        agent_name=user_name
                    )
                    session.add(history)
                
                # 3. Rabais automatiques
                auto_discounts = getattr(sale_data, 'automatic_discounts', []) or []
                for auto in auto_discounts:
                    auto_amount = auto.get('discount_amount', 0) if isinstance(auto, dict) else 0
                    if auto_amount > 0:
                        history = DiscountHistory(
                            sale_id=sale_id,
                            sale_number=sale_number,
                            discount_source=DiscountSource.AUTOMATIC,
                            discount_rule_id=auto.get('rule_id') if isinstance(auto, dict) else None,
                            rule_name=auto.get('rule_name') if isinstance(auto, dict) else None,
                            customer_id=sale_data.customer_id if sale_data.customer_id else None,
                            customer_name=customer.name if customer else None,
                            discount_type='amount',
                            discount_value=auto_amount,
                            discount_amount=auto_amount,
                            agent_code=employee_code,
                            agent_name=user_name
                        )
                        session.add(history)
                
                # 4. Rabais manuel (global)
                # discount_amount ne contient que la remise manuelle : code promo et rabais automatiques ont leurs propres champs
                manual_discount = getattr(sale_data, 'discount_amount', 0) or 0
                if manual_discount > 0:
                    history = DiscountHistory(
                        sale_id=sale_id,
                        sale_number=sale_number,
                        discount_source=DiscountSource.MANUAL,
                        customer_id=sale_data.customer_id if sale_data.customer_id else None,
                        customer_name=customer.name if customer else None,
                        discount_type=sale_data.discount_type or 'amount',
                        discount_value=sale_data.discount_value or manual_discount,
                        discount_amount=manual_discount,
                        agent_code=employee_code,
                        agent_name=user_name
                    )
                    session.add(history)
    
    def already_recorded(session, sale, sale_data, employee_code, sale_repo):
        """Réponse à un second envoi de la même vente. Contenu différent = autre vente : refusée plutôt que perdue en silence."""
        sent = sorted((str(i.get('product_id')), to_qty(i['quantity'])) for i in sale_data.items)
        stored = sorted((str(i.product_id), to_qty(i.quantity)) for i in sale.items)
        if sent != stored or sale.agent_code != employee_code or str(sale.customer_id or '') != str(sale_data.customer_id or ''):
            raise HTTPException(status_code=409, detail=f"Cette vente a déjà été enregistrée (N° {sale.sale_number}) avec un contenu différent. Actualisez la page.")
        result = sale_repo.to_dict(sale, include_items=True)
        result['customer_name'] = sale.customer.name if sale.customer else None
        claim = session.query(InsuranceClaim).filter(InsuranceClaim.sale_id == sale.id).first()
        result['insurance'] = {
            'insurer_name': claim.insurer.name if claim.insurer else None, 'card_number': claim.card_number,
            'beneficiary_name': claim.beneficiary_name, 'coverage_rate': float(claim.coverage_rate),
            'eligible_amount': float(claim.eligible_amount), 'covered_amount': float(claim.covered_amount),
            'patient_amount': float(claim.patient_amount),
        } if claim else None
        result['already_recorded'] = True
        return result

    @router.post("")
    def create_sale(sale_data: SaleCreate, current_user: dict = Depends(require_open_shift)):
        """
        Create a new sale (PostgreSQL version - simplified without lot management).
        REQUIRES: An open shift for the current user (admin exempt).
        """
        employee_code = current_user.get('employee_code', 'N/A')
        is_admin = current_user.get('role') == 'admin'
        
        sale_repo = SaleRepository()
        settings_repo = SettingsRepository()
        
        customer = None
        customer_name = None
        if not sale_data.items:
            raise HTTPException(status_code=400, detail="La vente ne contient aucun article")
        for item in sale_data.items:
            try:
                item['quantity'] = to_qty(item.get('quantity'))
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
            if item['quantity'] <= 0:
                raise HTTPException(status_code=400, detail="Quantité ou prix invalide")

        client_id = None
        if sale_data.client_id:
            try:
                client_id = uuid.UUID(sale_data.client_id)
            except ValueError:
                raise HTTPException(status_code=400, detail="Identifiant de vente invalide")

        tenant = get_current_tenant()
        sale_number = generate_sale_number()
        shift_id = current_user.get('shift_id')
        user_name = current_user.get('name', employee_code)

        # Une seule transaction : verrous lignes (clients, produits), stock, vente, dette, rabais.
        # Toute erreur => rollback complet (aucun stock déduit sans vente enregistrée).
        with db_manager.get_tenant_session(tenant) as session:
            # --- Même vente déjà reçue (double-clic, coupure réseau, file hors ligne) : on renvoie celle enregistrée ---
            if client_id:
                session.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(client_id)))))
                existing = session.query(Sale).filter(Sale.id == client_id).first()
                if existing:
                    return already_recorded(session, existing, sale_data, employee_code, sale_repo)

            # --- Client (verrouillé pour sérialiser le contrôle de crédit) ---
            if sale_data.customer_id:
                try:
                    customer_uuid = uuid.UUID(sale_data.customer_id)
                except ValueError:
                    raise HTTPException(status_code=404, detail="Client non trouvé")
                customer = session.query(Customer).filter(Customer.id == customer_uuid).with_for_update().first()
                if not customer:
                    raise HTTPException(status_code=404, detail="Client non trouvé")
                customer_name = customer.name

            def check_credit_limit():
                if not customer:
                    raise HTTPException(status_code=400, detail="Un client doit être sélectionné pour une vente à crédit")
                max_limit = float(customer.max_debt_limit or 0)
                current_debt = float(session.query(func.coalesce(func.sum(Debt.remaining_amount), 0.0)).filter(
                    Debt.customer_id == customer.id,
                    Debt.status.in_([DebtStatus.PENDING, DebtStatus.PARTIAL])
                ).scalar() or 0)
                if max_limit <= 0:
                    raise HTTPException(status_code=400, detail=f"Le client {customer_name} n'est pas autorisé à acheter à crédit (seuil: 0)")
                if current_debt + debt_amount > max_limit:
                    available_credit = max(0, max_limit - current_debt)
                    raise HTTPException(
                        status_code=400,
                        detail=f"Crédit insuffisant pour {customer_name}. Disponible: {available_credit:,.0f}, Demandé: {debt_amount:,.0f}"
                    )

            # --- Produits : verrouillés dans un ordre stable (anti-interblocage), quantités agrégées ---
            needed = {}
            for item in sale_data.items:
                try:
                    pid = uuid.UUID(item['product_id'])
                except (ValueError, TypeError, KeyError, AttributeError):
                    raise HTTPException(status_code=404, detail=f"Produit {item.get('product_id')} non trouvé")
                needed[pid] = to_qty(needed.get(pid, 0) + item['quantity'])
            product_ids = sorted(needed.keys())
            products = {}
            if product_ids:
                rows = session.query(Product).filter(Product.id.in_(product_ids)).order_by(Product.id).with_for_update().all()
                products = {p.id: p for p in rows}
            lots = product_lots(session, product_ids)
            for pid in product_ids:
                product = products.get(pid)
                if not product:
                    raise HTTPException(status_code=404, detail=f"Produit {pid} non trouvé")
                if not product.is_active:
                    raise HTTPException(status_code=409, detail=f"{product.name} est désactivé : il ne peut plus être vendu")
                if not product.sold_by_weight and needed[pid] != int(needed[pid]):
                    raise HTTPException(status_code=400, detail=f"{product.name} se vend à l'unité : la quantité doit être un nombre entier")
                available_stock = to_qty(product.stock or 0)
                if available_stock < needed[pid]:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Stock insuffisant pour {product.name} (disponible: {fmt_qty(available_stock)}, demandé: {fmt_qty(needed[pid])})"
                    )
                if lots[pid]['sellable'] < needed[pid]:
                    raise HTTPException(
                        status_code=409,
                        detail=(f"{product.name} : {fmt_qty(lots[pid]['expired'])} périmé(s) sur {fmt_qty(available_stock)} en stock, "
                                f"{fmt_qty(lots[pid]['sellable'])} vendable(s). Déclarez les périmés dans Pertes pour les sortir du stock.")
                    )
            for pid in product_ids:
                products[pid].stock = to_qty((products[pid].stock or 0) - needed[pid])

            enriched_items = []
            sale_tva_total = 0
            for item in sale_data.items:
                product = products[uuid.UUID(item['product_id'])]
                unit_price = item.get('unit_price', product.price or 0)
                if not float(unit_price or 0) >= 0:
                    raise HTTPException(status_code=400, detail=f"Quantité ou prix invalide pour {product.name}")
                if not is_admin and float(unit_price or 0) < float(product.price or 0) - 0.01:
                    raise HTTPException(status_code=400, detail=f"Le prix de {product.name} a changé ({product.price:g}). Actualisez la page et refaites la vente.")
                line_discount = float(item.get('discount_amount') or 0)
                if not 0 <= line_discount <= item['quantity'] * unit_price + 0.01:
                    raise HTTPException(status_code=400, detail=f"Remise invalide pour {product.name}")
                if not is_admin and line_discount > item['quantity'] * unit_price * STAFF_DISCOUNT_MAX_RATE + 1:
                    raise HTTPException(status_code=400, detail=f"Remise limitée à 5 % du prix de vente ({product.name})")
                subtotal = item['quantity'] * unit_price
                enriched_items.append({
                    "product_id": item['product_id'],
                    "product_name": product.name or 'Produit inconnu',
                    "quantity": item['quantity'],
                    "unit_price": unit_price,
                    "subtotal": round(subtotal, 2),
                    "tva_amount": 0,
                    "discount_type": item.get('discount_type'),
                    "discount_value": item.get('discount_value'),
                    "discount_amount": line_discount,
                    "discount_reason": item.get('discount_reason'),
                })

            calculated_subtotal = sum(i['subtotal'] for i in enriched_items)
            manual_discount = float(sale_data.discount_amount or 0)
            promo_discount = float(getattr(sale_data, 'promo_discount_amount', 0) or 0)
            auto_discount = float(getattr(sale_data, 'automatic_discount_amount', 0) or 0)
            product_discounts = 0.0
            for item in sale_data.items:
                item_discount = item.get('discount_amount', 0) if isinstance(item, dict) else getattr(item, 'discount_amount', 0)
                product_discounts += float(item_discount or 0)
            total_discount_amount = manual_discount + promo_discount + auto_discount + product_discounts
            if min(manual_discount, promo_discount, auto_discount, product_discounts) < 0 or total_discount_amount > calculated_subtotal + 0.01:
                raise HTTPException(status_code=400, detail="Remise invalide : elle ne peut pas être négative ni dépasser le montant de la vente")
            if not is_admin:
                check_staff_discount(session, employee_code, calculated_subtotal, manual_discount + product_discounts)
                check_automatic_discounts(session, sale_data, calculated_subtotal, auto_discount)
            promo = check_promo_code(session, sale_data, calculated_subtotal, promo_discount)
            final_total = round(max(0.0, calculated_subtotal - total_discount_amount), 2)
            if abs(float(sale_data.total) - final_total) > 1:
                raise HTTPException(status_code=400, detail=f"Le total envoyé ({float(sale_data.total):,.0f}) ne correspond pas au total calculé ({final_total:,.0f}). Actualisez la page et refaites la vente.")
            allocate_discounts(enriched_items, manual_discount + promo_discount + auto_discount)

            # --- Prise en charge assurance (client assuré) ---
            insurance_info = None
            insurance_covered = 0.0
            if sale_data.insurance and sale_data.insurance.get('member_id'):
                if sale_data.is_split_payment:
                    raise HTTPException(status_code=400, detail="Le paiement mixte n'est pas disponible avec une prise en charge assurance")
                try:
                    member_uuid = uuid.UUID(str(sale_data.insurance['member_id']))
                except ValueError:
                    raise HTTPException(status_code=404, detail="Carte d'assuré non trouvée")
                member = session.query(InsuredMember).filter(InsuredMember.id == member_uuid).with_for_update().first()
                if not member:
                    raise HTTPException(status_code=404, detail="Carte d'assuré non trouvée")
                if not customer or member.customer_id != customer.id:
                    raise HTTPException(status_code=400, detail="La carte d'assuré ne correspond pas au client sélectionné")
                if not insurance_svc.card_valid(member):
                    raise HTTPException(status_code=400, detail="Carte d'assuré inactive ou expirée")
                dependent = None
                if sale_data.insurance.get('dependent_id'):
                    try:
                        dependent_uuid = uuid.UUID(str(sale_data.insurance['dependent_id']))
                    except ValueError:
                        raise HTTPException(status_code=404, detail="Ayant droit non trouvé pour cet assuré")
                    dependent = session.query(InsuredDependent).filter(
                        InsuredDependent.id == dependent_uuid,
                        InsuredDependent.member_id == member.id, InsuredDependent.is_active == True
                    ).first()
                    if not dependent:
                        raise HTTPException(status_code=404, detail="Ayant droit non trouvé pour cet assuré")
                try:
                    rate = float(member.coverage_rate or 0)  # taux fixé par la carte de l'assuré, non modifiable à la vente
                    cov = insurance_svc.compute_coverage(session, member, rate, sale_data.items, products, final_total)
                except ValueError as e:
                    raise HTTPException(status_code=400, detail=str(e))
                insurance_covered = cov['covered_amount']
                patient_total = cov['patient_amount']
                # La caisse envoie les montants d'avant prise en charge : la part assurance est déduite ici
                if sale_data.payment_method in DEBT_METHODS:
                    debt_amount = patient_total
                else:
                    settle_payment(sale_data, final_total)
                    debt_amount = round(min(float(sale_data.debt_amount or 0), patient_total), 2)
                amount_paid = round(patient_total - debt_amount, 2)
                insurance_info = {
                    'member': member, 'dependent': dependent, 'rate': rate, **cov,
                    'beneficiary_name': dependent.name if dependent else customer_name,
                }
            else:
                amount_paid, debt_amount = settle_payment(sale_data, final_total)
            has_debt = debt_amount > 0

            # Contrôle du plafond de crédit (après déduction éventuelle de la part assurance)
            if has_debt:
                check_credit_limit()

            sale_dict = {
                'id': client_id,
                'sale_number': sale_number,
                'customer_id': sale_data.customer_id,
                'customer_name': customer_name,
                'subtotal': calculated_subtotal,
                'discount_type': sale_data.discount_type,
                'discount_value': sale_data.discount_value or 0,
                'discount_amount': total_discount_amount,
                'total': final_total,
                'tva_total': round(sale_tva_total, 2),
                'payment_method': sale_data.payment_method,
                'payment_details': sale_data.payment_details,
                'is_split_payment': sale_data.is_split_payment,
                'split_payments': sale_data.split_payments,
                'amount_paid': amount_paid,
                'insurance_amount': insurance_covered,
                'debt_amount': debt_amount if has_debt else 0,
                'has_debt': has_debt,
                'employee_code': employee_code,
                'user_name': user_name,
                'shift_id': shift_id,
            }
            sale = sale_repo.build(sale_dict, enriched_items)
            session.add(sale)
            session.flush()

            # --- Trace de sortie de stock par produit (historique des mouvements) ---
            for pid in product_ids:
                session.add(StockMovement(
                    id=uuid.uuid4(),
                    product_id=pid,
                    movement_type=StockMovementType.OUT,
                    quantity=-needed[pid],
                    stock_after=products[pid].stock or 0,
                    reference_type="sale",
                    reference_id=sale.id,
                    agent_code=employee_code,
                    reason=sale_number + (f" - {customer_name}" if customer_name else ""),
                    validation_status="validated",
                ))

            # --- Dette client liée à la vente ---
            if has_debt and debt_amount > 0:
                overdue_days = int(settings_repo.get('debt_overdue_days', 90) or 90)
                session.add(Debt(
                    id=uuid.uuid4(),
                    customer_id=customer.id,
                    sale_id=sale.id,
                    original_amount=float(debt_amount),
                    remaining_amount=float(debt_amount),
                    status=DebtStatus.PENDING,
                    due_date=(datetime.now(timezone.utc) + timedelta(days=overdue_days)).date(),
                    notes=f"Dette créée depuis la vente {sale_number}",
                    payments=[],
                ))

            # --- Créance sur l'assureur ---
            claim_dict = None
            if insurance_info and insurance_covered <= 0:
                claim_dict = {'covered_amount': 0, 'patient_amount': final_total, 'ceiling_applied': insurance_info['ceiling_applied'],
                              'insurer_name': insurance_info['member'].insurer.name if insurance_info['member'].insurer else None,
                              'message': 'Plafond de prise en charge atteint : aucune part assurance sur cette vente' if insurance_info['ceiling_applied'] else 'Aucun produit remboursable dans cette vente'}
            if insurance_info and insurance_covered > 0:
                member = insurance_info['member']
                session.add(InsuranceClaim(
                    id=uuid.uuid4(), sale_id=sale.id, sale_number=sale_number, insurer_id=member.insurer_id,
                    member_id=member.id, dependent_id=insurance_info['dependent'].id if insurance_info['dependent'] else None,
                    employer_id=member.employer_id, beneficiary_name=insurance_info['beneficiary_name'],
                    card_number=member.card_number, coverage_rate=insurance_info['rate'],
                    eligible_amount=insurance_info['eligible_amount'], covered_amount=insurance_covered,
                    patient_amount=insurance_info['patient_amount'], status="pending",
                ))
                claim_dict = {
                    'insurer_name': member.insurer.name if member.insurer else None, 'card_number': member.card_number,
                    'beneficiary_name': insurance_info['beneficiary_name'], 'coverage_rate': insurance_info['rate'],
                    'eligible_amount': insurance_info['eligible_amount'], 'covered_amount': insurance_covered,
                    'patient_amount': insurance_info['patient_amount'], 'ceiling_applied': insurance_info['ceiling_applied'],
                }

            # --- Utilisation du code promo : compteur global et trace par client ---
            if promo:
                promo.current_uses = (promo.current_uses or 0) + 1
                session.add(PromoCodeUsage(promo_code_id=promo.id, customer_id=customer.id if customer else None,
                                           sale_id=sale.id, discount_amount=promo_discount))

            if total_discount_amount > 0:
                record_discount_history(session, sale.id, sale_number, sale_data, customer, employee_code, user_name, promo)

            session.flush()
            result = sale_repo.to_dict(sale, include_items=True)

        result['customer_name'] = customer_name
        result['insurance'] = claim_dict
        result['valuation_method'] = settings_repo.get('stock_valuation_method', 'fefo')
        return result
    
    @router.get("")
    def get_sales(
        page: int = 1,
        limit: int = 20,
        search: str = None,
        date_from: str = None,
        date_to: str = None,
        payment_method: str = None,
        agent_code: str = None,
        customer_id: str = None,
        status: str = None,
        current_user: dict = Depends(get_current_user)
    ):
        """
        Get sales with pagination and filters.
        
        Query params:
        - page: Page number (default: 1)
        - limit: Items per page (default: 20, max: 100)
        - search: Search by sale number, agent name, or agent code
        - date_from: Start date (YYYY-MM-DD)
        - date_to: End date (YYYY-MM-DD)
        - payment_method: Filter by payment method
        - agent_code: Filter by agent code
        - customer_id: Filter by customer ID
        - status: Filter by status (completed, pending, cancelled, all)
        """
        from datetime import datetime as dt
        
        sale_repo = SaleRepository()
        user_repo = UserRepository()
        
        # Valider et limiter les paramètres
        page = max(1, page)
        limit = min(max(1, limit), 100)  # Max 100 items par page
        
        # Parser les dates
        parsed_date_from = None
        parsed_date_to = None
        
        if date_from:
            try:
                parsed_date_from = dt.strptime(date_from, "%Y-%m-%d").date()
            except ValueError:
                pass
        
        if date_to:
            try:
                parsed_date_to = dt.strptime(date_to, "%Y-%m-%d").date()
            except ValueError:
                pass
        
        # Récupérer les ventes paginées
        result = sale_repo.get_paginated(
            page=page,
            limit=limit,
            search=search,
            date_from=parsed_date_from,
            date_to=parsed_date_to,
            payment_method=payment_method,
            agent_code=agent_code,
            customer_id=customer_id,
            status=status
        )
        
        sales = result["items"]
        
        # Récupérer les utilisateurs pour enrichir les ventes
        users = user_repo.get_all(include_inactive=True)
        users_map = {u['id']: u for u in users}
        users_by_code = {u.get('employee_code'): u for u in users if u.get('employee_code')}
        
        # Enrichir chaque vente avec les infos utilisateur
        for sale in sales:
            if not sale.get('sale_number'):
                sale['sale_number'] = f"VNT-{sale['id'][:8].upper()}"
            
            agent_code_val = sale.get('agent_code')
            agent_name = sale.get('agent_name')
            
            user = None
            if agent_code_val and agent_code_val in users_by_code:
                user = users_by_code[agent_code_val]
            elif sale.get('employee_code') and sale['employee_code'] in users_by_code:
                user = users_by_code[sale['employee_code']]
            elif sale.get('user_id') and sale['user_id'] in users_map:
                user = users_map[sale['user_id']]
            
            if user:
                sale['user_role'] = user.get('role', 'caissier')
                sale['user_name'] = agent_name or user.get('name', 'Inconnu')
                sale['employee_code'] = agent_code_val or user.get('employee_code', 'N/A')
            elif agent_name:
                sale['user_role'] = 'caissier'
                sale['user_name'] = agent_name
                sale['employee_code'] = agent_code_val or 'N/A'
            else:
                sale['user_role'] = 'unknown'
                sale['user_name'] = 'Inconnu'
                sale['employee_code'] = 'N/A'
        
        # Retourner avec les métadonnées de pagination
        return {
            "items": sales,
            "total": result["total"],
            "page": result["page"],
            "limit": result["limit"],
            "pages": result["pages"]
        }
    
    @router.get("/{sale_id}")
    def get_sale(sale_id: str, current_user: dict = Depends(get_current_user)):
        """Get a specific sale"""
        sale_repo = SaleRepository()
        sale = sale_repo.get_by_id_str(sale_id)
        
        if not sale:
            raise HTTPException(status_code=404, detail="Sale not found")
        
        # Générer un sale_number si absent
        if not sale.get('sale_number'):
            sale['sale_number'] = f"VNT-{sale['id'][:8].upper()}"
        if float(sale.get('insurance_amount') or 0) > 0:
            with db_manager.get_tenant_session(get_current_tenant()) as session:
                c = session.query(InsuranceClaim).filter(InsuranceClaim.sale_id == uuid.UUID(sale_id)).first()
                if c:
                    sale['insurance'] = {
                        'insurer_name': c.insurer.name if c.insurer else None, 'card_number': c.card_number,
                        'beneficiary_name': c.beneficiary_name, 'coverage_rate': float(c.coverage_rate),
                        'eligible_amount': float(c.eligible_amount), 'covered_amount': float(c.covered_amount),
                        'patient_amount': float(c.patient_amount), 'status': c.status,
                    }
        
        return sale
    
    @router.delete("/{sale_id}")
    def delete_sale(sale_id: str, current_user: dict = Depends(require_role(["admin"]))):
        """
        Suppression de vente désactivée pour des raisons d'historique et de prévention de fraude.
        Les ventes ne peuvent pas être supprimées une fois enregistrées.
        """
        raise HTTPException(
            status_code=403, 
            detail="La suppression des ventes est désactivée pour des raisons d'historique et de prévention de fraude. Les ventes enregistrées ne peuvent pas être supprimées."
        )

