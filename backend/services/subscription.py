"""Abonnement annuel des pharmacies : échéance, avertissement 30 j avant, désactivation automatique 30 j après."""
import logging
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

from database.models_master import SubscriptionPayment, Tenant

logger = logging.getLogger(__name__)
WARNING_DAYS = 30
GRACE_DAYS = 30


def _add_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29 février
        return d.replace(year=d.year + n, day=28)


def config(tenant: Tenant) -> dict:
    return (tenant.settings or {}).get("subscription") or {}


def paid_until(tenant: Tenant, payments: List[SubscriptionPayment]) -> Optional[date]:
    """Date de fin de couverture : années consécutives entièrement payées depuis la date de début."""
    cfg = config(tenant)
    fee, start = float(cfg.get("annual_fee") or 0), cfg.get("start_date")
    if not start or fee <= 0:
        return None
    start_d = date.fromisoformat(start)
    paid_by_year: Dict[str, float] = {}
    for p in payments:
        paid_by_year[p.period] = paid_by_year.get(p.period, 0.0) + float(p.amount)
    n = 0
    while paid_by_year.get(str(start_d.year + n), 0.0) + 0.01 >= fee:
        n += 1
    return _add_years(start_d, n)


def summary(tenant: Tenant, payments: List[SubscriptionPayment], today: date) -> dict:
    cfg = config(tenant)
    fee, start = float(cfg.get("annual_fee") or 0), cfg.get("start_date")
    until = paid_until(tenant, payments)
    days_left = (until - today).days if until else None
    if not until:
        status = "unconfigured"
    elif days_left > WARNING_DAYS:
        status = "ok"
    elif days_left > 0:
        status = "expiring"      # avertissement : échéance dans ≤ 30 jours
    elif days_left > -GRACE_DAYS:
        status = "expired"       # échue, période de grâce de 30 jours
    else:
        status = "suspended"     # > 30 jours après l'échéance : désactivation automatique
    last = max(payments, key=lambda p: (p.paid_at, p.created_at or datetime.min.replace(tzinfo=timezone.utc)), default=None)
    next_year = str(until.year) if until else (start[:4] if start else None)
    return {
        "slug": tenant.slug, "name": tenant.name, "is_active": bool(tenant.is_active),
        "annual_fee": fee, "start_date": start, "configured": bool(until),
        "paid_until": until.isoformat() if until else None, "days_left": days_left, "status": status,
        "next_period": next_year, "warning_days": WARNING_DAYS, "grace_days": GRACE_DAYS,
        "auto_suspended": bool(cfg.get("auto_suspended")),
        "total_paid": round(sum(float(p.amount) for p in payments), 2),
        "last_payment": {"id": str(last.id), "period": last.period, "amount": float(last.amount), "paid_at": last.paid_at.isoformat()} if last else None,
    }


def enforce(session, tenant: Tenant, payments: List[SubscriptionPayment], today: date) -> dict:
    """Désactive la pharmacie 30 j après l'échéance ; la réactive dès qu'un paiement la remet en règle. Retourne le résumé."""
    s = summary(tenant, payments, today)
    cfg = dict(config(tenant))
    if s["status"] == "suspended" and tenant.is_active:
        tenant.is_active = False
        cfg["auto_suspended"] = True
        cfg["suspended_at"] = today.isoformat()
        logger.warning(f"Abonnement : pharmacie '{tenant.slug}' désactivée automatiquement (échue le {s['paid_until']})")
    elif s["status"] in ("ok", "expiring", "expired") and cfg.get("auto_suspended") and not tenant.is_active:
        tenant.is_active = True
        cfg.pop("auto_suspended", None)
        cfg.pop("suspended_at", None)
        logger.info(f"Abonnement : pharmacie '{tenant.slug}' réactivée (paiement reçu)")
    if cfg != config(tenant):
        settings = dict(tenant.settings or {})
        settings["subscription"] = cfg
        tenant.settings = settings
        session.flush()
        s = summary(tenant, payments, today)
    return s


def tenant_status(slug: str) -> Optional[dict]:
    """Résumé (pour le bandeau d'avertissement) d'une pharmacie, avec application de la politique."""
    from database.config import db_manager
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        if not tenant:
            return None
        payments = session.query(SubscriptionPayment).filter(SubscriptionPayment.tenant_slug == slug).all()
        return enforce(session, tenant, payments, datetime.now(timezone.utc).date())
