#!/usr/bin/env bash
# Installation / mise à jour de DynPharma en local (Linux / macOS) — sans fichier .env.
# Les secrets (mot de passe PostgreSQL, clé de chiffrement) sont générés ici dans secrets/ ; la pharmacie, le jeton cloud
# et les options sont saisis dans l'assistant web au premier démarrage et enregistrés chiffrés en base.
set -e
cd "$(dirname "$0")"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker n'est pas installé. Voir le guide : https://docs.docker.com/get-docker/"
  exit 1
fi

randtoken() { openssl rand -hex "$1" 2>/dev/null || head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
mkdir -p secrets backups && chmod 700 secrets
if [ ! -s secrets/db_password ]; then
  printf '%s' "$(randtoken 24)" > secrets/db_password
  echo "Mot de passe PostgreSQL généré dans secrets/db_password (fichier protégé)."
fi
if [ ! -s secrets/master_key ]; then
  printf '%s' "$(randtoken 32)" > secrets/master_key
  echo "Clé de chiffrement générée dans secrets/master_key (ne la perdez pas : sans elle, réinstallation depuis le cloud)."
fi
chmod 600 secrets/db_password secrets/master_key

# Ancienne installation configurée par .env : on ne garde que les 3 valeurs non sensibles dont Docker a besoin, le reste est en base
PG_USER=dynpharma; PG_DB=dynpharma; PORT=80
if [ -f .env ]; then
  envval() { grep -E "^$1=" .env | head -1 | cut -d= -f2- | tr -d '\r'; }
  [ -n "$(envval POSTGRES_USER)" ] && PG_USER=$(envval POSTGRES_USER)
  [ -n "$(envval POSTGRES_DB)" ] && PG_DB=$(envval POSTGRES_DB)
  [ -n "$(envval APP_PORT)" ] && PORT=$(envval APP_PORT)
  LEGACY_SCHEMA=$(envval TENANT_SCHEMA); LEGACY_WORKERS=$(envval UVICORN_WORKERS)
  if [ -n "$(envval POSTGRES_PASSWORD)" ]; then printf '%s' "$(envval POSTGRES_PASSWORD)" > secrets/db_password; fi
  grep -E '^(POSTGRES_USER|POSTGRES_DB|APP_PORT)=' .env > .env.tmp || true
  if [ -s .env.tmp ]; then mv .env.tmp .env; echo "Fichier .env réduit aux valeurs non sensibles (utilisateur/nom de base, port)."; else rm -f .env.tmp .env; echo "Fichier .env supprimé (plus nécessaire)."; fi
fi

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

if [ -n "$LEGACY_SCHEMA" ]; then
  # Paramètres de démarrage autrefois dans .env → table local_settings (le backend les lit en base)
  docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -v ON_ERROR_STOP=1 >/dev/null <<SQL
CREATE TABLE IF NOT EXISTS public.local_settings (key VARCHAR(100) PRIMARY KEY, value TEXT, updated_at TIMESTAMPTZ);
INSERT INTO public.local_settings (key, value, updated_at) VALUES ('TENANT_SCHEMA', '$LEGACY_SCHEMA', now())
  ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();
INSERT INTO public.local_settings (key, value, updated_at) VALUES ('UVICORN_WORKERS', '${LEGACY_WORKERS:-2}', now())
  ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();
SQL
  echo "Pharmacie $LEGACY_SCHEMA enregistrée en base (le .env n'est plus utilisé pour la configuration)."
fi

installed() { docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2>/dev/null | tr -d '[:space:]'; }

# Première installation : identifiant du commerce, nom de la base, jeton et options (pré-remplissent l'assistant web)
mkdir -p prefill && chmod 700 prefill
if [ -z "$(installed)" ] && [ -z "$LEGACY_SCHEMA" ] && [ ! -s prefill/setup.env ] && [ -t 0 ]; then
  echo
  echo "=== Paramètres du commerce (fournis par DynSoft, Entrée pour saisir plus tard dans le navigateur) ==="
  read -r -p "Identifiant du commerce (CLOUD_SYNC_SLUG, ex. test) : " P_SLUG
  read -r -p "Nom de la base (TENANT_SCHEMA, ex. t_test) : " P_SCHEMA
  read -r -s -p "Jeton de synchronisation (masqué) : " P_TOKEN; echo
  read -r -p "Heure de remontée vers le cloud (0-23) [4] : " P_HOUR
  read -r -p "Import automatique au démarrage (o/N) : " P_IMPORT
  read -r -p "Double authentification par SMS (o/N) : " P_2FA
  case "$P_HOUR" in ''|*[!0-9]*) P_HOUR=4;; esac; [ "$P_HOUR" -gt 23 ] && P_HOUR=4
  case "$P_IMPORT" in [oOyY]*) P_IMPORT=1;; *) P_IMPORT=0;; esac
  case "$P_2FA" in [oOyY]*) P_2FA=1;; *) P_2FA=0;; esac
  umask 077
  printf 'CLOUD_SYNC_SLUG=%s\nTENANT_SCHEMA=%s\nCLOUD_SYNC_TOKEN=%s\nCLOUD_SYNC_HOUR=%s\nCLOUD_IMPORT_ON_START=%s\nTWO_FACTOR_SMS=%s\n' \
    "$P_SLUG" "$P_SCHEMA" "$P_TOKEN" "$P_HOUR" "$P_IMPORT" "$P_2FA" > prefill/setup.env
  echo "Paramètres enregistrés (prefill/setup.env, supprimé automatiquement après l'installation)."
fi

echo "Construction des images et démarrage (première fois : 5 à 15 minutes)..."
docker compose up -d --build

echo
echo "Attente du démarrage du backend..."
for i in $(seq 1 60); do
  docker compose exec -T backend curl -fsS http://localhost:8001/health >/dev/null 2>&1 && break
  sleep 5
done

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
if [ -n "$(installed)" ]; then
  echo "DynPharma est à jour et démarré."
else
  echo "DynPharma est démarré : TERMINEZ L'INSTALLATION dans le navigateur."
  echo "  → Ouvrez http://localhost:${PORT} : l'assistant demande l'identifiant de la pharmacie et le jeton de synchronisation"
  echo "    (fournis par DynSoft dans /platform), vérifie le jeton sur le cloud, importe la pharmacie puis redémarre."
fi
echo "  Sur ce PC        : http://localhost:${PORT}"
[ -n "$IP" ] && echo "  Depuis un autre poste du réseau : http://${IP}:${PORT}"
echo
echo "Journal backend : docker compose logs -f backend"
