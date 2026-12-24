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
    from database.models_tenant import DiscountHistory, DiscountSource, Product, Customer, Debt, DebtStatus, PromoCode, StockMovement, StockMovementType, InsuredMember, InsuredDependent, InsuranceClaim
    from services import insurance as insurance_svc
    from sqlalchemy import func
    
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

    def check_configured_discounts(session, sale_data, subtotal, promo_discount, auto_discount):
        """Code promo et rabais automatiques : le montant envoyé ne peut pas dépasser ce que l'administrateur a configuré."""
        from routes.discounts import _calculate_discount
        from database.models_tenant import DiscountRule
        if promo_discount > 0:
            promo = session.query(PromoCode).filter(PromoCode.code == str(sale_data.promo_code or '').upper().strip()).first()
            if not promo:
                raise HTTPException(status_code=400, detail="Code promo invalide")
            if promo.discount_type == "percent":
                allowed = min(round(subtotal * promo.discount_value / 100), promo.max_discount_amount or float('inf'))
            else:
                allowed = min(promo.discount_value, subtotal)
            if promo_discount > allowed + 1:
                raise HTTPException(status_code=400, detail="Le montant du code promo ne correspond pas à sa définition")
        if auto_discount > 0:
            allowed = 0.0
            for auto in (sale_data.automatic_discounts or []):
                try:
                    rule = session.query(DiscountRule).filter(DiscountRule.id == uuid.UUID(str(auto.get('rule_id')))).first()
                except (ValueError, AttributeError):
                    rule = None
                if rule and rule.is_active:
                    allowed += min(float(auto.get('discount_amount') or 0), _calculate_discount(rule, subtotal))
            if auto_discount > allowed + 1:
                raise HTTPException(status_code=400, detail="Le rabais automatique ne correspond à aucune règle active")

    def record_discount_history(session, sale_id, sale_number, sale_data, customer, employee_code, user_name):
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
                        promo_code=getattr(sale_data, 'promo_code', None),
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
                manual_discount = getattr(sale_data, 'discount_amount', 0) or 0
                promo_discount_val = getattr(sale_data, 'promo_discount_amount', 0) or 0
                auto_discount_val = getattr(sale_data, 'automatic_discount_amount', 0) or 0
                # Le discount_amount global inclut tous les rabais, on doit soustraire les autres
                pure_manual = manual_discount - promo_discount_val - auto_discount_val
                
                # Vérifier si c'est un rabais manuel pur
                if pure_manual > 0 and sale_data.discount_type:
                    history = DiscountHistory(
                        sale_id=sale_id,
                        sale_number=sale_number,
                        discount_source=DiscountSource.MANUAL,
                        customer_id=sale_data.customer_id if sale_data.customer_id else None,
                        customer_name=customer.name if customer else None,
                        discount_type=sale_data.discount_type,
                        discount_value=sale_data.discount_value or 0,
                        discount_amount=pure_manual,
                        agent_code=employee_code,
                        agent_name=user_name
                    )
                    session.add(history)
    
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
        
        # Variables pour la gestion de la dette
        has_debt = False
        debt_amount = sale_data.debt_amount or 0
        amount_paid = sale_data.amount_paid if sale_data.amount_paid is not None else sale_data.total
        customer = None
        customer_name = None
        
        # === GESTION DES PAIEMENTS MULTIPLES (SPLIT PAYMENTS) ===
        if sale_data.is_split_payment and sale_data.split_payments:
            total_debt_in_split = 0
            total_paid_in_split = 0
            
            for payment in sale_data.split_payments:
                if payment.get('method') in DEBT_METHODS:
                    total_debt_in_split += payment.get('amount', 0)
                else:
                    total_paid_in_split += payment.get('amount', 0)
            
            # Calculer le total attendu (après rabais)
            # Note: sale_data.total est le total calculé par le frontend après tous les rabais
            expected_total = float(sale_data.total or 0)
            actual_total_payments = total_paid_in_split + total_debt_in_split
            
            # Vérifier si les paiements couvrent le total
            if total_debt_in_split > 0:
                has_debt = True
                debt_amount = total_debt_in_split
                amount_paid = total_paid_in_split
            elif actual_total_payments < expected_total:
                # Les paiements ne couvrent pas le total - créer une dette pour la différence
                difference = expected_total - actual_total_payments
                if difference > 0.01:  # Tolérance pour les erreurs d'arrondi
                    has_debt = True
                    debt_amount = round(difference, 2)
                    amount_paid = total_paid_in_split
            else:
                amount_paid = total_paid_in_split
        
        # === GESTION DU PAIEMENT SIMPLE (SINGLE PAYMENT) ===
        elif debt_amount > 0 or sale_data.payment_method in DEBT_METHODS:
            if sale_data.payment_method in DEBT_METHODS and debt_amount == 0:
                debt_amount = sale_data.total
                amount_paid = 0
            has_debt = True
        
        tenant = get_current_tenant()
        sale_number = generate_sale_number()
        shift_id = current_user.get('shift_id')
        user_name = current_user.get('name', employee_code)

        # Une seule transaction : verrous lignes (clients, produits), stock, vente, dette, rabais.
        # Toute erreur => rollback complet (aucun stock déduit sans vente enregistrée).
        with db_manager.get_tenant_session(tenant) as session:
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

            if has_debt and not customer:
                raise HTTPException(status_code=400, detail="Un client doit être sélectionné pour une vente à crédit")

            def check_credit_limit():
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
                except (ValueError, TypeError):
                    raise HTTPException(status_code=404, detail=f"Produit {item['product_id']} non trouvé")
                needed[pid] = needed.get(pid, 0) + int(item['quantity'])
            product_ids = sorted(needed.keys())
            products = {}
            if product_ids:
                rows = session.query(Product).filter(Product.id.in_(product_ids)).order_by(Product.id).with_for_update().all()
                products = {p.id: p for p in rows}
            for pid in product_ids:
                product = products.get(pid)
                if not product:
                    raise HTTPException(status_code=404, detail=f"Produit {pid} non trouvé")
                available_stock = product.stock or 0
                if available_stock < needed[pid]:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Stock insuffisant pour {product.name} (disponible: {available_stock}, demandé: {needed[pid]})"
                    )
            for pid in product_ids:
                products[pid].stock = (products[pid].stock or 0) - needed[pid]

            enriched_items = []
            sale_tva_total = 0
            for item in sale_data.items:
                product = products[uuid.UUID(item['product_id'])]
                unit_price = item.get('unit_price', product.price or 0)
                if float(item['quantity']) <= 0 or float(unit_price or 0) < 0:
                    raise HTTPException(status_code=400, detail=f"Quantité ou prix invalide pour {product.name}")
                if not is_admin and float(unit_price or 0) < float(product.price or 0) - 0.01:
                    raise HTTPException(status_code=400, detail=f"Le prix de {product.name} a changé ({product.price:g}). Actualisez la page et refaites la vente.")
                line_discount = float(item.get('discount_amount') or 0)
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
                check_configured_discounts(session, sale_data, calculated_subtotal, promo_discount, auto_discount)
            final_total = round(calculated_subtotal - total_discount_amount, 2)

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
                if has_debt:
                    debt_amount = min(float(debt_amount), patient_total) if sale_data.payment_method not in DEBT_METHODS else patient_total
                    amount_paid = round(patient_total - debt_amount, 2)
                else:
                    amount_paid = patient_total
                insurance_info = {
                    'member': member, 'dependent': dependent, 'rate': rate, **cov,
                    'beneficiary_name': dependent.name if dependent else customer_name,
                }

            # Contrôle du plafond de crédit (après déduction éventuelle de la part assurance)
            if has_debt and debt_amount > 0:
                check_credit_limit()

            sale_dict = {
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

            # --- Compteur d'utilisation du code promo (incrément atomique) ---
            promo_code = getattr(sale_data, 'promo_code', None)
            if promo_code and promo_discount > 0:
                session.query(PromoCode).filter(PromoCode.code == promo_code).update(
                    {PromoCode.current_uses: func.coalesce(PromoCode.current_uses, 0) + 1}, synchronize_session=False
                )

            if total_discount_amount > 0 or promo_code or getattr(sale_data, 'automatic_discounts', None):
                record_discount_history(session, sale.id, sale_number, sale_data, customer, employee_code, user_name)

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

