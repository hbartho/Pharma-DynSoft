"""Synchronisation cloud : remontée du schéma d'une pharmacie (local → DynSoft cloud).
Côté local (émetteur) : CloudSyncClient + scheduler nocturne. Côté cloud (récepteur) : fonctions apply_*.
Le schéma public n'est jamais synchronisé.
"""
import os
import re
import uuid
import enum
import logging
import threading
import time
from decimal import Decimal
from datetime import datetime, date, timezone, timedelta
from typing import Dict, Any, List, Optional

import requests
from sqlalchemy import select, text, func, Table, DateTime, Date, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PGUUID, insert as pg_insert

from database.base import Base
import database.models_tenant  # noqa: F401
from database.config import db_manager
from database.models_master import SyncState
from services import local_settings

logger = logging.getLogger(__name__)

CLOUD_SYNC_URL = local_settings.get("CLOUD_SYNC_URL").rstrip("/")
CLOUD_SYNC_TOKEN = local_settings.get("CLOUD_SYNC_TOKEN")
CLOUD_SYNC_SLUG = local_settings.get("CLOUD_SYNC_SLUG").lower()
CLOUD_SYNC_HOUR = min(23, max(0, int(local_settings.get("CLOUD_SYNC_HOUR", "2") or 2)))  # 0–23 ; 24 ne déclencherait jamais
CLOUD_SYNC_NUM = min(24, max(1, int(local_settings.get("CLOUD_SYNC_NUM", "1") or 1)))  # synchros par jour, la 1re à CLOUD_SYNC_HOUR
FULL_EVERY_DAYS = 7
CHUNK = 300
BATCH_ROWS = 1500              # synchro incrémentale : lignes regroupées dans un même appel
CURSOR_OVERLAP = timedelta(minutes=5)
MAX_ATTEMPTS_PER_NIGHT = 3   # sans connexion : 3 essais max (espacés de RETRY_AFTER), puis on attend la nuit suivante
UNKNOWN_TABLE = "Table inconnue: "   # réponse d'un cloud pas encore mis à jour ; les anciennes versions utilisent le même texte
LOCAL_ENABLED = bool(CLOUD_SYNC_URL and CLOUD_SYNC_TOKEN and CLOUD_SYNC_SLUG)

# Garde-fous de la synchro complète : elle remplace tout le schéma du cloud
SHRINK_CODE = "BAISSE_ANORMALE"      # repris par l'interface (CloudSyncCard) pour proposer « Envoyer quand même »
SHRINK_TABLES = ("users", "products", "customers", "suppliers", "sales", "supplies", "debts", "stock_movements")
SHRINK_MIN_ROWS = 20                 # sous ce nombre de lignes sur le cloud, une baisse n'est pas significative
SHRINK_RATIO = 0.5                   # refus si une table perd plus de la moitié de ses lignes


def assert_tenant_schema(schema: str, slug: str):
    """Seul le schéma propre à la pharmacie (t_<slug>) est synchronisé : jamais public ni un autre schéma."""
    from database.tenant_context import DEFAULT_TENANT
    if not schema or schema == "public" or slug in (DEFAULT_TENANT, "default", ""):
        raise RuntimeError("Le schéma public (pharmacie centrale) n'est jamais synchronisé")
    expected = "t_" + re.sub(r"[^a-z0-9_]", "_", slug.lower().strip())
    if schema != expected:
        raise RuntimeError(f"Schéma '{schema}' incohérent avec la pharmacie '{slug}' (attendu : {expected})")


def tenant_tables() -> List[Table]:
    return [t for t in Base.metadata.sorted_tables if t.schema is None]


def table_by_name(name: str) -> Optional[Table]:
    return next((t for t in tenant_tables() if t.name == name), None)


# Table « lignes » → colonne qui désigne son document (les lignes suivent leur document, pas le produit)
OWNER_FK = {"supply_items": "supply_id", "sale_items": "sale_id", "inventory_items": "session_id"}


def parent_link(table: Table):
    """Pour une table sans updated_at : (table parente avec updated_at, colonne FK locale)."""
    fks = sorted((fk for fk in table.foreign_keys if "updated_at" in fk.column.table.c), key=lambda fk: fk.parent.name)
    owner = OWNER_FK.get(table.name)
    for fk in sorted(fks, key=lambda fk: fk.parent.name != owner):
        return fk.column.table, fk.parent
    return None, None


