"""Assistant d'installation web d'un serveur local (remplace le .env).

Au premier démarrage d'un serveur local (LOCAL_SERVER=1) rien n'est configuré : l'interface affiche
l'assistant, qui vérifie le jeton sur le cloud, enregistre les paramètres chiffrés en base, importe la
pharmacie puis redémarre le backend. Ensuite ces routes ne servent plus qu'au réglage du serveur (super-admin DynSoft).
"""
import logging
import os
import re
import secrets as pysecrets
import signal
import subprocess
import sys
import threading
import time
from typing import Optional

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import require_role, require_super_admin
from database.tenant_context import DEFAULT_TENANT, FORCED_SCHEMA
from services import local_settings, secret_box

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/setup", tags=["setup"])

DEFAULT_CLOUD_URL = (os.environ.get("DEFAULT_CLOUD_URL") or "").strip().rstrip("/")
_state = {"phase": "idle", "log": [], "error": "", "pharmacy_name": "", "started_at": None}
_lock = threading.Lock()
SCHEMA_RE = r"[a-z][a-z0-9_]{1,62}"
PREFILL_KEYS = ("CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "TENANT_SCHEMA", "CLOUD_SYNC_TOKEN", "CLOUD_SYNC_HOUR", "CLOUD_IMPORT_ON_START", "TWO_FACTOR_SMS")


def _read_prefill() -> dict:
    """Valeurs du .env (saisies dans l'installateur .exe ou à la main) pour pré-remplir l'assistant de secours."""
    return {k: (os.environ.get(k) or "").strip() for k in PREFILL_KEYS if (os.environ.get(k) or "").strip()}


def is_local_server() -> bool:
    return os.environ.get("LOCAL_SERVER") == "1" or bool(FORCED_SCHEMA)


def needs_setup() -> bool:
    # Assistant web en veille : l'installation passe par le .env / l'installateur (SETUP_ASSISTANT=1 pour le réactiver)
    return os.environ.get("SETUP_ASSISTANT") == "1" and is_local_server() and not local_settings.is_installed()


class CloudCredentials(BaseModel):
    cloud_url: str = Field(min_length=8, max_length=300)
    slug: str = Field(min_length=2, max_length=50)
    token: str = Field("", max_length=500)
    tenant_schema: str = Field(min_length=2, max_length=63)
    sync_hour: int = Field(4, ge=0, le=23)
    import_on_start: bool = False
    two_factor_sms: bool = False


def _clean(creds: CloudCredentials):
    url = creds.cloud_url.strip().rstrip("/")
    if not re.fullmatch(r"https?://[A-Za-z0-9.\-:_/]+", url):
        raise HTTPException(status_code=400, detail="Adresse du cloud invalide (ex. https://dynpharmagn.com)")
    slug = creds.slug.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{2,50}", slug):
        raise HTTPException(status_code=400, detail="Identifiant de pharmacie invalide (lettres minuscules, chiffres et _ uniquement)")
    token = creds.token.strip() or _read_prefill().get("CLOUD_SYNC_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9._\-]{8,500}", token):
        raise HTTPException(status_code=400, detail="Jeton de synchronisation invalide")
    return url, slug, token


def _clean_schema(creds: CloudCredentials) -> str:
    schema = creds.tenant_schema.strip().lower()
    if not re.fullmatch(SCHEMA_RE, schema) or schema == "public" or schema.endswith("__import"):
        raise HTTPException(status_code=400, detail="Nom de la base invalide (ex. t_test : lettres minuscules, chiffres et _, commence par une lettre)")
    return schema


def _verify_on_cloud(url: str, slug: str, token: str) -> dict:
    try:
        r = requests.get(f"{url}/api/cloud-sync/{slug}/license", headers={"X-Sync-Token": token}, timeout=20)
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Cloud injoignable ({url}) : vérifiez l'adresse et la connexion Internet ({e.__class__.__name__})")
    if r.status_code == 401:
        raise HTTPException(status_code=400, detail=f"Jeton refusé par le cloud pour la pharmacie « {slug} »")
    if r.status_code == 404:
        raise HTTPException(status_code=400, detail=f"Pharmacie « {slug} » inconnue sur le cloud")
    if r.status_code == 403:
        raise HTTPException(status_code=400, detail=f"Synchronisation non activée sur le cloud pour « {slug} » (générez le jeton dans /platform)")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Réponse inattendue du cloud ({r.status_code})")
    data = r.json()
    schema = re.sub(r"[^a-z0-9_]", "", (data.get("schema") or "").strip().lower())
    if not schema or schema == "public":
        raise HTTPException(status_code=400, detail="Le cloud n'a pas renvoyé de schéma dédié pour cette pharmacie")
    if (data.get("slug") or slug).lower() != slug:
        raise HTTPException(status_code=400, detail=f"Le jeton correspond à la pharmacie « {data.get('slug')} » et non à « {slug} »")
    if not data.get("is_active", True):
        raise HTTPException(status_code=400, detail=f"La pharmacie « {slug} » est désactivée sur le cloud DynSoft")
    return {"name": data.get("name") or slug, "slug": slug, "schema": schema, "subscription": data.get("subscription")}


@router.get("/status")
def setup_status():
    """Public : indique à l'interface si l'assistant d'installation doit s'afficher."""
    pre = _read_prefill() if needs_setup() else {}
    return {
        "prefill": {
            "cloud_url": pre.get("CLOUD_SYNC_URL", ""), "slug": pre.get("CLOUD_SYNC_SLUG", ""), "tenant_schema": pre.get("TENANT_SCHEMA", ""),
            "sync_hour": int(pre["CLOUD_SYNC_HOUR"]) if pre.get("CLOUD_SYNC_HOUR", "").isdigit() and int(pre["CLOUD_SYNC_HOUR"]) < 24 else 4,
            "import_on_start": pre.get("CLOUD_IMPORT_ON_START") == "1", "two_factor_sms": pre.get("TWO_FACTOR_SMS") == "1",
            "has_token": bool(pre.get("CLOUD_SYNC_TOKEN")),
        },
        "local_server": is_local_server(),
        "installed": local_settings.is_installed(),
        "needs_setup": needs_setup(),
        "default_cloud_url": DEFAULT_CLOUD_URL,
        "encryption": secret_box.available(),
        "phase": _state["phase"],
        "pharmacy_name": _state["pharmacy_name"],
    }


@router.post("/verify")
def setup_verify(creds: CloudCredentials):
    if not needs_setup():
        raise HTTPException(status_code=403, detail="Serveur déjà installé")
    schema = _clean_schema(creds)
    info = _verify_on_cloud(*_clean(creds))
    return {**info, "cloud_schema": info["schema"], "schema": schema}


def _run_import(env: dict):
    _state.update(phase="importing", log=[], error="", started_at=time.time())
    cmd = [sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "import_from_cloud.py"), "--force"]
    try:
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                _state["log"].append(line[:300])
                del _state["log"][:-200]
        rc = proc.wait()
    except Exception as e:
        _state.update(phase="failed", error=f"Import impossible : {e}")
        return
    if rc != 0:
        _state.update(phase="failed", error="L'import depuis le cloud a échoué (voir le journal ci-dessous)")
        return
    local_settings.mark_installed()
    _state["phase"] = "done"
    logger.warning("Installation terminée : redémarrage du serveur pour charger la pharmacie")
    threading.Timer(2.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()


@router.post("/install")
def setup_install(creds: CloudCredentials):
    if not needs_setup():
        raise HTTPException(status_code=403, detail="Serveur déjà installé")
    if not secret_box.available():
        raise HTTPException(status_code=500, detail="Clé de chiffrement absente (secrets/master_key) : relancez install.bat / install.sh")
    schema = _clean_schema(creds)
    url, slug, token = _clean(creds)
    info = _verify_on_cloud(url, slug, token)
    info["cloud_schema"], info["schema"] = info["schema"], schema
    with _lock:
        if _state["phase"] == "importing":
            raise HTTPException(status_code=409, detail="Une installation est déjà en cours")
        local_settings.persist_from_env()
        for k, v in (("CLOUD_SYNC_URL", url), ("CLOUD_SYNC_SLUG", slug), ("CLOUD_SYNC_TOKEN", token), ("TENANT_SCHEMA", info["schema"])):
            local_settings.set_value(k, v)
        if not local_settings.get("JWT_SECRET_KEY"):
            local_settings.set_value("JWT_SECRET_KEY", pysecrets.token_urlsafe(48))
        local_settings.set_value("CLOUD_SYNC_HOUR", str(creds.sync_hour))
        local_settings.set_value("CLOUD_IMPORT_ON_START", "1" if creds.import_on_start else "0")
        local_settings.set_value("TWO_FACTOR_ENABLED", "1" if creds.two_factor_sms else "0")
        if not local_settings.get("TWO_FACTOR_SMS_PROVIDER"):
            local_settings.set_value("TWO_FACTOR_SMS_PROVIDER", "orange")
        if not local_settings.get("ORANGE_SMS_SENDER"):
            local_settings.set_value("ORANGE_SMS_SENDER", "tel:+2240000")
        _state["pharmacy_name"] = info["name"]
        env = {**os.environ, "CLOUD_SYNC_URL": url, "CLOUD_SYNC_SLUG": slug, "CLOUD_SYNC_TOKEN": token, "TENANT_SCHEMA": info["schema"]}
        threading.Thread(target=_run_import, args=(env,), daemon=True).start()
    return {"started": True, "pharmacy": info}


@router.get("/progress")
def setup_progress():
    if not is_local_server():
        raise HTTPException(status_code=404, detail="Non disponible")
    return {"phase": _state["phase"], "error": _state["error"], "log": _state["log"][-60:], "pharmacy_name": _state["pharmacy_name"],
            "installed": local_settings.is_installed()}


# ---------- Réglages du serveur local (après installation, super-admin) ----------
class LocalConfigIn(BaseModel):
    uvicorn_workers: Optional[int] = Field(default=None, ge=1, le=8)
    backup_hour: Optional[int] = Field(default=None, ge=0, le=23)
    cloud_sync_hour: Optional[int] = Field(default=None, ge=0, le=23)
    cloud_sync_num: Optional[int] = Field(default=None, ge=1, le=24)
    two_factor_enabled: Optional[bool] = None
    two_factor_sms_provider: Optional[str] = Field(default=None, max_length=30)
    orange_sms_client_id: Optional[str] = Field(default=None, max_length=200)
    orange_sms_client_secret: Optional[str] = Field(default=None, max_length=200)
    orange_sms_sender: Optional[str] = Field(default=None, max_length=50)
    super_admin_phone: Optional[str] = Field(default=None, max_length=30)


def _config_view() -> dict:
    local_settings.refresh()
    return {
        "local_server": is_local_server(),
        "installed_at": local_settings.get(local_settings.INSTALLED_KEY) or None,
        "tenant_schema": local_settings.get("TENANT_SCHEMA") or FORCED_SCHEMA,
        "cloud_url": local_settings.get("CLOUD_SYNC_URL"),
        "slug": local_settings.get("CLOUD_SYNC_SLUG"),
        "has_token": bool(local_settings.get("CLOUD_SYNC_TOKEN")),
        "uvicorn_workers": int(local_settings.get("UVICORN_WORKERS", "2") or 2),
        "cloud_sync_hour": int(local_settings.get("CLOUD_SYNC_HOUR", "2") or 2),
        "cloud_sync_num": int(local_settings.get("CLOUD_SYNC_NUM", "1") or 1),
        "backup_hour": int(local_settings.get("BACKUP_HOUR", "3") or 3),
        "two_factor_enabled": local_settings.get("TWO_FACTOR_ENABLED") in ("1", "true", "True"),
        "two_factor_sms_provider": local_settings.get("TWO_FACTOR_SMS_PROVIDER") or "orange",
        "orange_sms_sender": local_settings.get("ORANGE_SMS_SENDER"),
        "has_orange_credentials": bool(local_settings.get("ORANGE_SMS_CLIENT_ID") and local_settings.get("ORANGE_SMS_CLIENT_SECRET")),
        "super_admin_phone": local_settings.get("SUPER_ADMIN_PHONE"),
        "encryption": secret_box.available(),
        "env_file_free": not any((os.environ.get(k) or "").strip() for k in ("CLOUD_SYNC_TOKEN", "JWT_SECRET_KEY", "ORANGE_SMS_CLIENT_SECRET")),
    }


@router.get("/local-config")
def get_local_config(current_user: dict = Depends(require_role(["admin", "super_admin"]))):
    if not is_local_server():
        return {"local_server": False}
    return _config_view()


@router.put("/local-config")
def update_local_config(body: LocalConfigIn, current_user: dict = Depends(require_super_admin)):
    if not is_local_server():
        raise HTTPException(status_code=400, detail="Réglages disponibles uniquement sur un serveur local")
    mapping = {
        "uvicorn_workers": ("UVICORN_WORKERS", lambda v: str(int(v))),
        "cloud_sync_hour": ("CLOUD_SYNC_HOUR", lambda v: str(int(v))),
        "cloud_sync_num": ("CLOUD_SYNC_NUM", lambda v: str(int(v))),
        "backup_hour": ("BACKUP_HOUR", lambda v: str(int(v))),
        "two_factor_enabled": ("TWO_FACTOR_ENABLED", lambda v: "1" if v else "0"),
        "two_factor_sms_provider": ("TWO_FACTOR_SMS_PROVIDER", lambda v: re.sub(r"[^a-z0-9_]", "", str(v).lower())),
        "orange_sms_client_id": ("ORANGE_SMS_CLIENT_ID", lambda v: str(v).strip()),
        "orange_sms_client_secret": ("ORANGE_SMS_CLIENT_SECRET", lambda v: str(v).strip()),
        "orange_sms_sender": ("ORANGE_SMS_SENDER", lambda v: str(v).strip()),
        "super_admin_phone": ("SUPER_ADMIN_PHONE", lambda v: re.sub(r"[^0-9+]", "", str(v))),
    }
    if body.two_factor_enabled and local_settings.get("TWO_FACTOR_ENABLED") not in ("1", "true", "True"):
        from database.repositories import UserRepository
        without = [u["email"] for u in UserRepository(DEFAULT_TENANT).get_all() if u.get("role") == "admin" and not (u.get("phone") or "").strip()]
        if without:
            raise HTTPException(status_code=400, detail="Ajoutez d'abord un numéro de téléphone à ces administrateurs, sinon ils ne pourront plus se connecter : " + ", ".join(without))
    was_enabled = local_settings.get("TWO_FACTOR_ENABLED") in ("1", "true", "True")
    if was_enabled if body.two_factor_enabled is None else body.two_factor_enabled:
        # Seul le super-admin peut revenir sur ces réglages : il ne doit pas s'enfermer dehors
        from services.sms_orange import normalize_phone
        try:
            normalize_phone(local_settings.get("SUPER_ADMIN_PHONE") if body.super_admin_phone is None else body.super_admin_phone)
        except ValueError:
            raise HTTPException(status_code=400, detail="Double authentification SMS : saisissez un téléphone super-admin valide, sinon vous ne pourrez plus vous connecter")
    changed = []
    for field, (key, conv) in mapping.items():
        value = getattr(body, field)
        if value is None:
            continue
        if field in ("orange_sms_client_id", "orange_sms_client_secret") and not str(value).strip():
            continue  # champs écriture seule : vide = inchangé
        local_settings.set_value(key, conv(value))
        changed.append(key)
    return {"updated": changed, "restart_required": any(k in changed for k in ("UVICORN_WORKERS", "CLOUD_SYNC_HOUR", "CLOUD_SYNC_NUM", "TWO_FACTOR_ENABLED", "TWO_FACTOR_SMS_PROVIDER",
                                                                              "ORANGE_SMS_CLIENT_ID", "ORANGE_SMS_CLIENT_SECRET", "ORANGE_SMS_SENDER")), **_config_view()}


# ---------- Commerce relié au serveur local (vérifié sur le cloud avant enregistrement) ----------
class LocalCommerceIn(BaseModel):
    cloud_url: str = Field(min_length=8, max_length=300)
    slug: str = Field(min_length=2, max_length=50)
    tenant_schema: str = Field(min_length=2, max_length=63)
    token: str = Field("", max_length=500)  # vide = jeton déjà enregistré


@router.put("/local-commerce")
def update_local_commerce(body: LocalCommerceIn, current_user: dict = Depends(require_super_admin)):
    if not is_local_server():
        raise HTTPException(status_code=400, detail="Réglages disponibles uniquement sur un serveur local")
    local_settings.refresh()
    creds = CloudCredentials(cloud_url=body.cloud_url, slug=body.slug, tenant_schema=body.tenant_schema,
                             token=body.token.strip() or local_settings.get("CLOUD_SYNC_TOKEN"))
    url, slug, token = _clean(creds)
    schema = _clean_schema(creds)
    info = _verify_on_cloud(url, slug, token)
    if info["schema"] != schema:
        raise HTTPException(status_code=400, detail=f"La base « {schema} » ne correspond pas à celle du commerce « {slug} » sur le cloud (« {info['schema']} »)")
    current_schema = (local_settings.get("TENANT_SCHEMA") or FORCED_SCHEMA).lower()
    commerce_changed = slug != local_settings.get("CLOUD_SYNC_SLUG").lower() or schema != current_schema
    for key, value in (("CLOUD_SYNC_URL", url), ("CLOUD_SYNC_SLUG", slug), ("TENANT_SCHEMA", schema), ("CLOUD_SYNC_TOKEN", token)):
        local_settings.set_value(key, value)
    if commerce_changed:
        local_settings.set_value("CLOUD_IMPORT_ON_START", "1")  # le nouveau commerce est importé au redémarrage
    return {"verified_name": info["name"], "commerce_changed": commerce_changed, "restart_required": True, **_config_view()}


# ---------- Sauvegarde nocturne de la base locale ----------
@router.get("/backup/status")
def backup_status(current_user: dict = Depends(require_role(["admin", "super_admin"]))):   # admin : consultation et bandeau d'alerte
    from services import local_backup
    if not is_local_server():
        return {"enabled": False}
    return local_backup.status()


class PasswordIn(BaseModel):
    password: str = Field(max_length=200)


class KeyConfirmation(BaseModel):
    last_group: str = Field(max_length=60)


@router.post("/backup/recovery-key")
def backup_recovery_key(body: PasswordIn, current_user: dict = Depends(require_super_admin)):
    """Affiche la clé de récupération des sauvegardes (créée au premier appel). Mot de passe redemandé."""
    from auth import check_login_lockout, clear_login_attempts, record_failed_login, verify_password
    from database.directory import get_directory_entry
    from services import local_backup
    if not local_backup.enabled():
        raise HTTPException(status_code=400, detail="Sauvegarde disponible uniquement sur un serveur local installé")
    check_login_lockout("cle-sauvegarde", current_user["user_id"])
    entry = get_directory_entry(current_user.get("email") or "") or {}
    if not entry.get("is_super_admin") or not entry.get("password_hash") or not verify_password(body.password, entry["password_hash"]):
        record_failed_login("cle-sauvegarde", current_user["user_id"])
        raise HTTPException(status_code=400, detail="Mot de passe incorrect")
    clear_login_attempts("cle-sauvegarde", current_user["user_id"])
    try:
        return {"key": local_backup.recovery_key(create=True)}
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/backup/recovery-key/confirm")
def backup_confirm_key(body: KeyConfirmation, current_user: dict = Depends(require_super_admin)):
    from services import local_backup
    if not local_backup.enabled():
        raise HTTPException(status_code=400, detail="Sauvegarde disponible uniquement sur un serveur local installé")
    if not local_backup.confirm_recovery_key(body.last_group):
        raise HTTPException(status_code=400, detail="Ce ne sont pas les 4 derniers caractères de la clé")
    local_backup.trigger()      # première sauvegarde chiffrée sans attendre la nuit
    return local_backup.status()


@router.post("/backup/run")
def backup_run(current_user: dict = Depends(require_super_admin)):
    from services import local_backup
    if not local_backup.enabled():
        raise HTTPException(status_code=400, detail="Sauvegarde disponible uniquement sur un serveur local installé")
    result = local_backup.run_backup(manual=True)
    if not result.get("ok"):
        raise HTTPException(status_code=409 if result.get("busy") else 500, detail=result.get("error"))
    return result
