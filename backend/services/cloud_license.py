"""Serveur local : applique l'état d'activation de la pharmacie décidé sur le cloud (ex. mensualités impayées).

Toutes les heures (et à chaque synchronisation), le serveur interroge GET /api/cloud-sync/{slug}/license ;
si la pharmacie est désactivée sur le cloud, elle l'est aussi en local (connexions refusées) ; réactivée → rétablie.
Sans Internet, le dernier état connu est conservé.
"""
import json
import logging
from typing import Optional
from datetime import datetime, timezone

import requests

from database.config import db_manager
from database.models_master import Tenant
from services import local_settings

logger = logging.getLogger(__name__)

SUSPENDED_KEY = "REMOTE_SUSPENDED"
CHECKED_KEY = "REMOTE_STATUS_CHECKED_AT"
SUBSCRIPTION_KEY = "REMOTE_SUBSCRIPTION"
CHECK_EVERY_SECONDS = 3600


def is_suspended() -> bool:
    return local_settings.get(SUSPENDED_KEY) == "1"


def status() -> dict:
    return {"remote_suspended": is_suspended(), "remote_status_checked_at": local_settings.get(CHECKED_KEY) or None,
            "remote_message": local_settings.get(SUSPENDED_KEY + "_MESSAGE") or None}


def _apply(slug: str, active: bool, message: str = ""):
    from database.directory import invalidate_tenant_active_cache
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        if tenant and bool(tenant.is_active) != active:
            tenant.is_active = active
            session.commit()
            logger.warning(f"Pharmacie {slug} {'réactivée' if active else 'DÉSACTIVÉE'} en local (décision du cloud)")
    local_settings.set_value(SUSPENDED_KEY, "" if active else "1")
    local_settings.set_value(SUSPENDED_KEY + "_MESSAGE", "" if active else (message or ""))
    local_settings.set_value(CHECKED_KEY, datetime.now(timezone.utc).isoformat())
    invalidate_tenant_active_cache()


def check_remote_status() -> dict:
    from services import cloud_sync
    if not cloud_sync.LOCAL_ENABLED:
        return {"checked": False, "reason": "sync non configurée"}
    url = f"{cloud_sync.CLOUD_SYNC_URL}/api/cloud-sync/{cloud_sync.CLOUD_SYNC_SLUG}/license"
    try:
        r = requests.get(url, headers={"X-Sync-Token": cloud_sync.CLOUD_SYNC_TOKEN}, timeout=15)
    except requests.RequestException as e:
        logger.info(f"Statut cloud injoignable ({e.__class__.__name__}) : dernier état conservé")
        return {"checked": False, "reason": "injoignable"}
    if r.status_code != 200:
        logger.warning(f"Statut cloud : HTTP {r.status_code} — dernier état conservé")
        return {"checked": False, "reason": f"http {r.status_code}"}
    data = r.json()
    _apply(cloud_sync.CLOUD_SYNC_SLUG, bool(data.get("is_active")), data.get("message") or "")
    if data.get("subscription") is not None:
        local_settings.set_value(SUBSCRIPTION_KEY, json.dumps(data["subscription"]))
    return {"checked": True, "is_active": bool(data.get("is_active"))}


def cached_subscription() -> Optional[dict]:
    """Dernier état d'abonnement reçu du cloud (serveur local)."""
    raw = local_settings.get(SUBSCRIPTION_KEY)
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None
