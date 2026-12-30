"""
Routes - PostgreSQL Implementation
"""
from fastapi import APIRouter, Depends
from datetime import datetime, timezone, timedelta
import os
import logging

logger = logging.getLogger(__name__)

from auth import require_role, get_current_user
from services.tz_service import get_pharmacy_tz, local_day_bounds, parse_local_date, to_local_day_str, now_local

DATABASE_TYPE = os.environ.get("DATABASE_TYPE", "postgresql")
from database.tenant_context import get_current_tenant
from services.pricing import estimate_purchase_price


router = APIRouter(prefix="/reports", tags=["Reports"])

PAYMENT_METHOD_LABELS = {
    'cash': 'Espèces',
    'card': 'Carte bancaire',
    'check': 'Chèque',
    'orange_money': 'Orange Money',
    'mtn_money': 'MTN Money',
    'mobile_money': 'Mobile Money',
    'credit': 'Crédit/Dette',
    'mixed': 'Paiement mixte',
    'insurance': 'Part assurance (créance assureur)',
}

if DATABASE_TYPE == "postgresql":
    # ============ PostgreSQL Implementation ============
    from database.config import db_manager, USE_SUPABASE
    from database.models_tenant import Sale, SaleStatus, Product, Prescription, PrescriptionStatus, Setting, SaleReturn
    from sqlalchemy import func, and_
    
    def get_session():
        if USE_SUPABASE:
            return db_manager.get_tenant_session(get_current_tenant())
        return db_manager.get_tenant_session(get_current_tenant())
    
    def returned_debt(r) -> float:
        """Part d'un retour déduite de la dette du client : elle réduit le chiffre d'affaires sans sortir de la caisse."""
        return sum(float(i.get("debt_refund") or 0) for i in (r.items or []))

    def returned_insurer(r) -> float:
        """Part d'un retour déduite de la créance de l'assureur (ou due en avoir) : elle non plus ne sort pas de la caisse."""
        return sum(float(i.get("insurer_refund") or 0) for i in (r.items or []))

    def returned_value(r) -> float:
        """Valeur entière des articles rendus, comme la vente l'avait comptée : part du client et part de l'assureur."""
        return float(r.total_refund or 0) + returned_debt(r) + returned_insurer(r)

    @router.get("/dashboard")
    def get_dashboard_stats(current_user: dict = Depends(get_current_user)):
        """Get dashboard statistics"""
        day_start, day_end = local_day_bounds()
        
        with get_session() as session:
            # Ventes du jour
            today_sales = session.query(Sale).filter(
                Sale.created_at >= day_start,
                Sale.created_at < day_end,
                Sale.status != SaleStatus.CANCELLED
            ).all()
            
            today_gross = sum(s.total or 0 for s in today_sales)
            today_returns = session.query(SaleReturn).filter(
                SaleReturn.created_at >= day_start,
                SaleReturn.created_at < day_end,
                SaleReturn.status == "completed",
            ).all()
            today_returns_total = sum(returned_value(r) for r in today_returns)
            today_revenue = today_gross - today_returns_total
            from database.models_tenant import Debt as CustomerDebt
            today_write_offs_total = 0.0
            today_write_offs_count = 0
            for (payments,) in session.query(CustomerDebt.payments).filter(CustomerDebt.payments != None).all():
                for p in payments or []:
                    if p.get("type") != "write_off":
                        continue
                    try:
                        at = datetime.fromisoformat(str(p.get("created_at", "")).replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    if at.tzinfo is None:
                        at = at.replace(tzinfo=timezone.utc)
                    if day_start <= at < day_end:
                        today_write_offs_total += float(p.get("amount") or 0)
                        today_write_offs_count += 1
            
            # Produits
            products = session.query(Product).filter(Product.is_active == True).all()
            low_stock_count = len([p for p in products if (p.stock or 0) <= (p.min_stock or 10)])
            
            # Ordonnances en attente
            pending_prescriptions = session.query(Prescription).filter(
                Prescription.status == PrescriptionStatus.PENDING
            ).count()
            
            # Valeur du stock (estimation simple)
            total_stock_value = sum((p.stock or 0) * estimate_purchase_price(p.price, p.purchase_price) for p in products)
            
            # Méthode de valorisation
            setting = session.query(Setting).filter(Setting.key == 'stock_valuation_method').first()
            method = setting.value if setting else 'weighted_average'
            
            return {
                "today_sales_count": len(today_sales),
                "today_revenue": today_revenue,
                "today_gross_revenue": today_gross,
                "today_returns_total": today_returns_total,
                "today_returns_count": len(today_returns),
                "today_write_offs_total": today_write_offs_total,
                "today_write_offs_count": today_write_offs_count,
                "total_products": len(products),
                "low_stock_count": low_stock_count,
                "pending_prescriptions": pending_prescriptions,
                "insurance_overdue": _insurance_overdue(),
                "total_stock_value": round(total_stock_value, 2),
                "stock_valuation_method": method
            }
    
    def _insurance_overdue():
        try:
            from routes.insurance import overdue_summary
            return overdue_summary()
        except Exception as e:
            logger.warning(f"insurance overdue summary: {e}")
            return {"count": 0, "amount": 0, "days": 30}

    @router.get("/today-sales-by-payment")
    def get_today_sales_by_payment(
        date: str = None,
        current_user: dict = Depends(get_current_user)
    ):
        """Get sales breakdown by payment method for a specific date"""
        tz = get_pharmacy_tz()
        local_date = parse_local_date(date) if date else None
        if local_date is None:
            local_date = now_local(tz).date()
        
        day_start, day_end = local_day_bounds(local_date, tz)
        
        with get_session() as session:
            sales = session.query(Sale).filter(
                and_(
                    Sale.created_at >= day_start,
                    Sale.created_at < day_end,
                    Sale.status != SaleStatus.CANCELLED
                )
            ).all()
            
            by_payment = {}
            
            # Variables pour les rabais
            total_discount = 0
            discount_count = 0
            
            def add_to_payment(method, amount, is_partial=False):
                """
                Ajoute un montant à un mode de paiement.
                is_partial=True signifie que c'est une partie d'une vente mixte
                """
                if method not in by_payment:
                    by_payment[method] = {
                        "method": method,
                        "label": PAYMENT_METHOD_LABELS.get(method, method.replace('_', ' ').title()),
                        "count": 0,
                        "total": 0,
                        "full_sales_count": 0,
                        "partial_sales_count": 0
                    }
                by_payment[method]["total"] += amount
                if is_partial:
                    by_payment[method]["partial_sales_count"] += 1
                else:
                    by_payment[method]["full_sales_count"] += 1
                by_payment[method]["count"] = by_payment[method]["full_sales_count"] + by_payment[method]["partial_sales_count"]
            
            for sale in sales:
                # Comptabiliser les rabais
                sale_discount = sale.discount or 0
                if sale_discount > 0:
                    total_discount += sale_discount
                    discount_count += 1
                
                # Pour les ventes mixtes (split payments), ventiler par mode de paiement
                if sale.is_split_payment and sale.split_payments:
                    for payment in sale.split_payments:
                        method = payment.get('method', 'cash')
                        # Ignorer 'debt' car c'est pas un mode de paiement réel
                        if method == 'debt':
                            continue
                        amount = float(payment.get('amount', 0))
                        add_to_payment(method, amount, is_partial=True)
                else:
                    # Vente simple : la part assurance est une créance sur l'assureur, pas un encaissement
                    method = sale.payment_method.value if sale.payment_method else 'cash'
                    ins_amount = float(getattr(sale, 'insurance_amount', 0) or 0)
                    add_to_payment(method, (sale.total or 0) - ins_amount, is_partial=False)
                    if ins_amount > 0:
                        add_to_payment('insurance', ins_amount, is_partial=True)
            
            total_revenue = sum(s.total or 0 for s in sales)
            day_returns = session.query(SaleReturn).filter(
                SaleReturn.created_at >= day_start,
                SaleReturn.created_at < day_end,
                SaleReturn.status == "completed",
            ).all()
            returns_total = sum(returned_value(r) for r in day_returns)
            
            return {
                "date": local_date.isoformat(),
                "total_sales": len(sales),
                "total_revenue": total_revenue,
                "returns_total": returns_total,
                "returns_count": len(day_returns),
                "net_revenue": total_revenue - returns_total,
                "by_payment_method": list(by_payment.values()),
                "discount_info": {
                    "total_discount": total_discount,
                    "discount_count": discount_count
                }
            }
    
    @router.get("/weekly")
    def get_weekly_stats(current_user: dict = Depends(get_current_user)):
        """Get weekly sales statistics"""
        tz = get_pharmacy_tz()
        today_local = now_local(tz).date()
        week_start_utc, _ = local_day_bounds(today_local - timedelta(days=6), tz)
        
        with get_session() as session:
            sales = session.query(Sale).filter(
                and_(
                    Sale.created_at >= week_start_utc,
                    Sale.status != SaleStatus.CANCELLED
                )
            ).all()
            
            daily_stats = {}
            for i in range(7):
                day_str = (today_local - timedelta(days=6-i)).strftime('%Y-%m-%d')
                daily_stats[day_str] = {"date": day_str, "sales_count": 0, "revenue": 0}
            
            for sale in sales:
                if sale.created_at:
                    day_str = to_local_day_str(sale.created_at, tz)
                    if day_str in daily_stats:
                        daily_stats[day_str]["sales_count"] += 1
                        daily_stats[day_str]["revenue"] += sale.total or 0
            
            return {
                "period": "7 derniers jours",
                "start_date": (today_local - timedelta(days=6)).strftime('%Y-%m-%d'),
                "end_date": today_local.strftime('%Y-%m-%d'),
                "daily_stats": list(daily_stats.values()),
                "total_sales": len(sales),
                "total_revenue": sum(s.total or 0 for s in sales)
            }
    
    @router.get("/stock-alerts")
    def get_stock_alerts(current_user: dict = Depends(get_current_user)):
        """Get products with low stock"""
        with get_session() as session:
            products = session.query(Product).filter(Product.is_active == True).all()
            
            alerts = []
            for p in products:
                stock = p.stock or 0
                min_stock = p.min_stock or 10
                if stock <= min_stock:
                    alerts.append({
                        "id": str(p.id),
                        "name": p.name,
                        "current_stock": stock,
                        "min_stock": min_stock,
                        "shortage": max(0, min_stock - stock),
                        "status": "critical" if stock == 0 else "warning"
                    })
            
            alerts.sort(key=lambda x: x['shortage'], reverse=True)
            
            return {
                "total_alerts": len(alerts),
                "critical_count": len([a for a in alerts if a['status'] == 'critical']),
                "warning_count": len([a for a in alerts if a['status'] == 'warning']),
                "alerts": alerts
            }
    
    @router.get("/sales")
    def get_sales_report(
        days: int = 30,
        start_date: str = None,
        end_date: str = None,
        current_user: dict = Depends(get_current_user)
    ):
        """Get sales report for a period (start/end dates) or the last N days - used for charts"""
        tz = get_pharmacy_tz()
        today_local = now_local(tz).date()
        
        if start_date or end_date:
            sd = parse_local_date(start_date) or today_local.replace(day=1)
            ed = parse_local_date(end_date) or today_local
        else:
            sd = today_local - timedelta(days=days-1)
            ed = today_local
        if sd > ed:
            sd, ed = ed, sd
        
        start_utc, _ = local_day_bounds(sd, tz)
        _, end_utc = local_day_bounds(ed, tz)
        
        with get_session() as session:
            sales = session.query(Sale).filter(
                and_(
                    Sale.created_at >= start_utc,
                    Sale.created_at < end_utc,
                    Sale.status != SaleStatus.CANCELLED
                )
            ).all()
            
            # Agrégation par jour (fuseau pharmacie)
            daily_stats = {}
            nb_days = (ed - sd).days + 1
            for i in range(nb_days):
                day_str = (sd + timedelta(days=i)).strftime('%Y-%m-%d')
                daily_stats[day_str] = {"count": 0, "revenue": 0}
            
            for sale in sales:
                if sale.created_at:
                    day_str = to_local_day_str(sale.created_at, tz)
                    if day_str in daily_stats:
                        daily_stats[day_str]["count"] += 1
                        daily_stats[day_str]["revenue"] += sale.total or 0
            
            total_revenue = sum(s.total or 0 for s in sales)
            
            return {
                "start_date": sd.strftime('%Y-%m-%d'),
                "end_date": ed.strftime('%Y-%m-%d'),
                "total_sales": len(sales),
                "total_revenue": round(total_revenue, 2),
                "daily_stats": daily_stats
            }

    @router.get("/sales-summary")
    def get_sales_summary(
        start_date: str = None,
        end_date: str = None,
        current_user: dict = Depends(get_current_user)
    ):
        """Get sales summary for a date range"""
        tz = get_pharmacy_tz()
        now = datetime.now(timezone.utc)
        
        sd = parse_local_date(start_date) if start_date else None
        if sd:
            start, _ = local_day_bounds(sd, tz)
        else:
            first_of_month = now_local(tz).date().replace(day=1)
            start, _ = local_day_bounds(first_of_month, tz)
            sd = first_of_month
        
        ed = parse_local_date(end_date) if end_date else None
        if ed:
            _, end = local_day_bounds(ed, tz)
        else:
            end = now
            ed = now_local(tz).date()
        
        with get_session() as session:
            sales = session.query(Sale).filter(
                and_(
                    Sale.created_at >= start,
                    Sale.created_at < end,
                    Sale.status != SaleStatus.CANCELLED
                )
            ).all()
            
            total_revenue = sum(s.total or 0 for s in sales)
            total_items = sum(len(s.items) if s.items else 0 for s in sales)
            avg_sale = total_revenue / len(sales) if sales else 0
            
            # Par mode de paiement
            by_payment = {}
            for sale in sales:
                method = sale.payment_method.value if sale.payment_method else 'cash'
                if method not in by_payment:
                    by_payment[method] = {"count": 0, "total": 0}
                by_payment[method]["count"] += 1
                by_payment[method]["total"] += sale.total or 0
            
            return {
                "start_date": sd.strftime('%Y-%m-%d'),
                "end_date": ed.strftime('%Y-%m-%d'),
                "total_sales": len(sales),
                "total_revenue": round(total_revenue, 2),
                "total_items_sold": total_items,
                "average_sale": round(avg_sale, 2),
                "by_payment_method": by_payment
            }

    def _accounting_data(start_date: str = None, end_date: str = None) -> dict:
        """Résumé comptable : CA brut, rabais (par source), retours, CA net, dépenses, casses valorisées, solde fournisseurs."""
        from database.models_tenant import (
            DiscountHistory, SaleReturn, StockMovement as SM,
            StockMovementType as SMT, Product, SupplierDebt,
        )
        
        tz = get_pharmacy_tz()
        today_local = now_local(tz).date()
        
        sd = parse_local_date(start_date) if start_date else today_local.replace(day=1)
        ed = parse_local_date(end_date) if end_date else today_local
        start, _ = local_day_bounds(sd, tz)
        _, end = local_day_bounds(ed, tz)
        
        with get_session() as session:
            # Ventes de la période (hors annulées)
            sales = session.query(Sale).filter(
                Sale.created_at >= start,
                Sale.created_at < end,
                Sale.status != SaleStatus.CANCELLED
            ).all()
            
            gross = sum(s.subtotal or 0 for s in sales)
            discounts_total = sum(s.discount or 0 for s in sales)
            net_sales = sum(s.total or 0 for s in sales)
            
            # Rabais ventilés par source
            discount_rows = session.query(DiscountHistory).filter(
                DiscountHistory.created_at >= start,
                DiscountHistory.created_at < end,
            ).all()
            by_source = {}
            for d in discount_rows:
                src = d.discount_source.value if hasattr(d.discount_source, 'value') else str(d.discount_source)
                if src not in by_source:
                    by_source[src] = {"count": 0, "amount": 0}
                by_source[src]["count"] += 1
                by_source[src]["amount"] += d.discount_amount or 0
            
            # Retours : somme rendue, part déduite d'une dette et part de l'assureur
            returns = session.query(SaleReturn).filter(
                SaleReturn.created_at >= start,
                SaleReturn.created_at < end,
            ).all()
            returns_total = sum(returned_value(r) for r in returns)
            returns_on_debt = sum(returned_debt(r) for r in returns)
            ins_returns_total = sum(returned_insurer(r) for r in returns)
            
            # Casses / pertes validées, valorisées au coût d'achat
            losses = session.query(SM).filter(
                SM.created_at >= start,
                SM.created_at < end,
                SM.movement_type == SMT.LOSS,
                SM.validation_status == 'validated',
            ).all()
            losses_value = 0.0
            losses_qty = 0
            for m in losses:
                product = session.query(Product).filter(Product.id == m.product_id).first()
                unit_cost = (product.purchase_price if product and product.purchase_price else 0) or 0
                qty = abs(m.quantity or 0)
                losses_qty += qty
                losses_value += qty * unit_cost
            
            pending_losses_count = session.query(SM).filter(
                SM.created_at >= start,
                SM.created_at < end,
                SM.movement_type == SMT.LOSS,
            ).filter((SM.validation_status == 'pending') | (SM.validation_status.is_(None))).count()
            
            # Créances clients abandonnées sur la période (perte sur créances irrécouvrables)
            from database.models_tenant import Debt as CustomerDebt, Customer as CustomerModel
            write_offs = []
            wo_rows = session.query(CustomerDebt, CustomerModel.name).outerjoin(
                CustomerModel, CustomerModel.id == CustomerDebt.customer_id
            ).filter(CustomerDebt.payments != None).all()
            for debt, customer_name in wo_rows:
                for p in (debt.payments or []):
                    if p.get("type") != "write_off":
                        continue
                    try:
                        at = datetime.fromisoformat(str(p.get("created_at", "")).replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    if at.tzinfo is None:
                        at = at.replace(tzinfo=timezone.utc)
                    if start <= at < end:
                        write_offs.append({
                            "date": at.isoformat(),
                            "customer_name": customer_name or "Client inconnu",
                            "debt_id": str(debt.id),
                            "sale_id": str(debt.sale_id) if debt.sale_id else None,
                            "amount": float(p.get("amount") or 0),
                            "reason": p.get("reason") or "",
                            "created_by": p.get("created_by") or "",
                        })
            write_offs.sort(key=lambda w: w["date"])
            write_offs_total = sum(w["amount"] for w in write_offs)
            
            # Part des ventes de la période vendue à crédit (non encaissée) et remboursements de dettes encaissés
            sale_ids = [s.id for s in sales]
            credit_part = 0.0
            if sale_ids:
                credit_part = float(session.query(func.coalesce(func.sum(CustomerDebt.original_amount), 0)).filter(
                    CustomerDebt.sale_id.in_(sale_ids)
                ).scalar() or 0)
            credit_part -= returns_on_debt  # articles rendus et déduits de la dette : ni encaissés, ni encore dus
            insurance_part = sum(float(getattr(s, 'insurance_amount', 0) or 0) for s in sales)
            debt_payments_total = 0.0
            debt_payments_count = 0
            debt_payments_by_method = {}
            for debt, _name in wo_rows:
                for p in (debt.payments or []):
                    if p.get("type") in ("write_off", "return"):
                        continue
                    try:
                        at = datetime.fromisoformat(str(p.get("created_at", "")).replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    if at.tzinfo is None:
                        at = at.replace(tzinfo=timezone.utc)
                    if start <= at < end:
                        amt = float(p.get("amount") or 0)
                        debt_payments_total += amt
                        debt_payments_count += 1
                        m = str(p.get("payment_method") or "cash")
                        debt_payments_by_method[m] = debt_payments_by_method.get(m, 0.0) + amt
            
            # Fournisseurs : solde courant + mouvements de la période (paiements décaissés, avoirs, abandons)
            from database.models_tenant import Supplier as SupplierModel
            sup_rows = session.query(SupplierDebt, SupplierModel.name).outerjoin(
                SupplierModel, SupplierModel.id == SupplierDebt.supplier_id
            ).all()
            outstanding = sum(
                d.remaining_amount or 0 for d, _n in sup_rows
                if (d.status.value if hasattr(d.status, 'value') else str(d.status)).lower() not in ('paid', 'cancelled')
            )
            def _in_period(p):
                try:
                    at = datetime.fromisoformat(str(p.get("date") or p.get("created_at") or "").replace("Z", "+00:00"))
                except ValueError:
                    return False
                if at.tzinfo is None:
                    at = at.replace(tzinfo=timezone.utc)
                return start <= at < end
            sup_payments_total, sup_payments_count, sup_payments_by_method = 0.0, 0, {}
            avoirs_period, avoirs_count, avoirs_items = 0.0, 0, []
            sup_write_offs_total, sup_write_offs_items = 0.0, []
            for d, supplier_name in sup_rows:
                for p in (d.payments or []):
                    if not _in_period(p):
                        continue
                    amt = float(p.get("amount") or 0)
                    base = {"date": p.get("date"), "supplier_name": supplier_name or "Fournisseur inconnu",
                            "debt_id": str(d.id), "amount": amt, "reason": p.get("reason") or "",
                            "notes": p.get("notes") or "", "recorded_by": p.get("recorded_by") or ""}
                    kind = p.get("type")
                    if kind == "credit":
                        avoirs_period += amt
                        avoirs_count += 1
                        avoirs_items.append(base)
                    elif kind == "write_off":
                        sup_write_offs_total += amt
                        sup_write_offs_items.append(base)
                    else:
                        sup_payments_total += amt
                        sup_payments_count += 1
                        m = str(p.get("method") or "cash")
                        sup_payments_by_method[m] = sup_payments_by_method.get(m, 0.0) + amt
            
            # Assurances : part assurance des ventes (créance), règlements encaissés, rejets, bordereaux, solde dû
            from database.models_tenant import InsuranceClaim, InsuranceStatement, Insurer as InsurerModel
            ins_payments_total, ins_payments_count, ins_payments_by_method, ins_payments_items = 0.0, 0, {}, []
            stmt_rows = session.query(InsuranceStatement, InsurerModel.name).outerjoin(
                InsurerModel, InsurerModel.id == InsuranceStatement.insurer_id
            ).all()
            statements_created = sum(1 for st, _n in stmt_rows if st.created_at and start <= st.created_at < end)
            for st, insurer_name in stmt_rows:
                for p in (st.payments or []):
                    if not _in_period(p):
                        continue
                    amt = float(p.get("amount") or 0)
                    ins_payments_total += amt
                    ins_payments_count += 1
                    m = str(p.get("method") or "transfer")
                    ins_payments_by_method[m] = ins_payments_by_method.get(m, 0.0) + amt
                    ins_payments_items.append({"date": p.get("date"), "insurer_name": insurer_name or "Assureur",
                                               "statement_number": st.statement_number, "amount": amt,
                                               "method": m, "reference": p.get("reference") or "", "recorded_by": p.get("recorded_by") or ""})
            ins_outstanding = float(session.query(func.coalesce(func.sum(InsuranceClaim.covered_amount - InsuranceClaim.rejected_amount), 0))
                                    .filter(InsuranceClaim.status.in_(["pending", "submitted"])).scalar() or 0)
            ins_rejected_rows = session.query(InsuranceClaim).filter(
                InsuranceClaim.rejected_amount > 0, InsuranceClaim.updated_at >= start, InsuranceClaim.updated_at < end
            ).all()
            ins_rejected_total = sum(float(c.rejected_amount or 0) for c in ins_rejected_rows)
            ins_claims_period = session.query(func.count(InsuranceClaim.id)).filter(
                InsuranceClaim.created_at >= start, InsuranceClaim.created_at < end).scalar() or 0
            # Avoirs dus aux assureurs pour des retours sur ventes assurées
            from database.models_tenant import InsuranceCredit
            ins_credits_period = session.query(InsuranceCredit).filter(InsuranceCredit.created_at >= start, InsuranceCredit.created_at < end).all()
            ins_credits_total = sum(float(c.amount or 0) for c in ins_credits_period)
            ins_credits_pending = float(session.query(func.coalesce(func.sum(InsuranceCredit.amount), 0)).filter(InsuranceCredit.status == "pending").scalar() or 0)
            # Avoirs remboursés directement aux assureurs (sortie de trésorerie, à la date du remboursement)
            ins_credit_refunds = [c.refund for c in session.query(InsuranceCredit).filter(InsuranceCredit.status == "refunded").all() if c.refund and _in_period(c.refund)]
            ins_credit_refunds_total = sum(float(r.get("amount") or 0) for r in ins_credit_refunds)

            # Dépenses courantes (électricité, loyer, salaires…), à la date saisie ; les achats de marchandises n'y sont pas
            from database.models_tenant import Expense
            from services.expenses import category_label, totals_by_category
            expenses_q = session.query(Expense).filter(Expense.expense_date >= sd, Expense.expense_date <= ed, Expense.cancelled_at.is_(None))
            expenses = expenses_q.order_by(Expense.expense_date, Expense.created_at).all()
            expenses_total = sum(e.amount for e in expenses)
            expenses_by_method = {}
            for e in expenses:
                expenses_by_method[e.payment_method] = expenses_by_method.get(e.payment_method, 0.0) + e.amount

            return {
                "start_date": sd.isoformat(),
                "end_date": ed.isoformat(),
                "insurance": {
                    "sales_count": int(ins_claims_period),
                    "covered_period": round(insurance_part, 2),
                    "payments_period": round(ins_payments_total, 2),
                    "payments_count": ins_payments_count,
                    "payments_by_method": {k: round(v, 2) for k, v in ins_payments_by_method.items()},
                    "payments_items": ins_payments_items,
                    "rejected_period": round(ins_rejected_total, 2),
                    "rejected_count": len(ins_rejected_rows),
                    "statements_created": statements_created,
                    "outstanding": round(ins_outstanding - ins_credits_pending, 2),
                    "returns_insurer_part": round(ins_returns_total, 2),
                    "credits_period": round(ins_credits_total, 2),
                    "credits_count": len(ins_credits_period),
                    "credits_pending": round(ins_credits_pending, 2),
                    "credit_refunds_period": round(ins_credit_refunds_total, 2),
                    "credit_refunds_count": len(ins_credit_refunds),
                },
                "sales": {
                    "count": len(sales),
                    "gross_revenue": round(gross, 2),
                    "total_discounts": round(discounts_total, 2),
                    "net_revenue": round(net_sales, 2),
                },
                "discounts_by_source": by_source,
                "returns": {"count": len(returns), "total_refunded": round(returns_total, 2)},
                "write_offs": {"count": len(write_offs), "total": round(write_offs_total, 2), "items": write_offs},
                "credit_sales": round(credit_part, 2),
                "insurance_sales": round(insurance_part, 2),
                "debt_payments": {
                    "count": debt_payments_count,
                    "total": round(debt_payments_total, 2),
                    "by_method": {k: round(v, 2) for k, v in debt_payments_by_method.items()},
                },
                "net_collected": round(net_sales - returns_total, 2),
                "cash_collected": round(net_sales - credit_part - insurance_part + ins_returns_total + debt_payments_total + ins_payments_total - returns_total, 2),
                "expenses": {
                    "count": len(expenses),
                    "total": round(expenses_total, 2),
                    "by_category": totals_by_category(expenses_q),
                    "by_method": {k: round(v, 2) for k, v in expenses_by_method.items()},
                    "items": [{"id": str(e.id), "date": e.expense_date.isoformat(), "label": category_label(e.category),
                               "description": e.description or "", "beneficiary": e.beneficiary or "", "amount": e.amount} for e in expenses],
                },
                "net_result": round(net_sales - returns_total - write_offs_total - expenses_total, 2),
                "losses": {
                    "validated_count": len(losses),
                    "validated_quantity": losses_qty,
                    "validated_value": round(losses_value, 2),
                    "pending_count": pending_losses_count,
                },
                "suppliers": {
                    "outstanding_debts": round(outstanding, 2),
                    "credits_period": round(avoirs_period, 2),
                    "credits_count": avoirs_count,
                    "credits_items": avoirs_items,
                    "payments_period": round(sup_payments_total, 2),
                    "payments_count": sup_payments_count,
                    "payments_by_method": {k: round(v, 2) for k, v in sup_payments_by_method.items()},
                    "write_offs_period": round(sup_write_offs_total, 2),
                    "write_offs_count": len(sup_write_offs_items),
                    "write_offs_items": sup_write_offs_items,
                },
                "net_cash_flow": round(net_sales - credit_part - insurance_part + ins_returns_total + debt_payments_total + ins_payments_total - returns_total - sup_payments_total - ins_credit_refunds_total - expenses_total, 2),
            }

    @router.get("/accounting-summary")
    def get_accounting_summary(
        start_date: str = None,
        end_date: str = None,
        current_user: dict = Depends(require_role(["admin"]))
    ):
        return _accounting_data(start_date, end_date)

    PAYMENT_LABELS = {
        "cash": "Espèces", "card": "Carte", "orange_money": "Orange Money", "mtn_money": "MTN Money",
        "mobile_money": "Mobile Money", "check": "Chèque", "transfer": "Virement",
    }

    SOURCE_LABELS = {
        "manual": "Rabais manuels",
        "promo_code": "Codes promo",
        "automatic": "Rabais automatiques",
        "product": "Rabais par produit",
    }

    def _accounting_rows(data: dict, fmt) -> list:
        """Lignes (section, libellé, valeur) communes aux exports PDF et Excel."""
        rows = [("EXERCICE VENTES", f"{data['sales']['count']} vente(s)", "")]
        rows.append(("", "Chiffre d'affaires brut", fmt(data['sales']['gross_revenue'])))
        total_rabais_count = sum(v['count'] for v in data['discounts_by_source'].values())
        rows.append(("", f"Rabais accordés ({total_rabais_count})", f"- {fmt(data['sales']['total_discounts'])}"))
        for src, v in data['discounts_by_source'].items():
            rows.append(("", f"    {SOURCE_LABELS.get(src, src)} ({v['count']})", f"- {fmt(v['amount'])}"))
        rows.append(("", f"Retours clients ({data['returns']['count']})", f"- {fmt(data['returns']['total_refunded'])}"))
        rows.append(("", "CA NET ENCAISSÉ", fmt(data['net_collected'])))
        rows.append(("", f"Créances clients abandonnées ({data['write_offs']['count']})", f"- {fmt(data['write_offs']['total'])}"))
        exp = data['expenses']
        rows.append(("", f"Dépenses courantes ({exp['count']})", f"- {fmt(exp['total'])}"))
        for c in exp['by_category']:
            rows.append(("", f"    {c['label']} ({c['count']})", f"- {fmt(c['amount'])}"))
        rows.append(("", "RÉSULTAT NET (après créances abandonnées et dépenses)", fmt(data['net_result'])))
        rows.append(("TRÉSORERIE ENCAISSÉE", "", ""))
        rows.append(("", "CA net encaissé", fmt(data['net_collected'])))
        rows.append(("", "Ventes à crédit de la période (non encaissées)", f"- {fmt(data['credit_sales'])}"))
        rows.append(("", f"Remboursements de dettes clients encaissés ({data['debt_payments']['count']})", f"+ {fmt(data['debt_payments']['total'])}"))
        for m, v in data['debt_payments']['by_method'].items():
            rows.append(("", f"    {PAYMENT_LABELS.get(m, m)}", fmt(v)))
        ins = data.get('insurance') or {}
        rows.append(("", f"Part assurance des ventes de la période (créances assureurs, non encaissée) ({ins.get('sales_count', 0)})", f"- {fmt(data['insurance_sales'])}"))
        if ins.get('returns_insurer_part'):
            rows.append(("", "Part assurance des retours (déduite des créances, non sortie de caisse)", f"+ {fmt(ins['returns_insurer_part'])}"))
        rows.append(("", f"Règlements assureurs encaissés ({ins.get('payments_count', 0)})", f"+ {fmt(ins.get('payments_period', 0))}"))
        for m, v in (ins.get('payments_by_method') or {}).items():
            rows.append(("", f"    {PAYMENT_LABELS.get(m, m)}", fmt(v)))
        rows.append(("", "TOTAL RÉELLEMENT ENCAISSÉ", fmt(data['cash_collected'])))
        rows.append(("ASSURANCES — SUIVI DES CRÉANCES", "", ""))
        rows.append(("", f"Ventes avec prise en charge ({ins.get('sales_count', 0)})", fmt(data['insurance_sales'])))
        rows.append(("", f"Bordereaux émis sur la période", str(ins.get('statements_created', 0))))
        rows.append(("", f"Rejets assureurs ({ins.get('rejected_count', 0)}) — reportés en dettes clients", f"- {fmt(ins.get('rejected_period', 0))}"))
        if ins.get('returns_insurer_part'):
            rows.append(("", "Retours sur ventes assurées — part assureur (déduite des créances ou en avoir)", f"- {fmt(ins.get('returns_insurer_part', 0))}"))
        if ins.get('credits_period'):
            rows.append(("", f"Avoirs dus aux assureurs créés sur la période ({ins.get('credits_count', 0)})", fmt(ins.get('credits_period', 0))))
        if ins.get('credits_pending'):
            rows.append(("", "Avoirs à déduire des prochains bordereaux", fmt(ins.get('credits_pending', 0))))
        if ins.get('credit_refunds_period'):
            rows.append(("", f"Avoirs remboursés directement aux assureurs ({ins.get('credit_refunds_count', 0)}) — sortie de trésorerie", f"- {fmt(ins.get('credit_refunds_period', 0))}"))
        rows.append(("", "Solde net dû par les assureurs (toutes périodes, avoirs déduits)", fmt(ins.get('outstanding', 0))))
        for w in ins.get('payments_items') or []:
            ref = f" · {w['reference']}" if w['reference'] else ""
            rows.append(("", f"    {str(w['date'])[:10]} · {w['insurer_name']} · {w['statement_number']}{ref}", f"+ {fmt(w['amount'])}"))
        if data['write_offs']['items']:
            rows.append(("DÉTAIL DES CRÉANCES ABANDONNÉES", "", ""))
            for w in data['write_offs']['items']:
                when = w['date'][:10]
                motif = f" — {w['reason']}" if w['reason'] else ""
                rows.append(("", f"    {when} · {w['customer_name']} · {w['created_by']}{motif}", f"- {fmt(w['amount'])}"))
        if exp['items']:
            rows.append(("DÉTAIL DES DÉPENSES", "", ""))
            for e in exp['items']:
                about = " · ".join(x for x in (e['label'], e['description'], e['beneficiary']) if x)
                rows.append(("", f"    {e['date']} · {about}", f"- {fmt(e['amount'])}"))
        rows.append(("JUSTIFICATIFS & ENGAGEMENTS", "", ""))
        rows.append(("", f"Casses/pertes validées ({data['losses']['validated_quantity']} unité(s), coût d'achat)", fmt(data['losses']['validated_value'])))
        if data['losses']['pending_count'] > 0:
            rows.append(("", "Pertes en attente de validation", str(data['losses']['pending_count'])))
        rows.append(("", "Dettes fournisseurs en cours", fmt(data['suppliers']['outstanding_debts'])))
        sup = data['suppliers']
        rows.append(("FOURNISSEURS — MOUVEMENTS DE LA PÉRIODE", "", ""))
        rows.append(("", f"Paiements fournisseurs décaissés ({sup['payments_count']})", f"- {fmt(sup['payments_period'])}"))
        for m, v in sup['payments_by_method'].items():
            rows.append(("", f"    {PAYMENT_LABELS.get(m, m)}", fmt(v)))
        rows.append(("", f"Avoirs fournisseurs obtenus ({sup['credits_count']})", fmt(sup['credits_period'])))
        for w in sup['credits_items']:
            motif = f" — {w['reason']}" if w['reason'] else ""
            rows.append(("", f"    {str(w['date'])[:10]} · {w['supplier_name']}{motif}", fmt(w['amount'])))
        rows.append(("", f"Dettes fournisseurs abandonnées par le fournisseur ({sup['write_offs_count']})", fmt(sup['write_offs_period'])))
        for w in sup['write_offs_items']:
            motif = f" — {w['reason']}" if w['reason'] else ""
            rows.append(("", f"    {str(w['date'])[:10]} · {w['supplier_name']}{motif}", fmt(w['amount'])))
        rows.append(("DÉPENSES DÉCAISSÉES", "", ""))
        rows.append(("", f"Dépenses courantes payées ({exp['count']})", f"- {fmt(exp['total'])}"))
        for m, v in exp['by_method'].items():
            rows.append(("", f"    {PAYMENT_LABELS.get(m, m)}", fmt(v)))
        rows.append(("", "FLUX NET DE TRÉSORERIE (encaissé − paiements fournisseurs − dépenses)", fmt(data['net_cash_flow'])))
        return rows

    @router.get("/accounting-summary/export")
    def export_accounting_summary(
        format: str = "pdf",
        start_date: str = None,
        end_date: str = None,
        current_user: dict = Depends(require_role(["admin"]))
    ):
        """Export PDF ou Excel du résumé comptable (admin uniquement)."""
        import io
        from fastapi.responses import StreamingResponse
        from database.repositories import SettingsRepository

        data = _accounting_data(start_date, end_date)
        settings = SettingsRepository().get_all()
        pharmacy_name = (settings.get("pharmacy_name") or "").strip() or "DynPharma"
        currency = settings.get("currency", "GNF")

        def fmt(v):
            return f"{round(v or 0):,}".replace(",", " ") + f" {currency}"

        periode = f"{data['start_date']} au {data['end_date']}"
        filename = f"resume_comptable_{data['start_date']}_{data['end_date']}"
        rows = _accounting_rows(data, fmt)

        if format == "excel":
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment

            wb = Workbook()
            ws = wb.active
            ws.title = "Résumé comptable"
            ws.column_dimensions['A'].width = 55
            ws.column_dimensions['B'].width = 22

            ws.append([pharmacy_name])
            ws['A1'].font = Font(bold=True, size=14)
            ws.append([f"Résumé comptable — Période : {periode}"])
            ws['A2'].font = Font(size=11, italic=True)
            ws.append([])

            section_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
            for section, label, value in rows:
                if section:
                    ws.append([f"{section}  {label}".strip()])
                    c = ws.cell(row=ws.max_row, column=1)
                    c.font = Font(bold=True, color="FFFFFF")
                    c.fill = section_fill
                    ws.cell(row=ws.max_row, column=2).fill = section_fill
                else:
                    ws.append([label, value])
                    ws.cell(row=ws.max_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
                    if label.startswith("CA NET") or label.startswith("Dettes"):
                        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
                        ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
                    ws.cell(row=ws.max_row, column=2).alignment = Alignment(horizontal="right")

            ws.append([])
            ws.append([f"Généré le {now_local().strftime('%d/%m/%Y à %H:%M')} — chaque rabais, retour et casse est tracé individuellement."])
            ws.cell(row=ws.max_row, column=1).font = Font(size=9, italic=True, color="888888")

            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            return StreamingResponse(
                buf,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="{filename}.xlsx"'},
            )

        # PDF (reportlab)
        from xml.sax.saxutils import escape
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=1.5*cm, bottomMargin=1.5*cm)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('T', parent=styles['Title'], fontSize=16, spaceAfter=2, textColor=colors.HexColor('#0f172a'))
        sub_style = ParagraphStyle('S', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#64748b'), spaceAfter=14)
        long_style = ParagraphStyle('L', parent=styles['Normal'], fontSize=9.5, leading=12)
        long_detail_style = ParagraphStyle('LD', parent=long_style, leftIndent=10)
        foot_style = ParagraphStyle('F', parent=styles['Normal'], fontSize=8, textColor=colors.HexColor('#94a3b8'))

        elements = [
            Paragraph(pharmacy_name, title_style),
            Paragraph(f"Résumé comptable — Période : {periode}", sub_style),
        ]

        table_data = []
        style_cmds = [
            ('FONTSIZE', (0, 0), (-1, -1), 9.5),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ('LINEBELOW', (0, 0), (-1, -1), 0.4, colors.HexColor('#e2e8f0')),
        ]
        for section, label, value in rows:
            idx = len(table_data)
            if section:
                table_data.append([f"{section}  {label}".strip(), ""])
                style_cmds += [
                    ('BACKGROUND', (0, idx), (-1, idx), colors.HexColor('#0f766e')),
                    ('TEXTCOLOR', (0, idx), (-1, idx), colors.white),
                    ('FONTNAME', (0, idx), (-1, idx), 'Helvetica-Bold'),
                ]
            else:
                # Un détail trop long passe à la ligne au lieu de recouvrir le montant
                table_data.append([label if len(label) <= 68 else Paragraph(escape(label.strip()), long_detail_style if label.startswith(' ') else long_style), value])
                if label.startswith("CA NET") or label.startswith("Dettes"):
                    style_cmds.append(('FONTNAME', (0, idx), (-1, idx), 'Helvetica-Bold'))

        table = Table(table_data, colWidths=[12.2*cm, 4.8*cm])
        table.setStyle(TableStyle(style_cmds))
        elements.append(table)
        elements.append(Spacer(1, 14))
        elements.append(Paragraph(
            f"Généré le {now_local().strftime('%d/%m/%Y à %H:%M')} — chaque rabais, retour et casse est tracé individuellement "
            "(historique des rabais, retours, mouvements de stock). Document à remettre au comptable.",
            foot_style,
        ))
        doc.build(elements)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'},
        )

