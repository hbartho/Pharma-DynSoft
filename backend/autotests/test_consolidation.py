"""Étape 4 : clé des réglages dans la sauvegarde, restauration sûre, base non mise à jour, clôture par moyen de paiement, listes."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

import pytest
from sqlalchemy import create_engine, text
from test_acces import local_server, sql, user  # noqa: F401 (fixtures)
from test_argent_stock import Shop

BACKEND = os.path.join(os.path.dirname(__file__), "..")


@pytest.fixture
def other_db():
    """Base séparée : un « autre PC ». Rend (url, exécuter une requête)."""
    url = os.environ["DATABASE_URL"]
    base, name = url.rsplit("/", 1)
    target = f"{name}_autre"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{target}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{target}"'))
    engine = create_engine(f"{base}/{target}", isolation_level="AUTOCOMMIT")

    def run(statement):
        with engine.connect() as c:
            r = c.execute(text(statement))
            return r.fetchall() if r.returns_rows else None
    yield f"{base}/{target}", run
    engine.dispose()
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{target}" WITH (FORCE)'))
    admin.dispose()


def restore(path, url, folder, master="un-autre-pc", typed=""):
    env = {**os.environ, "DATABASE_URL": url, "LOCAL_MASTER_KEY": master, "BACKUP_DIR": str(folder)}
    r = subprocess.run([sys.executable, "scripts/sauvegarde.py", "restaurer", str(path)], cwd=BACKEND, env=env, input=typed, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


# ---------- 25 : réglages lisibles sur un nouveau PC ----------
def test_reglages_repris_sur_un_nouveau_pc(user, local_server, other_db, tmp_path_factory):  # noqa: F811
    from services import local_backup, local_settings, secret_box
    admin, (url, other) = user("admin"), other_db
    local_settings.set_value("CLOUD_SYNC_TOKEN", "jeton-du-commerce")
    key = local_backup.recovery_key(create=True)
    assert local_backup.confirm_recovery_key(key[-4:])
    path = local_server / local_backup.run_backup()["file"]
    assert b"cle-maitre-de-test" not in path.read_bytes()

    code, out = restore(path, url, tmp_path_factory.mktemp("b"), typed=key + "\n")
    assert code == 0 and "ressaisissez" not in out, out
    stored = other("SELECT value FROM public.local_settings WHERE key='CLOUD_SYNC_TOKEN'")[0][0]
    assert stored.startswith("enc:v1:") and secret_box._fernet_for("un-autre-pc").decrypt(stored[7:].encode()) == b"jeton-du-commerce"
    assert other(f"SELECT count(*) FROM t_{admin.slug}.users WHERE email='{admin.email}'")[0][0] == 1
    sql("DELETE FROM public.local_settings WHERE key='CLOUD_SYNC_TOKEN'")
    local_settings.refresh()


# ---------- 26 : restauration sûre ----------
def test_restauration_sauvegarde_avant_et_annule_a_la_premiere_erreur(user, local_server, other_db, tmp_path_factory):  # noqa: F811
    from services import local_backup
    user("admin")
    (url, other), folder = other_db, tmp_path_factory.mktemp("b")
    path = local_server / local_backup.run_backup()["file"]
    assert path.name.endswith(".dump")
    code, out = restore(path, url, folder)
    assert code == 0 and not list(folder.iterdir()), out                      # base vide : rien à sauvegarder avant

    # Table ajoutée depuis la sauvegarde, liée aux anciennes : elle ne bloque pas la restauration
    other("CREATE TABLE public.nouvelle (k varchar REFERENCES public.local_settings(key))")
    other("INSERT INTO public.local_settings (key, value) VALUES ('TEMOIN', 'avant')")
    code, out = restore(path, url, folder)
    assert code == 0 and "avant-restauration" in out, out
    before = list(folder.glob("*_avant-restauration.dump"))
    assert len(before) == 1 and other("SELECT count(*) FROM public.local_settings WHERE key='TEMOIN'")[0][0] == 0
    assert other("SELECT to_regclass('public.nouvelle')")[0][0] is None
    code, out = restore(before[0], url, folder)                               # retour en arrière
    assert code == 0 and other("SELECT value FROM public.local_settings WHERE key='TEMOIN'")[0][0] == "avant", out

    # Fichier coupé : refusé à la vérification
    cut = folder / "coupe.dump"
    cut.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    code, out = restore(cut, url, folder)
    assert code == 4 and "n'a pas été modifiée" in out, out
    assert other("SELECT value FROM public.local_settings WHERE key='TEMOIN'")[0][0] == "avant"


def test_restauration_interrompue_ne_change_rien(user, local_server, other_db, tmp_path_factory, monkeypatch):  # noqa: F811
    """Le fichier est lisible mais la base refuse une ligne (ou la lecture s'arrête) : tout est annulé."""
    from scripts import sauvegarde
    from services import local_backup
    user("admin")
    url, other = other_db
    path = local_server / local_backup.run_backup()["file"]
    assert restore(path, url, tmp_path_factory.mktemp("b"))[0] == 0
    other("INSERT INTO public.local_settings (key, value) VALUES ('TEMOIN', 'avant')")
    monkeypatch.setenv("DATABASE_URL", url)
    data = path.read_bytes()
    with pytest.raises(sauvegarde.RestoreError):
        sauvegarde._apply(iter([data[: len(data) * 3 // 4]]))
    monkeypatch.setattr(sauvegarde, "EMPTY_DATABASE", sauvegarde.EMPTY_DATABASE + "CREATE TABLE public.local_settings (x int);\n")
    with pytest.raises(sauvegarde.RestoreError):
        sauvegarde._apply(iter([data]))
    assert other("SELECT value FROM public.local_settings WHERE key='TEMOIN'")[0][0] == "avant"


# ---------- 27 : base non mise à jour ----------
def test_mise_a_jour_en_echec_suspend_le_commerce(client, shop, platform, monkeypatch):
    from database.config import db_manager
    from scripts import migrate_db
    slug, admin = shop
    real = migrate_db.ensure_tenant_schema
    monkeypatch.setattr(migrate_db, "ensure_tenant_schema", lambda s: (_ for _ in ()).throw(RuntimeError("colonne absente")) if s == f"t_{slug}" else "ok")
    failed = migrate_db.failures(migrate_db.migrate_all())
    assert list(failed) == [f"t_{slug}"]
    monkeypatch.setattr(migrate_db, "ensure_tenant_schema", real)
    try:
        db_manager.not_updated = set(failed)
        r = admin("GET", "/products")
        assert r.status_code == 503 and r.json()["maintenance"] and "mise à jour" in r.json()["detail"]
        assert platform("GET", "/platform/pharmacies").status_code == 200      # les autres commerces continuent
        db_manager.not_updated = {"public"}
        assert client.post("/api/auth/login", json={"email": "x@y.gn", "password": "motdepasse"}).status_code == 503
    finally:
        db_manager.not_updated = set()
    assert admin("GET", "/products").status_code == 200


def test_serveur_local_arrete_avec_un_message(other_db):
    url, other = other_db
    env = {**os.environ, "DATABASE_URL": url}
    init = lambda: subprocess.run([sys.executable, "scripts/init_local_db.py"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert init().returncode == 0
    other("UPDATE public.alembic_version SET version_num='version_inconnue'")
    r = init()
    assert r.returncode == 3 and "MISE À JOUR DE LA BASE EN ÉCHEC" in r.stderr, r.stdout + r.stderr

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "scripts/arret_mise_a_jour.py", str(port)], cwd=BACKEND, stdout=subprocess.DEVNULL)
    try:
        for method, data in (("GET", None), ("POST", b'{"items": []}')):
            for _ in range(50):
                try:
                    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/sales", data=data, method=method), timeout=5)
                except urllib.error.HTTPError as e:
                    assert e.code == 503 and json.loads(e.read())["maintenance"] is True
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                pytest.fail("pas de réponse")
    finally:
        proc.kill()
        proc.wait()


# ---------- 28 : un attendu par moyen de paiement ----------
@pytest.fixture
def caisse(shop):
    s = Shop(*shop)
    r = s.call("POST", "/shifts/open", json={"opening_amount": 10000})
    assert r.status_code == 200, r.text
    return s


def expected(s):
    r = s.call("GET", "/shifts/calculate-expected")
    assert r.status_code == 200, r.text
    return r.json()["expected_closing_amount"], {e["method"]: e["expected"] for e in r.json()["expected_by_method"]}


def test_attendu_separe_par_moyen(caisse):
    s, pid = caisse, caisse.product(stock=100)
    s.sold([(pid, 5)], 5000)
    s.sold([(pid, 3)], 3000, "orange_money")
    s.sold([(pid, 4)], 4000, "split", is_split_payment=True, split_payments=[{"method": "cash", "amount": 1000}, {"method": "card", "amount": 3000}])
    s.sold([(pid, 4)], 4000, customer_id=s.customer, amount_paid=1500, debt_amount=2500)
    for method, amount in (("cash", 500), ("orange_money", 700)):
        assert s.call("POST", "/debts/payment", json={"debt_id": s.debt()["id"], "amount": amount, "payment_method": method}).status_code == 200
    sale = s.sold([(pid, 2)], 2000)
    assert s.give_back(sale, (pid, 1)).status_code == 200
    # espèces : 10000 + 5000 + 1000 + 1500 + 500 + 2000 - 1000 rendus
    assert expected(s) == (19000, {"cash": 19000, "orange_money": 3700, "card": 3000})

    r = s.call("POST", "/shifts/close", json={"actual_closing_amount": 19000, "counted_by_method": {"orange_money": 3000}, "closing_notes": "700 pas encore reçus"})
    assert r.status_code == 200, r.text
    shift_id = s.sql(f"SELECT id FROM {s.schema}.shifts")
    d = s.call("GET", f"/shifts/details/{shift_id}").json()
    assert (d["expected_closing_amount"], d["difference"]) == (19000, 0)
    assert {e["method"]: (e["expected"], e["counted"]) for e in d["expected_by_method"]} == {
        "cash": (19000, 19000), "orange_money": (3700, 3000), "card": (3000, None)}


def test_mobile_money_seul_ne_change_pas_les_especes(caisse):
    s, pid = caisse, caisse.product()
    s.sold([(pid, 2)], 2000, "orange_money")
    assert expected(s) == (10000, {"cash": 10000, "orange_money": 2000})


def test_ancienne_cloture_garde_ses_montants(caisse):
    s, pid = caisse, caisse.product()
    s.sold([(pid, 2)], 2000, "orange_money")
    assert s.call("POST", "/shifts/close", json={"actual_closing_amount": 10000}).status_code == 200
    s.sql(f"UPDATE {s.schema}.shifts SET closing_details = NULL, expected_amount = 12000")
    d = s.call("GET", f"/shifts/details/{s.sql(f'SELECT id FROM {s.schema}.shifts')}").json()
    assert (d["expected_closing_amount"], d["expected_by_method"]) == (12000, None)
    row = s.call("GET", "/shifts/paginated").json()["items"][0]
    assert row["expected_closing_amount"] == 12000


def test_ventes_d_un_admin_comptees_dans_sa_caisse(shop):
    s = Shop(*shop)
    pid = s.product(stock=100)
    before = s.sold([(pid, 1)], 1000)  # vendu sans caisse ouverte
    assert s.call("POST", "/shifts/open", json={"opening_amount": 2400}).status_code == 200
    assert s.give_back(before, (pid, 1)).status_code == 200
    s.sold([(pid, 12)], 11000, "split", customer_id=s.customer, discount_type="amount", discount_value=1000, discount_amount=1000, is_split_payment=True,
           split_payments=[{"method": "cash", "amount": 7000}, {"method": "debt", "amount": 4000}])
    assert s.debt()["remaining_amount"] == 4000
    assert expected(s) == (8400, {"cash": 8400})  # 2400 + 7000 en espèces - 1000 rendus ; les 4000 à crédit ne sont pas en caisse
    # vente faite avant la correction : rattachée à aucun shift, mais bien dans cette caisse
    s.sql(f"UPDATE {s.schema}.sales SET shift_id = NULL")
    assert expected(s) == (8400, {"cash": 8400})
    assert s.call("POST", "/shifts/close", json={"actual_closing_amount": 8400}).status_code == 200
    d = s.call("GET", f"/shifts/details/{s.sql(f'SELECT id FROM {s.schema}.shifts')}").json()
    assert (d["total_sales_count"], d["total_cash_sales"], d["expected_closing_amount"], d["difference"]) == (1, 7000, 8400, 0)
    assert s.sql(f"SELECT count(*) FROM {s.schema}.sales WHERE shift_id IS NULL") == 1
    s.sold([(pid, 1)], 1000)  # caisse fermée : un admin peut toujours vendre


# ---------- 29 : plus de fausse vérification Mobile Money ----------
def test_plus_de_verification_simulee(shop):
    r = shop[1]("POST", "/payments/verify-otp", json={"phone": "620000000", "otp": "1234"})
    assert r.status_code == 404


# ---------- 30 : listes ----------
def test_listes_rapides_et_justes(shop):
    s = Shop(*shop)
    pid = s.product()
    supplier = s.call("POST", "/suppliers", json={"name": "Grossiste"}).json()["id"]
    for i in range(3):
        s.receive(pid, 5, "2099-01-01", f"L{i}")
    s.sql(f"UPDATE {s.schema}.supplies SET supplier_id = '{supplier}'")
    full, light = s.call("GET", "/supplies").json(), s.call("GET", "/supplies?status=validated&include_items=false").json()
    page = s.call("GET", "/supplies/paginated").json()["items"]
    for rows in (full, light, page):
        assert [(r["supplier_name"], r["items_count"]) for r in rows] == [("Grossiste", 1)] * 3
    assert len(full[0]["items"]) == 1 and light[0]["items"] == []

    s.sold([(pid, 4)], 4000, customer_id=s.customer, amount_paid=1000, debt_amount=3000)
    s.sold([(pid, 1)], 1000, "debt", customer_id=s.customer)
    s.sql(f"UPDATE {s.schema}.debts SET due_date = '2020-01-01' WHERE remaining_amount = 1000")
    row = s.call("GET", "/debts/customers-summary?only_with_debt=true").json()
    assert [(r["total_debt"], r["debts_count"], r["overdue_amount"], r["overdue_count"], r["available_credit"]) for r in row] == [(4000, 2, 1000, 1, 996000)]

    moves = s.call("GET", "/stock/movements/paginated?limit=1").json()
    assert moves["items"][0]["product_name"].startswith("P")
    assert (moves["stats"]["total_movements"], moves["stats"]["total_out"]) == (2, 5)


def test_nombre_de_requetes_independant_du_nombre_de_lignes(shop):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    s = Shop(*shop)
    pid, seen = s.product(), []
    count = lambda *a: seen.append(1)

    def queries(path):
        seen.clear()
        event.listen(Engine, "before_cursor_execute", count)
        try:
            assert s.call("GET", path).status_code == 200
        finally:
            event.remove(Engine, "before_cursor_execute", count)
        return len(seen)
    paths = ("/supplies", "/supplies/paginated", "/debts/customers-summary", "/prescriptions")
    def add():
        s.receive(pid, 1, "2099-01-01", "L")
        s.sql(f"INSERT INTO {s.schema}.customers (id, name, is_active, max_debt_limit, created_at, updated_at) VALUES (gen_random_uuid(), 'C', true, 0, now(), now())")
        s.sql(f"INSERT INTO {s.schema}.prescriptions (id, customer_id, doctor_name, status, medications, created_at, updated_at) "
              f"SELECT gen_random_uuid(), id, 'Dr', 'PENDING', '[]', now(), now() FROM {s.schema}.customers ORDER BY created_at DESC LIMIT 1")
    add()
    for p in paths:
        queries(p)
    before = [queries(p) for p in paths]
    for _ in range(5):
        add()
    assert [queries(p) for p in paths] == before
