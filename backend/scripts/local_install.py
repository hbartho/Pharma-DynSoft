"""Cycle d'installation d'un serveur local.

  python scripts/local_install.py preflight   → 'install' (mode mise à jour en veille) ; vérifie le jeton cloud ; code 2 = abandon
  python scripts/local_install.py finalize    → copie les valeurs remplies du .env en base (super admin compris) et marque l'installation terminée
  python scripts/local_install.py status      → 'installed' | 'not-installed'
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from services import local_settings  # noqa: E402
from database.tenant_context import FORCED_SCHEMA  # noqa: E402


def _legacy_installed() -> bool:
    """Installation antérieure à la table local_settings : la pharmacie existe déjà en base."""
    if not FORCED_SCHEMA:
        return False
    try:
        from database.config import db_manager
        from database.models_master import Tenant
        with db_manager.get_master_session() as session:
            return session.query(Tenant.id).filter(Tenant.database_name == FORCED_SCHEMA).first() is not None
    except Exception:
        return False


# Clés sans valeur par défaut dans docker-compose : présentes seulement tant que le .env n'a pas été réduit
INSTALL_KEYS = ("JWT_SECRET_KEY", "CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN", "SUPER_ADMIN_PHONE",
                "SUPERADMIN_EMAIL", "SUPERADMIN_PASSWORD")


def _env(key: str) -> str:
    return (os.environ.get(key) or "").strip()


def _import_requested() -> bool:
    return bool(FORCED_SCHEMA) and _env("CLOUD_IMPORT_ON_START") == "1"


def _install_run() -> bool:
    """Valeurs de paramétrage présentes dans le .env : installation (le .env est réduit ensuite, un redémarrage n'en contient plus)."""
    return any(_env(k) for k in INSTALL_KEYS)


def verify_cloud() -> str:
    """Vérifie CLOUD_SYNC_TOKEN auprès du cloud (valeurs du .env, sinon celles en base). '' si OK, sinon le motif."""
    import requests
    url, slug, token = (local_settings.get(k) for k in ("CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN"))
    if not (url and slug and token):
        return "CLOUD_SYNC_URL / CLOUD_SYNC_SLUG / CLOUD_SYNC_TOKEN manquants (.env ou base)"
    try:
        r = requests.get(f"{url.rstrip('/')}/api/cloud-sync/{slug}/license", headers={"X-Sync-Token": token}, timeout=20)
    except requests.RequestException as e:
        return f"cloud injoignable ({e.__class__.__name__}) : vérifiez la connexion Internet et CLOUD_SYNC_URL"
    if r.status_code != 200:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = r.text[:150]
        return f"cloud {r.status_code} : {detail}"
    return ""


def preflight() -> int:
    """Installation uniquement. Le jeton cloud doit être valide pour que les valeurs du .env soient écrites en base
    et pour l'import (CLOUD_IMPORT_ON_START=1). Un simple redémarrage (.env réduit) ne vérifie rien."""
    if _legacy_installed() and not local_settings.is_installed():
        local_settings.mark_installed()
    print("install")
    if not (_install_run() or _import_requested()):
        return 0
    problem = verify_cloud()
    if problem:
        print("ABANDON DE L'INSTALLATION : vérification du jeton cloud impossible, la base n'est pas modifiée.")
        print(f"  - {problem}")
        return 2
    print("Jeton cloud vérifié : les valeurs du .env vont remplacer celles en base")
    return 0


def _apply_super_admin():
    """Super admin du .env (remplace ceux en base), sauf si l'import cloud a fourni ceux du cloud."""
    if _import_requested():
        print("CLOUD_IMPORT_ON_START=1 : super admin du cloud conservé (SUPERADMIN_* du .env ignorés)")
        return
    email, password = _env("SUPERADMIN_EMAIL").lower(), os.environ.get("SUPERADMIN_PASSWORD") or ""
    if not email and not password:
        return
    if not email or len(password) < 8:
        print("SUPERADMIN_EMAIL / SUPERADMIN_PASSWORD (8 caractères min.) incomplets : super admin inchangé")
        return
    from sqlalchemy import text
    from auth import hash_password
    from database.config import db_manager
    from database.directory import upsert_directory_entry
    if not upsert_directory_entry(email, tenant_slug=None, is_super_admin=True, password_hash=hash_password(password), name="DynSoft"):
        raise SystemExit("Echec de l'enregistrement du super admin")
    with db_manager.get_master_engine().begin() as conn:
        conn.execute(text("DELETE FROM public.user_directory WHERE is_super_admin AND lower(email) <> :e"), {"e": email})
    print(f"Super admin enregistré depuis le .env : {email}")


def finalize() -> int:
    converted = local_settings.decrypt_existing()
    if converted:
        print(f"{converted} paramètre(s) chiffré(s) par une ancienne version réécrit(s) en clair : LOCAL_MASTER_KEY n'est plus nécessaire")
    install = _install_run() or _import_requested()
    n = local_settings.persist_from_env(copy_env=install)
    if install:
        _apply_super_admin()
    if not local_settings.is_installed():
        local_settings.mark_installed()
    print(f"Paramètres enregistrés en base : {n} clé(s). Installation finalisée — le .env peut être réduit aux accès PostgreSQL.")
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").lower()
    if cmd == "preflight":
        sys.exit(preflight())
    if cmd == "finalize":
        sys.exit(finalize())
    print("installed" if local_settings.is_installed() else "not-installed")


if __name__ == "__main__":
    main()
