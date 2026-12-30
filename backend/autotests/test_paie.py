"""Gestion de paie : droits, heures, avances, validation, comptabilité, caisse, bulletin, synchronisation et mise à jour des bases en service."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from test_acces import sql, user  # noqa: F401  (user : fabrique de comptes)
from test_depenses import TODAY, body, s  # noqa: F401  (s : commerce avec raccourcis dépenses et comptabilité)

THIS = TODAY.replace(day=1)
LAST = (THIS - timedelta(days=1)).replace(day=1)
key = lambda month: month.isoformat()[:7]


@pytest.fixture
def pay(s, user):  # noqa: F811
    """Employé sans caisse, à 1000 de l'heure, et raccourcis sur sa paie."""
    employee = user("caissier")

    class Pay:
        id = employee.id
        cashier = employee

        def __call__(self, method, path="", month=THIS, **json):
            return s(method, f"/payroll/{employee.id}{path}?month={key(month)}", **({"json": json} if method != "GET" else {}))

        def ok(self, *a, **k):
            r = self(*a, **k)
            assert r.status_code == 200, r.text
            return r.json()

        def get(self, month=THIS):
            return self.ok("GET", month=month)

        def hours(self, hours, month=THIS, **extra):
            return self.ok("PUT", month=month, adjust_minutes=hours * 60, **extra)

        def advance(self, amount, month=THIS, **extra):
            return self("POST", "/advances", month=month, amount=amount, payment_date=TODAY.isoformat(), **extra)

        def validate(self, month=THIS, net=None, **extra):
            net = self.get(month)["net"] if net is None else net
            return self("POST", "/validate", month=month, expected_net=net, payment_date=TODAY.isoformat(), **extra)

        def shift(self, start, minutes, active=False):
            i = str(uuid.uuid4())
            sql(f"""INSERT INTO {s.schema}.shifts (id, user_id, opening_amount, started_at, ended_at, is_active, alert_30min_shown, alert_5min_shown, alert_end_shown)
                VALUES (:i, :u, 0, :s, :e, :a, false, false, false)""", i=i, u=employee.id, s=start, e=None if active else start + timedelta(minutes=minutes), a=active)
            return i
    p = Pay()
    assert s("PUT", f"/payroll/{employee.id}/profile", json={"hourly_rate": 1000, "job_title": "Magasinier"}).status_code == 200
    return p


def at(day, hour=8, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc)


def test_reserve_aux_administrateurs(user, s, pay):  # noqa: F811
    for role in ("pharmacien", "caissier"):
        u = user(role, ["/sales", "/payroll", "/expenses"])
        for method, path in (("GET", ""), ("GET", "/contributions"), ("PUT", "/contributions"), ("GET", "/declaration"), ("GET", f"/{pay.id}"), ("GET", f"/{pay.id}/pdf"), ("PUT", f"/{pay.id}/profile"), ("POST", f"/{pay.id}/validate"), ("POST", f"/{pay.id}/advances")):
            assert u(method, f"/payroll{path}?month={key(THIS)}", json={}).status_code == 403, path
    # Le taux horaire ne sort pas avec la liste des comptes ; un administrateur sans la page « Dépenses » peut choisir la caisse
    assert "hourly_rate" not in s("GET", f"/users/{pay.id}").json()
    limited = user("admin", ["/payroll"])
    assert limited("GET", "/expenses/registers").status_code == 200
    assert limited("GET", "/expenses").status_code == 403


def test_heures_des_shifts_et_correction(pay):
    pay.shift(at(LAST, 8), 450)
    pay.shift(at(LAST + timedelta(days=1), 8), 13 * 60)               # clôture sans doute oubliée
    pay.shift(at(LAST - timedelta(days=1), 23), 60)                   # mois d'avant
    pay.shift(at(THIS - timedelta(days=1), 23, 59), 61)               # commence le dernier jour du mois : compté dans ce mois
    p = pay.get(LAST)
    assert (p["shift_minutes"], p["base"], [x["long"] for x in p["shifts"]]) == (450 + 780 + 61, 21517, [False, True, False])
    p = pay.ok("PUT", month=LAST, adjust_minutes=-300, adjust_note="Clôture oubliée", bonuses=[{"label": "Prime", "amount": 5000}], deductions=[{"label": "Casse", "amount": 1000}])
    assert (p["total_minutes"], p["base"], p["gross"], p["net"]) == (991, 16517, 21517, 20517)
    assert pay.get(LAST)["adjust_note"] == "Clôture oubliée"