# ---------- (dé)sérialisation ----------
def serialize_value(v):
    if isinstance(v, enum.Enum):
        return v.name
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def serialize_row(row) -> Dict[str, Any]:
    return {k: serialize_value(v) for k, v in dict(row._mapping).items()}


def deserialize_row(table: Table, row: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for col in table.columns:
        if col.name not in row:
            continue
        v = row[col.name]
        if v is not None:
            t = col.type
            if isinstance(t, PGUUID):
                v = uuid.UUID(v)
            elif isinstance(t, DateTime):
                v = datetime.fromisoformat(v)
            elif isinstance(t, Date):
                v = date.fromisoformat(v)
            elif isinstance(t, SAEnum) and t.enum_class is not None:
                v = t.enum_class[v] if v in t.enum_class.__members__ else t.enum_class(v)
        out[col.name] = v
    return out


# ---------- état (public.sync_state) ----------
def get_state(slug: str) -> Dict[str, Any]:
    with db_manager.get_master_session() as session:
        st = session.query(SyncState).filter(SyncState.slug == slug).first()
        if not st:
            return {"slug": slug}
        return {
            "slug": slug,
            "cursor": st.cursor.isoformat() if st.cursor else None,
            "last_full_at": st.last_full_at.isoformat() if st.last_full_at else None,
            "last_success_at": st.last_success_at.isoformat() if st.last_success_at else None,
            "last_attempt_at": st.last_attempt_at.isoformat() if st.last_attempt_at else None,
            "last_error": st.last_error,
            "last_stats": st.last_stats or {},
            "needs_full": bool(st.needs_full),
            "active_session_id": st.active_session_id,
            "active_full": bool(st.active_full),
        }


def update_state(slug: str, **fields):
    with db_manager.get_master_session() as session:
        st = session.query(SyncState).filter(SyncState.slug == slug).first()
        if not st:
            st = SyncState(id=uuid.uuid4(), slug=slug, last_stats={})
            session.add(st)
        for k, v in fields.items():
            setattr(st, k, v)
        session.commit()


# ======================================================================
# CÔTÉ CLOUD (récepteur)
# ======================================================================
def staging_schema(schema: str) -> str:
    return f"{schema}__staging"


def previous_schema(schema: str) -> str:
    """Copie du cloud d'avant la dernière synchro complète (voir scripts/restore_previous_sync.py)."""
    return f"{schema}__prev"


def _count_rows(conn, schema: str, table: str) -> int:
    if conn.execute(text("SELECT to_regclass(:n)"), {"n": f'"{schema}"."{table}"'}).scalar() is None:
        return 0
    return conn.execute(text(f'SELECT COUNT(*) FROM "{schema}"."{table}"')).scalar() or 0


def full_sync_problem(conn, live: str, incoming: str, allow_shrink: bool = False) -> Optional[str]:
    """Raison de refuser le remplacement de `live` par `incoming`, ou None si les données reçues sont plausibles."""
    if _count_rows(conn, incoming, "users") == 0:
        return "Synchronisation refusée : la base reçue ne contient aucun utilisateur (base locale vide ou non installée). Les données du cloud sont conservées."
    if allow_shrink:
        return None
    drops = []
    for table in SHRINK_TABLES:
        before = _count_rows(conn, live, table)
        if before >= SHRINK_MIN_ROWS:
            after = _count_rows(conn, incoming, table)
            if after < before * SHRINK_RATIO:
                drops.append(f"{table} {before} → {after}")
    if drops:
        return f"{SHRINK_CODE} : la base locale contient beaucoup moins de données que le cloud ({', '.join(drops)}). Les données du cloud sont conservées."
    return None


def cloud_begin(slug: str, schema: str, full: bool, source_schema: Optional[str] = None) -> Dict[str, Any]:
    assert_tenant_schema(schema, slug)
    if source_schema and source_schema != schema:
        raise RuntimeError(f"Le schéma local '{source_schema}' ne correspond pas au schéma cloud '{schema}' de cette pharmacie")
    session_id = uuid.uuid4().hex
    target = staging_schema(schema) if full else schema
    engine = db_manager.schema_engine("public")
    if full:
        with engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{target}" CASCADE'))
            conn.commit()
    _ensure_tables(target, force=full)
    update_state(slug, active_session_id=session_id, active_full=full, last_attempt_at=datetime.now(timezone.utc))
    return {"session_id": session_id, "full": full, "schema": target}


_tables_checked = set()


def _ensure_tables(schema: str, force: bool = False):
    """Vérifie les tables du schéma une fois par processus (et non à chaque synchro : une requête par table)."""
    if force or schema not in _tables_checked:
        db_manager.create_schema_tables(schema)
        _tables_checked.add(schema)


def cloud_sync_once(slug: str, schema: str, source_schema: Optional[str], pushes: List[Dict[str, Any]], prunes: List[Dict[str, Any]],
                    cursor: Optional[str], stats: Dict[str, Any]) -> Dict[str, Any]:
    """Petite synchro incrémentale en un seul appel (ouverture + lignes + clôture)."""
    assert_tenant_schema(schema, slug)
    if source_schema and source_schema != schema:
        raise RuntimeError(f"Le schéma local '{source_schema}' ne correspond pas au schéma cloud '{schema}' de cette pharmacie")
    _ensure_tables(schema)
    sid = uuid.uuid4().hex
    state = {"active_session_id": sid, "active_full": False}
    upserted = sum(cloud_push(slug, schema, sid, p["table"], p["rows"], state) for p in pushes)
    removed = sum(cloud_prune(slug, schema, sid, p["table"], p["parent_ids"], p.get("keep_ids") or [], state) for p in prunes)
    now = datetime.now(timezone.utc)
    update_state(slug, active_session_id=None, active_full=False, last_attempt_at=now, last_success_at=now, last_error=None,
                 last_stats=stats or {}, cursor=datetime.fromisoformat(cursor) if cursor else None)
    return {"upserted": upserted, "removed": removed}


def cloud_push(slug: str, schema: str, session_id: str, table_name: str, rows: List[Dict[str, Any]], state: Optional[Dict[str, Any]] = None) -> int:
    assert_tenant_schema(schema, slug)
    state = state or get_state(slug)
    if state.get("active_session_id") != session_id:
        raise ValueError("Session de synchronisation invalide ou expirée")
    table = table_by_name(table_name)
    if table is None:
        raise ValueError(f"{UNKNOWN_TABLE}{table_name}")
    target = staging_schema(schema) if state.get("active_full") else schema
    engine = db_manager.schema_engine(target)
    values = [deserialize_row(table, r) for r in rows]
    if not values:
        return 0
    with engine.begin() as conn:
        for i in range(0, len(values), 200):
            stmt = pg_insert(table).values(values[i:i + 200])
            stmt = stmt.on_conflict_do_update(
                index_elements=[table.c.id],
                set_={c.name: stmt.excluded[c.name] for c in table.columns if c.name != "id"},
            )
            conn.execute(stmt)
    return len(values)


PRUNE_MAX_PARENTS = 5000


def cloud_prune(slug: str, schema: str, session_id: str, table_name: str, parent_ids: List[str], keep_ids: List[str],
                state: Optional[Dict[str, Any]] = None) -> int:
    """Synchro incrémentale : retire du cloud les lignes supprimées en local pour les documents remontés."""
    assert_tenant_schema(schema, slug)
    state = state or get_state(slug)
    if state.get("active_session_id") != session_id:
        raise ValueError("Session de synchronisation invalide ou expirée")
    table = table_by_name(table_name)
    if table is None or table.name not in OWNER_FK or state.get("active_full") or not parent_ids or len(parent_ids) > PRUNE_MAX_PARENTS:
        return 0
    fk_col = table.c[OWNER_FK[table.name]]
    parents = [uuid.UUID(str(i)) for i in parent_ids]
    keep = [uuid.UUID(str(i)) for i in keep_ids]
    with db_manager.schema_engine(schema).begin() as conn:
        stmt = table.delete().where(fk_col.in_(parents))
        if keep:
            stmt = stmt.where(table.c.id.notin_(keep))
        return conn.execute(stmt).rowcount or 0


def cloud_push_batch(slug: str, schema: str, session_id: str, pushes: List[Dict[str, Any]], prunes: List[Dict[str, Any]]) -> Dict[str, int]:
    """Plusieurs tables en un seul appel (synchro incrémentale) : moins d'allers-retours local → cloud."""
    state = get_state(slug)
    upserted = sum(cloud_push(slug, schema, session_id, p["table"], p["rows"], state) for p in pushes)
    removed = sum(cloud_prune(slug, schema, session_id, p["table"], p["parent_ids"], p.get("keep_ids") or [], state) for p in prunes)
    return {"upserted": upserted, "removed": removed}


def cloud_finish(slug: str, schema: str, session_id: str, cursor: Optional[str], stats: Dict[str, Any], allow_shrink: bool = False) -> Dict[str, Any]:
    assert_tenant_schema(schema, slug)
    state = get_state(slug)
    if state.get("active_session_id") != session_id:
        raise ValueError("Session de synchronisation invalide ou expirée")
    now = datetime.now(timezone.utc)
    if state.get("active_full"):
        stg = staging_schema(schema)
        prev = previous_schema(schema)
        with db_manager.schema_engine("public").connect() as conn:
            problem = full_sync_problem(conn, schema, stg, allow_shrink)
            if problem:
                conn.execute(text(f'DROP SCHEMA IF EXISTS "{stg}" CASCADE'))
                conn.commit()
                update_state(slug, active_session_id=None, active_full=False, last_error=problem)
                raise RuntimeError(problem)
            # La version remplacée est gardée jusqu'à la prochaine synchro complète
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{prev}" CASCADE'))
            if conn.execute(text("SELECT to_regnamespace(:n)"), {"n": f'"{schema}"'}).scalar() is not None:
                conn.execute(text(f'ALTER SCHEMA "{schema}" RENAME TO "{prev}"'))
            conn.execute(text(f'ALTER SCHEMA "{stg}" RENAME TO "{schema}"'))
            conn.commit()
        db_manager._schema_session_factories.pop(schema, None)
    update_state(
        slug,
        active_session_id=None, active_full=False,
        last_success_at=now, last_error=None, last_stats=stats or {},
        cursor=datetime.fromisoformat(cursor) if cursor else None,
        **({"last_full_at": now} if state.get("active_full") else {}),
    )
    return get_state(slug)


def cloud_restore_previous(slug: str, schema: str) -> Dict[str, Any]:
    """Remet la version d'avant la dernière synchro complète ; la version actuelle prend sa place (opération réversible)."""
    assert_tenant_schema(schema, slug)
    prev, tmp = previous_schema(schema), f"{schema}__swap"
    with db_manager.schema_engine("public").connect() as conn:
        if conn.execute(text("SELECT to_regnamespace(:n)"), {"n": f'"{prev}"'}).scalar() is None:
            raise RuntimeError(f"Aucune version précédente conservée pour '{slug}'")
        conn.execute(text(f'ALTER SCHEMA "{schema}" RENAME TO "{tmp}"'))
        conn.execute(text(f'ALTER SCHEMA "{prev}" RENAME TO "{schema}"'))
        conn.execute(text(f'ALTER SCHEMA "{tmp}" RENAME TO "{prev}"'))
        conn.commit()
        counts = {t: _count_rows(conn, schema, t) for t in SHRINK_TABLES}
    db_manager._schema_session_factories.pop(schema, None)
    return counts


# ======================================================================
# EXPORT COMPLET (côté cloud) : pharmacie (public.tenants / user_directory) + toutes les tables du schéma
# ======================================================================
def serialize_obj(obj) -> Dict[str, Any]:
    return {c.name: serialize_value(getattr(obj, c.name)) for c in obj.__table__.columns}


def iter_export(slug: str, schema: str):
    """Générateur NDJSON : une ligne JSON par lot de lignes. Utilisé pour l'installation initiale d'un serveur local."""
    import json
    from database.models_master import Tenant, UserDirectory
    yield json.dumps({"meta": {"slug": slug, "schema": schema, "exported_at": datetime.now(timezone.utc).isoformat()}}) + "\n"
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == slug).first()
        tenant_row = serialize_obj(tenant) if tenant else None
        if tenant_row:
            tenant_row["settings"] = {k: v for k, v in (tenant_row.get("settings") or {}).items() if k not in ("sync_mode", "sync_token_hash")}
        directory = [serialize_obj(d) for d in session.query(UserDirectory).filter(UserDirectory.tenant_slug == slug, UserDirectory.is_super_admin.is_(False)).all()]
    yield json.dumps({"master": "tenants", "rows": [tenant_row] if tenant_row else []}) + "\n"
    yield json.dumps({"master": "user_directory", "rows": directory}) + "\n"
    counts: Dict[str, int] = {}
    engine = db_manager.schema_engine(schema)
    for table in tenant_tables():
        with engine.connect() as conn:
            result = conn.execution_options(stream_results=True).execute(select(table))
            while True:
                chunk = result.fetchmany(CHUNK)
                if not chunk:
                    break
                counts[table.name] = counts.get(table.name, 0) + len(chunk)
                yield json.dumps({"table": table.name, "rows": [serialize_row(r) for r in chunk]}) + "\n"
    yield json.dumps({"done": True, "counts": counts, "rows": sum(counts.values())}) + "\n"


