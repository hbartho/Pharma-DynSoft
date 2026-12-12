"""Sauvegarde nocturne de la base locale (pg_dump) dans le dossier des sauvegardes, conservation 30 jours.

Actif uniquement sur un serveur local installé. État (dernière réussite, erreur, fichier) dans public.local_settings.
Un seul worker réalise la sauvegarde grâce à un verrou advisory PostgreSQL.
"""
import logging
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional

from sqlalchemy import create_engine, text

from services import local_settings

logger = logging.getLogger(__name__)

BACKUP_DIR = Path(os.environ.get("BACKUP_DIR") or "/backups")
RETENTION_DAYS = 30
STALE_DAYS = 2  # bandeau d'alerte aux admins au-delà
ADVISORY_LOCK_KEY = 72401
PREFIX = "dynpharma_"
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


def list_backups():
    if not BACKUP_DIR.is_dir():
        return []
    files = sorted(BACKUP_DIR.glob(f"{PREFIX}*.dump"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "size": p.stat().st_size, "created_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat()} for p in files]


def purge_old() -> int:
    limit = time.time() - RETENTION_DAYS * 86400
    n = 0
    for p in BACKUP_DIR.glob(f"{PREFIX}*.dump"):
        if p.stat().st_mtime < limit:
            try:
                p.unlink()
                n += 1
            except OSError as e:
                logger.warning(f"Suppression impossible {p.name} : {e}")
    return n


def run_backup(manual: bool = False) -> Dict:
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
                    stamp = datetime.now().strftime("%Y%m%d_%H%M")
                    final = BACKUP_DIR / f"{PREFIX}{stamp}{'_manuel' if manual else ''}.dump"
                    tmp = final.with_suffix(".part")
                    proc = subprocess.run(["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "-f", str(tmp), url],
                                          capture_output=True, text=True, timeout=3600)
                    if proc.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
                        tmp.unlink(missing_ok=True)
                        err = (proc.stderr or "pg_dump a échoué").strip().splitlines()[-1][:300]
                        local_settings.set_value("BACKUP_LAST_ERROR", err)
                        local_settings.set_value("BACKUP_LAST_ATTEMPT_AT", datetime.now(timezone.utc).isoformat())
                        logger.error(f"Sauvegarde locale échouée : {err}")
                        return {"ok": False, "error": err}
                    tmp.rename(final)
                    size = final.stat().st_size
                    purged = purge_old()
                    now = datetime.now(timezone.utc).isoformat()
                    for k, v in (("BACKUP_LAST_SUCCESS_AT", now), ("BACKUP_LAST_ATTEMPT_AT", now), ("BACKUP_LAST_FILE", final.name),
                                 ("BACKUP_LAST_SIZE", str(size)), ("BACKUP_LAST_ERROR", "")):
                        local_settings.set_value(k, v)
                    logger.info(f"Sauvegarde locale OK : {final.name} ({size // 1024} Ko), {purged} ancienne(s) supprimée(s)")
                    return {"ok": True, "file": final.name, "size": size, "purged": purged}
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
