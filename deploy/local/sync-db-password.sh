# Exécuté dans le conteneur db (docker compose exec -T db sh < sync-db-password.sh) :
# aligne le mot de passe de l'utilisateur PostgreSQL sur POSTGRES_PASSWORD du .env (connexion locale sans mot de passe).
if [ -z "$POSTGRES_PASSWORD" ]; then
  echo "POSTGRES_PASSWORD vide dans .env" >&2
  exit 1
fi
printf '%s\n' "ALTER ROLE :\"usr\" WITH PASSWORD :'pw';" | psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v usr="$POSTGRES_USER" -v pw="$POSTGRES_PASSWORD"