# ======================================================================
# CÔTÉ LOCAL (émetteur)
# ======================================================================
class UnknownTable(RuntimeError):
    """Le cloud, dans une version plus ancienne, n'a pas encore cette table."""
    def __init__(self, table: str):
        super().__init__(f"{UNKNOWN_TABLE}{table}")
        self.table = table


def _raise_if_unknown_table(r):
    if r.status_code != 409:
        return
    try:
        detail = str(r.json()["detail"])
    except (ValueError, KeyError, TypeError):
        return
    if detail.startswith(UNKNOWN_TABLE):
        raise UnknownTable(detail[len(UNKNOWN_TABLE):].strip())


class CloudSyncClient:
    def __init__(self, schema: str):
        self.schema = schema
        self.base = f"{CLOUD_SYNC_URL}/api/cloud-sync/{CLOUD_SYNC_SLUG}"
        self.headers = {"X-Sync-Token": CLOUD_SYNC_TOKEN}
        self.http = requests.Session()   # connexion gardée ouverte pendant toute la synchro
        self.http.headers.update(self.headers)
        self.batch_ok = True
        self.unknown = set()   # tables que le cloud n'a pas encore : elles ne doivent pas bloquer les autres
        self.engine = db_manager.schema_engine(schema)

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        r = self.http.post(f"{self.base}/{path}", json=payload, timeout=120)
        _raise_if_unknown_table(r)
        if r.status_code >= 400:
            try:
                detail = str(r.json()["detail"])
            except (ValueError, KeyError, TypeError):
                detail = r.text[:200]
            raise RuntimeError(f"Cloud {r.status_code} sur {path}: {detail[:400]}")
        return r.json()

    def ping(self) -> Dict[str, Any]:
        r = self.http.get(f"{self.base}/state", timeout=20)
        if r.status_code >= 400:
            raise RuntimeError(f"Cloud {r.status_code}: {r.text[:200]}")
        return r.json()

    def _iter_rows(self, table: Table, since: Optional[datetime]):
        with self.engine.connect() as conn:
            if since is None:
                stmt = select(table)
            elif "updated_at" in table.c:
                stmt = select(table).where(table.c.updated_at > since)
            else:
                parent, fk_col = parent_link(table)
                if parent is None:
                    stmt = select(table)
                else:
                    stmt = select(table).join(parent, fk_col == parent.c.id).where(parent.c.updated_at > since)
            # curseur côté serveur seulement pour la synchro complète (gros volumes)
            result = conn.execution_options(stream_results=since is None).execute(stmt)
            while True:
                chunk = result.fetchmany(CHUNK)
                if not chunk:
                    break
                yield [serialize_row(r) for r in chunk]

    def _prune_entry(self, table: Table, since: datetime, pushed_ids: list) -> Optional[Dict[str, Any]]:
        """Lignes supprimées en local (document modifié) : le cloud les retire aussi, sinon elles apparaissent en double."""
        parent, _ = parent_link(table)
        with self.engine.connect() as conn:
            parent_ids = [str(r[0]) for r in conn.execute(select(parent.c.id).where(parent.c.updated_at > since))]
        if not parent_ids or len(parent_ids) > PRUNE_MAX_PARENTS:
            return None
        return {"table": table.name, "parent_ids": parent_ids, "keep_ids": pushed_ids}

    def _without_unknown(self, send, pushes: list, prunes: list):
        """Envoie le lot ; chaque table que le cloud n'a pas encore est retirée, puis le reste est renvoyé (sans effet double)."""
        while True:
            for entries in (pushes, prunes):
                entries[:] = [e for e in entries if e["table"] not in self.unknown]
            try:
                return send(pushes, prunes)
            except UnknownTable as e:
                if e.table in self.unknown:
                    raise
                self.unknown.add(e.table)

    def _sync_once(self, pushes: list, prunes: list, cursor: datetime, stats: Dict[str, Any]) -> bool:
        """Petite synchro : un seul appel au cloud. False si le cloud n'a pas encore cette possibilité."""
        if not self.batch_ok:
            return False
        r = self.http.post(f"{self.base}/sync-once", timeout=180, json={
            "schema": self.schema, "pushes": pushes, "prunes": prunes, "cursor": cursor.isoformat(), "stats": stats})
        if r.status_code in (404, 405):
            return False
        _raise_if_unknown_table(r)
        if r.status_code >= 400:
            raise RuntimeError(f"Cloud {r.status_code} sur sync-once: {r.text[:200]}")
        return True

    def _flush(self, session_id: str, pushes: list, prunes: list):
        """Envoie le lot en un appel ; cloud pas encore à jour : appels séparés comme avant."""
        if not pushes and not prunes:
            return
        if self.batch_ok:
            r = self.http.post(f"{self.base}/push-batch", json={"session_id": session_id, "pushes": pushes, "prunes": prunes}, timeout=180)
            if r.status_code in (404, 405):
                self.batch_ok = False
            _raise_if_unknown_table(r)
            if self.batch_ok and r.status_code >= 400:
                raise RuntimeError(f"Cloud {r.status_code} sur push-batch: {r.text[:200]}")
        if not self.batch_ok:
            for p in pushes:
                self._post("push", {"session_id": session_id, **p})
            for p in prunes:
                r = self.http.post(f"{self.base}/prune", json={"session_id": session_id, **p}, timeout=120)
                if r.status_code >= 400 and r.status_code not in (404, 405):
                    raise RuntimeError(f"Cloud {r.status_code} sur prune: {r.text[:200]}")
        pushes.clear()
        prunes.clear()

    def _local_users(self) -> int:
        with self.engine.connect() as conn:
            return conn.execute(select(func.count()).select_from(table_by_name("users"))).scalar() or 0

    def run(self, force_full: bool = False, allow_shrink: bool = False) -> Dict[str, Any]:
        state = get_state(CLOUD_SYNC_SLUG)
        now = datetime.now(timezone.utc)
        last_full = datetime.fromisoformat(state["last_full_at"]) if state.get("last_full_at") else None
        full = force_full or state.get("needs_full") or last_full is None or (now - last_full) > timedelta(days=FULL_EVERY_DAYS)
        since = None if full else (datetime.fromisoformat(state["cursor"]) - CURSOR_OVERLAP if state.get("cursor") else None)
        if since is None:
            full = True
        # Tables refusées la dernière fois : renvoyées en entier, le cloud a pu être mis à jour depuis
        resend = set((state.get("last_stats") or {}).get("skipped_tables") or [])
        new_cursor = now
        update_state(CLOUD_SYNC_SLUG, last_attempt_at=now)
        try:
            assert_tenant_schema(self.schema, CLOUD_SYNC_SLUG)
            session = {"id": None}

            def begin() -> str:
                if session["id"] is None:
                    b = self._post("begin", {"full": full, "schema": self.schema})
                    if b.get("schema", "").replace("__staging", "") != self.schema:
                        raise RuntimeError(f"Le cloud cible le schéma '{b.get('schema')}' au lieu de '{self.schema}'")
                    session["id"] = b["session_id"]
                return session["id"]

            if full:
                if self._local_users() == 0:
                    raise RuntimeError("Base locale vide (aucun utilisateur) : rien n'est envoyé, les données du cloud sont conservées. Relancez l'installation ou restaurez une sauvegarde.")
                begin()
            stats = {"full": full, "tables": {}}
            pushes, prunes, buffered = [], [], 0
            for table in tenant_tables():
                sent = 0
                pushed_ids = []
                for rows in self._iter_rows(table, None if table.name in resend else since):
                    sent += len(rows)
                    if full:
                        try:
                            self._post("push", {"session_id": begin(), "table": table.name, "rows": rows})
                        except UnknownTable as e:
                            self.unknown.add(e.table)
                            break
                        continue
                    pushes.append({"table": table.name, "rows": rows})
                    buffered += len(rows)
                    if table.name in OWNER_FK:
                        pushed_ids += [r["id"] for r in rows]
                    if buffered >= BATCH_ROWS:
                        sid = begin()
                        self._without_unknown(lambda p, d: self._flush(sid, p, d), pushes, prunes)
                        buffered = 0
                if table.name in OWNER_FK and not full:
                    entry = self._prune_entry(table, since, pushed_ids)
                    if entry:
                        prunes.append(entry)
                if sent:
                    stats["tables"][table.name] = sent
            stats["rows"] = sum(stats["tables"].values())
            if not (session["id"] is None and self._without_unknown(lambda p, d: self._sync_once(p, d, new_cursor, stats), pushes, prunes)):
                sid = begin()
                self._without_unknown(lambda p, d: self._flush(sid, p, d), pushes, prunes)
                self._post("finish", {"session_id": begin(), "cursor": new_cursor.isoformat(), "stats": stats, "allow_shrink": allow_shrink})
            if self.unknown:
                stats["skipped_tables"] = sorted(self.unknown)
                for name in self.unknown:
                    stats["tables"].pop(name, None)
                stats["rows"] = sum(stats["tables"].values())
                logger.warning(f"Synchro cloud : tables absentes du cloud, à mettre à jour ({', '.join(stats['skipped_tables'])})")
            update_state(
                CLOUD_SYNC_SLUG, cursor=new_cursor, last_success_at=datetime.now(timezone.utc),
                last_error=None, last_stats=stats, needs_full=False,
                **({"last_full_at": now} if full else {}),
            )
            logger.info(f"Synchro cloud OK ({'complète' if full else 'incrémentale'}) : {stats['rows']} lignes")
            return {"ok": True, **stats}
        except Exception as e:
            msg = str(e)[:500]
            logger.warning(f"Synchro cloud échouée : {msg}")
            update_state(CLOUD_SYNC_SLUG, last_error=msg, **({"needs_full": True} if "IntegrityError" in msg or "violates" in msg else {}))
            return {"ok": False, "error": msg}


