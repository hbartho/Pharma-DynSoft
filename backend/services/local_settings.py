"""Paramètres d'installation locale : lus dans l'environnement, sinon dans la table public.local_settings.

Première installation : les valeurs du .env sont copiées en base (persist_from_env) puis le script
d'installation retire les clés sensibles du .env ; aux démarrages suivants, elles proviennent de la base.
Priorité : pendant une installation (jeton présent dans le .env) le .env l'emporte ; sinon la base l'emporte
(réglages faits dans Paramètres → Serveur local), puis le .env, puis la valeur par défaut.
Les clés SENSITIVE_KEYS sont chiffrées en base (services.secret_box) quand une clé maître est disponible.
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
    "ORANGE_SMS_SENDER", "SUPER_ADMIN_PHONE", "TENANT_SCHEMA", "UVICORN_WORKERS", "CLOUD_IMPORT_ON_START", "CLOUD_SYNC_NUM",
)
SENSITIVE_KEYS = ("JWT_SECRET_KEY", "CLOUD_SYNC_TOKEN", "ORANGE_SMS_CLIENT_ID", "ORANGE_SMS_CLIENT_SECRET", "SUPER_ADMIN_PHONE",
                  "BACKUP_RECOVERY_KEY")
INSTALLED_KEY = "INSTALLED_AT"

_cache: Optional[Dict[str, str]] = None
_warned = set()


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
            if k not in _warned:
                _warned.add(k)
                logger.error(f"Paramètre '{k}' illisible : {e}. Relancez l'installation avec cette valeur dans le .env "
                             "(ou ressaisissez-la dans Paramètres → Serveur local) : elle sera rechiffrée avec la clé actuelle.")
            values[k] = ""
    _cache = values
    return values


def refresh():
    global _cache
    _cache = None


def _is_local() -> bool:
    return os.environ.get("LOCAL_SERVER") == "1" or bool((os.environ.get("TENANT_SCHEMA") or "").strip())


def install_run() -> bool:
    """Installation en cours : le jeton est dans le .env (il en est effacé après une installation réussie)."""
    return bool((os.environ.get("CLOUD_SYNC_TOKEN") or "").strip())


def get(key: str, default: str = "") -> str:
    env = (os.environ.get(key) or "").strip()
    if env and (key not in MANAGED_KEYS or install_run() or not _is_local()):
        return env
    return (_load().get(key) or "").strip() or env or default


def set_value(key: str, value: str):
    engine = _engine()
    if engine is None:
        raise RuntimeError("DATABASE_URL requis pour enregistrer les paramètres locaux")
    stored = secret_box.encrypt(value) if key in SENSITIVE_KEYS else value
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO public.local_settings (key, value, updated_at) VALUES (:k, :v, :t) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at"
            ), {"k": key, "v": stored, "t": datetime.now(timezone.utc)})
    finally:
        engine.dispose()
    refresh()


def persist_from_env() -> int:
    """Copie en base toutes les clés gérées présentes (non vides) dans l'environnement (1re installation ou installation relancée)."""
    n = 0
    if not get("JWT_SECRET_KEY"):  # absent ou illisible (clé de chiffrement changée) : nouveau secret, les sessions sont à rouvrir
        set_value("JWT_SECRET_KEY", (os.environ.get("JWT_SECRET_KEY") or "").strip() or secrets.token_urlsafe(48))
        n += 1
    if is_installed() and not install_run():
        return n
    for key in MANAGED_KEYS:
        value = (os.environ.get(key) or "").strip()
        if value:
            set_value(key, value)
            n += 1
    two_fa = (os.environ.get("TWO_FACTOR_SMS") or "").strip()
    if two_fa and not (os.environ.get("TWO_FACTOR_ENABLED") or "").strip():
        set_value("TWO_FACTOR_ENABLED", "1" if two_fa.lower() in ("1", "true", "yes", "on", "o", "oui") else "0")
        n += 1
    return n


def encrypt_existing() -> int:
    """Chiffre les valeurs sensibles encore en clair en base (installations antérieures). Retourne le nombre chiffré."""
    if not secret_box.available():
        return 0
    raw = _load_raw() or {}
    n = 0
    for key in SENSITIVE_KEYS:
        value = raw.get(key) or ""
        if value and not secret_box.is_encrypted(value):
            set_value(key, value)
            n += 1
    return n


def adopt_former_key(former_master_key: str) -> Dict[str, int]:
    """Après la restauration d'une sauvegarde venue d'un autre serveur : rechiffre les réglages avec la clé de celui-ci."""
    result = {"readable": 0, "unreadable": 0}
    for key, value in (_load_raw() or {}).items():
        if not secret_box.is_encrypted(value):
            continue
        try:
            secret_box.decrypt(value)
        except RuntimeError:
            value = secret_box.rewrap(value, former_master_key) if former_master_key else None
            if value is None:
                result["unreadable"] += 1
                continue
            set_value(key, value)
        result["readable"] += 1
    refresh()
    return result


def encryption_status() -> Dict[str, int]:
    raw = _load_raw() or {}
    present = [k for k in SENSITIVE_KEYS if raw.get(k)]
    return {"sensitive": len(present), "encrypted": sum(1 for k in present if secret_box.is_encrypted(raw[k]))}


def is_installed() -> bool:
    return bool(get(INSTALLED_KEY))


def mark_installed():
    set_value(INSTALLED_KEY, datetime.now(timezone.utc).isoformat())
