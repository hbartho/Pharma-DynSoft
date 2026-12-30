"""Dépenses courantes : droits, comptabilité, caisse, synchronisation et mise à jour des bases en service."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from test_acces import sql, user  # noqa: F401  (user : fabrique de comptes)

TODAY = datetime.now(timezone.utc).date()      # fuseau par défaut (Conakry) = UTC, même si le PC est dans un autre


@pytest.fixture
def s(shop):
    slug, call = shop

    class Shop:
        schema = f"t_{slug}"

        def __call__(self, *a, **k):
            return call(*a, **k)

        def spend(self, amount=1000, **extra):
            return call("POST", "/expenses", json={"expense_date": TODAY.isoformat(), "category": "electricity", "amount": amount, **extra})

        def spent(self, *a, **k):
            r = self.spend(*a, **k)
            assert r.status_code == 200, r.text
            return r.json()

        def accounts(self, start=TODAY, end=TODAY):
            return call("GET", f"/reports/accounting-summary?start_date={start}&end_date={end}").json()

        def expected(self):
            return call("GET", "/shifts/calculate-expected").json()["expected_closing_amount"]

        def open(self, amount=10000):
            assert call("POST", "/shifts/open", json={"opening_amount": amount}).status_code == 200
            return call("GET", "/expenses/registers").json()[0]
    return Shop()


def body(e, **changes):
    keep = ("expense_date", "category", "amount", "payment_method", "shift_id", "description", "beneficiary", "reference")
    return {**{k: e[k] for k in keep}, **changes}


def test_reserve_aux_administrateurs(user, s):
    for role in ("pharmacien", "caissier"):
        u = user(role, ["/sales", "/reports", "/expenses"])
        assert u("GET", "/expenses").status_code == 403
        assert u("POST", "/expenses", json={}).status_code == 403
        assert u("GET", "/expenses/registers").status_code == 403


@pytest.mark.parametrize("extra", [
    {"amount": 0}, {"amount": -5}, {"category": "inconnue"}, {"category": "other"}, {"category": "other", "description": "  "},
    {"expense_date": (TODAY + timedelta(days=2)).isoformat()}, {"payment_method": "credit"}, {"shift_id": str(uuid.uuid4())}])
def test_saisies_refusees(s, extra):
    assert s.spend(**extra).status_code in (400, 422)
    assert s("GET", "/expenses").json()["total"] == 0


def test_comptabilite(s):
    before = s.accounts()
    s.spent(3000, description="Facture")
    s.spent(2000, category="rent", payment_method="transfer")
    s.spent(700, category="water", expense_date=(TODAY - timedelta(days=40)).isoformat())
    gone = s.spent(9000)
    assert s("POST", f"/expenses/{gone['id']}/cancel").status_code == 200
    after = s.accounts()
    assert (after["expenses"]["total"], after["expenses"]["count"]) == (5000, 2)
    assert {c["category"]: c["amount"] for c in after["expenses"]["by_category"]} == {"electricity": 3000, "rent": 2000}
    assert after["expenses"]["by_method"] == {"cash": 3000, "transfer": 2000}
    assert after["net_result"] == before["net_result"] - 5000
    assert after["net_cash_flow"] == before["net_cash_flow"] - 5000
    for unchanged in ("net_collected", "cash_collected"):
        assert after[unchanged] == before[unchanged]
    assert s.accounts(TODAY - timedelta(days=60), TODAY - timedelta(days=30))["expenses"]["total"] == 700


@pytest.mark.parametrize("fmt", ["pdf", "excel"])
def test_exports(s, fmt):
    import io
    s.spent(3000, description="Très longue description <b>& suite " * 7)
    r = s("GET", f"/reports/accounting-summary/export?format={fmt}")
    assert r.status_code == 200, r.text
    if fmt == "excel":
        from openpyxl import load_workbook
        lines = [(row[0], row[1] if len(row) > 1 else None) for row in load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True)]
        assert ("Dépenses courantes (1)", "- 3 000 GNF") in lines
        assert any(a and a.startswith("FLUX NET") and b == "-3 000 GNF" for a, b in lines)


def test_seules_les_especes_de_la_caisse_baissent_l_attendu(s):
    register = s.open()
    assert (register["is_mine"], register["available"]) == (True, 10000)
    s.spent(500)                                          # espèces hors caisse
    s.spent(600, payment_method="orange_money")
    assert s.expected() == 10000
    s.spent(4000, shift_id=register["shift_id"])
    assert s.expected() == 6000
    assert s.spend(100, shift_id=register["shift_id"], payment_method="transfer").status_code == 400
    assert s.spend(6001, shift_id=register["shift_id"]).status_code == 400      # plus que la caisse ne contient
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    assert s.spend(100, shift_id=register["shift_id"], expense_date=yesterday).status_code == 400
    stats = s("GET", "/expenses").json()["stats"]
    assert (stats["total"], stats["from_registers"]) == (5100, 4000)


def test_modifier_et_annuler_caisse_ouverte(s):
    register = s.open()
    e = s.spent(4000, shift_id=register["shift_id"])
    path = f"/expenses/{e['id']}"
    assert s("PUT", path, json=body(e, amount=10000)).status_code == 200       # les 4000 déjà pris sont disponibles pour elle-même
    assert s.expected() == 0
    assert s("PUT", path, json=body(e, amount=10001)).status_code == 400
    assert s("PUT", path, json=body(e, shift_id=None)).status_code == 200
    assert s.expected() == 10000
    assert s("PUT", path, json=body(e, amount=3000)).status_code == 200
    assert s("POST", f"{path}/cancel").status_code == 200
    assert s.expected() == 10000
    assert s("POST", f"{path}/cancel").status_code == 400
    assert s("PUT", path, json=body(e)).status_code == 400


def test_caisse_cloturee_figee(s):
    register = s.open()
    e = s.spent(4000, shift_id=register["shift_id"])
    closed = s("POST", "/shifts/close", json={"actual_closing_amount": 6000}).json()
    assert (closed["expected_amount"], closed["difference"], closed["expenses_amount"]) == (6000, 0, 4000)
    path = f"/expenses/{e['id']}"
    assert s("PUT", path, json=body(e, amount=1)).status_code == 400
    assert s("PUT", path, json=body(e, shift_id=None)).status_code == 400
    assert s("PUT", path, json=body(e, description="EDG décembre")).json()["description"] == "EDG décembre"
    assert s.spend(1, shift_id=register["shift_id"]).status_code == 400
    assert s("POST", f"{path}/cancel").status_code == 200
    seen = s("GET", f"/shifts/details/{register['shift_id']}").json()
    assert (seen["expected_closing_amount"], seen["expenses_amount"], seen["difference"]) == (6000, 4000, 0)
    assert s.accounts()["expenses"]["total"] == 0
    # La suppression d'un shift par l'administrateur reste possible et garde la dépense
    assert s("DELETE", f"/shifts/{register['shift_id']}").status_code == 200
    assert s("GET", "/expenses").json()["items"][0]["shift_id"] is None


def test_depense_dans_la_caisse_d_un_employe(s, user):
    cashier = user("caissier")
    assert cashier("POST", "/shifts/open", json={"opening_amount": 5000}).status_code == 200
    register = s("GET", "/expenses/registers").json()[0]
    assert register["is_mine"] is False
    s.spent(1500, shift_id=register["shift_id"])
    assert cashier("GET", "/shifts/calculate-expected").json()["expected_closing_amount"] == 3500


def test_recherche_filtre_et_pages(s):
    for i in range(3):
        s.spent(100, description=f"facture {i}", beneficiary="EDG 100%")
    s.spent(50, category="rent")
    r = s("GET", "/expenses?limit=2").json()
    assert (len(r["items"]), r["total"], r["has_next"], r["stats"]["total"]) == (2, 4, True, 350)
    assert s("GET", "/expenses?search=100%25").json()["total"] == 3
    assert s("GET", "/expenses?category=rent").json()["stats"]["total"] == 50


def test_synchro_et_remise_a_zero(s, client, platform):
    from services import cloud_sync
    from services.tenant_reset import reset_tenant_data
    from database.config import db_manager
    slug = s.schema[2:]
    s.spent(1234)
    table = cloud_sync.table_by_name("expenses")
    assert "updated_at" in table.c       # changements et annulations repris par la synchro incrémentale
    with db_manager.schema_engine(s.schema).connect() as conn:
        rows = [cloud_sync.serialize_row(r) for r in conn.execute(table.select())]
    headers = {"X-Sync-Token": platform("POST", f"/platform/pharmacies/{slug}/sync-token").json()["token"]}
    base = f"/api/cloud-sync/{slug}"
    sid = client.post(f"{base}/begin", json={"full": False, "schema": s.schema}, headers=headers).json()["session_id"]
    rows[0]["amount"] = 4321
    r = client.post(f"{base}/push", headers=headers, json={"session_id": sid, "table": "expenses", "rows": rows})
    assert r.status_code == 200, r.text
    assert sql(f"SELECT amount FROM {s.schema}.expenses")[0][0] == 4321
    result = reset_tenant_data(s.schema)
    assert result["deleted"]["expenses"] == 1
    assert sql(f"SELECT count(*) FROM {result['backup_schema']}.expenses")[0][0] == 1


def test_mise_a_jour_d_une_base_en_service(s, user):
    from scripts.migrate_db import ensure_tenant_schema, migrate_schema
    full, limited, cashier = user("admin", ["/users", "/supplier-debts"]), user("admin", ["/sales"]), user("caissier", ["/sales"])
    customers = sql(f"SELECT count(*) FROM {s.schema}.users")[0][0]
    for table in ("salary_advances", "payslips", "payroll_profiles", "expenses"):
        sql(f"DROP TABLE {s.schema}.{table}")
    sql(f"UPDATE {s.schema}.alembic_version SET version_num = '0010_shift_closing_details'")
    assert migrate_schema("tenant", s.schema) == "upgraded"
    assert ensure_tenant_schema(s.schema) == "upgraded"      # relancée : sans effet
    assert sql(f"SELECT count(*) FROM {s.schema}.users")[0][0] == customers
    pages = lambda u: sql(f"SELECT permissions FROM {s.schema}.users WHERE id=:i", i=u.id)[0][0]
    assert pages(full) == ["/users", "/supplier-debts", "/expenses", "/payroll"]
    assert (pages(limited), pages(cashier)) == (["/sales"], ["/sales"])
    assert s.spent(10)["amount"] == 10
