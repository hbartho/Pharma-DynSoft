#!/bin/sh
# Accès HTTPS du serveur local. Le certificat est créé par le backend dans le volume « certs » : nginx démarre en HTTP,
# puis ajoute HTTPS quand le certificat apparaît et se recharge quand il est renouvelé. Sans certificat : HTTP seulement.
CERTS=${CERTS_DIR:-/certs}
CONF=${NGINX_CONF_DIR:-/etc/nginx/conf.d}/https.conf
INC=${NGINX_INC_DIR:-/etc/nginx/dynpharma}
PORT_HTTPS=${HTTPS_PORT:-8443}
rm -f "$CONF" "$INC/redirection.inc"

appliquer() {
  [ -s "$CERTS/serveur.crt" ] && [ -s "$CERTS/serveur.key" ] || return 1
  cat > "$CONF" <<FIN
server {
    listen 443 ssl;
    server_name _;
    ssl_certificate $CERTS/serveur.crt;
    ssl_certificate_key $CERTS/serveur.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:dynpharma:2m;
    include $INC/app.inc;
}
FIN
  # FORCER_HTTPS=1 : les autres postes sont renvoyés vers HTTPS ; sur le PC serveur, http://localhost reste utilisable
  if [ "$FORCER_HTTPS" = "1" ]; then
    SUFFIXE=":$PORT_HTTPS"; [ "$PORT_HTTPS" = "443" ] && SUFFIXE=""
    printf 'if ($host !~ "^(localhost|127\\.0\\.0\\.1)$") { return 307 https://$host%s$request_uri; }\n' "$SUFFIXE" > "$INC/redirection.inc"
  fi
}

empreinte() { md5sum "$CERTS/serveur.crt" 2>/dev/null; }

VU=""
if appliquer; then VU=$(empreinte); fi
(
  while :; do
    if [ -z "$VU" ]; then sleep 5; else sleep 60; fi
    NOUVEAU=$(empreinte)
    if [ -n "$NOUVEAU" ] && [ "$NOUVEAU" != "$VU" ] && appliquer; then
      if nginx -t >/dev/null 2>&1; then nginx -s reload && VU=$NOUVEAU
      else echo "HTTPS local : configuration refusée, HTTP conservé"; rm -f "$CONF" "$INC/redirection.inc"; VU=$NOUVEAU; fi
    fi
  done
) &
