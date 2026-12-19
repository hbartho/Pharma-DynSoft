"""Cycle d'installation d'un serveur local.

  python scripts/local_install.py env         → lignes `export CLE='valeur'` (TENANT_SCHEMA, UVICORN_WORKERS) lues en base, pour le conteneur
  python scripts/local_install.py preflight   → 'update' | 'setup' (serveur local non installé : assistant web) | 'first-install' (serveur multi-pharmacies)
  python scripts/local_install.py finalize    → copie les éventuels paramètres d'environnement en base et marque l'installation terminée
  python scripts/local_install.py status      → 'installed' | 'not-installed'
  python scripts/local_install.py check       → vérifie sur le cloud le commerce du .env (slug + schéma + jeton) ; code 1 = installation à arrêter
  python scripts/local_install.py auto        → 1re installation sans assistant si le .env contient CLOUD_SYNC_URL/SLUG/TOKEN et TENANT_SCHEMA
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from services import local_settings, secret_box  # noqa: E402
from database.tenant_context import FORCED_SCHEMA  # noqa: E402


def _legacy_installed() -> bool:
    """Installation antérieure à la table local_settings : la pharmacie existe déjà en base."""
    if not FORCED_SCHEMA:
        return False
    try:
        from database.config import db_manager
        from database.models_master import Tenant
        with db_manager.get_master_session() as session:
            return session.query(Tenant.id).filter(Tenant.database_name == FORCED_SCHEMA).first() is not None
    except Exception:
        return False


def _is_local_server() -> bool:
    return os.environ.get("LOCAL_SERVER") == "1" or bool(FORCED_SCHEMA)


def env_exports() -> int:
    """Paramètres de démarrage lus en base (après install) ou repris d'un ancien .env (puis enregistrés en base)."""
    if local_settings.is_installed() or _legacy_installed():
        if not local_settings.is_installed():
            local_settings.mark_installed()
        try:
            local_settings.persist_from_env()
        except Exception as e:
            print(f"# persist_from_env ignoré : {e.__class__.__name__}")
    local_settings.refresh()
    for key in ("TENANT_SCHEMA", "UVICORN_WORKERS", "CLOUD_IMPORT_ON_START"):
        value = local_settings.get(key)
        if value:
            print(f"export {key}='{value.replace(chr(39), '')}'")
    print(f"export DYNPHARMA_INSTALLED='{'1' if local_settings.is_installed() else '0'}'")
    return 0


def preflight() -> int:
    if local_settings.is_installed():
        print("update")
        return 0
    if _legacy_installed():
        local_settings.mark_installed()
        print("update")
        return 0
    if _is_local_server():
        # Serveur local non installé : l'assistant web (routes/setup.py) prend le relais ; aucun paramètre dans le .env
        print("setup")
        return 0
    print("first-install")
    return 0


def _env(key: str) -> str:
    return (os.environ.get(key) or "").strip()


def check() -> int:
    """Contrôle avant installation (valeurs du .env / de l'installateur) : tout problème arrête l'installation."""
    problems = _check_cloud_access()
    if not problems and _env("CLOUD_IMPORT_ON_START") != "1":
        first = _first_install()
        if first is None:
            problems.append("Base locale injoignable : impossible de savoir s'il s'agit d'une première installation")
        elif first:
            problems.append("Première installation : CLOUD_IMPORT_ON_START doit être égal à 1 (le commerce est importé depuis le cloud)")
    for p in problems:
        print(f"ERREUR : {p}")
    return 1 if problems else 0


def _first_install():
    """True si le commerce n'est pas encore dans la base locale ; None si la base est injoignable."""
    import psycopg2
    from urllib.parse import quote_plus
    url = _env("DATABASE_URL")
    if not url:
        pw = _env("POSTGRES_PASSWORD")
        pw_file = _env("POSTGRES_PASSWORD_FILE")
        if not pw and pw_file and os.path.exists(pw_file):
            pw = open(pw_file).read().strip()
        url = (f"postgresql://{quote_plus(_env('POSTGRES_USER') or 'dynpharma')}:{quote_plus(pw)}@{_env('POSTGRES_HOST') or 'db'}:"
               f"{_env('POSTGRES_PORT') or '5432'}/{_env('POSTGRES_DB') or 'dynpharma'}")
    try:
        conn = psycopg2.connect(url, connect_timeout=15)
    except Exception:
        return None
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.tenants') IS NOT NULL")
            if not cur.fetchone()[0]:
                return True
            cur.execute("SELECT 1 FROM public.tenants WHERE database_name = %s LIMIT 1", (FORCED_SCHEMA,))
            return cur.fetchone() is None
    finally:
        conn.close()


