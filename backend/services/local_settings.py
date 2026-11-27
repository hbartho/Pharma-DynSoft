"""Paramètres d'installation locale : lus dans l'environnement, sinon dans la table public.local_settings.

Première installation : les valeurs du .env sont copiées en base (persist_from_env) puis le script
d'installation retire les clés sensibles du .env ; aux démarrages suivants, elles proviennent de la base.
Priorité : variable d'environnement non vide > base > valeur par défaut.
"""
import logging
import os
import secrets
from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy import text

logger = logging.getLogger(__name__)

MANAGED_KEYS = (
    "JWT_SECRET_KEY", "CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN", "CLOUD_SYNC_HOUR",
    "TWO_FACTOR_ENABLED", "TWO_FACTOR_SMS_PROVIDER", "ORANGE_SMS_CLIENT_ID", "ORANGE_SMS_CLIENT_SECRET",
    "ORANGE_SMS_SENDER", "SUPER_ADMIN_PHONE",
)
INSTALLED_KEY = "INSTALLED_AT"

_cache: Optional[Dict[str, str]] = None


def _engine():
    url = os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_URL")
    if not url:
        return None
    from sqlalchemy import create_engine
    return create_engine(url, pool_pre_ping=True, pool_size=1, max_overflow=0)


def _load() -> Dict[str, str]:
    global _cache
    if _cache is not None:
        return _cache
    values: Dict[str, str] = {}
    engine = _engine()
    if engine is not None:
        try:
            with engine.connect() as conn:
                rows = conn.execute(text("SELECT key, value FROM public.local_settings")).fetchall()
                values = {k: (v or "") for k, v in rows}
        except Exception as e:  # table absente (première installation) ou base injoignable
            logger.debug(f"local_settings indisponible : {e.__class__.__name__}")
            return {}
        finally:
            engine.dispose()
    _cache = values
    return values


def refresh():
    global _cache
    _cache = None


def get(key: str, default: str = "") -> str:
    env = (os.environ.get(key) or "").strip()
    if env:
        return env
    return (_load().get(key) or "").strip() or default


def set_value(key: str, value: str):
    engine = _engine()
    if engine is None:
        raise RuntimeError("DATABASE_URL requis pour enregistrer les paramètres locaux")
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO public.local_settings (key, value, updated_at) VALUES (:k, :v, :t) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at"
            ), {"k": key, "v": value, "t": datetime.now(timezone.utc)})
    finally:
        engine.dispose()
    refresh()


def persist_from_env() -> int:
    """Copie en base toutes les clés gérées présentes (non vides) dans l'environnement."""
    n = 0
    for key in MANAGED_KEYS:
        value = (os.environ.get(key) or "").strip()
        if value:
            set_value(key, value)
            n += 1
    if not get("JWT_SECRET_KEY"):
        set_value("JWT_SECRET_KEY", secrets.token_urlsafe(48))
        n += 1
    return n


def is_installed() -> bool:
    return bool(get(INSTALLED_KEY))


def mark_installed():
    set_value(INSTALLED_KEY, datetime.now(timezone.utc).isoformat())
