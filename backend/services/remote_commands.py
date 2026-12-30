"""Actions de l'admin faites sur le cloud pour un commerce relié à un serveur local.
Cloud : l'action est mise en file, le serveur local la récupère (interrogation continue), l'exécute et renvoie le résultat."""
import json
import os
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

import requests
from sqlalchemy import func, text

from database.config import db_manager
from database.models_master import RemoteCommand, SyncState

logger = logging.getLogger(__name__)

WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
# Seules actions relayées : approvisionnements, shifts, horaires de travail, gestion des prix (prix des lots)
_ID = r"[0-9a-fA-F-]{36}"
ALLOWED = re.compile(
    r"^/api/(supplies(/" + _ID + r"(/(validate|correct))?)?"
    r"|shifts/(open|close|extend|" + _ID + r"(/extend)?|mark-alert/[a-z_]+)"
    r"|shift-schedules(/(bulk|" + _ID + r"|date/\d{4}-\d{2}-\d{2}))?"
    r"|prices/update|stock-lots/(bulk-update|" + _ID + r"))/?$")
ONLINE_WITHIN = 50          # s : le serveur local est joignable s'il a interrogé le cloud récemment
POLL_HOLD = 20              # s : durée d'une interrogation du local quand rien n'est en attente
WAIT_RESULT = 20            # s : attente du résultat avant de répondre « en attente »
WAIT_SYNC = 25              # s : attente supplémentaire de la remontée des données vers le cloud
STALE_RUNNING = timedelta(minutes=10)
KEEP_HISTORY = timedelta(hours=24)   # après leur fin, les opérations appliquées ou refusées sont effacées du cloud
PURGE_EVERY = 600           # s
PENDING_DETAIL = ("Opération en attente : le serveur local du commerce est injoignable pour le moment. "
                  "Elle sera appliquée automatiquement dès son retour.")


NEVER_DETAIL = ("Opération en attente : le serveur local du commerce ne s'est encore jamais connecté au cloud pour recevoir les opérations. "
                "Vérifiez qu'il est allumé, relié à Internet et mis à jour avec la dernière version ; l'opération sera appliquée dès sa connexion.")


def pending_detail(slug: str) -> str:
    with db_manager.get_master_session() as s:
        st = s.query(SyncState).filter(SyncState.slug == slug).first()
        return PENDING_DETAIL if st and st.last_poll_at else NEVER_DETAIL


def is_relayable(method: str, path: str) -> bool:
    # chemins exacts uniquement : aucun « .. », encodage ou double barre qui ferait sortir de la liste autorisée
    if ".." in path or "%" in path or "//" in path or "\\" in path:
        return False
    return method in WRITE_METHODS and bool(ALLOWED.fullmatch(path))


# ---------------------------------------------------------------- côté cloud
def local_online(slug: str) -> bool:
    with db_manager.get_master_session() as s:
        st = s.query(SyncState).filter(SyncState.slug == slug).first()
        return bool(st and st.last_poll_at and datetime.now(timezone.utc) - st.last_poll_at < timedelta(seconds=ONLINE_WITHIN))


_LOT_PATH = re.compile(r"^/api/stock-lots/([0-9a-fA-F-]{36})/?$")
_BULK_PATH = "/api/stock-lots/bulk-update"


def _lot_changes(path: str, body: str) -> Optional[Dict[str, dict]]:
    """Changements de prix d'une action, par lot ; None si ce n'est pas une action de prix lisible."""
    try:
        data = json.loads(body or "null")
        m = _LOT_PATH.match(path)
        if m and isinstance(data, dict):
            return {m.group(1).lower(): data}
        if path.rstrip("/") == _BULK_PATH and isinstance(data, list):
            return {str(u.get("lot_id") or u.get("id")).lower(): u for u in data if isinstance(u, dict) and (u.get("lot_id") or u.get("id"))}
    except Exception:
        pass
    return None


def _replace_pending_prices(s, slug: str, path: str, body: bytes) -> bytes:
    """Un prix modifié deux fois avant d'être appliqué : l'ancienne action en attente est remplacée par la nouvelle."""
    new = _lot_changes(path, body.decode("utf-8", "replace") if body else "")
    if not new:
        return body
    pending = (s.query(RemoteCommand).filter(RemoteCommand.tenant_slug == slug, RemoteCommand.status == "pending",
                                             RemoteCommand.path.like("/api/stock-lots/%"))
               .order_by(RemoteCommand.created_at).with_for_update().all())
    for c in pending:
        old = _lot_changes(c.path, c.body)
        if not old:
            continue
        common = [lot for lot in old if lot in new]
        if not common:
            continue
        for lot in common:
            # champs modifiés seulement par l'ancienne action : gardés ; les autres prennent la nouvelle valeur
            keep = {k: v for k, v in old.pop(lot).items() if k not in ("lot_id", "id")}
            new[lot] = {**keep, **new[lot]}
        if old:
            c.body = json.dumps(list(old.values()))   # il ne reste que des lots d'une action groupée
        else:
            s.delete(c)
    merged = list(new.values())[0] if _LOT_PATH.match(path) else list(new.values())
    return json.dumps(merged).encode("utf-8")