# ---------- scheduler nocturne (thread) ----------
_lock = threading.Lock()
_run_now = threading.Event()
_allow_shrink_next = False   # accord de l'administrateur, valable pour la prochaine synchro seulement
_last_fail_at: Optional[datetime] = None
RETRY_AFTER = timedelta(minutes=15)
ADVISORY_LOCK_KEY = 7342901  # verrou PostgreSQL : une seule synchro à la fois, tous workers confondus
ATTEMPTS_KEY = "SYNC_ATTEMPTS"  # local_settings : "AAAA-MM-JJ:n" (compteur partagé entre workers)


def sync_times() -> list:
    """Heures des synchros du jour (minutes depuis minuit), réparties sur 24 h à partir de CLOUD_SYNC_HOUR."""
    return sorted({(CLOUD_SYNC_HOUR * 60 + round(i * 1440 / CLOUD_SYNC_NUM)) % 1440 for i in range(CLOUD_SYNC_NUM)})


def _latest_slot(now: Optional[datetime] = None) -> datetime:
    """Dernier créneau de synchro échu (heure locale du serveur)."""
    now = now or datetime.now()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    slots = [midnight + timedelta(days=d, minutes=m) for d in (-1, 0) for m in sync_times()]
    return max(s for s in slots if s <= now)


