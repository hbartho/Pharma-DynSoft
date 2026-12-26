#!/usr/bin/env bash
# Sauvegarde complète de la base locale dans deploy/local/backups, chiffrée si le chiffrement est activé dans l'application.
set -e
cd "$(dirname "$0")"
[ -f .env ] && { set -a; . ./.env; set +a; }
POSTGRES_USER=${POSTGRES_USER:-dynpharma}; POSTGRES_DB=${POSTGRES_DB:-dynpharma}
mkdir -p backups
CODE=0
docker compose run --rm --no-deps -T --entrypoint python backend scripts/sauvegarde.py creer || CODE=$?
[ "$CODE" = "0" ] && exit 0
[ "$CODE" = "4" ] && exit 1
# Version installée plus ancienne, sans ce script : sauvegarde directe, non chiffrée
FILE="dynpharma_$(date +%Y%m%d_%H%M).dump"
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner --no-privileges -f "/backups/$FILE"
echo "Sauvegarde créée, non chiffrée : backups/$FILE"
# Conserver les 30 dernières sauvegardes
ls -1t backups/dynpharma_*.dump 2>/dev/null | tail -n +31 | xargs -r rm -f