def enqueue(slug: str, method: str, path: str, query: str, body: bytes, content_type: str, user: Dict[str, Any]) -> str:
    cmd_id = uuid.uuid4()
    with db_manager.get_master_session() as s:
        body = _replace_pending_prices(s, slug, path, body)
        s.add(RemoteCommand(id=cmd_id, tenant_slug=slug, method=method, path=path, query=query or "",
                            body=body.decode("utf-8", "replace") if body else "", content_type=content_type or "",
                            user=user, status="pending"))
    return str(cmd_id)


def _get(cmd_id: str) -> Optional[Dict[str, Any]]:
    with db_manager.get_master_session() as s:
        c = s.query(RemoteCommand).filter(RemoteCommand.id == cmd_id).first()
        return {"status": c.status, "code": c.response_status, "body": c.response_body, "synced": bool(c.synced_at)} if c else None


def wait_result(cmd_id: str, slug: str) -> Optional[Dict[str, Any]]:
    """Attend le résultat du serveur local. None = toujours en attente (local injoignable ou trop lent)."""
    if not local_online(slug):
        return None
    deadline = time.time() + WAIT_RESULT
    cmd = None
    while time.time() < deadline:
        cmd = _get(cmd_id)
        if cmd and cmd["status"] in ("done", "failed"):
            break
        time.sleep(0.4)
    if not cmd or cmd["status"] not in ("done", "failed"):
        return None
    if (cmd["code"] or 500) < 400:
        deadline = time.time() + WAIT_SYNC
        while time.time() < deadline and not cmd["synced"]:
            time.sleep(0.4)
            cmd = _get(cmd_id)
    return cmd


def claim(slug: str, hold: int = POLL_HOLD) -> List[Dict[str, Any]]:
    """Appelé par le serveur local : renvoie les actions en attente (au plus tard après `hold` secondes)."""
    deadline = time.time() + max(0, min(hold, 25))
    now = datetime.now(timezone.utc)
    with db_manager.get_master_session() as s:
        st = s.query(SyncState).filter(SyncState.slug == slug).first()
        if not st:
            st = SyncState(id=uuid.uuid4(), slug=slug, last_stats={})
            s.add(st)
        st.last_poll_at = now
        s.query(RemoteCommand).filter(RemoteCommand.tenant_slug == slug, RemoteCommand.status == "running",
                                      RemoteCommand.claimed_at < now - STALE_RUNNING).update(
            {"status": "failed", "response_status": 504, "executed_at": now,
             "response_body": json.dumps({"detail": "Résultat inconnu : le serveur local n'a pas répondu après avoir reçu l'action."})},
            synchronize_session=False)
    while True:
        now = datetime.now(timezone.utc)
        with db_manager.get_master_session() as s:
            rows = (s.query(RemoteCommand).filter(RemoteCommand.tenant_slug == slug, RemoteCommand.status == "pending")
                    .order_by(RemoteCommand.created_at).with_for_update(skip_locked=True).limit(20).all())
            out = []
            for c in rows:
                c.status, c.claimed_at = "running", now
                out.append({"id": str(c.id), "method": c.method, "path": c.path, "query": c.query, "body": c.body,
                            "content_type": c.content_type, "user": c.user or {}})
        if out or time.time() >= deadline:
            return out
        time.sleep(1)


def purge_history() -> int:
    """Efface les opérations terminées depuis plus de KEEP_HISTORY, tous commerces confondus.
    Celles en attente ou en cours sont toujours gardées : elles restent à appliquer ou attendent leur résultat."""
    ended = func.coalesce(RemoteCommand.executed_at, RemoteCommand.claimed_at, RemoteCommand.created_at)
    with db_manager.get_master_session() as s:
        return (s.query(RemoteCommand).filter(RemoteCommand.status.in_(("done", "failed")),
                                              ended < datetime.now(timezone.utc) - KEEP_HISTORY)
                .delete(synchronize_session=False))


def _purge_loop():
    while True:
        try:
            n = purge_history()
            if n:
                logger.info(f"Historique des opérations envoyées aux serveurs locaux : {n} opération(s) effacée(s)")
        except Exception as e:
            logger.warning(f"Effacement de l'historique des opérations en échec, nouvel essai dans {PURGE_EVERY // 60} min : {e}")
        time.sleep(PURGE_EVERY)


def set_result(slug: str, cmd_id: str, code: int, body: str):
    with db_manager.get_master_session() as s:
        c = s.query(RemoteCommand).filter(RemoteCommand.id == cmd_id, RemoteCommand.tenant_slug == slug).first()
        if c:
            c.status = "done" if code < 400 else "failed"
            c.response_status, c.response_body, c.executed_at = code, (body or "")[:200000], datetime.now(timezone.utc)


def set_synced(slug: str, cmd_id: str):
    with db_manager.get_master_session() as s:
        s.query(RemoteCommand).filter(RemoteCommand.id == cmd_id, RemoteCommand.tenant_slug == slug).update(
            {"synced_at": datetime.now(timezone.utc)}, synchronize_session=False)


