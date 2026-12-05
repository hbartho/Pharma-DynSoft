#!/bin/sh
set -e

# Secrets Docker (hors .env) : mot de passe PostgreSQL et clé maître de chiffrement
if [ -z "$POSTGRES_PASSWORD" ] && [ -n "$POSTGRES_PASSWORD_FILE" ] && [ -s "$POSTGRES_PASSWORD_FILE" ]; then
  POSTGRES_PASSWORD=$(tr -d '\r\n' < "$POSTGRES_PASSWORD_FILE")
  export POSTGRES_PASSWORD
fi

if [ -z "$DATABASE_URL" ]; then
  if [ -z "$POSTGRES_PASSWORD" ]; then
    echo "DATABASE_URL, POSTGRES_PASSWORD ou POSTGRES_PASSWORD_FILE (secrets/db_password) requis" >&2
    exit 1
  fi
  DATABASE_URL=$(python - <<'EOF'
import os
from urllib.parse import quote_plus
u = quote_plus(os.environ.get("POSTGRES_USER", "dynpharma"))
p = quote_plus(os.environ["POSTGRES_PASSWORD"])
h = os.environ.get("POSTGRES_HOST", "db")
port = os.environ.get("POSTGRES_PORT", "5432")
db = os.environ.get("POSTGRES_DB", "dynpharma")
print(f"postgresql://{u}:{p}@{h}:{port}/{db}")
EOF
)
  export DATABASE_URL
fi

# Serveur local d'une pharmacie : la clé maître est obligatoire (paramètres sensibles chiffrés en base)
if [ -n "$TENANT_SCHEMA" ] && [ -z "$LOCAL_MASTER_KEY" ]; then
  MK_FILE="${MASTER_KEY_FILE:-/run/secrets/master_key}"
  if [ ! -s "$MK_FILE" ]; then
    echo "Clé maître absente ($MK_FILE) : relancez install.bat / ./install.sh pour générer deploy/local/secrets/master_key" >&2
    exit 1
  fi
fi

python scripts/init_local_db.py

# Première installation ou mise à jour ? (état lu en base, pas sur le disque)
set +e
MODE=$(python scripts/local_install.py preflight)
RC=$?
set -e
echo "$MODE"
if [ "$RC" -ne 0 ]; then
  echo "INSTALLATION ABANDONNEE : corrigez deploy/local/.env puis relancez l'installation." >&2
  exit 1
fi

case "$MODE" in
  first-install*)
    if [ -n "$TENANT_SCHEMA" ]; then
      # Import cloud obligatoire : un échec abandonne l'installation
      python scripts/import_from_cloud.py --force
    fi
    ;;
  *)
    if [ "${CLOUD_IMPORT_ON_START:-0}" = "1" ]; then
      python scripts/import_from_cloud.py --if-empty
    fi
    ;;
esac

python scripts/local_install.py finalize

exec uvicorn server:app --host 0.0.0.0 --port 8001 --workers "${UVICORN_WORKERS:-2}"
