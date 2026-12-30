"""Synchronisation cloud : réception (côté DynSoft cloud) et pilotage local (côté pharmacie)."""
import hashlib
import hmac
import logging
from typing import List, Dict, Any, Optional

from fastapi import APIRouter, HTTPException, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from auth import require_admin, require_role, require_super_admin
from database.config import db_manager
from database.models_master import Tenant
from database.tenant_context import tenant_schema_name
from services import cloud_sync

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cloud-sync", tags=["Cloud Sync"])


class BeginPayload(BaseModel):
    full: bool = False
    schema: Optional[str] = None  # schéma local annoncé (doit être t_<slug>)


class PushPayload(BaseModel):
    session_id: str
    table: str
    rows: List[Dict[str, Any]]


class PrunePayload(BaseModel):
    session_id: str
    table: str
    parent_ids: List[str]
    keep_ids: List[str] = []


class BatchPayload(BaseModel):
    session_id: str
    pushes: List[Dict[str, Any]] = []
    prunes: List[Dict[str, Any]] = []


class SyncOncePayload(BaseModel):
    source_schema: Optional[str] = Field(default=None, alias="schema")
    pushes: List[Dict[str, Any]] = []
    prunes: List[Dict[str, Any]] = []
    cursor: Optional[str] = None
    stats: Dict[str, Any] = {}


class FinishPayload(BaseModel):
    session_id: str
    cursor: Optional[str] = None
    stats: Dict[str, Any] = {}
    allow_shrink: bool = False  # accord explicite de l'administrateur local (baisse anormale)


# ---------- côté local (pharmacie) ----------
@router.get("/local/status")
def local_status(current_user: dict = Depends(require_role(["admin", "super_admin"]))):
    if not cloud_sync.LOCAL_ENABLED:
        return {"enabled": False}
    state = cloud_sync.get_state(cloud_sync.CLOUD_SYNC_SLUG)
    from services import cloud_license
    return {
        "enabled": True,
        **cloud_license.status(),
        "cloud_url": cloud_sync.CLOUD_SYNC_URL,
        "slug": cloud_sync.CLOUD_SYNC_SLUG,
        "sync_hour": cloud_sync.CLOUD_SYNC_HOUR,
        "sync_num": cloud_sync.CLOUD_SYNC_NUM,
        "sync_times": [f"{m // 60:02d}:{m % 60:02d}" for m in cloud_sync.sync_times()],
        "running": cloud_sync._lock.locked(),
        **cloud_sync.attempts_status(),
        **{k: state.get(k) for k in ("last_success_at", "last_attempt_at", "last_full_at", "last_error", "last_stats", "needs_full")},
    }


@router.post("/local/run")
def local_run(full: bool = False, allow_shrink: bool = False, current_user: dict = Depends(require_super_admin)):
    if not cloud_sync.LOCAL_ENABLED:
        raise HTTPException(status_code=400, detail="Synchronisation cloud non configurée sur ce serveur")
    if cloud_sync._lock.locked():
        return {"started": False, "message": "Une synchronisation est déjà en cours"}
    problem = cloud_sync.install_problem()
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    if full or allow_shrink:
        cloud_sync.update_state(cloud_sync.CLOUD_SYNC_SLUG, needs_full=True)
    cloud_sync.trigger_sync(allow_shrink=allow_shrink)
    return {"started": True}


# ---------- côté cloud (récepteur, authentifié par jeton) ----------
def _tenant_by_token(slug: str, x_sync_token: str, require_active: bool) -> Tenant:
    if not x_sync_token:
        raise HTTPException(status_code=401, detail="Jeton de synchronisation manquant")
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        if not tenant or (require_active and not tenant.is_active):
            raise HTTPException(status_code=404, detail="Pharmacie inconnue ou désactivée")
        settings = tenant.settings or {}
        expected = settings.get("sync_token_hash")
        if settings.get("sync_mode") != "mirror" or not expected:
            raise HTTPException(status_code=403, detail="Synchronisation non activée pour cette pharmacie")
        if not hmac.compare_digest(hashlib.sha256(x_sync_token.encode()).hexdigest(), str(expected)):
            raise HTTPException(status_code=401, detail="Jeton de synchronisation invalide")
        session.expunge(tenant)
        return tenant


def verify_sync_token(slug: str, x_sync_token: str = Header(default="")) -> Tenant:
    return _tenant_by_token(slug, x_sync_token, require_active=True)


@router.get("/{slug}/license")
def cloud_license(slug: str, x_sync_token: str = Header(default="")):
    """Statut d'activation de la pharmacie, consulté par son serveur local (jeton valide même si désactivée)."""
    tenant = _tenant_by_token(slug, x_sync_token, require_active=False)
    from services import subscription as sub
    subscription = sub.tenant_status(slug) or {}
    is_active = subscription.get("is_active", bool(tenant.is_active))
    if subscription.get("status") == "suspended":
        message = f"Abonnement DynSoft échu depuis plus de {sub.GRACE_DAYS} jours (fin de couverture : {subscription.get('paid_until')}) : pharmacie désactivée. Contactez DynSoft pour régulariser."
    else:
        message = None if is_active else "Cette pharmacie est désactivée sur le cloud DynSoft. Contactez DynSoft."
    return {"slug": slug, "name": tenant.name, "is_active": is_active,
            "schema": tenant.database_name or tenant_schema_name(slug),
            "message": message,
            "subscription": {k: subscription.get(k) for k in ("status", "paid_until", "days_left", "warning_days", "grace_days", "next_period", "annual_fee")}}


