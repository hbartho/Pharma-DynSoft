#!/usr/bin/env bash
# Installation / mise à jour de DynPharma - DynShop en local (Linux / macOS).
# Paramètres dans .env (copie de env.example.txt) : les valeurs sensibles sont copiées chiffrées en base au démarrage
# puis effacées du .env. Une valeur vide conserve la valeur existante en base.
set -e
cd "$(dirname "$0")"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker n'est pas installé. Voir le guide : https://docs.docker.com/get-docker/"
  exit 1
fi

randtoken() { openssl rand -hex "$1" 2>/dev/null || head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
mkdir -p backups

DB_EXISTS=0
docker volume inspect dynpharma_pgdata >/dev/null 2>&1 && DB_EXISTS=1

if [ ! -f .env ]; then
  cp env.example.txt .env
  chmod 600 .env
  if [ "$DB_EXISTS" = "1" ]; then
    # Installation existante sans .env : on garde l'ancien utilisateur / nom de base
    sed -i.bak -e 's/^POSTGRES_USER=.*/POSTGRES_USER=dynpharma/' -e 's/^POSTGRES_DB=.*/POSTGRES_DB=dynpharma/' .env && rm -f .env.bak
  fi
  echo "Fichier .env créé depuis env.example.txt."
  echo "Complétez-le (TENANT_SCHEMA, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN, SUPERADMIN_EMAIL / PASSWORD...) puis relancez ./install.sh."
  echo "Mise à jour : laissez vide ce qui ne change pas (la valeur en base est conservée)."
  exit 0
fi
chmod 600 .env

envval() { grep -E "^$1=" .env | head -1 | cut -d= -f2- | tr -d '\r'; }
PG_USER=$(envval POSTGRES_USER); PG_DB=$(envval POSTGRES_DB); PORT=$(envval APP_PORT)
if [ -z "$PG_USER" ]; then PG_USER=postgres; [ "$DB_EXISTS" = "1" ] && PG_USER=dynpharma; fi
if [ -z "$PG_DB" ]; then PG_DB=postgres; [ "$DB_EXISTS" = "1" ] && PG_DB=dynpharma; fi
PORT=${PORT:-80}
export POSTGRES_USER="$PG_USER" POSTGRES_DB="$PG_DB" APP_PORT="$PORT"

# Mot de passe BD et clé maître : volume Docker dynpharma_secrets (générés au 1er démarrage par le service secrets-init).
# Ancienne installation : le dossier secrets/ est repris dans le volume puis supprimé du disque.
if [ -s secrets/master_key ]; then
  docker compose run --rm --no-deps -v "$(pwd)/secrets:/legacy:ro" secrets-init
  if docker compose run --rm --no-deps --entrypoint sh secrets-init -c "test -s /secrets/db_password && test -s /secrets/master_key"; then
    rm -rf secrets && echo "Dossier secrets transféré dans Docker puis supprimé du disque."
  fi
fi

echo "Démarrage de la base de données..."
docker compose up -d db
for i in $(seq 1 30); do
  docker compose exec -T db pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1 && break
  sleep 2
done
if ! docker compose exec -T db pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
  echo "La base de données ne répond pas (POSTGRES_USER / POSTGRES_DB ou volume Docker dynpharma_secrets supprimé après une première installation ?)."
  exit 1
fi

installed() { docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2>/dev/null | tr -d '[:space:]'; }

echo "Vérification du commerce sur le cloud (TENANT_SCHEMA, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN)..."
docker compose build backend
if ! docker compose run --rm --no-deps --entrypoint python backend scripts/local_install.py check; then
  echo
  echo "INSTALLATION ARRÊTÉE (voir ERREUR ci-dessus) : jeton vide ou refusé, commerce non reconnu, cloud injoignable, ou première installation sans CLOUD_IMPORT_ON_START=1. Rien n'a été modifié."
  echo "Corrigez le .env (TENANT_SCHEMA, CLOUD_SYNC_URL, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN, CLOUD_IMPORT_ON_START) puis relancez ./install.sh."
  exit 1
fi

echo "Construction de la nouvelle version (première fois : 5 à 15 minutes)..."
APP_BUILD=$(date +%Y%m%d%H%M%S); export APP_BUILD
if ! docker compose build; then
  echo "INSTALLATION ARRÊTÉE : la construction de la nouvelle version a échoué. L'ancienne version continue de fonctionner."
  exit 1
fi
# Une autre application (ancienne installation lancée depuis un autre dossier) occupe le port : elle est arrêtée, ses données restent
for c in $(docker ps --format '{{.ID}} {{.Ports}}' | grep ":${PORT}->" | awk '{print $1}'); do
  if [ -z "$(docker ps -q --filter "id=$c" --filter label=com.docker.compose.project=dynpharma)" ]; then
    echo "Arrêt de l'ancien conteneur $c qui occupe le port ${PORT}"
    docker update --restart=no "$c" >/dev/null 2>&1; docker stop "$c" >/dev/null 2>&1
  fi
done
echo "Remplacement de l'ancienne version et démarrage (import du commerce compris)..."
./activer-https.sh preparer || true
docker compose up -d --force-recreate --remove-orphans

echo
echo "Attente du démarrage du backend..."
for i in $(seq 1 120); do
  docker compose exec -T backend curl -fsS http://localhost:8001/health >/dev/null 2>&1 && break
  if docker compose exec -T backend curl -s http://localhost:8001/health 2>/dev/null | grep -q '"maintenance"'; then
    docker compose logs --no-color --tail 40 backend
    echo "MISE À JOUR DE LA BASE EN ÉCHEC : le serveur est arrêté pour protéger les données, qui n'ont pas été modifiées. Envoyez les lignes ci-dessus à DynSoft."
    exit 1
  fi
  sleep 5
done

if [ "$(curl -fsS "http://localhost:${PORT}/version.txt" 2>/dev/null)" != "$APP_BUILD" ]; then
  echo "ATTENTION : http://localhost:${PORT} n'affiche pas la version qui vient d'être construite (autre logiciel ou ancienne installation sur ce port ? voir : docker ps)."
  exit 1
fi
echo "Nouvelle version en service (construction $APP_BUILD)."

./activer-https.sh apres-install || true
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
if [ -n "$(installed)" ]; then
  # Valeurs sensibles désormais chiffrées en base : effacées du .env (vide = valeur en base conservée)
  for k in JWT_SECRET_KEY SUPERADMIN_PASSWORD CLOUD_SYNC_TOKEN ORANGE_SMS_CLIENT_ID ORANGE_SMS_CLIENT_SECRET SUPER_ADMIN_PHONE POSTGRES_PASSWORD; do
    sed -i.bak -e "s/^$k=.*/$k=/" .env && rm -f .env.bak
  done
  echo "DynPharma - DynShop est installé / à jour et démarré. Valeurs sensibles effacées du .env (conservées chiffrées en base)."
else
  echo "DynPharma - DynShop est démarré mais le commerce n'est pas encore installé."
  echo "  → .env incomplet ou refusé par le cloud (voir : docker compose logs backend)."
  echo "  → Corrigez le .env puis relancez ./install.sh."
fi
echo "  Sur ce PC        : http://localhost:${PORT}"
[ -n "$IP" ] && echo "  Depuis un autre poste, sans certificat (mots de passe en clair) : http://${IP}:${PORT}"
echo
echo "Journal backend : docker compose logs -f backend"