def test_shift_ouvert_non_compte(pay):
    pay.shift(datetime.now(timezone.utc), 0, active=True)
    p = pay.get()
    assert (p["open_shift"], p["shift_minutes"]) == (True, 0)


@pytest.mark.parametrize("extra", [{"bonuses": [{"label": " ", "amount": 5}]}, {"bonuses": [{"label": "x", "amount": -5}]}, {"adjust_minutes": 10**6}])
def test_saisies_refusees(pay, extra):
    assert pay("PUT", **extra).status_code == 422


def test_validations_refusees(s, pay, user):  # noqa: F811
    assert "Rien à payer" in pay.validate().json()["detail"]
    pay.hours(-1)
    assert pay.validate().status_code == 400
    pay.hours(1, deductions=[{"label": "x", "amount": 1001}])
    assert "retenues" in pay.validate().json()["detail"]
    pay.hours(1)
    assert pay.validate(net=999).status_code == 409
    assert pay("POST", "/validate", expected_net=1000, payment_date=(THIS - timedelta(days=1)).isoformat()).status_code == 400
    assert pay("POST", "/validate", expected_net=1000, payment_date=(TODAY + timedelta(days=2)).isoformat()).status_code == 400
    assert pay.validate(payment_method="credit").status_code == 400
    assert pay("GET", month=THIS + timedelta(days=40)).status_code == 400
    assert s("GET", f"/payroll/{pay.id}?month=2026-13").status_code == 422
    assert s("PUT", f"/payroll/{pay.id}/profile", json={"hourly_rate": None}).status_code == 200
    assert "taux horaire" in pay.validate().json()["detail"]
    assert s("GET", "/expenses").json()["total"] == 0


def test_avance_puis_paie_comptees_une_seule_fois(s, pay):
    before = s.accounts()
    pay.hours(100, bonuses=[{"label": "Prime de transport", "amount": 20000}], deductions=[{"label": "Retenue", "amount": 5000}])
    p = pay.advance(30000, note="Loyer").json()
    assert (p["gross"], p["advances_deducted"], p["net"]) == (120000, 30000, 85000)
    assert s.accounts()["expenses"]["total"] == 30000
    r = pay.validate(payment_method="orange_money", reference="OM1")
    assert r.status_code == 200, r.text
    assert r.json()["payment"] == {"date": TODAY.isoformat(), "method": "orange_money", "reference": "OM1", "in_register": False}
    after = s.accounts()
    assert after["expenses"]["total"] == 115000            # brut - retenue
    assert after["expenses"]["by_category"] == [{"category": "salaries", "label": "Salaires et primes", "count": 2, "amount": 115000}]
    assert after["expenses"]["by_method"] == {"cash": 30000, "orange_money": 85000}
    assert after["net_result"] == before["net_result"] - 115000
    items = s("GET", "/expenses").json()["items"]
    assert all(e["from_payroll"] and e["beneficiary"] == "U T" for e in items)
    assert pay.validate(net=85000).status_code == 400      # une seule fois
    assert pay("PUT").status_code == 400
    assert pay.advance(1).status_code == 400
    # Chiffres figés : ni le taux ni les heures suivantes ne changent une paie validée
    s("PUT", f"/payroll/{pay.id}/profile", json={"hourly_rate": 5})
    pay.shift(at(THIS), 60)
    assert (pay.get()["net"], pay.get()["hourly_rate"]) == (85000, 1000)


def test_depense_de_paie_verrouillee_dans_depenses(s, pay):
    pay.advance(100)
    e = s("GET", "/expenses").json()["items"][0]
    assert s("PUT", f"/expenses/{e['id']}", json=body(e, amount=5)).status_code == 400
    assert s("POST", f"/expenses/{e['id']}/cancel").status_code == 400
    assert s.spent(10)["from_payroll"] is False