def _slot_key() -> str:
    return _latest_slot().strftime("%Y-%m-%dT%H%M")


def _attempts_today() -> int:
    """Tentatives automatiques déjà faites pour le créneau en cours."""
    from services import local_settings
    local_settings.refresh()
    slot, _, count = local_settings.get(ATTEMPTS_KEY).rpartition(":")
    return int(count or 0) if slot == _slot_key() else 0


def _bump_attempts() -> int:
    from services import local_settings
    n = _attempts_today() + 1
    local_settings.set_value(ATTEMPTS_KEY, f"{_slot_key()}:{n}")
    return n


def attempts_status() -> Dict[str, Any]:
    count = _attempts_today()
    return {"attempts_today": count, "max_attempts": MAX_ATTEMPTS_PER_NIGHT, "gave_up_today": count >= MAX_ATTEMPTS_PER_NIGHT}


def install_problem() -> Optional[str]:
    """Serveur local dont l'installation (import du commerce) n'est pas terminée : il ne doit rien envoyer."""
    if os.environ.get("LOCAL_SERVER") != "1":
        return None
    local_settings.refresh()
    if local_settings.is_installed():
        return None
    return "Installation non terminée : le commerce n'a pas été importé depuis le cloud. Relancez l'installation avant de synchroniser."