def list_recent(slug: str, limit: int = 30) -> List[Dict[str, Any]]:
    with db_manager.get_master_session() as s:
        rows = (s.query(RemoteCommand).filter(RemoteCommand.tenant_slug == slug)
                .order_by(RemoteCommand.created_at.desc()).limit(limit).all())
        return [{"id": str(c.id), "method": c.method, "path": c.path, "status": c.status,
                 "created_at": c.created_at.isoformat() if c.created_at else None,
                 "executed_at": c.executed_at.isoformat() if c.executed_at else None,
                 "response_status": c.response_status, "user_code": (c.user or {}).get("employee_code"),
                 "error": _detail(c.response_body) if c.status == "failed" else None} for c in rows]


def cancel(slug: str, cmd_id: str) -> bool:
    with db_manager.get_master_session() as s:
        n = s.query(RemoteCommand).filter(RemoteCommand.id == cmd_id, RemoteCommand.tenant_slug == slug,
                                          RemoteCommand.status == "pending").delete(synchronize_session=False)
        return bool(n)


def _detail(body: Optional[str]) -> str:
    try:
        d = json.loads(body or "{}").get("detail")
        return d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)[:300]
    except Exception:
        return (body or "")[:300]


# ---------------------------------------------------------------- côté serveur local
LOCAL_API = os.environ.get("LOCAL_API_URL", "http://127.0.0.1:8001")


def _execute(cmd: Dict[str, Any]) -> (int, str):
    from auth import create_access_token
    user = cmd.get("user") or {}
    if not is_relayable(cmd.get("method", ""), cmd.get("path", "")) or user.get("role") != "admin":
        return 403, json.dumps({"detail": "Action non autorisée depuis le cloud"})
    from services import cloud_sync
    # le commerce est toujours celui de ce serveur, jamais celui annoncé par le cloud
    token = create_access_token({"sub": user.get("sub"), "tenant_id": cloud_sync.CLOUD_SYNC_SLUG, "role": "admin",
                                 "employee_code": user.get("employee_code")})
    url = LOCAL_API + cmd["path"] + (f"?{cmd['query']}" if cmd.get("query") else "")
    headers = {"Authorization": f"Bearer {token}"}
    if cmd.get("content_type"):
        headers["Content-Type"] = cmd["content_type"]
    r = requests.request(cmd["method"], url, data=(cmd.get("body") or "").encode("utf-8") or None, headers=headers, timeout=120)
    return r.status_code, r.text


def _sync_now(cloud_sync) -> bool:
    """Remonte tout de suite le changement vers le cloud (attend si une synchro est déjà en cours)."""
    for _ in range(12):
        result = cloud_sync.run_sync()
        if result.get("ok"):
            return True
        if "déjà en cours" not in str(result.get("error")):
            return False
        time.sleep(5)
    return False


def _worker():
    from services import cloud_sync
    base = f"{cloud_sync.CLOUD_SYNC_URL}/api/cloud-sync/{cloud_sync.CLOUD_SYNC_SLUG}"
    http = requests.Session()   # connexion gardée ouverte : pas de nouvelle négociation à chaque appel
    http.headers.update({"X-Sync-Token": cloud_sync.CLOUD_SYNC_TOKEN})
    time.sleep(25)
    while True:
        try:
            r = http.get(f"{base}/commands", params={"wait": POLL_HOLD}, timeout=(10, POLL_HOLD + 20))
            if r.status_code != 200:
                logger.warning(f"Actions depuis le cloud : réponse {r.status_code} du cloud ({r.text[:120]}), nouvel essai dans 60 s")
                time.sleep(60)
                continue
            for cmd in r.json().get("commands", []):
                try:
                    code, body = _execute(cmd)
                except Exception as e:
                    code, body = 500, json.dumps({"detail": f"Exécution locale impossible : {str(e)[:200]}"})
                logger.info(f"Action cloud {cmd['method']} {cmd['path']} par {(cmd.get('user') or {}).get('employee_code')} → {code}")
                http.post(f"{base}/commands/{cmd['id']}/result", json={"status_code": code, "body": body}, timeout=30)
                if code < 400 and _sync_now(cloud_sync):
                    http.post(f"{base}/commands/{cmd['id']}/synced", timeout=30)
                elif code in (404, 409):   # le cloud montrait un état dépassé (shift déjà clôturé…) : il est remis à jour
                    cloud_sync.sync_soon(0)
        except Exception as e:
            logger.warning(f"Actions depuis le cloud : cloud injoignable ({e.__class__.__name__}), nouvel essai dans 15 s")
            time.sleep(15)


def start_worker():
    from services import cloud_sync
    if cloud_sync.LOCAL_ENABLED:
        threading.Thread(target=_worker, name="cloud-commands", daemon=True).start()
        logger.info("Actions depuis le cloud activées (approvisionnements, shifts, horaires, prix)")
    else:   # cloud : effacement automatique, même si le serveur local d'un commerce est éteint
        threading.Thread(target=_purge_loop, name="commands-purge", daemon=True).start()
