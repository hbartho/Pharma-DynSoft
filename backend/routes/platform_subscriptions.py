"""Suivi des mensualités (abonnement DynSoft) de chaque pharmacie — super admin."""
import uuid
from datetime import date, datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from database.config import db_manager
from database.models_master import Tenant, SubscriptionPayment
from routes.platform import require_super_admin

router = APIRouter(prefix="/platform/subscriptions", tags=["Platform"])


class SubscriptionConfig(BaseModel):
    monthly_fee: float = Field(..., ge=0)
    start_month: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$")  # AAAA-MM du premier mois dû


class SubscriptionPaymentIn(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    amount: float = Field(..., gt=0)
    method: str = "cash"
    reference: Optional[str] = None
    notes: Optional[str] = None
    paid_at: Optional[date] = None


def _months(start: str, end: str) -> List[str]:
    y, m = int(start[:4]), int(start[5:7])
    ey, em = int(end[:4]), int(end[5:7])
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def _payment_dict(p: SubscriptionPayment) -> dict:
    return {"id": str(p.id), "period": p.period, "amount": float(p.amount), "method": p.method, "reference": p.reference,
            "notes": p.notes, "paid_at": p.paid_at.isoformat(), "recorded_by": p.recorded_by}


def _summary(tenant: Tenant, payments: List[SubscriptionPayment], today: date) -> dict:
    cfg = (tenant.settings or {}).get("subscription") or {}
    fee = float(cfg.get("monthly_fee") or 0)
    start = cfg.get("start_month")
    current = today.strftime("%Y-%m")
    paid_by_period: dict = {}
    for p in payments:
        paid_by_period[p.period] = paid_by_period.get(p.period, 0.0) + float(p.amount)
    due = _months(start, current) if start and start <= current else []
    unpaid = [m for m in due if paid_by_period.get(m, 0.0) + 0.01 < fee] if fee > 0 else []
    overdue = [m for m in unpaid if m < current]
    last = max(payments, key=lambda p: (p.paid_at, p.created_at or datetime.min.replace(tzinfo=timezone.utc)), default=None)
    return {
        "slug": tenant.slug, "name": tenant.name, "is_active": bool(tenant.is_active),
        "monthly_fee": fee, "start_month": start, "configured": bool(start and fee > 0),
        "months_due": len(due), "unpaid_months": unpaid, "overdue_months": overdue,
        "overdue_amount": round(sum(fee - paid_by_period.get(m, 0.0) for m in overdue), 2),
        "current_month_paid": current not in unpaid if due else True,
        "total_paid": round(sum(float(p.amount) for p in payments), 2),
        "last_payment": _payment_dict(last) if last else None,
        "status": "overdue" if overdue else ("due" if unpaid else ("ok" if start and fee > 0 else "unconfigured")),
    }


@router.get("")
def list_subscriptions(current_user: dict = Depends(require_super_admin)):
    today = datetime.now(timezone.utc).date()
    with db_manager.get_master_session() as session:
        tenants = session.query(Tenant).order_by(Tenant.name).all()
        payments = session.query(SubscriptionPayment).all()
        by_slug: dict = {}
        for p in payments:
            by_slug.setdefault(p.tenant_slug, []).append(p)
        items = [_summary(t, by_slug.get(t.slug, []), today) for t in tenants]
        return {"items": items, "today": today.isoformat(),
                "overdue_count": sum(1 for i in items if i["status"] == "overdue"),
                "overdue_amount": round(sum(i["overdue_amount"] for i in items), 2),
                "paid_this_month": round(sum(float(p.amount) for p in payments if p.paid_at.strftime("%Y-%m") == today.strftime("%Y-%m")), 2)}


@router.put("/{slug}")
def configure_subscription(slug: str, data: SubscriptionConfig, current_user: dict = Depends(require_super_admin)):
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Pharmacie non trouvée")
        settings = dict(tenant.settings or {})
        settings["subscription"] = {"monthly_fee": data.monthly_fee, "start_month": data.start_month}
        tenant.settings = settings
        session.commit()
        payments = session.query(SubscriptionPayment).filter(SubscriptionPayment.tenant_slug == slug).all()
        return _summary(tenant, payments, datetime.now(timezone.utc).date())


@router.get("/{slug}/payments")
def list_payments(slug: str, current_user: dict = Depends(require_super_admin)):
    with db_manager.get_master_session() as session:
        rows = session.query(SubscriptionPayment).filter(SubscriptionPayment.tenant_slug == slug)\
            .order_by(SubscriptionPayment.period.desc(), SubscriptionPayment.paid_at.desc()).all()
        return [_payment_dict(p) for p in rows]


@router.post("/{slug}/payments")
def add_payment(slug: str, data: SubscriptionPaymentIn, current_user: dict = Depends(require_super_admin)):
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Pharmacie non trouvée")
        p = SubscriptionPayment(
            id=uuid.uuid4(), tenant_slug=slug, period=data.period, amount=data.amount, method=data.method,
            reference=data.reference, notes=data.notes, paid_at=data.paid_at or datetime.now(timezone.utc).date(),
            recorded_by=current_user.get("email") or current_user.get("employee_code"),
        )
        session.add(p)
        session.commit()
        payments = session.query(SubscriptionPayment).filter(SubscriptionPayment.tenant_slug == slug).all()
        return {"payment": _payment_dict(p), "summary": _summary(tenant, payments, datetime.now(timezone.utc).date())}


@router.delete("/{slug}/payments/{payment_id}")
def delete_payment(slug: str, payment_id: str, current_user: dict = Depends(require_super_admin)):
    with db_manager.get_master_session() as session:
        try:
            pid = uuid.UUID(payment_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Paiement non trouvé")
        p = session.query(SubscriptionPayment).filter(SubscriptionPayment.id == pid, SubscriptionPayment.tenant_slug == slug).first()
        if not p:
            raise HTTPException(status_code=404, detail="Paiement non trouvé")
        session.delete(p)
        session.commit()
        return {"message": "Paiement supprimé"}