class CommandResult(BaseModel):
    status_code: int
    body: str = ""


@router.get("/remote/commands")
def remote_commands_list(current_user: dict = Depends(require_admin)):
    """Actions faites sur le cloud pour ce commerce (en attente, appliquées, refusées)."""
    from services import remote_commands
    slug = current_user["tenant_id"]
    from database.directory import is_mirror_tenant
    mirror = is_mirror_tenant(slug)
    return {"mirror": mirror, "local_online": mirror and remote_commands.local_online(slug),
            "never_connected": mirror and remote_commands.pending_detail(slug) == remote_commands.NEVER_DETAIL,
            "commands": remote_commands.list_recent(slug) if mirror else []}


@router.post("/remote/commands/{cmd_id}/cancel")
def remote_command_cancel(cmd_id: str, current_user: dict = Depends(require_admin)):
    from services import remote_commands
    if not remote_commands.cancel(current_user["tenant_id"], cmd_id):
        raise HTTPException(status_code=409, detail="Cette opération n'est plus en attente")
    return {"cancelled": True}


@router.get("/{slug}/commands")
def cloud_commands(slug: str, wait: int = 0, tenant: Tenant = Depends(verify_sync_token)):
    from services import remote_commands
    return {"commands": remote_commands.claim(slug, wait)}


@router.post("/{slug}/commands/{cmd_id}/result")
def cloud_command_result(slug: str, cmd_id: str, payload: CommandResult, tenant: Tenant = Depends(verify_sync_token)):
    from services import remote_commands
    remote_commands.set_result(slug, cmd_id, payload.status_code, payload.body)
    return {"ok": True}


@router.post("/{slug}/commands/{cmd_id}/synced")
def cloud_command_synced(slug: str, cmd_id: str, tenant: Tenant = Depends(verify_sync_token)):
    from services import remote_commands
    remote_commands.set_synced(slug, cmd_id)
    return {"ok": True}


@router.get("/{slug}/state")
def cloud_state(slug: str, tenant: Tenant = Depends(verify_sync_token)):
    return cloud_sync.get_state(slug)


@router.get("/{slug}/export")
def cloud_export(slug: str, tenant: Tenant = Depends(verify_sync_token)):
    """Export complet (NDJSON) de la pharmacie pour initialiser un serveur local."""
    return StreamingResponse(cloud_sync.iter_export(slug, tenant_schema_name(slug)), media_type="application/x-ndjson")


@router.post("/{slug}/begin")
def cloud_begin(slug: str, payload: BeginPayload, tenant: Tenant = Depends(verify_sync_token)):
    try:
        return cloud_sync.cloud_begin(slug, tenant_schema_name(slug), payload.full, payload.schema)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{slug}/push")
def cloud_push(slug: str, payload: PushPayload, tenant: Tenant = Depends(verify_sync_token)):
    try:
        n = cloud_sync.cloud_push(slug, tenant_schema_name(slug), payload.session_id, payload.table, payload.rows)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"table": payload.table, "upserted": n}


@router.post("/{slug}/prune")
def cloud_prune(slug: str, payload: PrunePayload, tenant: Tenant = Depends(verify_sync_token)):
    try:
        n = cloud_sync.cloud_prune(slug, tenant_schema_name(slug), payload.session_id, payload.table, payload.parent_ids, payload.keep_ids)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"table": payload.table, "removed": n}


@router.post("/{slug}/push-batch")
def cloud_push_batch(slug: str, payload: BatchPayload, tenant: Tenant = Depends(verify_sync_token)):
    try:
        return cloud_sync.cloud_push_batch(slug, tenant_schema_name(slug), payload.session_id, payload.pushes, payload.prunes)
    except (ValueError, RuntimeError, KeyError) as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{slug}/sync-once")
def cloud_sync_once(slug: str, payload: SyncOncePayload, tenant: Tenant = Depends(verify_sync_token)):
    try:
        return cloud_sync.cloud_sync_once(slug, tenant_schema_name(slug), payload.source_schema, payload.pushes, payload.prunes,
                                          payload.cursor, payload.stats)
    except (ValueError, RuntimeError, KeyError) as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/{slug}/finish")
def cloud_finish(slug: str, payload: FinishPayload, tenant: Tenant = Depends(verify_sync_token)):
    try:
        return cloud_sync.cloud_finish(slug, tenant_schema_name(slug), payload.session_id, payload.cursor, payload.stats, payload.allow_shrink)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=409, detail=str(e))
