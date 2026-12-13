"""Paramètres d'installation locale : lus dans l'environnement, sinon dans la table public.local_settings.

Première installation : les valeurs du .env sont copiées en base (persist_from_env) puis le script
d'installation retire les clés sensibles du .env ; aux démarrages suivants, elles proviennent de la base.
Priorité : variable d'environnement non vide > base > valeur par défaut.
Aucune clé maître n'est générée : les valeurs sont stockées en clair dans la base (protégée par POSTGRES_PASSWORD).
Les valeurs chiffrées par d'anciennes versions sont relues avec LOCAL_MASTER_KEY puis réécrites en clair (decrypt_existing).
"""
import logging
import os
import secrets
from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy import text

from services import secret_box

logger = logging.getLogger(__name__)

MANAGED_KEYS = (
    "JWT_SECRET_KEY", "CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN", "CLOUD_SYNC_HOUR",
    "TWO_FACTOR_ENABLED", "TWO_FACTOR_SMS_PROVIDER", "ORANGE_SMS_CLIENT_ID", "ORANGE_SMS_CLIENT_SECRET",
    "ORANGE_SMS_SENDER", "SUPER_ADMIN_PHONE", "TENANT_SCHEMA", "UVICORN_WORKERS", "CLOUD_IMPORT_ON_START",
)
SENSITIVE_KEYS = ("JWT_SECRET_KEY", "CLOUD_SYNC_TOKEN", "ORANGE_SMS_CLIENT_ID", "ORANGE_SMS_CLIENT_SECRET", "SUPER_ADMIN_PHONE")
INSTALLED_KEY = "INSTALLED_AT"

_cache: Optional[Dict[str, str]] = None


def _engine():
    url = os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_URL")
    if not url:
        return None
    from sqlalchemy import create_engine
    return create_engine(url, pool_pre_ping=True, pool_size=1, max_overflow=0)


def _load_raw() -> Optional[Dict[str, str]]:
    engine = _engine()
    if engine is None:
        return {}
    try:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT key, value FROM public.local_settings")).fetchall()
            return {k: (v or "") for k, v in rows}
    except Exception as e:  # table absente (première installation) ou base injoignable
        logger.debug(f"local_settings indisponible : {e.__class__.__name__}")
        return None
    finally:
        engine.dispose()


def _load() -> Dict[str, str]:
    global _cache
    if _cache is not None:
        return _cache
    raw = _load_raw()
    if raw is None:
        return {}
    values: Dict[str, str] = {}
    for k, v in raw.items():
        try:
            values[k] = secret_box.decrypt(v)
        except RuntimeError as e:
            logger.error(f"Paramètre '{k}' illisible : {e}. Renseignez LOCAL_MASTER_KEY (ancien secrets/master_key) dans le .env, ou ressaisissez la valeur dans le .env.")
            values[k] = ""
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
    stored = value
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO public.local_settings (key, value, updated_at) VALUES (:k, :v, :t) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at"
            ), {"k": key, "v": stored, "t": datetime.now(timezone.utc)})
    finally:
        engine.dispose()
    refresh()


def persist_from_env(copy_env: bool = True) -> int:
    """Copie en base toutes les clés gérées présentes (non vides) dans l'environnement ; génère la clé JWT si absente."""
    n = 0
    for key in (MANAGED_KEYS if copy_env else ()):
        value = (os.environ.get(key) or "").strip()
        if value:
            set_value(key, value)
            n += 1
    two_fa = (os.environ.get("TWO_FACTOR_SMS") or "").strip()
    if copy_env and two_fa and not (os.environ.get("TWO_FACTOR_ENABLED") or "").strip():
        set_value("TWO_FACTOR_ENABLED", "1" if two_fa.lower() in ("1", "true", "yes", "on", "o", "oui") else "0")
        n += 1
    if not get("JWT_SECRET_KEY"):
        set_value("JWT_SECRET_KEY", secrets.token_urlsafe(48))
        n += 1
    return n


def decrypt_existing() -> int:
    """Réécrit en clair les valeurs chiffrées par d'anciennes versions (clé LOCAL_MASTER_KEY requise). Retourne le nombre converti."""
    raw = _load_raw() or {}
    n = 0
    for key, value in raw.items():
        if secret_box.is_encrypted(value):
            try:
                set_value(key, secret_box.decrypt(value))
                n += 1
            except RuntimeError as e:
                logger.error(f"Paramètre '{key}' toujours chiffré : {e}")
    return n


def encryption_status() -> Dict[str, int]:
    raw = _load_raw() or {}
    present = [k for k in SENSITIVE_KEYS if raw.get(k)]
    return {"sensitive": len(present), "encrypted": sum(1 for k in present if secret_box.is_encrypted(raw[k]))}


def is_installed() -> bool:
    return bool(get(INSTALLED_KEY))


def mark_installed():
    set_value(INSTALLED_KEY, datetime.now(timezone.utc).isoformat())
