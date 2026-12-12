"""Abonnement annuel DynSoft de chaque pharmacie — super admin.
Avertissement 30 jours avant l'échéance, désactivation automatique 30 jours après (services.subscription)."""
import uuid
from datetime import date, datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from database.config import db_manager
from database.models_master import Tenant, SubscriptionPayment
from routes.platform import require_super_admin
from auth import get_current_user
from services import subscription as sub

router = APIRouter(prefix="/platform/subscriptions", tags=["Platform"])


class SubscriptionConfig(BaseModel):
    annual_fee: float = Field(..., ge=0)
    start_date: date  # début de la première année d'abonnement


class SubscriptionPaymentIn(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}$")  # année d'abonnement couverte (année de début de la période)
    amount: float = Field(..., gt=0)
    method: str = "cash"
    reference: Optional[str] = None
    notes: Optional[str] = None
    paid_at: Optional[date] = None


def _payment_dict(p: SubscriptionPayment) -> dict:
    return {"id": str(p.id), "period": p.period, "amount": float(p.amount), "method": p.method, "reference": p.reference,
            "notes": p.notes, "paid_at": p.paid_at.isoformat(), "recorded_by": p.recorded_by}


def _payments(session, slug: str) -> List[SubscriptionPayment]:
    return session.query(SubscriptionPayment).filter(SubscriptionPayment.tenant_slug == slug).all()


@router.get("")
def list_subscriptions(current_user: dict = Depends(require_super_admin)):
    today = datetime.now(timezone.utc).date()
    with db_manager.get_master_session() as session:
        tenants = session.query(Tenant).order_by(Tenant.name).all()
        by_slug: dict = {}
        for p in session.query(SubscriptionPayment).all():
            by_slug.setdefault(p.tenant_slug, []).append(p)
        items = [sub.enforce(session, t, by_slug.get(t.slug, []), today) for t in tenants]
        year = today.strftime("%Y")
        for t, item in zip(tenants, items):
            item["business_type"] = t.business_type or "pharmacy"
            item["paid_this_year"] = round(sum(float(p.amount) for p in by_slug.get(t.slug, []) if p.paid_at.strftime("%Y") == year), 2)
        return {"items": items, "today": today.isoformat(), "warning_days": sub.WARNING_DAYS, "grace_days": sub.GRACE_DAYS,
                "expiring_count": sum(1 for i in items if i["status"] == "expiring"),
                "expired_count": sum(1 for i in items if i["status"] in ("expired", "suspended")),
                "paid_this_year": round(sum(float(p.amount) for ps in by_slug.values() for p in ps if p.paid_at.strftime("%Y") == year), 2)}


@router.put("/{slug}")
def configure_subscription(slug: str, data: SubscriptionConfig, current_user: dict = Depends(require_super_admin)):
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        if not tenant:
            raise HTTPException(status_code=404, detail="Pharmacie non trouvée")
        settings = dict(tenant.settings or {})
        prev = settings.get("subscription") or {}
        settings["subscription"] = {"annual_fee": data.annual_fee, "start_date": data.start_date.isoformat(),
                                    **({"auto_suspended": True, "suspended_at": prev.get("suspended_at")} if prev.get("auto_suspended") else {})}
        tenant.settings = settings
        session.flush()
        return sub.enforce(session, tenant, _payments(session, slug), datetime.now(timezone.utc).date())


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
        session.flush()
        summary = sub.enforce(session, tenant, _payments(session, slug), datetime.now(timezone.utc).date())
        return {"payment": _payment_dict(p), "summary": summary}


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
        session.flush()
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        sub.enforce(session, tenant, _payments(session, slug), datetime.now(timezone.utc).date())
        return {"message": "Paiement supprimé"}


status_router = APIRouter(prefix="/subscription", tags=["Subscription"])


@status_router.get("/status")
def my_subscription_status(current_user: dict = Depends(get_current_user)):
    """État de l'abonnement de la pharmacie connectée (bandeau d'avertissement). Cloud : calcul direct ; local : dernier état reçu du cloud."""
    from database.tenant_context import FORCED_SCHEMA, get_current_tenant
    if FORCED_SCHEMA:
        from services.cloud_license import cached_subscription
        data = cached_subscription()
        return data or {"status": "unknown"}
    slug = get_current_tenant()
    if not slug or slug == "public":
        return {"status": "none"}
    data = sub.tenant_status(slug) or {"status": "none"}
    return {k: data.get(k) for k in ("status", "paid_until", "days_left", "warning_days", "grace_days", "next_period", "annual_fee")}
