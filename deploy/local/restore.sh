#!/usr/bin/env bash
# Le fichier est vérifié, la base actuelle est sauvegardée, puis tout est restauré en une fois : à la première erreur, rien ne change.
# Restaure une sauvegarde (.dump ou .dump.enc) dans la base locale. Usage : ./restore.sh backups/dynpharma_XXXX.dump
set -e
cd "$(dirname "$0")"
if [ -z "$1" ] || [ ! -f "$1" ]; then
  echo "Usage : ./restore.sh backups/<fichier>.dump"
  ls -1 backups/*.dump backups/*.enc 2>/dev/null || true
  exit 1
fi
FILE=$(basename "$1")
[ "$1" -ef "backups/$FILE" ] || cp -f "$1" "backups/$FILE"

echo "ATTENTION : les données actuelles de la base locale seront remplacées par $FILE"
echo "Elles seront d'abord sauvegardées dans backups."
read -r -p "Continuer ? (oui/non) : " OK
[ "$OK" = "oui" ] || exit 1

docker compose stop backend
if ! docker compose run --rm --entrypoint python backend scripts/sauvegarde.py restaurer "/backups/$FILE"; then
  docker compose start backend
  echo "RESTAURATION NON EFFECTUÉE (voir le message ci-dessus). Les données précédentes sont toujours en place."
  exit 1
fi
docker compose start backend
echo "Restauration terminée."
