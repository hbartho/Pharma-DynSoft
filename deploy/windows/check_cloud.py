"""Vérifie le jeton de synchronisation enregistré (chiffré) en base, depuis le conteneur backend existant.
Lancé par l'installateur lors d'une mise à jour quand le jeton est laissé vide :
  docker compose exec -T -e CHECK_URL=.. -e CHECK_SLUG=.. -e CHECK_SCHEMA=.. backend python - < check_cloud.py
Affiche une seule ligne : OK|nom|slug|schéma  ou  ERR|message  ou  NET|message
"""
import os
import sys

sys.path.insert(0, "/app/backend")
os.chdir("/app/backend")
try:
    import requests
    from services import local_settings
except Exception as e:
    print(f"ERR|Paramètres locaux illisibles ({e.__class__.__name__})")
    sys.exit(0)


def val(check_key, key):
    return (os.environ.get(check_key) or "").strip() or (local_settings.get(key) or "").strip()


url = val("CHECK_URL", "CLOUD_SYNC_URL").rstrip("/")
slug = val("CHECK_SLUG", "CLOUD_SYNC_SLUG").lower()
schema = val("CHECK_SCHEMA", "TENANT_SCHEMA").lower()
token = (local_settings.get("CLOUD_SYNC_TOKEN") or "").strip()
if not (url and slug and token):
    print("ERR|Aucun jeton de synchronisation enregistré en base : saisissez-le (CLOUD_SYNC_TOKEN)")
    sys.exit(0)
try:
    r = requests.get(f"{url}/api/cloud-sync/{slug}/license", headers={"X-Sync-Token": token}, timeout=20)
except requests.RequestException as e:
    print(f"NET|Cloud injoignable ({url}) : {e.__class__.__name__}")
    sys.exit(0)
messages = {
    401: f"Le jeton enregistré en base est refusé par le cloud pour « {slug} » : saisissez un nouveau jeton",
    404: f"Commerce « {slug} » inconnu sur le cloud",
    403: f"Synchronisation non activée sur le cloud pour « {slug} »",
}
if r.status_code != 200:
    print("ERR|" + messages.get(r.status_code, f"Réponse inattendue du cloud ({r.status_code})"))
    sys.exit(0)
data = r.json()
cloud_schema = (data.get("schema") or "").strip().lower()
if not data.get("is_active", True):
    print(f"ERR|Le commerce « {slug} » est désactivé sur le cloud DynSoft")
elif schema and cloud_schema and schema != cloud_schema:
    print(f"ERR|TENANT_SCHEMA « {schema} » ne correspond pas à la base du commerce sur le cloud (« {cloud_schema} »)")
else:
    print(f"OK|{data.get('name') or slug}|{slug}|{cloud_schema or schema}")
