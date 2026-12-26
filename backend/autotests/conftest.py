import os
import subprocess
import sys
import uuid

import pytest

BACKEND = os.path.join(os.path.dirname(__file__), "..")
URL = os.environ.get("TEST_DATABASE_URL", "")
if "test" not in URL.rsplit("/", 1)[-1]:
    pytest.exit("TEST_DATABASE_URL doit désigner une base de test vide (nom contenant « test »)", returncode=2)

for key in ("TENANT_SCHEMA", "LOCAL_SERVER", "CLOUD_SYNC_URL", "CLOUD_SYNC_SLUG", "CLOUD_SYNC_TOKEN"):
    os.environ.pop(key, None)
SUPER = ("super@autotest.gn", uuid.uuid4().hex)
os.environ.update(DATABASE_URL=URL, SUPERADMIN_EMAIL=SUPER[0], SUPERADMIN_PASSWORD=SUPER[1])
os.environ.setdefault("JWT_SECRET_KEY", uuid.uuid4().hex)
sys.path.insert(0, BACKEND)


@pytest.fixture(scope="session")
def client():
    # Base remise à neuf : le super admin est créé avec le mot de passe de cette exécution
    from sqlalchemy import create_engine, text
    engine = create_engine(URL, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        for (name,) in conn.execute(text("SELECT nspname FROM pg_namespace WHERE nspname LIKE 't\\_%'")).fetchall():
            conn.execute(text(f'DROP SCHEMA "{name}" CASCADE'))
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    subprocess.run([sys.executable, "scripts/init_local_db.py"], cwd=BACKEND, check=True, capture_output=True)
    from fastapi.testclient import TestClient
    from server import app
    with TestClient(app) as c:
        yield c


class Session:
    def __init__(self, client, email, password):
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        self.client, self.headers = client, {"Authorization": f"Bearer {r.json()['access_token']}"}

    def __call__(self, method, path, **kwargs):
        return self.client.request(method, f"/api{path}", headers=self.headers, **kwargs)


@pytest.fixture(scope="session")
def platform(client):
    return Session(client, *SUPER)


@pytest.fixture
def shop(client, platform):
    """Pharmacie fictive : slug, session administrateur."""
    slug = f"auto{uuid.uuid4().hex[:8]}"
    password = uuid.uuid4().hex
    r = platform("POST", "/platform/pharmacies", json={
        "name": slug, "slug": slug, "admin_email": f"adm@{slug}.gn", "admin_password": password,
        "admin_first_name": "A", "admin_last_name": "B", "phone": "620000000", "address": "Conakry"})
    assert r.status_code == 200, r.text
    return slug, Session(client, f"adm@{slug}.gn", password)
