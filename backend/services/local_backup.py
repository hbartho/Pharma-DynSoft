"""Sauvegarde nocturne de la base locale (pg_dump) dans le dossier des sauvegardes, conservation 30 jours.

Actif uniquement sur un serveur local installé. État (dernière réussite, erreur, fichier) dans public.local_settings.
Chiffrée dès que l'administrateur a noté la clé de récupération (services.backup_crypto) ; avant cela elle reste en clair,
pour ne jamais produire une sauvegarde que personne ne pourrait rouvrir après la perte du PC.
Un seul worker réalise la sauvegarde grâce à un verrou advisory PostgreSQL.
"""
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict

from sqlalchemy import create_engine, text

from services import backup_crypto, local_settings, secret_box

logger = logging.getLogger(__name__)

BACKUP_DIR = Path(os.environ.get("BACKUP_DIR") or "/backups")
RETENTION_DAYS = 30
STALE_DAYS = 2  # bandeau d'alerte aux admins au-delà
ADVISORY_LOCK_KEY = 72401
PREFIX = "dynpharma_"
COPY_STATE = "copie-etat.json"  # écrit par copier-sauvegardes.ps1 / .sh après chaque copie sur le second support
COPY_STALE_DAYS = 3
KEY_SETTING, KEY_CONFIRMED = "BACKUP_RECOVERY_KEY", "BACKUP_RECOVERY_CONFIRMED"
_run_now = threading.Event()
_lock = threading.Lock()


def backup_hour() -> int:
    try:
        return min(23, max(0, int(local_settings.get("BACKUP_HOUR", "3") or 3)))
    except ValueError:
        return 3


def enabled() -> bool:
    from database.tenant_context import FORCED_SCHEMA
    return (os.environ.get("LOCAL_SERVER") == "1" or bool(FORCED_SCHEMA)) and local_settings.is_installed()


def _db_url() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_URL") or ""


def recovery_key(create: bool = False) -> str:
    """Clé de récupération enregistrée sur ce serveur (chiffrée en base) ; créée à la demande."""
    local_settings.refresh()
    key = local_settings.get(KEY_SETTING)
    if not key and create:
        if not secret_box.available():
            raise RuntimeError("Clé de chiffrement du serveur absente : relancez l'installation")
        key = backup_crypto.new_recovery_key()
        local_settings.set_value(KEY_SETTING, key)
    return key


def confirm_recovery_key(last_group: str) -> bool:
    """L'administrateur recopie le dernier groupe : preuve qu'il a la clé. Les sauvegardes suivantes sont chiffrées."""
    key = recovery_key()
    if not key or backup_crypto.normalize_key(last_group) != backup_crypto.normalize_key(key)[-4:]:
        return False
    local_settings.set_value(KEY_CONFIRMED, backup_crypto.fingerprint(key))
    return True


def active_key() -> str:
    """Clé à utiliser pour chiffrer, vide tant qu'elle n'a pas été notée."""
    key = recovery_key()
    return key if key and local_settings.get(KEY_CONFIRMED) == backup_crypto.fingerprint(key) else ""


def _files():
    return [p for pattern in ("*.dump", f"*{backup_crypto.SUFFIX}") for p in BACKUP_DIR.glob(f"{PREFIX}{pattern}")]


