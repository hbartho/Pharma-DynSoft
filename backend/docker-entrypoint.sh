#!/bin/sh
# Démarrage du backend DynPharma.
#  - mot de passe PostgreSQL et clé maître : secrets Docker (deploy/local/secrets/)
#  - commerce, jeton cloud, SMS, JWT : deploy/local/.env (installateur .exe ou saisie), copiés chiffrés dans public.local_settings ;
#    une valeur vide dans le .env conserve la valeur en base. Sans commerce dans le .env : assistant web de secours.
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

# Tables du schéma public (dont local_settings) — sans pharmacie tant que l'assistant n'a pas tourné
python scripts/init_local_db.py

while :; do
  # Paramètres de démarrage lus en base (TENANT_SCHEMA, UVICORN_WORKERS) ; un ancien .env est repris puis mémorisé en base
  eval "$(python scripts/local_install.py env)"

  if [ "$DYNPHARMA_INSTALLED" != "1" ] && [ "$LOCAL_SERVER" = "1" ] && [ -z "$AUTO_INSTALL_TRIED" ]; then
    AUTO_INSTALL_TRIED=1
    if python scripts/local_install.py auto; then
      continue
    fi
  fi

  if [ "$DYNPHARMA_INSTALLED" = "1" ] || [ "$LOCAL_SERVER" != "1" ]; then
    if [ -n "$TENANT_SCHEMA" ]; then
      python scripts/init_local_db.py   # schéma de la pharmacie (migrations) maintenant que TENANT_SCHEMA est connu
    fi
    python scripts/local_install.py finalize
    if [ "$CLOUD_IMPORT_ON_START" = "1" ]; then
      python scripts/import_from_cloud.py --if-empty || echo "Import cloud au démarrage ignoré (voir journal)"
    fi
    echo "Démarrage DynPharma (${TENANT_SCHEMA:-multi-pharmacies}, ${UVICORN_WORKERS:-2} workers)"
    exec uvicorn server:app --host 0.0.0.0 --port 8001 --workers "${UVICORN_WORKERS:-2}"
  fi

  echo "Serveur local non installé : ouvrez l'application dans le navigateur pour lancer l'assistant d'installation."
  set +e
  uvicorn server:app --host 0.0.0.0 --port 8001 --workers 1
  set -e
  if [ "$(python scripts/local_install.py status)" != "installed" ]; then
    echo "Backend arrêté avant la fin de l'installation" >&2
    exit 1
  fi
  echo "Installation terminée : redémarrage avec la pharmacie importée..."
done