def test_rouvrir(s, pay):
    pay.hours(10)
    a = pay.advance(3000).json()["advances"][0]
    assert pay.validate().status_code == 200
    assert s("POST", f"/payroll/advances/{a['id']}/cancel").status_code == 400
    p = pay.ok("POST", "/reopen")
    assert (p["validated"], p["net"], p["advances_total"]) == (False, 7000, 3000)
    assert s.accounts()["expenses"]["total"] == 3000       # l'avance reste versée
    assert pay("POST", "/reopen").status_code == 400
    r = s("POST", f"/payroll/advances/{a['id']}/cancel").json()
    assert (r["net"], len(r["cancelled_advances"])) == (10000, 1)
    assert s("POST", f"/payroll/advances/{a['id']}/cancel").status_code == 400
    assert s.accounts()["expenses"]["total"] == 0
    assert pay.validate().json()["net"] == 10000


def test_avance_superieure_au_salaire_reportee(s, pay):
    pay.hours(10, month=LAST)
    pay.advance(15000, month=LAST)
    p = pay.validate(LAST).json()
    assert (p["net"], p["carry_out"], p["payment"]["method"]) == (0, 5000, None)
    pay.hours(8)
    pay.advance(1000)
    p = pay.get()
    assert (p["carry_in"], p["advances_deducted"], p["net"]) == (5000, 6000, 2000)
    assert pay.validate().status_code == 200
    assert "rouvrez-la d'abord" in pay("POST", "/reopen", month=LAST).json()["detail"]
    assert s.accounts()["expenses"]["total"] == 18000      # 18 heures en tout
    pay.ok("POST", "/reopen")
    assert pay.ok("POST", "/reopen", month=LAST)["advances_total"] == 15000
    assert pay.get()["carry_in"] == 0


def test_avance_oubliee_reprise_par_la_paie_suivante(pay):
    pay.advance(1000, month=LAST)
    pay.hours(8)
    assert pay.get()["net"] == 7000


def test_shift_fait_apres_la_paie_paye_le_mois_suivant(pay):
    pay.shift(at(LAST), 600)
    assert pay.validate(LAST).json()["net"] == 10000
    pay.shift(at(THIS - timedelta(days=1)), 120)
    p = pay.get()
    assert [(x["minutes"], x["late"]) for x in p["shifts"]] == [(120, True)]
    assert pay.validate().json()["net"] == 2000
    assert pay.get(LAST)["net"] == 10000


def test_argent_pris_dans_la_caisse(s, pay):
    register = s.open(10000)
    assert pay.advance(4000, shift_id=register["shift_id"]).status_code == 200
    assert s.expected() == 6000
    pay.hours(11)
    assert pay.validate(shift_id=register["shift_id"]).status_code == 400       # 7000 à payer, 6000 en caisse
    assert pay.get()["validated"] is False
    pay.hours(9)
    assert pay.validate(shift_id=register["shift_id"]).status_code == 200
    assert s.expected() == 1000
    pay.ok("POST", "/reopen")
    assert s.expected() == 6000


def test_liste_du_mois(s, pay, user):  # noqa: F811
    gone = user("caissier")
    sql(f"UPDATE {s.schema}.users SET is_active=false WHERE id=:i", i=gone.id)
    pay.hours(10)
    pay.advance(2000)
    r = s("GET", f"/payroll?month={key(THIS)}").json()
    ids = [x["employee"]["id"] for x in r["items"]]
    assert pay.id in ids and gone.id not in ids
    assert (r["to_pay"], r["paid"], r["advances"]) == (8000, 0, 2000)
    pay.validate()
    r = s("GET", f"/payroll?month={key(THIS)}").json()
    assert (r["to_pay"], r["paid"]) == (0, 8000)


