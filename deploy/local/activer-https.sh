#!/usr/bin/env bash
# Active l'accès HTTPS sur le réseau local et prépare le dossier « certificat » pour les postes (Linux / macOS).
# Usage : ./activer-https.sh [obligatoire|facultatif|apres-install|preparer]
set -e
cd "$(dirname "$0")"
[ -f .env ] || { echo "Fichier .env absent : lancez d'abord ./install.sh"; exit 1; }

lire() { grep -E "^$1=" .env | head -1 | cut -d= -f2- | tr -d '\r'; }
ecrire() {
  if grep -qE "^$1=" .env; then sed -i.bak -e "s|^$1=.*|$1=$2|" .env && rm -f .env.bak; else printf '%s=%s\n' "$1" "$2" >> .env; fi
}
preparer() {
  local ips
  ips=$( { hostname -I 2>/dev/null || ifconfig 2>/dev/null | awk '/inet /{print $2}'; } | tr ' ' '\n' \
        | grep -E '^(10\.|192\.168\.)' | sort -u | paste -sd, - || true)
  if [ -n "$ips" ] || [ -z "$(lire LAN_HOSTS)" ]; then
    ecrire LAN_HOSTS "$(hostname | cut -d. -f1 | tr '[:upper:]' '[:lower:]')${ips:+,$ips}"
  fi
  if [ -z "$(lire HTTPS_PORT)" ]; then
    if (exec 3<>/dev/tcp/127.0.0.1/443) 2>/dev/null; then ecrire HTTPS_PORT 8443; else ecrire HTTPS_PORT 443; fi
  fi
  mkdir -p certificat
  local suffixe=":$(lire HTTPS_PORT)"; [ "$suffixe" = ":443" ] && suffixe=""
  lire LAN_HOSTS | tr ',' '\n' | sed -e 's|^|https://|' -e "s|\$|$suffixe|" > certificat/adresses.txt
}

case "${1:-}" in
  obligatoire) ecrire FORCER_HTTPS 1 ;;
  facultatif) ecrire FORCER_HTTPS 0 ;;
esac
[ "${1:-}" = "apres-install" ] || preparer
[ "${1:-}" = "preparer" ] && exit 0
[ "${1:-}" = "apres-install" ] || docker compose up -d backend frontend
for _ in $(seq 1 30); do docker compose exec -T backend test -s /certs/serveur.crt >/dev/null 2>&1 && break; sleep 2; done
docker compose cp backend:/certs/ca.crt certificat/DynPharma-certificat.crt >/dev/null || { echo "Certificat HTTPS non créé : accès en http seulement."; exit 1; }
cp -f installer-certificat.bat certificat/
echo "HTTPS est prêt. Adresses :"; cat certificat/adresses.txt
echo "Sur chaque poste Windows : copiez le dossier « certificat », lancez installer-certificat.bat, puis ouvrez une de ces adresses."
echo "Sur Linux / macOS / Android : ajoutez certificat/DynPharma-certificat.crt aux autorités de confiance du poste."
