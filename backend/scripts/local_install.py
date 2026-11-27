"""Cycle d'installation d'un serveur local.

  python scripts/local_install.py preflight   → 'first-install' | 'update' ; code 2 si la première installation doit être abandonnée
  python scripts/local_install.py finalize    → copie les paramètres du .env en base et marque l'installation terminée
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


def preflight() -> int:
    if local_settings.is_installed():
        print("update")
        return 0
    if _legacy_installed():
        local_settings.mark_installed()
        print("update")
        return 0
    print("first-install")
    if not FORCED_SCHEMA:
        return 0  # serveur multi-pharmacies : pas d'import cloud obligatoire
    problems = []
    if (os.environ.get("CLOUD_IMPORT_ON_START") or "0").strip() != "1":
        problems.append("CLOUD_IMPORT_ON_START doit valoir 1 pour une première installation (import des données de la pharmacie depuis le cloud)")
    for key in ("CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN"):
        if not (os.environ.get(key) or "").strip():
            problems.append(f"{key} manquant dans le .env")
    if problems:
        print("ABANDON DE L'INSTALLATION :")
        for p in problems:
            print(f"  - {p}")
        return 2
    return 0


def finalize() -> int:
    n = local_settings.persist_from_env()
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