@pytest.mark.parametrize("kind", ["pharmacy", "shop"])
def test_bulletin_pdf(s, pay, kind):
    from database.repositories import SettingsRepository
    repo = SettingsRepository(s.schema[2:])
    for k, v in {"business_type": kind, "pharmacy_address": "Kaloum & <Conakry>", "receipt_logo": "data:image/png;base64,abîmé"}.items():
        repo.set(k, v)
    pay.hours(10, bonuses=[{"label": "Prime <b>&", "amount": 10}] * 20, deductions=[{"label": "Long " * 19, "amount": 10}] * 20, notes="é" * 500)
    pay.advance(1000)
    assert pay("GET", "/pdf").content.startswith(b"%PDF")
    pay.validate()
    r = pay("GET", "/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "bulletin_" in r.headers["content-disposition"]


CNSS = {"label": "CNSS", "base": "gross", "employee_rate": 5, "employer_rate": 18, "floor": 50000, "ceiling": 200000}
TAX = {"label": "Impôt", "base": "after", "brackets": [{"up_to": 100000, "rate": 0}, {"up_to": 200000, "rate": 10}, {"up_to": None, "rate": 20}]}


def test_cotisations(s, pay):
    before = s.accounts()["net_result"]
    items = s("PUT", "/payroll/contributions", json={"items": [CNSS, TAX]}).json()["items"]
    assert s("GET", "/payroll/contributions").json()["items"] == items
    pay.hours(10)                                   # 10000 brut : plancher de 50000, impôt nul
    p = pay.get()
    assert [(c["base"], c["amount"], c["employer_amount"]) for c in p["contributions"]] == [(50000, 2500, 9000), (7500, 0, 0)]
    pay.hours(300, deductions=[{"label": "Casse", "amount": 1000}])
    pay.advance(4000)
    p = pay.get()                                   # plafond 200000 -> 10000 ; impôt sur 290000 : 10000 + 18000
    assert [(c["base"], c["amount"], c["employer_amount"]) for c in p["contributions"]] == [(200000, 10000, 36000), (290000, 28000, 0)]
    assert (p["contributions_total"], p["employer_total"], p["net"]) == (38000, 36000, 257000)
    assert s("GET", f"/payroll?month={key(THIS)}").json()["declaration"] == []      # rien à déclarer avant validation
    assert pay.validate().status_code == 200
    assert s.accounts()["net_result"] == before - 261000                          # la retenue devient une dépense à son versement
    listed = s("GET", f"/payroll?month={key(THIS)}").json()["declaration"]
    assert [(d["label"], d["employees"], d["employee"], d["employer"]) for d in listed] == [("CNSS", 1, 10000, 36000), ("Impôt", 1, 28000, 0)]
    s("PUT", "/payroll/contributions", json={"items": []})
    assert pay.get()["contributions_total"] == 38000                              # paie validée : figée
    assert pay("GET", "/pdf").content.startswith(b"%PDF")


def test_cotisation_non_appliquee_a_un_employe_et_cumuls(s, pay):
    item = s("PUT", "/payroll/contributions", json={"items": [{"label": "CNSS", "employee_rate": 10}]}).json()["items"][0]
    pay.hours(10)
    assert pay.get()["net"] == 9000
    fields = {"registration_number": "M-7", "cnss_number": "=1+1", "pension_number": "R9", "birth_date": "1998-06-15", "family_status": "Marié(e)", "dependents": 2}
    assert s("PUT", f"/payroll/{pay.id}/profile", json={"hourly_rate": 1000, "exempt": [item["id"]], **fields}).status_code == 200
    p = pay.get()
    assert (p["net"], p["contributions"]) == (10000, []) and {k: p["employee"][k] for k in fields} == fields
    s("PUT", f"/payroll/{pay.id}/profile", json={"hourly_rate": 1000, **fields})
    pay.hours(5, month=LAST)
    assert pay.validate(LAST).status_code == 200
    assert pay.get()["year"]["gross"] == (15000 if LAST.year == THIS.year else 10000)
    assert pay.validate().status_code == 200
    import io
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(s("GET", f"/payroll/declaration?month={key(THIS)}").content)).active
    row = [c.value for c in ws[5]]
    assert row[1:] == ["M-7", "'=1+1", 10000, "CNSS", 10000, 1000, 0, 1000]


@pytest.mark.parametrize("bad", [{"label": " "}, {"employee_rate": 101}, {"floor": 10, "ceiling": 5}, {"base": "x"},
                                 {"brackets": [{"up_to": None, "rate": 1}, {"up_to": 5, "rate": 1}]}, {"brackets": [{"up_to": 5, "rate": 1}, {"up_to": 5, "rate": 2}]}])
