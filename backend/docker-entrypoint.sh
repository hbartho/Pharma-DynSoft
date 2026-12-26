#!/bin/sh
# Démarrage du backend DynPharma.
#  - mot de passe PostgreSQL et clé maître : secrets Docker (deploy/local/secrets/)
#  - commerce, jeton cloud, SMS, JWT : deploy/local/.env (installateur .exe ou saisie), copiés chiffrés dans public.local_settings ;
#    une valeur vide dans le .env conserve la valeur en base. Assistant web en veille (SETUP_ASSISTANT=1 pour le réactiver).
set -e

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

# Serveur local : la clé maître est obligatoire (paramètres sensibles chiffrés en base)
if [ "$LOCAL_SERVER" = "1" ] || [ -n "$TENANT_SCHEMA" ]; then
  if [ -z "$LOCAL_MASTER_KEY" ]; then
    MK_FILE="${MASTER_KEY_FILE:-/run/secrets/master_key}"
    if [ ! -s "$MK_FILE" ]; then
      echo "Clé maître absente ($MK_FILE) : relancez install.bat / ./install.sh pour générer deploy/local/secrets/master_key" >&2
      exit 1
    fi
  fi
fi

# Certificat HTTPS du réseau local (créé si LAN_HOSTS est renseigné, renouvelé avant expiration)
if [ "$LOCAL_SERVER" = "1" ]; then
  python scripts/certificat_local.py || true
fi

# Base non mise à jour : l'application ne travaille pas dessus. Un message clair est affiché à la place, les données ne bougent pas.
preparer_base() {
  CODE=0
  python scripts/init_local_db.py || CODE=$?
  if [ "$CODE" = "3" ]; then exec python scripts/arret_mise_a_jour.py; fi
  [ "$CODE" = "0" ] || exit "$CODE"
}

# Tables du schéma public (dont local_settings)
preparer_base

# Paramètres de démarrage lus en base (TENANT_SCHEMA, UVICORN_WORKERS). Jeton validé sur le cloud : les valeurs non vides du .env remplacent la base.
eval "$(python scripts/local_install.py env)"

# Première installation : commerce du .env vérifié sur le cloud puis importé (assistant web en veille)
if [ "$DYNPHARMA_INSTALLED" != "1" ] && [ "$LOCAL_SERVER" = "1" ]; then
  if python scripts/local_install.py auto; then
    eval "$(python scripts/local_install.py env)"
  else
    echo "COMMERCE NON INSTALLÉ : renseignez TENANT_SCHEMA, CLOUD_SYNC_SLUG et CLOUD_SYNC_TOKEN dans le .env (ou l'installateur) puis relancez l'installation."
  fi
fi

if [ "$DYNPHARMA_INSTALLED" = "1" ] || [ "$LOCAL_SERVER" != "1" ]; then
  if [ -n "$TENANT_SCHEMA" ]; then
    preparer_base   # schéma du commerce (migrations) maintenant que TENANT_SCHEMA est connu
  fi
  python scripts/local_install.py finalize
  if [ "$CLOUD_IMPORT_ON_START" = "1" ]; then
    python scripts/import_from_cloud.py --if-empty || echo "Import cloud au démarrage ignoré (voir journal)"
  fi
fi

echo "Démarrage DynPharma (${TENANT_SCHEMA:-commerce non installé}, ${UVICORN_WORKERS:-2} workers)"
exec uvicorn server:app --host 0.0.0.0 --port 8001 --workers "${UVICORN_WORKERS:-2}"
