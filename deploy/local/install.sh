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
# Secrets d'anciennes versions (dossier secrets/) repris dans .env : aucun secret n'est plus généré
for pair in POSTGRES_PASSWORD:secrets/db_password LOCAL_MASTER_KEY:secrets/master_key; do
  k=${pair%%:*}; f=${pair#*:}
  if [ -z "$(envval "$k")" ] && [ -s "$f" ]; then
    grep -v "^$k=" .env > .env.tmp || true; mv .env.tmp .env
    printf '\n%s=%s\n' "$k" "$(tr -d '\r\n' < "$f")" >> .env
    echo "$k repris depuis $f"
  fi
done
if [ -z "$(envval POSTGRES_PASSWORD)" ]; then
  echo "POSTGRES_PASSWORD manquant dans .env : renseignez le mot de passe de la base (celui de la première installation si la base existe déjà)."
  exit 1
fi
PG_USER=$(envval POSTGRES_USER); PG_USER=${PG_USER:-dynpharma}
PG_DB=$(envval POSTGRES_DB); PG_DB=${PG_DB:-dynpharma}
TENANT=$(envval TENANT_SCHEMA)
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
  echo "La base de données ne répond pas (mot de passe POSTGRES_PASSWORD changé après une première installation ?)."
  exit 1
fi
# Mot de passe PostgreSQL aligné sur POSTGRES_PASSWORD du .env (évite « Base non prête » si la base existait déjà)
if ! docker compose exec -T db sh < sync-db-password.sh; then
  echo "ECHEC : impossible d'appliquer POSTGRES_PASSWORD (vide dans .env, ou POSTGRES_USER / POSTGRES_DB différents de la base existante)."
  exit 1
fi

# Installation uniquement (mode mise à jour en veille) : CLOUD_IMPORT_ON_START=1 → import du cloud, 0 → pas d'import
MODE=install
if [ "$(envval CLOUD_IMPORT_ON_START)" = "1" ]; then
  echo "CLOUD_IMPORT_ON_START=1 : les données seront importées depuis le cloud."
  for k in TENANT_SCHEMA CLOUD_SYNC_URL CLOUD_SYNC_SLUG CLOUD_SYNC_TOKEN; do
    if [ -z "$(envval $k)" ]; then echo "ABANDON : $k manquant dans .env."; exit 1; fi
  done
else
  echo "CLOUD_IMPORT_ON_START=0 : pas d'import depuis le cloud."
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
  echo "ECHEC : l'installation n'a pas pu être finalisée (import cloud impossible : jeton, pharmacie ou connexion Internet)."
  echo "Dernières lignes du journal backend :"
  docker compose logs --no-color --tail 30 backend
  docker compose stop backend frontend >/dev/null 2>&1 || true
  echo "Corrigez deploy/local/.env puis relancez ./install.sh"
  exit 1
fi

# Les paramètres sont désormais en base : on ne conserve dans .env que ce dont Docker a besoin pour démarrer
if grep -qE '^(JWT_SECRET_KEY|CLOUD_SYNC_TOKEN|ORANGE_SMS_CLIENT_SECRET|SUPERADMIN_PASSWORD)=.+' .env; then
  grep -E '^(POSTGRES_USER|POSTGRES_PASSWORD|POSTGRES_DB|APP_PORT|UVICORN_WORKERS|TENANT_SCHEMA|GITHUB_REPO)=' .env > .env.tmp
  mv .env.tmp .env
  echo "Paramètres sensibles enregistrés en base et retirés de .env (il ne contient plus que les accès PostgreSQL et le port)."
fi

PORT=$(envval APP_PORT)
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "DynSoft Pharma est démarré ($MODE)."
echo "  Sur ce PC        : http://localhost:${PORT:-80}"
[ -n "$IP" ] && echo "  Depuis un autre poste du réseau : http://${IP}:${PORT:-80}"
echo
echo "Journal backend : docker compose logs -f backend"