def run_sync(force_full: bool = False, allow_shrink: bool = False) -> Dict[str, Any]:
    from database.tenant_context import tenant_schema_name
    from database.config import db_manager
    if not LOCAL_ENABLED:
        return {"ok": False, "error": "Synchronisation cloud non configurée (CLOUD_SYNC_URL / CLOUD_SYNC_TOKEN / CLOUD_SYNC_SLUG)"}
    problem = install_problem()
    if problem:
        logger.warning(f"Synchro cloud bloquée : {problem}")
        update_state(CLOUD_SYNC_SLUG, last_error=problem)
        return {"ok": False, "error": problem}
    if not _lock.acquire(blocking=False):
        return {"ok": False, "error": "Une synchronisation est déjà en cours"}
    try:
        # Verrou inter-processus : une connexion dédiée garde le verrou consultatif pendant toute la synchro
        with db_manager.get_master_engine().connect() as lock_conn:
            if not lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": ADVISORY_LOCK_KEY}).scalar():
                return {"ok": False, "error": "Une synchronisation est déjà en cours (autre processus)"}
            try:
                return CloudSyncClient(tenant_schema_name(CLOUD_SYNC_SLUG)).run(force_full=force_full, allow_shrink=allow_shrink)
            finally:
                lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": ADVISORY_LOCK_KEY})
    finally:
        _lock.release()


