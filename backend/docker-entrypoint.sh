#!/bin/sh
set -e

if [ -z "$DATABASE_URL" ]; then
  if [ -z "$POSTGRES_PASSWORD" ]; then
    echo "DATABASE_URL ou POSTGRES_PASSWORD requis" >&2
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

python scripts/init_local_db.py

# Installation uniquement (mode mise à jour en veille) : CLOUD_IMPORT_ON_START=1 → import du cloud, 0 → pas d'import
set +e
MODE=$(python scripts/local_install.py preflight)
RC=$?
set -e
echo "$MODE"
if [ "$RC" -ne 0 ]; then
  echo "INSTALLATION ABANDONNEE : corrigez deploy/local/.env puis relancez l'installation." >&2
  exit 1
fi

# Marqueur dans le conteneur : import une seule fois par installation (conteneur recréé), jamais à un simple redémarrage
IMPORT_MARK=/tmp/.cloud_import_done
if [ "${CLOUD_IMPORT_ON_START:-0}" = "1" ] && [ -n "$TENANT_SCHEMA" ] && [ -f "$IMPORT_MARK" ]; then
  echo "Import cloud déjà fait pour cette installation : redémarrage sans réimport"
elif [ "${CLOUD_IMPORT_ON_START:-0}" = "1" ] && [ -n "$TENANT_SCHEMA" ]; then
  # Import cloud demandé : un échec abandonne l'installation
  python scripts/import_from_cloud.py --force
  touch "$IMPORT_MARK"
else
  echo "CLOUD_IMPORT_ON_START=0 : pas d'import depuis le cloud"
fi

python scripts/local_install.py finalize

exec uvicorn server:app --host 0.0.0.0 --port 8001 --workers "${UVICORN_WORKERS:-2}"
