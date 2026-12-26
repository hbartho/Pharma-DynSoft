"""Sauvegarde et restauration de la base locale depuis backup.bat / restore.bat (et .sh).

  python scripts/sauvegarde.py creer                     → même sauvegarde que celle de la nuit (chiffrée si elle est activée)
  python scripts/sauvegarde.py restaurer /backups/X      → vérifie le fichier entier, sauvegarde la base actuelle, puis restaure ;
                                                           demande la clé de récupération si la sauvegarde vient d'un autre PC
Code 4 : l'opération a échoué (message affiché). La restauration se fait en une seule transaction : à la première erreur,
elle est annulée et la base actuelle reste telle quelle.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from scripts.env_conteneur import preparer  # noqa: E402

FAILED = 4
UNCHANGED = "Restauration annulée, la base n'a pas été modifiée"
CHUNK = 1024 * 1024
# La base est vidée avant la restauration, dans la même transaction : une table ajoutée depuis la sauvegarde ne peut pas la gêner
EMPTY_DATABASE = r"""
BEGIN;
SET client_min_messages = warning;
DO $$
DECLARE s text;
BEGIN
  FOR s IN SELECT nspname FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname <> 'information_schema' LOOP
    EXECUTE format('DROP SCHEMA %I CASCADE', s);
  END LOOP;
END $$;
CREATE SCHEMA public AUTHORIZATION pg_database_owner;
GRANT USAGE ON SCHEMA public TO PUBLIC;
"""


class RestoreError(Exception):
    pass


def create() -> int:
    from services import local_backup
    r = local_backup.run_backup(manual=True)
    if not r["ok"]:
        print(f"Échec de la sauvegarde : {r['error']}")
        return FAILED
    print(f"Sauvegarde créée : backups/{r['file']}" + ("" if r["encrypted"] else
          "\nElle n'est pas chiffrée : activez le chiffrement dans Paramètres > Serveur local."))
    return 0


def _last_line(raw: bytes, default: str) -> str:
    lines = [line for line in raw.decode("utf-8", "replace").splitlines() if line.strip()]
    return (next((line for line in lines if "ERROR" in line or "error" in line), None) or (lines[-1] if lines else default))[:300]


def _pg_restore(blocks, target) -> str:
    """Traduit la sauvegarde en SQL vers target (fichier ou tube). Retourne le message d'erreur, vide si tout est lu."""
    import tempfile
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(["pg_restore", "--no-owner", "--no-privileges", "-f", "-"], stdin=subprocess.PIPE, stdout=target, stderr=errors)
        try:
            for block in blocks:
                proc.stdin.write(block)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        code = proc.wait()
        errors.seek(0)
        return "" if code == 0 else _last_line(errors.read(), "fichier illisible")


def _has_data() -> bool:
    from sqlalchemy import create_engine, text
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as conn:
            return conn.execute(text("SELECT to_regclass('public.local_settings') IS NOT NULL")).scalar()
    finally:
        engine.dispose()


def _apply(blocks):
    import tempfile
    with tempfile.TemporaryFile() as errors:
        psql = subprocess.Popen(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", os.environ["DATABASE_URL"]],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors)
        problem = ""
        try:
            psql.stdin.write(EMPTY_DATABASE.encode())
            psql.stdin.flush()
            problem = _pg_restore(blocks, psql.stdin)
            if not problem:
                psql.stdin.write(b"\nCOMMIT;\n")   # jamais envoyé si la lecture a échoué : PostgreSQL annule alors tout
            psql.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException:
            psql.kill()
            psql.wait()
            raise
        code = psql.wait()
        errors.seek(0)
        if code or problem:
            raise RestoreError(_last_line(errors.read(), problem or "échec de la restauration") if code else problem)


def restore(path: str) -> int:
    from services import backup_crypto, local_backup, local_settings, secret_box
    typed = []

    def ask():
        if not typed:
            print("Cette sauvegarde vient d'un autre PC (ou la clé de ce serveur a changé).", flush=True)
            typed.append(input("Clé de récupération des sauvegardes : "))
        return typed[0]

    def blocks(f):
        if path.endswith(".enc"):
            return backup_crypto.decrypt_stream(f, secret_box.master_key(), ask)
        return iter(lambda: f.read(CHUNK), b"")

    try:
        print("Vérification du fichier...", flush=True)
        with open(path, "rb") as f:
            problem = _pg_restore(blocks(f), subprocess.DEVNULL)
        if problem:
            raise RestoreError(problem)

        if _has_data():
            print("Sauvegarde de la base actuelle...", flush=True)
            r = local_backup.run_backup(label="avant-restauration")
            if r["ok"]:
                print(f"Base actuelle gardée dans backups/{r['file']}", flush=True)
            else:
                print(f"La base actuelle n'a pas pu être sauvegardée : {r['error']}", flush=True)
                if input("Restaurer quand même, sans pouvoir revenir en arrière ? (oui/non) : ").strip().lower() != "oui":
                    print(UNCHANGED + ".")
                    return FAILED

        print("Restauration...", flush=True)
        with open(path, "rb") as f:
            _apply(blocks(f))
    except (backup_crypto.BackupKeyError, backup_crypto.BackupCorrupted, RestoreError, OSError, EOFError) as e:
        print(f"{UNCHANGED} : {e}")
        return FAILED

    former = ""
    if typed:
        with open(path, "rb") as f:
            former = backup_crypto.original_master_key(f, typed[0])
    local_settings.refresh()
    if local_settings.adopt_former_key(former)["unreadable"]:
        print("Cette sauvegarde ne contient pas la clé des réglages : ressaisissez le jeton cloud et les identifiants SMS "
              "dans Paramètres > Serveur local.")
    return 0


if __name__ == "__main__":
    preparer()
    if sys.argv[1:] == ["creer"]:
        raise SystemExit(create())
    if len(sys.argv) == 3 and sys.argv[1] == "restaurer":
        raise SystemExit(restore(sys.argv[2]))
    raise SystemExit(__doc__)