def trigger_sync(allow_shrink: bool = False):
    global _allow_shrink_next
    _allow_shrink_next = allow_shrink
    _run_now.set()


def sync_soon(delay: float = 2.0):
    """Serveur local : remonte vers le cloud juste après un changement (sans effet sur le cloud)."""
    if LOCAL_ENABLED:
        threading.Timer(delay, _run_now.set).start()


def _due(state: Dict[str, Any]) -> bool:
    last_ok = state.get("last_success_at")
    if last_ok and datetime.fromisoformat(last_ok).astimezone().replace(tzinfo=None) >= _latest_slot():
        return False  # déjà synchronisé depuis le dernier créneau
    if _attempts_today() >= MAX_ATTEMPTS_PER_NIGHT:
        return False  # 3 échecs pour ce créneau : on réessaiera au créneau suivant
    if _last_fail_at and datetime.now(timezone.utc) - _last_fail_at < RETRY_AFTER:
        return False  # Internet absent : nouvelle tentative dans 15 min
    return True


def _loop():
    global _last_fail_at, _allow_shrink_next
    from services import cloud_license
    time.sleep(20)
    next_license_check = 0.0
    while True:
        try:
            forced = _run_now.wait(timeout=60)
            _run_now.clear()
            if time.time() >= next_license_check:
                cloud_license.check_remote_status()
                next_license_check = time.time() + cloud_license.CHECK_EVERY_SECONDS
            if forced or _due(get_state(CLOUD_SYNC_SLUG)):
                attempts = _bump_attempts() if not forced else 0
                allow_shrink, _allow_shrink_next = _allow_shrink_next, False
                result = run_sync(allow_shrink=allow_shrink)
                _last_fail_at = None if result.get("ok") else datetime.now(timezone.utc)
                if not result.get("ok") and not forced and attempts >= MAX_ATTEMPTS_PER_NIGHT:
                    logger.warning(f"Synchro cloud : {MAX_ATTEMPTS_PER_NIGHT} tentatives échouées, prochaine tentative au créneau suivant")
        except Exception as e:
            logger.warning(f"Scheduler synchro : {e}")
            _last_fail_at = datetime.now(timezone.utc)


def start_scheduler():
    if not LOCAL_ENABLED:
        return
    threading.Thread(target=_loop, name="cloud-sync", daemon=True).start()
    logger.info(f"Synchro cloud activée : {CLOUD_SYNC_SLUG} → {CLOUD_SYNC_URL} ({CLOUD_SYNC_NUM} fois par jour à partir de {CLOUD_SYNC_HOUR}h, {MAX_ATTEMPTS_PER_NIGHT} tentatives max par créneau)")
