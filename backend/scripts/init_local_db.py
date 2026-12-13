"""Initialise une installation locale : tables et migrations du schéma public et du schéma du commerce.
Idempotent : peut être relancé à chaque démarrage du conteneur backend.
Variables : DATABASE_URL (ou SUPABASE_URL), TENANT_SCHEMA.
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


def wait_for_db(engine, retries: int = 30):
    from sqlalchemy import text
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as e:
            reason = str(getattr(e, "orig", None) or e).strip().splitlines()[0][:160]
            print(f"Base non prête ({attempt}/{retries}) : {reason}")
            if "password authentication failed" in reason or "does not exist" in reason:
                raise SystemExit("Accès PostgreSQL refusé : POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB du .env ne correspondent "
                                 "pas à la base existante. Relancez l'installation (elle réaligne le mot de passe).")
            time.sleep(2)
    raise SystemExit("Impossible de joindre PostgreSQL")


def main():
    from database.config import db_manager, USE_SUPABASE
    import database.models_master  # noqa: F401
    import database.models_tenant  # noqa: F401

    if not USE_SUPABASE:
        raise SystemExit("DATABASE_URL manquant : le mode local requiert une URL PostgreSQL unique")

    from database.tenant_context import FORCED_SCHEMA

    engine = db_manager._engines["supabase"]
    wait_for_db(engine)
    from scripts.migrate_db import migrate_all, ensure_tenant_schema
    for k, v in migrate_all().items():
        print(f"  {k:28} {v}")
    print("Tables et migrations OK")

    if FORCED_SCHEMA and FORCED_SCHEMA != "public":
        ensure_tenant_schema(FORCED_SCHEMA)
        print(f"Serveur dédié : schéma {FORCED_SCHEMA} OK")
        from database.models_master import Tenant
        with db_manager.get_master_session() as session:
            tenant = session.query(Tenant).filter(Tenant.database_name == FORCED_SCHEMA).first()
            from services import local_settings
            if tenant and not tenant.is_active and local_settings.get("REMOTE_SUSPENDED") != "1":
                tenant.is_active = True
                session.commit()
                print(f"Pharmacie {tenant.slug} réactivée (serveur dédié)")
            elif tenant and not tenant.is_active:
                print(f"Pharmacie {tenant.slug} désactivée par le cloud : reste désactivée en local")
    # Super admin : enregistré par scripts/local_install.py finalize (.env) ou importé du cloud


if __name__ == "__main__":
    main()