def _dump_plain(url: str, target: Path) -> str:
    proc = subprocess.run(["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "-f", str(target), url],
                          capture_output=True, text=True, timeout=3600)
    return "" if proc.returncode == 0 else (proc.stderr or "pg_dump a échoué")


def _dump_encrypted(url: str, target: Path, key: str) -> str:
    """pg_dump écrit dans un tube : la base n'est jamais posée en clair sur le disque."""
    with tempfile.TemporaryFile() as errors, open(target, "wb") as out:
        proc = subprocess.Popen(["pg_dump", "--format=custom", "--no-owner", "--no-privileges", url], stdout=subprocess.PIPE, stderr=errors)
        timer = threading.Timer(3600, proc.kill)
        timer.start()
        try:
            total = backup_crypto.encrypt_stream(proc.stdout, out, key, secret_box.master_key())
            code = proc.wait()
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if code == 0 and total:
            out.flush()
            os.fsync(out.fileno())
            return ""
        errors.seek(0)
        return errors.read().decode("utf-8", "replace") or "pg_dump a échoué"


def copy_status() -> Dict:
    """Dernière copie sur le second support (clé USB, autre disque), faite par une tâche planifiée du PC."""
    try:
        data = json.loads((BACKUP_DIR / COPY_STATE).read_text(encoding="utf-8-sig"))
        last = data.get("derniere_reussite") or None
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() / 86400 if last else None
    except (OSError, ValueError, TypeError, AttributeError):
        return {"configured": False, "last_success_at": None, "error": None, "stale": False}
    return {"configured": True, "last_success_at": last, "error": str(data.get("erreur") or "")[:300] or None, "stale": age is None or age > COPY_STALE_DAYS}


def list_backups():
    if not BACKUP_DIR.is_dir():
        return []
    files = sorted(_files(), key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "size": p.stat().st_size, "encrypted": p.name.endswith(".enc"), "created_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat()} for p in files]


def purge_old() -> int:
    limit = time.time() - RETENTION_DAYS * 86400
    n = 0
    for p in _files():
        if p.stat().st_mtime < limit:
            try:
                p.unlink()
                n += 1
            except OSError as e:
                logger.warning(f"Suppression impossible {p.name} : {e}")
    return n


def run_backup(manual: bool = False, label: str = "") -> Dict:
    """pg_dump --format=custom de toute la base locale. Retourne {ok, file, size, error}."""
    url = _db_url()
    if not url:
        return {"ok": False, "error": "DATABASE_URL absent"}
    if not shutil.which("pg_dump"):
        return {"ok": False, "error": "pg_dump introuvable dans le conteneur backend (reconstruisez l'image : docker compose up -d --build)"}
    with _lock:
        engine = create_engine(url, pool_pre_ping=True, pool_size=1, max_overflow=0)
        try:
            with engine.connect() as lock_conn:
                if not lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": ADVISORY_LOCK_KEY}).scalar():
                    return {"ok": False, "error": "Une sauvegarde est déjà en cours", "busy": True}
                try:
                    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
                    key = active_key()
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S" if label else "%Y%m%d_%H%M")
                    final = BACKUP_DIR / f"{PREFIX}{stamp}{'_' + label if label else '_manuel' if manual else ''}{backup_crypto.SUFFIX if key else '.dump'}"
                    tmp = final.with_name(final.name + ".part")
                    try:
                        problem = _dump_encrypted(url, tmp, key) if key else _dump_plain(url, tmp)
                    except BaseException:
                        tmp.unlink(missing_ok=True)
                        raise
                    if problem or not tmp.exists() or tmp.stat().st_size == 0:
                        tmp.unlink(missing_ok=True)
                        err = (problem or "pg_dump a échoué").strip().splitlines()[-1][:300]
                        local_settings.set_value("BACKUP_LAST_ERROR", err)
                        local_settings.set_value("BACKUP_LAST_ATTEMPT_AT", datetime.now(timezone.utc).isoformat())
                        logger.error(f"Sauvegarde locale échouée : {err}")
                        return {"ok": False, "error": err}
                    tmp.rename(final)
                    size = final.stat().st_size
                    purged = 0 if label else purge_old()   # avant une restauration : le fichier à restaurer peut être ancien
                    now = datetime.now(timezone.utc).isoformat()
                    for k, v in (("BACKUP_LAST_SUCCESS_AT", now), ("BACKUP_LAST_ATTEMPT_AT", now), ("BACKUP_LAST_FILE", final.name),
                                 ("BACKUP_LAST_SIZE", str(size)), ("BACKUP_LAST_ERROR", "")):
                        local_settings.set_value(k, v)
                    logger.info(f"Sauvegarde locale OK : {final.name} ({size // 1024} Ko), {purged} ancienne(s) supprimée(s)")
                    return {"ok": True, "file": final.name, "size": size, "encrypted": bool(key), "purged": purged}
                finally:
                    lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": ADVISORY_LOCK_KEY})
        except Exception as e:
            local_settings.set_value("BACKUP_LAST_ERROR", str(e)[:300])
            local_settings.set_value("BACKUP_LAST_ATTEMPT_AT", datetime.now(timezone.utc).isoformat())
            logger.error(f"Sauvegarde locale : {e}")
            return {"ok": False, "error": str(e)[:300]}
        finally:
            engine.dispose()


def status() -> Dict:
    local_settings.refresh()
    last = local_settings.get("BACKUP_LAST_SUCCESS_AT") or None
    now = datetime.now()
    nxt = now.replace(hour=backup_hour(), minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += timedelta(days=1)
    backups = list_backups()
    ref = last or local_settings.get(local_settings.INSTALLED_KEY) or None
    try:
        age_days = (datetime.now(timezone.utc) - datetime.fromisoformat(ref)).total_seconds() / 86400 if ref else None
    except ValueError:
        age_days = None
    stale = enabled() and (age_days is None or age_days > STALE_DAYS)
    return {
        "stale": stale, "stale_days": STALE_DAYS, "days_since_success": round(age_days, 1) if (last and age_days is not None) else None,
        "enabled": enabled(), "hour": backup_hour(), "retention_days": RETENTION_DAYS, "dir": str(BACKUP_DIR),
        "pg_dump_available": bool(shutil.which("pg_dump")),
        "last_success_at": last, "last_attempt_at": local_settings.get("BACKUP_LAST_ATTEMPT_AT") or None,
        "last_error": local_settings.get("BACKUP_LAST_ERROR") or None, "last_file": local_settings.get("BACKUP_LAST_FILE") or None,
        "last_size": int(local_settings.get("BACKUP_LAST_SIZE", "0") or 0),
        "next_run_at": nxt.isoformat(), "count": len(backups), "total_size": sum(b["size"] for b in backups),
        "encrypted": bool(active_key()), "encryption_available": secret_box.available(), "copy": copy_status(),
        "running": _lock.locked(), "backups": backups[:10],
    }


def _due() -> bool:
    now = datetime.now()
    if now.hour < backup_hour():
        return False
    last = local_settings.get("BACKUP_LAST_SUCCESS_AT")
    if not last:
        return True
    try:
        last_local = datetime.fromisoformat(last).astimezone().date()
    except ValueError:
        return True
    return last_local < now.date()


def _loop():
    time.sleep(90)
    while True:
        try:
            forced = _run_now.wait(timeout=60)
            _run_now.clear()
            local_settings.refresh()
            if forced or _due():
                run_backup(manual=forced)
        except Exception as e:
            logger.warning(f"Scheduler sauvegarde : {e}")


def trigger():
    _run_now.set()


def start_scheduler():
    if not enabled():
        return
    threading.Thread(target=_loop, name="local-backup", daemon=True).start()
    logger.info(f"Sauvegarde nocturne activée : chaque jour à {backup_hour()}h dans {BACKUP_DIR} (conservation {RETENTION_DAYS} jours)")
