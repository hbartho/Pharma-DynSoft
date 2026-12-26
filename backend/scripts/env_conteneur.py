"""Réglages d'un script lancé à la main dans le conteneur (docker compose run / exec), sans passer par docker-entrypoint.sh."""
import os
from urllib.parse import quote_plus


def preparer():
    """Adresse de la base (mot de passe lu dans le volume des secrets), puis commerce du serveur lu en base."""
    env = os.environ.get
    if not env("DATABASE_URL"):
        password = env("POSTGRES_PASSWORD") or ""
        path = env("POSTGRES_PASSWORD_FILE")
        if not password and path:
            with open(path, encoding="utf-8") as f:
                password = f.read().strip()
        os.environ["DATABASE_URL"] = (f"postgresql://{quote_plus(env('POSTGRES_USER') or 'postgres')}:{quote_plus(password)}"
                                      f"@{env('POSTGRES_HOST') or 'db'}:{env('POSTGRES_PORT') or '5432'}/{env('POSTGRES_DB') or 'postgres'}")
    from services import local_settings
    schema = local_settings.get("TENANT_SCHEMA")
    if schema:
        os.environ["TENANT_SCHEMA"] = schema
