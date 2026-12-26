"""Une synchro complète ne remplace jamais le cloud par une base vide ou anormalement réduite."""
import uuid

import pytest
from sqlalchemy import text

from services import cloud_sync


def sql(query):
    from database.config import db_manager
    with db_manager.schema_engine("public").begin() as conn:
        result = conn.execute(text(query))
        return result.scalar() if result.returns_rows else None


def customers(schema, n):
    sql(f"INSERT INTO {schema}.customers (id, name, is_active, max_debt_limit, created_at, updated_at) "
        f"SELECT gen_random_uuid(), 'c' || g, true, 0, now(), now() FROM generate_series(1, {n}) g")


@pytest.fixture
def cloud(client, platform, shop):
    """Commerce avec 40 clients sur le cloud, et une fonction qui joue une synchro complète."""
    slug, _ = shop
    schema = f"t_{slug}"
    customers(schema, 40)
    headers = {"X-Sync-Token": platform("POST", f"/platform/pharmacies/{slug}/sync-token").json()["token"]}

    def full_sync(users=True, n_customers=0, **finish):
        base = f"/api/cloud-sync/{slug}"
        begin = client.post(f"{base}/begin", json={"full": True, "schema": schema}, headers=headers).json()
        if users:
            rows = [cloud_sync.serialize_row(r) for r in _rows(schema, "users")]
            assert client.post(f"{base}/push", headers=headers, json={"session_id": begin["session_id"], "table": "users", "rows": rows}).status_code == 200
        if n_customers:
            customers(f"{schema}__staging", n_customers)
        return client.post(f"{base}/finish", headers=headers, json={"session_id": begin["session_id"], **finish})

    return slug, schema, full_sync


def _rows(schema, table):
    from database.config import db_manager
    with db_manager.schema_engine(schema).connect() as conn:
        return conn.execute(cloud_sync.table_by_name(table).select()).fetchall()


def count(schema, table="customers"):
    return sql(f"SELECT COUNT(*) FROM {schema}.{table}")


def test_base_vide_refusee_meme_avec_accord(cloud):
    _, schema, full_sync = cloud
    for extra in ({}, {"allow_shrink": True}):
        r = full_sync(users=False, **extra)
        assert r.status_code == 409 and "aucun utilisateur" in r.json()["detail"]
    assert (count(schema, "users"), count(schema)) == (1, 40)


def test_baisse_anormale_refusee_puis_acceptee_avec_accord(cloud):
    _, schema, full_sync = cloud
    r = full_sync(n_customers=5)
    assert r.status_code == 409 and cloud_sync.SHRINK_CODE in r.json()["detail"]
    assert count(schema) == 40
    assert full_sync(n_customers=5, allow_shrink=True).status_code == 200
    assert count(schema) == 5


def test_synchro_normale_et_retour_a_la_version_precedente(cloud):
    slug, schema, full_sync = cloud
    for n in (45, 50):
        assert full_sync(n_customers=n).status_code == 200
        assert count(schema) == n
    assert count(f"{schema}__prev") == 45
    cloud_sync.cloud_restore_previous(slug, schema)
    assert (count(schema), count(f"{schema}__prev")) == (45, 50)


def test_suppression_du_commerce_supprime_les_copies(cloud):
    from database.config import db_manager
    slug, schema, full_sync = cloud
    assert full_sync(n_customers=45).status_code == 200
    db_manager.drop_tenant_schema(slug)
    assert sql(f"SELECT COUNT(*) FROM pg_namespace WHERE nspname LIKE '{schema}%'") == 0


def test_serveur_local_non_installe_n_envoie_rien(client, monkeypatch):
    monkeypatch.setenv("LOCAL_SERVER", "1")
    monkeypatch.setattr(cloud_sync, "LOCAL_ENABLED", True)
    monkeypatch.setattr(cloud_sync, "CLOUD_SYNC_SLUG", f"x{uuid.uuid4().hex[:6]}")
    monkeypatch.setattr(cloud_sync, "CloudSyncClient", lambda *_: pytest.fail("ne doit pas contacter le cloud"))
    result = cloud_sync.run_sync()
    assert result["ok"] is False and "Installation non terminée" in result["error"]