def _check_cloud_access() -> list:
    """Vérifie sur le cloud que le jeton est valide et correspond bien au slug et au schéma saisis."""
    import requests
    url = _env("CLOUD_SYNC_URL").rstrip("/") or _env("DEFAULT_CLOUD_URL").rstrip("/")
    slug = _env("CLOUD_SYNC_SLUG").lower()
    token = _env("CLOUD_SYNC_TOKEN")
    missing = [k for k, v in (("CLOUD_SYNC_URL", url), ("CLOUD_SYNC_SLUG", slug), ("CLOUD_SYNC_TOKEN", token), ("TENANT_SCHEMA", FORCED_SCHEMA)) if not v]
    if missing:
        return [f"{', '.join(missing)} vide : renseignez-le dans le .env ou dans l'installateur"]
    try:
        r = requests.get(f"{url}/api/cloud-sync/{slug}/license", headers={"X-Sync-Token": token}, timeout=20)
    except requests.RequestException as e:
        return [f"Cloud injoignable ({url}) : {e.__class__.__name__}. Vérifiez CLOUD_SYNC_URL et la connexion Internet"]
    if r.status_code == 401:
        return [f"CLOUD_SYNC_TOKEN refusé par le cloud pour la pharmacie '{slug}' (jeton invalide)"]
    if r.status_code == 404:
        return [f"CLOUD_SYNC_SLUG '{slug}' inconnu sur le cloud"]
    if r.status_code == 403:
        return [f"Synchronisation non activée sur le cloud pour la pharmacie '{slug}' (mode miroir / jeton non générés)"]
    if r.status_code != 200:
        return [f"Réponse inattendue du cloud ({r.status_code}) lors de la vérification du jeton"]
    data = r.json()
    cloud_schema = (data.get("schema") or "").strip().lower()
    problems = []
    if (data.get("slug") or slug).lower() != slug:
        problems.append(f"Le jeton correspond à la pharmacie '{data.get('slug')}' et non à CLOUD_SYNC_SLUG '{slug}'")
    if cloud_schema and cloud_schema != FORCED_SCHEMA:
        problems.append(f"TENANT_SCHEMA '{FORCED_SCHEMA}' ne correspond pas au schéma de la pharmacie '{slug}' sur le cloud ('{cloud_schema}')")
    if not data.get("is_active", True):
        problems.append(f"La pharmacie '{slug}' est désactivée sur le cloud DynSoft")
    if not problems:
        print(f"Jeton validé sur le cloud : pharmacie '{data.get('name') or slug}' ({slug} → {FORCED_SCHEMA})")
    return problems


def _purge_other_tenants():
    """Serveur dédié : à chaque démarrage, ne garde que le commerce installé, si le cloud confirme slug + schéma + jeton."""
    slug, schema = _env("CLOUD_SYNC_SLUG").lower(), FORCED_SCHEMA
    # Simple redémarrage (jeton effacé du .env après installation) : cloud non contacté, rien n'est supprimé
    if not (slug and schema and _env("CLOUD_SYNC_TOKEN") and _is_local_server()):
        return
    try:
        from database.config import db_manager
        from database.models_master import Tenant
        from services.cloud_import import purge_foreign_tenants
        with db_manager.get_master_session() as session:
            own = session.query(Tenant.id).filter(Tenant.slug == slug, Tenant.database_name == schema).first()
        if own is None:
            print(f"Nettoyage des autres commerces ignoré : commerce '{slug}' ({schema}) absent de la base")
            return
        problems = _check_cloud_access()
        if problems:
            print(f"Nettoyage des autres commerces ignoré (commerce non confirmé par le cloud) : {problems[0]}")
            return
        removed = purge_foreign_tenants(slug, schema)
        if removed:
            print(f"Autres commerces retirés du serveur local : {', '.join(removed)}")
    except Exception as e:
        print(f"Nettoyage des autres commerces ignoré : {e.__class__.__name__}")


def finalize() -> int:
    n = local_settings.persist_from_env()
    if not local_settings.is_installed():
        local_settings.mark_installed()
    n_enc = local_settings.encrypt_existing()
    _purge_other_tenants()
    st = local_settings.encryption_status()
    if secret_box.available():
        crypto = f"chiffrement actif ({st['encrypted']}/{st['sensitive']} paramètres sensibles chiffrés, {n_enc} nouvellement)"
    else:
        crypto = "chiffrement inactif (aucune clé maître : secrets/master_key)"
    print(f"Paramètres enregistrés en base : {n} clé(s) ; {crypto}. Installation finalisée — le .env peut être réduit.")
    return 0


def auto_install() -> int:
    """Le .env (installateur .exe ou saisie manuelle) contient le commerce : vérification cloud, import, installation."""
    import subprocess
    if local_settings.is_installed():
        return 0
    missing = [k for k in ("CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN", "TENANT_SCHEMA") if not (os.environ.get(k) or "").strip()]
    if missing:
        print(f"Installation automatique impossible ({', '.join(missing)} vide dans le .env)")
        return 1
    problems = _check_cloud_access()
    if not problems and _env("CLOUD_IMPORT_ON_START") != "1":
        problems = ["Première installation : CLOUD_IMPORT_ON_START doit être égal à 1 (le commerce est importé depuis le cloud)"]
    if problems:
        for p in problems:
            print(f"ERREUR : {p}")
        print("Installation automatique abandonnée : corrigez le .env puis relancez l'installation")
        return 1
    local_settings.persist_from_env()
    for key, default in (("CLOUD_SYNC_HOUR", "4"), ("CLOUD_SYNC_NUM", "1"), ("CLOUD_IMPORT_ON_START", "0"), ("TWO_FACTOR_SMS_PROVIDER", "orange"),
                         ("ORANGE_SMS_SENDER", "tel:+2240000"), ("UVICORN_WORKERS", "2")):
        if not local_settings.get(key):
            local_settings.set_value(key, default)
    rc = subprocess.call([sys.executable, os.path.join(os.path.dirname(__file__), "import_from_cloud.py"), "--force"])
    if rc != 0:
        print("Import depuis le cloud échoué : relancez l'installation")
        return 1
    local_settings.mark_installed()
    print("Installation automatique terminée")
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").lower()
    if cmd == "auto":
        sys.exit(auto_install())
    if cmd == "check":
        sys.exit(check())
    if cmd == "preflight":
        sys.exit(preflight())
    if cmd == "env":
        sys.exit(env_exports())
    if cmd == "finalize":
        sys.exit(finalize())
    print("installed" if local_settings.is_installed() else "not-installed")


if __name__ == "__main__":
    main()