def test_cotisations_refusees(s, bad):
    assert s("PUT", "/payroll/contributions", json={"items": [{"label": "CNSS", **bad}]}).status_code == 422


def test_adresse_et_contacts_du_bulletin(s, pay, monkeypatch):
    from services import payroll_pdf
    seen = []
    real = payroll_pdf.build
    monkeypatch.setattr(payroll_pdf, "build", lambda p, settings: seen.append(settings) or real(p, settings))
    header = lambda: [seen[-1][f"pharmacy_{k}"] for k in ("address", "phone", "email")]
    assert s("PUT", "/settings", json={"pharmacy_address": "", "pharmacy_phone": ""}).status_code == 200
    assert pay("GET", "/pdf").status_code == 200
    assert header()[:2] == ["Conakry", "620000000"]        # Paramètres vides : fiche du commerce
    s("PUT", "/settings", json={"pharmacy_address": "Kaloum", "pharmacy_phone": "611", "pharmacy_email": "a@b.gn"})
    assert pay("GET", "/pdf").status_code == 200
    assert header() == ["Kaloum", "611", "a@b.gn"]


def test_synchro_et_remise_a_zero(s, pay, client, platform):
    from database.config import db_manager
    from services import cloud_sync
    from services.tenant_reset import reset_tenant_data
    pay.hours(10)
    pay.advance(1000)
    pay.validate()
    slug = s.schema[2:]
    names = [t.name for t in cloud_sync.tenant_tables()]
    order = [names.index(n) for n in ("users", "expenses", "payslips", "salary_advances")]
    assert order == sorted(order)
    headers = {"X-Sync-Token": platform("POST", f"/platform/pharmacies/{slug}/sync-token").json()["token"]}
    base = f"/api/cloud-sync/{slug}"
    sid = client.post(f"{base}/begin", json={"full": False, "schema": s.schema}, headers=headers).json()["session_id"]
    for name in ("payroll_profiles", "payslips", "salary_advances"):
        table = cloud_sync.table_by_name(name)
        assert "updated_at" in table.c
        with db_manager.schema_engine(s.schema).connect() as conn:
            rows = [cloud_sync.serialize_row(r) for r in conn.execute(table.select())]
        assert len(rows) == 1
        r = client.post(f"{base}/push", headers=headers, json={"session_id": sid, "table": name, "rows": rows})
        assert r.status_code == 200, r.text
    assert pay.get()["net"] == 9000
    result = reset_tenant_data(s.schema)
    assert (result["deleted"]["payslips"], result["deleted"]["salary_advances"]) == (1, 1)
    assert pay.get()["hourly_rate"] == 1000                # le taux reste, comme les comptes


def test_mise_a_jour_d_une_base_en_service(s, user):  # noqa: F811
    from scripts.migrate_db import ensure_tenant_schema, migrate_schema
    full, limited = user("admin", ["/users", "/expenses"]), user("admin", ["/users"])
    s.spent(500)
    for table in ("salary_advances", "payslips", "payroll_profiles"):
        sql(f"DROP TABLE {s.schema}.{table}")
    sql(f"UPDATE {s.schema}.alembic_version SET version_num = '0011_expenses'")
    assert migrate_schema("tenant", s.schema) == "upgraded"
    assert ensure_tenant_schema(s.schema) == "upgraded"      # relancée : sans effet
    pages = lambda u: sql(f"SELECT permissions FROM {s.schema}.users WHERE id=:i", i=u.id)[0][0]
    assert (pages(full), pages(limited)) == (["/users", "/expenses", "/payroll"], ["/users"])
    assert s("GET", "/expenses").json()["total"] == 1
    path = f"/payroll/{full.id}"
    assert s("PUT", f"{path}/profile", json={"hourly_rate": 100}).status_code == 200
    assert s("PUT", f"{path}?month={key(THIS)}", json={"adjust_minutes": 60}).json()["net"] == 100
    r = s("POST", f"{path}/validate?month={key(THIS)}", json={"expected_net": 100, "payment_date": TODAY.isoformat()})
    assert r.status_code == 200, r.text
