"""
Routes Returns - PostgreSQL Implementation
Gère les retours de ventes
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from datetime import datetime, timezone, timedelta
import uuid
import os

from auth import get_current_user, require_open_shift
from models.returns import SaleReturnCreate

router = APIRouter(prefix="/returns", tags=["Returns"])

DATABASE_TYPE = os.environ.get("DB_TYPE", "postgresql")
from database.tenant_context import get_current_tenant


if DATABASE_TYPE == "postgresql":
    from database.config import db_manager, USE_SUPABASE
    from database.models_tenant import SaleReturn as SaleReturnModel, Sale, StockMovement, Product, InsuranceClaim, InsuranceStatement, InsuranceCredit, Debt, DebtStatus
    from routes.insurance import _refresh_statement_status
    from database.models_tenant import StockMovementType
    from services.quantities import fmt_qty, to_qty
    from sqlalchemy import desc
    from sqlalchemy.orm import joinedload
    
    def get_session():
        if USE_SUPABASE:
            return db_manager.get_tenant_session(get_current_tenant())
        return db_manager.get_tenant_session(get_current_tenant())
    
    def _insurer_ratio(session, sale, claim) -> float:
        """Proportion réellement prise en charge par l'assureur sur les produits remboursables de la vente
        (part assurance d'origine / total facturé des lignes remboursables : tient compte du plafond et des rabais). Repli : taux de la carte."""
        refundable_total = 0.0
        for si in (sale.items or []):
            product = session.query(Product).filter(Product.id == si.product_id).first()
            if product is not None and not getattr(product, 'non_refundable', False):
                refundable_total += float(si.final_subtotal if si.final_subtotal is not None else si.subtotal or 0)
        if refundable_total <= 0:
            return float(claim.coverage_rate) / 100.0
        already = 0.0
        for prev in session.query(SaleReturnModel).filter(SaleReturnModel.sale_id == sale.id).all():
            already += sum(float(pi.get('insurer_refund') or 0) for pi in (prev.items or []))
        original_covered = float(claim.covered_amount or 0) + already
        return max(0.0, min(1.0, original_covered / refundable_total))

    def _money(value: float) -> float:
        """Arrondi au plus petit montant de la devise du commerce (GNF et XOF : pas de centimes)."""
        from database.repositories import SettingsRepository
        currency = SettingsRepository().get("currency", "GNF") or "GNF"
        return float(round(value)) if currency in ("GNF", "XOF") else round(value, 2)

    def _requested_quantities(return_data) -> dict:
        """{product_id: (quantité, motif)} : lignes d'un même produit regroupées, quantités nulles ou négatives refusées."""
        requested = {}
        for item in return_data.items:
            try:
                pid, qty = str(uuid.UUID(str(item.get('product_id')))), to_qty(item.get('quantity'))
            except ValueError:
                raise HTTPException(status_code=400, detail="Produit ou quantité de retour invalide")
            if qty <= 0:
                raise HTTPException(status_code=400, detail="La quantité retournée doit être supérieure à 0")
            before, reason = requested.get(pid, (0.0, None))
            requested[pid] = (to_qty(before + qty), item.get('reason') or reason)
        if not requested:
            raise HTTPException(status_code=400, detail="Aucun article à retourner")
        return requested

    def _compute_return(session, sale, return_data, lock: bool) -> dict:
        """Montants d'un retour, sans rien écrire (sert à l'aperçu et à l'enregistrement).

        - Prix réellement payé : remises de ligne et remises globales déduites.
        - Vente assurée : la part assureur n'est pas rendue au client.
        - Vente à crédit : le retour réduit d'abord la dette ; seul ce qui a été encaissé est remboursé.
        """
        requested = _requested_quantities(return_data)
        previous = session.query(SaleReturnModel).filter(SaleReturnModel.sale_id == sale.id).all()
        returned = {}  # product_id -> [quantité, montant] déjà retournés
        for prev in previous:
            for pi in (prev.items or []):
                done = returned.setdefault(str(pi.get('product_id')), [0.0, 0.0])
                done[0] = to_qty(done[0] + float(pi.get('quantity') or 0))
                done[1] += float(pi.get('refund_amount') or 0) + float(pi.get('insurer_refund') or 0)

        def line_net(si):
            return float(si.final_subtotal if si.final_subtotal is not None else si.subtotal or 0)

        # Ramené au total de la vente : couvre aussi les ventes d'avant l'enregistrement des remises par ligne
        billed = sum(line_net(si) for si in (sale.items or []))
        ratio = float(sale.total or 0) / billed if billed > 0 else 0.0
        sold = {}
        for si in (sale.items or []):
            line = sold.setdefault(str(si.product_id), {"quantity": 0.0, "paid": 0.0, "net": 0.0, "name": si.product_name, "unit_price": si.unit_price})
            line["quantity"] = to_qty(line["quantity"] + si.quantity)
            line["paid"] += line_net(si) * ratio
            line["net"] += line_net(si)

        claim = stmt = None
        if float(getattr(sale, 'insurance_amount', 0) or 0) > 0:
            q = session.query(InsuranceClaim).filter(InsuranceClaim.sale_id == sale.id)
            claim = (q.with_for_update() if lock else q).first()
        if claim is not None and claim.statement_id:
            q = session.query(InsuranceStatement).filter(InsuranceStatement.id == claim.statement_id)
            stmt = (q.with_for_update() if lock else q).first()
        insurer_ratio = _insurer_ratio(session, sale, claim) if claim is not None else 0.0

        products_q = session.query(Product).filter(Product.id.in_([uuid.UUID(pid) for pid in requested])).order_by(Product.id)
        products = {str(p.id): p for p in (products_q.with_for_update() if lock else products_q).all()}

        items, client_total, insurer_total = [], 0.0, 0.0
        for pid, (qty, reason) in requested.items():
            line, product = sold.get(pid), products.get(pid)
            if line is None:
                raise HTTPException(status_code=400, detail=f"Produit {pid} non trouvé dans cette vente")
            if product is not None and not product.sold_by_weight and line["quantity"] == int(line["quantity"]) and qty != int(qty):
                raise HTTPException(status_code=400, detail=f"{line['name']} se vend à l'unité : la quantité doit être un nombre entier")
            done_qty, done_amount = returned.get(pid, (0.0, 0.0))
            remaining_qty = to_qty(max(0.0, line["quantity"] - done_qty))
            if qty > remaining_qty:
                raise HTTPException(status_code=400, detail=f"Quantité de retour supérieure à la quantité restante ({fmt_qty(remaining_qty)}) pour {line['name']}")
            # Par cumul : des retours partiels ne rendent jamais plus que le montant payé
            refund = _money(line["paid"] * (done_qty + qty) / line["quantity"]) - _money(line["paid"] * done_qty / line["quantity"])
            refund = round(max(0.0, min(refund, line["paid"] - done_amount)), 2)
            insurer_share = 0.0
            if claim is not None and product is not None and not getattr(product, 'non_refundable', False):
                # Produit remboursable : réparti client / assureur selon la proportion réelle de la vente (non remboursable : tout au client)
                share = float(round(line["net"] * qty / line["quantity"] * insurer_ratio))  # GNF entiers
                claim_remaining = max(0.0, float(claim.covered_amount) - float(claim.rejected_amount or 0) - insurer_total)
                insurer_share = min(share, claim_remaining, refund)
            client = round(refund - insurer_share, 2)
            client_total += client
            insurer_total += insurer_share
            items.append({"product_id": pid, "product_name": line["name"], "quantity": qty, "unit_price": line["unit_price"],
                          "refund_amount": client, "insurer_refund": insurer_share, "debt_refund": 0.0,
                          "reason": reason or return_data.reason})

        # Dette de la vente : réduite d'abord, puis remboursement limité à ce que le client a réellement versé
        client_total = round(client_total, 2)
        q = session.query(Debt).filter(Debt.sale_id == sale.id)
        debt = (q.with_for_update() if lock else q).first()
        debt_part, cash = 0.0, client_total
        if debt is not None:
            never_paid = sum(float(p.get('amount') or 0) for p in (debt.payments or []) if p.get('type') in ('write_off', 'return'))
            received = (float(sale.total or 0) - float(getattr(sale, 'insurance_amount', 0) or 0)
                        - float(debt.remaining_amount or 0) - never_paid - sum(float(p.total_refund or 0) for p in previous))
            debt_part = min(client_total, float(debt.remaining_amount or 0))
            cash = round(max(0.0, min(client_total - debt_part, received)), 2)
            left = debt_part = round(debt_part, 2)
            for it in items:
                it["debt_refund"] = round(min(left, it["refund_amount"]), 2)
                left = round(left - it["debt_refund"], 2)
        return {"items": items, "products": products, "claim": claim, "stmt": stmt, "debt": debt, "client_total": client_total,
                "insurer_total": insurer_total, "debt_part": debt_part, "cash": cash}

    def generate_return_number() -> str:
        """Générer un numéro de retour unique"""
        unique_id = str(uuid.uuid4()).replace('-', '')[:8].upper()
        return f"RET-{unique_id}"
    
    def get_return_delay_days() -> int:
        """Récupérer le délai de retour configuré (tenant courant)"""
        from database.repositories import SettingsRepository
        value = SettingsRepository().get("return_delay_days")
        if value:
            try:
                return int(value)
            except (TypeError, ValueError):
                return 3
        return 3  # 3 jours par défaut
    
    def check_sale_return_eligibility(sale_created_at) -> tuple:
        """Vérifier si une vente est éligible au retour"""
        return_delay_days = get_return_delay_days()
        
        sale_date = sale_created_at
        if isinstance(sale_date, str):
            sale_date = datetime.fromisoformat(sale_date.replace('Z', '+00:00'))
        
        deadline = sale_date + timedelta(days=return_delay_days)
        now = datetime.now(timezone.utc)
        
        if now > deadline:
            days_elapsed = (now - sale_date).days
            return (False, f"Le délai de retour de {return_delay_days} jour(s) est dépassé. Cette vente date de {days_elapsed} jour(s).", 0)
        
        days_remaining = (deadline - now).days
        return (True, f"{days_remaining} jour(s) restant(s) pour le retour", days_remaining)
    
    def return_to_dict(r) -> dict:
        """Convertir un retour en dictionnaire"""
        # Le status peut être un enum ou une chaîne
        status_value = r.status.value if hasattr(r.status, 'value') else (r.status or "completed")
        return {
            "id": str(r.id),
            "return_number": r.return_number,
            "sale_id": str(r.sale_id) if r.sale_id else None,
            "total_refund": r.total_refund,
            "debt_refund": round(sum(float(i.get("debt_refund") or 0) for i in (r.items or [])), 2),
            "reason": r.reason,
            "status": status_value,
            "items": r.items or [],
            "agent_code": r.agent_code,
            "agent_name": r.agent_name,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "tenant_id": get_current_tenant()
        }
    
    # ============== ROUTES ==============
    
    @router.post("", response_model=dict)
    def create_return(
        return_data: SaleReturnCreate,
        current_user: dict = Depends(require_open_shift)
    ):
        """Créer un retour d'articles pour une vente"""
        employee_code = current_user.get('employee_code', 'N/A')
        employee_name = current_user.get('name', 'Inconnu')
        
        # Vérifier que le motif est fourni
        if not return_data.reason or not return_data.reason.strip():
            raise HTTPException(status_code=400, detail="Le motif du retour est obligatoire")
        
        with get_session() as session:
            # Vérifier que la vente existe
            sale = session.query(Sale).filter(Sale.id == uuid.UUID(return_data.sale_id)).with_for_update().first()
            if not sale:
                raise HTTPException(status_code=404, detail="Vente non trouvée")
            
            # Vérifier le délai de retour
            is_eligible, message, _ = check_sale_return_eligibility(sale.created_at)
            if not is_eligible:
                raise HTTPException(status_code=400, detail=message)
            
            r = _compute_return(session, sale, return_data, lock=True)
            return_items, claim, stmt, debt = r["items"], r["claim"], r["stmt"], r["debt"]
            total_refund, insurer_refund_total = r["cash"], r["insurer_total"]
            return_number = generate_return_number()

            for it in return_items:
                product = r["products"].get(it["product_id"])
                if not product:
                    continue
                product.stock = to_qty((product.stock or 0) + it["quantity"])
                session.add(StockMovement(
                    product_id=product.id,
                    movement_type=StockMovementType.RETURN,
                    quantity=it["quantity"],
                    stock_after=product.stock,
                    reference_type="return",
                    agent_code=employee_code,
                    reason=f"Retour vente - {return_data.reason}"
                ))

            if debt is not None and r["debt_part"] > 0:
                debt.remaining_amount = round(max(0.0, float(debt.remaining_amount) - r["debt_part"]), 2)
                debt.status = DebtStatus.PAID if debt.remaining_amount <= 0 else DebtStatus.PARTIAL
                debt.payments = list(debt.payments or []) + [{
                    "id": str(uuid.uuid4()), "type": "return", "amount": r["debt_part"], "payment_method": "return",
                    "notes": f"Retour {return_number} : {return_data.reason}",
                    "created_at": datetime.now(timezone.utc).isoformat(), "created_by": employee_code,
                }]
            
            # Impact assurance : créance non réglée → déduite ; déjà réglée (ou bordereau partiellement payé) → avoir à déduire du prochain bordereau
            insurer_deducted, insurer_credit = 0.0, 0.0
            if claim is not None and insurer_refund_total > 0:
                if claim.status == "paid" or (stmt is not None and float(stmt.paid_amount or 0) > 0):
                    insurer_credit = insurer_refund_total
                else:
                    insurer_deducted = insurer_refund_total
                    if stmt is not None and insurer_refund_total > float(stmt.total_amount or 0):
                        # le bordereau a déjà absorbé des avoirs : on ne déduit que son solde, le reste devient un avoir
                        insurer_deducted = round(float(stmt.total_amount or 0), 2)
                        insurer_credit = round(insurer_refund_total - insurer_deducted, 2)
                    claim.covered_amount = round(float(claim.covered_amount) - insurer_refund_total, 2)
                    if claim.covered_amount - float(claim.rejected_amount or 0) <= 0.009:
                        claim.status = "cancelled"
                    if stmt is not None:
                        stmt.total_amount = round(max(0.0, float(stmt.total_amount or 0) - insurer_deducted), 2)
                        _refresh_statement_status(stmt)
                claim.notes = ((claim.notes + " | ") if claim.notes else "") + (
                    f"Retour : avoir de {insurer_credit:,.0f} GNF dû à l'assureur (à déduire du prochain bordereau)" if insurer_credit
                    else f"Retour : {insurer_deducted:,.0f} GNF déduit de la créance")
            
            # Créer le retour
            new_return = SaleReturnModel(
                return_number=return_number,
                sale_id=sale.id,
                total_refund=total_refund,
                reason=return_data.reason,
                status="completed",
                items=return_items,
                agent_code=employee_code,
                agent_name=employee_name
            )
            session.add(new_return)
            session.flush()
            if insurer_credit > 0:
                session.add(InsuranceCredit(
                    insurer_id=claim.insurer_id, member_id=claim.member_id, claim_id=claim.id, sale_id=sale.id,
                    sale_number=sale.sale_number, return_id=new_return.id, return_number=return_number,
                    beneficiary_name=claim.beneficiary_name, amount=round(insurer_credit, 2),
                    reason=f"Retour {return_number} sur vente {sale.sale_number} réglée — {return_data.reason}",
                    status="pending", created_by=employee_code,
                ))
            session.commit()
            session.refresh(new_return)
            
            result = return_to_dict(new_return)
            result["sale_number"] = sale.sale_number
            result["debt_refund"] = r["debt_part"]
            result["insurer_refund"] = round(insurer_refund_total, 2)
            result["insurer_deducted"] = round(insurer_deducted, 2)
            result["insurer_credit"] = round(insurer_credit, 2)
            return result
    
    @router.post("/preview")
    def preview_return(return_data: SaleReturnCreate, current_user: dict = Depends(get_current_user)):
        """Répartition client / dette / assureur d'un retour avant validation (aucune écriture)."""
        with get_session() as session:
            sale = session.query(Sale).filter(Sale.id == uuid.UUID(return_data.sale_id)).first()
            if not sale:
                raise HTTPException(status_code=404, detail="Vente non trouvée")
            r = _compute_return(session, sale, return_data, lock=False)
            claim, stmt = r["claim"], r["stmt"]
            mode = None
            if claim is not None:
                mode = "credit" if (claim.status == "paid" or (stmt is not None and float(stmt.paid_amount or 0) > 0)) else "deduct"
            return {"client_refund": r["cash"], "debt_refund": r["debt_part"], "insurer_refund": round(r["insurer_total"], 2), "insurer_mode": mode,
                    "insurer_name": getattr(claim.insurer, 'name', None) if claim is not None and getattr(claim, 'insurer', None) else None}

    @router.get("", response_model=List[dict])
    def get_returns(
        sale_id: Optional[str] = None,
        limit: int = 100,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer tous les retours"""
        with get_session() as session:
            query = session.query(SaleReturnModel)
            
            if sale_id:
                try:
                    query = query.filter(SaleReturnModel.sale_id == uuid.UUID(sale_id))
                except ValueError:
                    pass
            
            returns = query.order_by(desc(SaleReturnModel.created_at)).limit(limit).all()
            return [return_to_dict(r) for r in returns]
    
    @router.get("/history", response_model=List[dict])
    def get_returns_history(
        limit: int = 50,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer l'historique des retours"""
        with get_session() as session:
            returns = session.query(SaleReturnModel).order_by(desc(SaleReturnModel.created_at)).limit(limit).all()
            return [return_to_dict(r) for r in returns]
    
    @router.get("/check-eligibility/{sale_id}", response_model=dict)
    def check_eligibility_alt(
        sale_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Vérifier l'éligibilité d'une vente au retour (route alternative)"""
        with get_session() as session:
            sale = session.query(Sale).filter(Sale.id == uuid.UUID(sale_id)).first()
            if not sale:
                raise HTTPException(status_code=404, detail="Vente non trouvée")
            
            is_eligible, message, days_remaining = check_sale_return_eligibility(sale.created_at)
            
            return {
                "sale_id": sale_id,
                "is_eligible": is_eligible,
                "message": message,
                "days_remaining": days_remaining,
                "return_delay_days": get_return_delay_days()
            }
    
    @router.get("/sale/{sale_id}", response_model=List[dict])
    def get_returns_by_sale(
        sale_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer les retours pour une vente spécifique"""
        with get_session() as session:
            try:
                returns = session.query(SaleReturnModel).filter(
                    SaleReturnModel.sale_id == uuid.UUID(sale_id)
                ).order_by(desc(SaleReturnModel.created_at)).all()
                return [return_to_dict(r) for r in returns]
            except ValueError:
                return []
    
    @router.get("/sale/{sale_id}/eligibility", response_model=dict)
    def check_eligibility(
        sale_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Vérifier l'éligibilité d'une vente au retour"""
        with get_session() as session:
            sale = session.query(Sale).filter(Sale.id == uuid.UUID(sale_id)).first()
            if not sale:
                raise HTTPException(status_code=404, detail="Vente non trouvée")
            
            is_eligible, message, days_remaining = check_sale_return_eligibility(sale.created_at)
            
            return {
                "sale_id": sale_id,
                "is_eligible": is_eligible,
                "message": message,
                "days_remaining": days_remaining,
                "return_delay_days": get_return_delay_days()
            }
    
    from fastapi import Query
    
    @router.get("/history/paginated")
    def get_operations_history_paginated(
        page: int = Query(default=1, ge=1),
        limit: int = Query(default=20, ge=1, le=100),
        type_filter: Optional[str] = Query(default=None, description="all, sale, return"),
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer l'historique des opérations (ventes + retours) avec pagination optimisée"""
        with get_session() as session:
            operations = []
            offset = (page - 1) * limit
            
            # Pour le mode "all", on doit calculer le total et charger intelligemment
            # On utilise une limite basée sur la page demandée
            max_items_to_fetch = (page + 2) * limit  # Charger un peu plus pour permettre le scroll
            
            # Requête optimisée pour les ventes avec eager loading
            if type_filter in [None, 'all', 'sale']:
                sales_query = session.query(Sale).options(
                    joinedload(Sale.customer)
                ).filter(
                    Sale.status == 'completed'
                ).order_by(desc(Sale.created_at))
                
                if type_filter == 'sale':
                    total_sales = sales_query.count()
                    sales = sales_query.offset(offset).limit(limit).all()
                    
                    for sale in sales:
                        customer_name = sale.customer.name if sale.customer else 'Client anonyme'
                        operations.append({
                            "id": str(sale.id),
                            "type": "sale",
                            "operation_number": sale.sale_number,
                            "amount": sale.total or 0,
                            "items_count": len(sale.items or []),
                            "employee_code": sale.agent_code,
                            "user_name": sale.agent_name,
                            "user_role": None,
                            "customer_name": customer_name,
                            "payment_method": sale.payment_method.value if sale.payment_method else None,
                            "date": sale.created_at.isoformat() if sale.created_at else None,
                            "created_at": sale.created_at.isoformat() if sale.created_at else None,
                            "details": None
                        })
                    
                    return {
                        "items": operations,
                        "total": total_sales,
                        "page": page,
                        "limit": limit,
                        "pages": (total_sales + limit - 1) // limit if total_sales > 0 else 1,
                        "has_next": page < ((total_sales + limit - 1) // limit),
                        "has_prev": page > 1
                    }
                else:
                    # Mode "all": limiter les ventes chargées
                    sales = sales_query.limit(max_items_to_fetch).all()
                    for sale in sales:
                        customer_name = sale.customer.name if sale.customer else 'Client anonyme'
                        operations.append({
                            "id": str(sale.id),
                            "type": "sale",
                            "operation_number": sale.sale_number,
                            "amount": sale.total or 0,
                            "items_count": len(sale.items or []),
                            "employee_code": sale.agent_code,
                            "user_name": sale.agent_name,
                            "user_role": None,
                            "customer_name": customer_name,
                            "payment_method": sale.payment_method.value if sale.payment_method else None,
                            "date": sale.created_at.isoformat() if sale.created_at else None,
                            "created_at": sale.created_at.isoformat() if sale.created_at else None,
                            "details": None
                        })
            
            # Requête optimisée pour les retours
            if type_filter in [None, 'all', 'return']:
                returns_query = session.query(SaleReturnModel).order_by(desc(SaleReturnModel.created_at))
                
                if type_filter == 'return':
                    total_returns = returns_query.count()
                    returns = returns_query.offset(offset).limit(limit).all()
                    
                    for r in returns:
                        sale = session.query(Sale).filter(Sale.id == r.sale_id).first()
                        operations.append({
                            "id": str(r.id),
                            "type": "return",
                            "operation_number": r.return_number,
                            "amount": r.total_refund,
                            "items_count": len(r.items or []),
                            "employee_code": r.agent_code,
                            "user_name": r.agent_name,
                            "user_role": None,
                            "reason": r.reason,
                            "sale_number": sale.sale_number if sale else None,
                            "date": r.created_at.isoformat() if r.created_at else None,
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                            "details": {
                                "id": str(r.id),
                                "return_number": r.return_number,
                                "sale_id": str(r.sale_id) if r.sale_id else None,
                                "sale_number": sale.sale_number if sale else None,
                                "total_refund": r.total_refund,
                                "reason": r.reason,
                                "items": r.items or [],
                                "agent_code": r.agent_code,
                                "agent_name": r.agent_name,
                                "employee_code": r.agent_code,
                                "created_at": r.created_at.isoformat() if r.created_at else None
                            }
                        })
                    
                    return {
                        "items": operations,
                        "total": total_returns,
                        "page": page,
                        "limit": limit,
                        "pages": (total_returns + limit - 1) // limit if total_returns > 0 else 1,
                        "has_next": page < ((total_returns + limit - 1) // limit),
                        "has_prev": page > 1
                    }
                else:
                    # Mode "all": limiter les retours chargés
                    returns = returns_query.limit(max_items_to_fetch).all()
                    # Pré-charger les ventes associées
                    sale_ids = [r.sale_id for r in returns if r.sale_id]
                    sales_map = {}
                    if sale_ids:
                        related_sales = session.query(Sale).filter(Sale.id.in_(sale_ids)).all()
                        sales_map = {s.id: s for s in related_sales}
                    
                    for r in returns:
                        sale = sales_map.get(r.sale_id)
                        operations.append({
                            "id": str(r.id),
                            "type": "return",
                            "operation_number": r.return_number,
                            "amount": r.total_refund,
                            "items_count": len(r.items or []),
                            "employee_code": r.agent_code,
                            "user_name": r.agent_name,
                            "user_role": None,
                            "reason": r.reason,
                            "sale_number": sale.sale_number if sale else None,
                            "date": r.created_at.isoformat() if r.created_at else None,
                            "created_at": r.created_at.isoformat() if r.created_at else None,
                            "details": {
                                "id": str(r.id),
                                "return_number": r.return_number,
                                "sale_id": str(r.sale_id) if r.sale_id else None,
                                "sale_number": sale.sale_number if sale else None,
                                "total_refund": r.total_refund,
                                "reason": r.reason,
                                "items": r.items or [],
                                "agent_code": r.agent_code,
                                "agent_name": r.agent_name,
                                "employee_code": r.agent_code,
                                "created_at": r.created_at.isoformat() if r.created_at else None
                            }
                        })
            
            # Trier par date décroissante (pour le mode "all")
            operations.sort(key=lambda x: x.get('created_at') or '', reverse=True)
            
            # Calculer le total approximatif (basé sur les éléments chargés)
            total = len(operations)
            
            # Pagination
            paginated_operations = operations[offset:offset + limit]
            
            # Calculer le nombre de pages basé sur les éléments disponibles
            pages = (total + limit - 1) // limit if total > 0 else 1
            
            return {
                "items": paginated_operations,
                "total": total,
                "page": page,
                "limit": limit,
                "pages": pages,
                "has_next": len(paginated_operations) == limit,
                "has_prev": page > 1
            }
    
    @router.get("/history/operations", response_model=List[dict])
    def get_operations_history(
        limit: int = 50,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer l'historique des opérations (ventes + retours)"""
        with get_session() as session:
            # Récupérer les retours
            returns = session.query(SaleReturnModel).order_by(desc(SaleReturnModel.created_at)).limit(limit).all()
            
            operations = []
            for r in returns:
                operations.append({
                    "id": str(r.id),
                    "type": "return",
                    "reference": r.return_number,
                    "amount": r.total_refund,
                    "items_count": len(r.items or []),
                    "agent_code": r.agent_code,
                    "agent_name": r.agent_name,
                    "reason": r.reason,
                    "created_at": r.created_at.isoformat() if r.created_at else None
                })
            
            return operations
    
    # Route avec paramètre dynamique - doit être à la fin pour éviter les conflits
    @router.get("/{return_id}", response_model=dict)
    def get_return(
        return_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer un retour par ID"""
        with get_session() as session:
            try:
                ret = session.query(SaleReturnModel).filter(SaleReturnModel.id == uuid.UUID(return_id)).first()
            except ValueError:
                ret = session.query(SaleReturnModel).filter(SaleReturnModel.return_number == return_id).first()
            
            if not ret:
                raise HTTPException(status_code=404, detail="Retour non trouvé")
            
            return return_to_dict(ret)
