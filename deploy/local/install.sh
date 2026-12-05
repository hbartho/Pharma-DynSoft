#!/usr/bin/env bash
# Installation / mise à jour de DynSoft Pharma en local (Linux / macOS)
# Première installation : .env complet → import cloud obligatoire → paramètres enregistrés en base → .env réduit aux accès PostgreSQL.
set -e
cd "$(dirname "$0")"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker n'est pas installé. Voir le guide : https://docs.docker.com/get-docker/"
  exit 1
fi

if [ ! -f .env ]; then
  cp env.example.txt .env
  echo "Fichier de configuration .env créé dans $(pwd)."
  echo ">>> Ouvrez-le, remplacez toutes les valeurs CHANGEZ_MOI (et renseignez TENANT_SCHEMA, CLOUD_SYNC_*), puis relancez ./install.sh"
  exit 0
fi

if grep -q "CHANGEZ_MOI" .env; then
  echo "Le fichier .env contient encore des valeurs CHANGEZ_MOI. Modifiez-les avant de continuer."
  exit 1
fi

envval() { grep -E "^$1=" .env | head -1 | cut -d= -f2- | tr -d '\r'; }
PG_USER=$(envval POSTGRES_USER); PG_USER=${PG_USER:-dynpharma}
PG_DB=$(envval POSTGRES_DB); PG_DB=${PG_DB:-dynpharma}
TENANT=$(envval TENANT_SCHEMA)

# Secrets Docker hors .env : mot de passe PostgreSQL (celui saisi dans .env, déplacé dans un fichier protégé) et clé maître de chiffrement
randtoken() { openssl rand -hex "$1" 2>/dev/null || head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
mkdir -p secrets && chmod 700 secrets
if [ ! -s secrets/db_password ]; then
  PW=$(envval POSTGRES_PASSWORD)
  [ -z "$PW" ] && PW=$(randtoken 24)
  printf '%s' "$PW" > secrets/db_password
  echo "Mot de passe PostgreSQL enregistré dans secrets/db_password (fichier protégé)."
fi
if [ ! -s secrets/master_key ]; then
  printf '%s' "$(randtoken 32)" > secrets/master_key
  echo "Clé de chiffrement générée dans secrets/master_key (ne la perdez pas : sans elle, réinstallation depuis le cloud)."
fi
chmod 600 secrets/db_password secrets/master_key
if grep -q '^POSTGRES_PASSWORD=' .env; then
  grep -v '^POSTGRES_PASSWORD=' .env > .env.tmp && mv .env.tmp .env
  echo "POSTGRES_PASSWORD retiré de .env (désormais dans secrets/db_password)."
fi
installed_at() {
  local v
  v=$(docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2>/dev/null | tr -d '[:space:]')
  if [ -z "$v" ] && [ -n "$TENANT" ]; then
    # installation antérieure (sans table local_settings) : la pharmacie est déjà en base
    v=$(docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -tAc "SELECT 'legacy' FROM public.tenants WHERE database_name='$TENANT' LIMIT 1" 2>/dev/null | tr -d '[:space:]')
  fi
  echo "$v"
}

mkdir -p backups
echo "Démarrage de la base de données..."
docker compose up -d db
for i in $(seq 1 30); do
  docker compose exec -T db pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1 && break
  sleep 2
done
if ! docker compose exec -T db pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
  echo "La base de données ne répond pas (fichier secrets/db_password modifié après une première installation ?)."
  exit 1
fi

# Première installation = aucune installation enregistrée dans la base (et non : présence d'un dossier)
if [ -n "$(installed_at)" ]; then
  MODE=update
  echo "Installation existante détectée (base de données joignable) : MISE À JOUR."
else
  MODE=install
  echo "Aucune installation dans la base : PREMIÈRE INSTALLATION."
  if [ "$(envval CLOUD_IMPORT_ON_START)" != "1" ]; then
    echo "ABANDON : CLOUD_IMPORT_ON_START doit valoir 1 pour une première installation (import des données depuis le cloud)."
    exit 1
  fi
  for k in TENANT_SCHEMA CLOUD_SYNC_URL CLOUD_SYNC_SLUG CLOUD_SYNC_TOKEN; do
    if [ -z "$(envval $k)" ]; then echo "ABANDON : $k manquant dans .env."; exit 1; fi
  done
fi

echo "Construction des images et démarrage (première fois : 5 à 15 minutes)..."
docker compose up -d --build

echo
echo "Attente du démarrage du backend..."
for i in $(seq 1 60); do
  if docker compose exec -T backend curl -fsS http://localhost:8001/health >/dev/null 2>&1; then
    break
  fi
  sleep 5
done

if [ -z "$(installed_at)" ]; then
  echo
  echo "ECHEC : l'installation n'a pas pu être finalisée (jeton refusé par le cloud, CLOUD_SYNC_SLUG / TENANT_SCHEMA ne correspondant pas à la pharmacie, ou pas d'Internet)."
  echo "Dernières lignes du journal backend :"
  docker compose logs --no-color --tail 30 backend
  docker compose stop backend frontend >/dev/null 2>&1 || true
  echo "Corrigez deploy/local/.env puis relancez ./install.sh"
  exit 1
fi

# Les paramètres sont désormais en base (chiffrés) : on ne conserve dans .env que ce dont Docker a besoin pour démarrer
if grep -qE '^(JWT_SECRET_KEY|CLOUD_SYNC_TOKEN|ORANGE_SMS_CLIENT_SECRET|SUPERADMIN_PASSWORD|SUPER_ADMIN_PHONE|ORANGE_SMS_CLIENT_ID)=.+' .env; then
  grep -E '^(POSTGRES_USER|POSTGRES_DB|APP_PORT|UVICORN_WORKERS|TENANT_SCHEMA|GITHUB_REPO)=' .env > .env.tmp
  mv .env.tmp .env
  echo "Paramètres sensibles enregistrés en base (chiffrés) et retirés de .env (il ne contient plus que le port, le schéma et le nom de la base)."
fi

PORT=$(envval APP_PORT)
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "DynSoft Pharma est démarré ($MODE)."
echo "  Sur ce PC        : http://localhost:${PORT:-80}"
[ -n "$IP" ] && echo "  Depuis un autre poste du réseau : http://${IP}:${PORT:-80}"
echo
echo "Journal backend : docker compose logs -f backend"
