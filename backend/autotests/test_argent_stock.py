"""Étape 2 : l'argent et le stock restent justes (retours, dettes, remises, quantités décimales, périmés, inventaire)."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from conftest import Session
from sqlalchemy import text


class Shop:
    """Pharmacie fictive avec une caisse ouverte."""

    def __init__(self, slug, admin):
        self.schema, self.call = f"t_{slug}", admin
        self.sql(f"INSERT INTO {self.schema}.customers (id, name, is_active, max_debt_limit, created_at, updated_at) "
                 "VALUES (gen_random_uuid(), 'Client', true, 1000000, now(), now())")
        self.customer = str(self.sql(f"SELECT id FROM {self.schema}.customers"))

    def sql(self, query):
        from database.config import db_manager
        with db_manager.schema_engine("public").begin() as conn:
            result = conn.execute(text(query))
            return result.scalar() if result.returns_rows else None

    def product(self, stock=10, price=1000, **extra):
        r = self.call("POST", "/products", json={"name": f"P{uuid.uuid4().hex[:6]}", "price": price, "purchase_price": 500, **extra})
        assert r.status_code == 200, r.text
        pid = r.json()["id"]
        self.sql(f"UPDATE {self.schema}.products SET stock = {stock} WHERE id = '{pid}'")
        return pid

    def stock(self, pid):
        return self.sql(f"SELECT stock FROM {self.schema}.products WHERE id = '{pid}'")

    def sell(self, lines, total, method="cash", **extra):
        items = [{"product_id": pid, "quantity": qty, "unit_price": 1000, **(rest[0] if rest else {})} for pid, qty, *rest in lines]
        return self.call("POST", "/sales", json={"items": items, "total": total, "payment_method": method, **extra})

    def sold(self, *args, **kwargs):
        r = self.sell(*args, **kwargs)
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def give_back(self, sale_id, *lines, path="/returns"):
        return self.call("POST", path, json={"sale_id": sale_id, "reason": "test", "items": [
            {"product_id": pid, "quantity": qty} for pid, qty in lines]})

    def debt(self):
        debts = self.call("GET", "/debts").json()
        assert len(debts) == 1
        return debts[0]

    def receive(self, pid, qty, expires, lot, days_ago=0):
        """Lot validé il y a `days_ago` jours, sans toucher au stock."""
        when = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
        sid = uuid.uuid4()
        self.sql(f"INSERT INTO {self.schema}.supplies (id, supply_number, supply_date, is_validated, validated_at, total_amount, tax_amount, created_at, updated_at) "
                 f"VALUES ('{sid}', '{str(sid)[:20]}', '{when}', true, '{when}', 0, 0, '{when}', '{when}')")
        self.sql(f"INSERT INTO {self.schema}.supply_items (id, supply_id, product_id, product_name, quantity, purchase_price, selling_price, subtotal, expiration_date, lot_number) "
                 f"VALUES (gen_random_uuid(), '{sid}', '{pid}', 'P', {qty}, 500, 1000, 0, '{expires}', '{lot}')")


@pytest.fixture
def s(shop):
    return Shop(*shop)


# ---------- Retours (points 3, 4, 5) ----------

@pytest.mark.parametrize("qty", [0, -2, "abc", None])
def test_retour_quantite_invalide(s, qty):
    pid = s.product()
    sale = s.sold([(pid, 2)], 2000)
    assert s.give_back(sale, (pid, qty)).status_code == 400
    assert s.stock(pid) == 8


def test_retour_lignes_du_meme_produit_regroupees(s):
    pid = s.product()
    sale = s.sold([(pid, 2)], 2000)
    assert s.give_back(sale, (pid, 2), (pid, 2)).status_code == 400
    r = s.give_back(sale, (pid, 1), (pid, 1))
    assert (r.status_code, r.json()["total_refund"], s.stock(pid)) == (200, 2000, 10)
    assert s.give_back(sale, (pid, 1)).status_code == 400


def test_retour_rembourse_le_prix_paye(s):
    a, b = s.product(), s.product()
    # 3 x a avec 600 de remise de ligne, 1 x b, puis 10 % sur le tout : 3400 -> 3060
    sale = s.sold([(a, 3, {"discount_type": "amount", "discount_value": 600, "discount_amount": 600}), (b, 1)], 3060,
                  discount_type="percent", discount_value=10, discount_amount=340)
    assert [s.give_back(sale, (a, 1)).json()["total_refund"] for _ in range(3)] == [720, 720, 720]
    assert s.give_back(sale, (b, 1), path="/returns/preview").json()["client_refund"] == 900
    assert s.give_back(sale, (b, 1)).json()["total_refund"] == 900


def test_retours_partiels_jamais_plus_que_le_paye(s):
    pid = s.product()
    sale = s.sold([(pid, 3)], 1000, discount_type="amount", discount_value=2000, discount_amount=2000)
    assert sum(s.give_back(sale, (pid, 1)).json()["total_refund"] for _ in range(3)) == 1000


def test_remise_de_chaque_ligne_enregistree(s):
    pid = s.product()
    sale = s.sold([(pid, 2, {"discount_type": "percent", "discount_value": 10, "discount_amount": 200, "discount_reason": "fidèle"})], 1800)
    item = s.call("GET", f"/sales/{sale}").json()["items"][0]
    assert (item["discount_amount"], item["final_subtotal"]) == (200, 1800)


def test_retour_vente_a_credit_reduit_la_dette(s):
    pid = s.product()
    sale = s.sold([(pid, 4)], 4000, "debt", customer_id=s.customer)
    r = s.give_back(sale, (pid, 1)).json()
    assert (r["total_refund"], r["debt_refund"]) == (0, 1000)
    assert (s.debt()["remaining_amount"], s.debt()["status"]) == (3000, "partial")


def test_retour_vente_a_credit_en_partie_payee(s):
    pid = s.product()
    sale = s.sold([(pid, 4)], 4000, customer_id=s.customer, amount_paid=1500, debt_amount=2500)
    assert s.call("POST", "/debts/payment", json={"debt_id": s.debt()["id"], "amount": 500, "payment_method": "cash"}).status_code == 200
    seen = s.give_back(sale, (pid, 4), path="/returns/preview").json()
    assert (seen["client_refund"], seen["debt_refund"]) == (2000, 2000)
    first, second = s.give_back(sale, (pid, 1)).json(), s.give_back(sale, (pid, 3)).json()
    assert (first["total_refund"], first["debt_refund"]) == (0, 1000)
    assert (second["total_refund"], second["debt_refund"]) == (2000, 1000)
    assert (s.debt()["remaining_amount"], s.debt()["status"]) == (0, "paid")


def test_retour_apres_abandon_de_dette_ne_rembourse_pas_ce_qui_n_a_pas_ete_paye(s):
    pid = s.product()
    sale = s.sold([(pid, 4)], 4000, customer_id=s.customer, amount_paid=1000, debt_amount=3000)
    r = s.call("POST", f"/debts/{s.debt()['id']}/write-off", json={"amount": 3000, "reason": "test abandon"})
    assert r.status_code == 200, r.text
    assert s.give_back(sale, (pid, 4)).json()["total_refund"] == 1000


def test_retour_vente_assuree_a_credit(s):
    s.call("POST", "/shifts/open", json={"opening_amount": 5000})
    pid = s.product()
    insurer = s.call("POST", "/insurance/insurers", json={"name": "Assureur"}).json()["id"]
    member = s.call("POST", "/insurance/members", json={"customer_id": s.customer, "insurer_id": insurer, "card_number": "C1", "coverage_rate": 80})
    assert member.status_code == 200, member.text
    sale = s.sold([(pid, 4)], 4000, "debt", customer_id=s.customer, insurance={"member_id": member.json()["id"], "coverage_rate": 80})
    assert s.debt()["remaining_amount"] == 800
    r = s.give_back(sale, (pid, 1)).json()
    assert (r["total_refund"], r["debt_refund"], r["insurer_refund"]) == (0, 200, 800)
    assert s.debt()["remaining_amount"] == 600
    assert s.call("GET", "/shifts/calculate-expected").json()["expected_closing_amount"] == 5000


def test_credit_d_un_client_assure_controle_sur_sa_part(s):
    s.sql(f"UPDATE {s.schema}.customers SET max_debt_limit = 2000")
    pid = s.product(stock=100)
    s.sold([(pid, 1)], 1000, customer_id=s.customer, amount_paid=600, debt_amount=400)
    insurer = s.call("POST", "/insurance/insurers", json={"name": "Assureur"}).json()["id"]
    member = s.call("POST", "/insurance/members", json={"customer_id": s.customer, "insurer_id": insurer, "card_number": "C1", "coverage_rate": 80}).json()["id"]
    insured = {"customer_id": s.customer, "amount_paid": 0, "insurance": {"member_id": member, "coverage_rate": 80}}
    s.sold([(pid, 3)], 3000, "credit", debt_amount=3000, **insured)  # 400 + 600 sur un seuil de 2000
    assert sorted(d["remaining_amount"] for d in s.call("GET", "/debts").json()) == [400, 600]
    assert s.sell([(pid, 6)], 6000, "credit", debt_amount=6000, **insured).status_code == 400  # 1000 + 1200


def test_cloture_et_comptabilite_avec_retour_sur_dette(s):
    s.call("POST", "/shifts/open", json={"opening_amount": 0})
    pid = s.product()
    sale = s.sold([(pid, 4)], 4000, customer_id=s.customer, amount_paid=1500, debt_amount=2500)
    s.sql(f"UPDATE {s.schema}.sales SET shift_id = (SELECT id FROM {s.schema}.shifts)")  # ventes d'un admin : rattachées à aucune caisse
    assert s.give_back(sale, (pid, 3)).status_code == 200  # 2500 sur la dette, 500 rendus
    r = s.call("GET", "/shifts/calculate-expected")
    assert r.status_code == 200, r.text
    assert r.json()["expected_closing_amount"] == 1000, r.json()
    today = datetime.now(timezone.utc).date()
    r = s.call("GET", f"/reports/accounting-summary?start_date={today - timedelta(days=1)}&end_date={today + timedelta(days=1)}")
    assert r.status_code == 200, r.text
    assert (r.json()["net_collected"], r.json()["cash_collected"]) == (1000, 1000), r.text


def test_retour_assure_deduit_en_entier_du_chiffre_d_affaires(s):
    """La vente compte 100 % du prix : son retour aussi, sans changer l'argent réellement encaissé."""
    pid = s.product()
    insurer = s.call("POST", "/insurance/insurers", json={"name": "Assureur"}).json()["id"]
    member = s.call("POST", "/insurance/members", json={"customer_id": s.customer, "insurer_id": insurer, "card_number": "C1", "coverage_rate": 80}).json()["id"]
    sale = s.sold([(pid, 4)], 4000, customer_id=s.customer, insurance={"member_id": member, "coverage_rate": 80})
    r = s.give_back(sale, (pid, 1)).json()
    assert (r["total_refund"], r["insurer_refund"]) == (200, 800)
    day = s.call("GET", "/reports/dashboard").json()
    assert (day["today_returns_total"], day["today_revenue"]) == (1000, 3000)
    by_mode = s.call("GET", "/reports/today-sales-by-payment").json()
    assert (by_mode["returns_total"], by_mode["net_revenue"]) == (1000, 3000)
    acc = s.call("GET", "/reports/accounting-summary").json()
    assert (acc["net_collected"], acc["net_result"]) == (3000, 3000)
    assert (acc["cash_collected"], acc["net_cash_flow"], acc["insurance"]["outstanding"]) == (600, 600, 2400)
    # Le détail affiché redonne le total encaissé
    assert acc["net_collected"] - acc["insurance_sales"] + acc["insurance"]["returns_insurer_part"] == acc["cash_collected"]


# ---------- Dettes (points 7, 9) ----------

def test_tous_les_paiements_de_dette_gardes(s):
    pid = s.product()
    s.sold([(pid, 3)], 3000, "debt", customer_id=s.customer)
    for amount in (500, 700, 800):
        assert s.call("POST", "/debts/payment", json={"debt_id": s.debt()["id"], "amount": amount, "payment_method": "cash"}).status_code == 200
    assert [p["amount"] for p in s.debt()["payments"]] == [500, 700, 800]
    assert s.debt()["remaining_amount"] == 1000


def test_ecarts_passes_retrouves(s):
    from database.config import db_manager
    from scripts.ecarts_dettes import find_gaps
    pid = s.product()
    s.sold([(pid, 3)], 3000, "debt", customer_id=s.customer)
    s.call("POST", "/debts/payment", json={"debt_id": s.debt()["id"], "amount": 500, "payment_method": "cash"})
    with db_manager.schema_engine("public").connect() as conn:
        assert find_gaps(conn, s.schema) == []
    s.sql(f"UPDATE {s.schema}.debts SET remaining_amount = 1800")
    with db_manager.schema_engine("public").connect() as conn:
        assert [g[5] for g in find_gaps(conn, s.schema)] == [700]


@pytest.mark.parametrize("extra", [
    {"amount_paid": 500}, {"amount_paid": 500, "debt_amount": 1000}, {"amount_paid": -500, "debt_amount": 2500},
    {"amount_paid": 2000, "debt_amount": 500},
    {"is_split_payment": True, "split_payments": [{"method": "cash", "amount": 500}, {"method": "debt", "amount": 500}]},
])
def test_paye_plus_dette_egale_total(s, extra):
    pid = s.product()
    assert s.sell([(pid, 2)], 2000, customer_id=s.customer, **extra).status_code == 400
    assert s.stock(pid) == 10


def test_total_recalcule_par_le_serveur(s):
    pid = s.product()
    assert s.sell([(pid, 2)], 100).status_code == 400
    assert s.sell([(pid, 2)], 2000).status_code == 200


# ---------- Quantités décimales (point 6) ----------

def test_vente_et_retour_au_poids(s):
    pid = s.product(stock=2, sold_by_weight=True)
    sale = s.sold([(pid, 1.255)], 1255)
    assert s.stock(pid) == 0.745
    assert s.give_back(sale, (pid, 0.255)).json()["total_refund"] == 255
    assert s.stock(pid) == 1
    assert s.give_back(sale, (pid, 1)).json()["total_refund"] == 1000


def test_decimale_refusee_pour_un_produit_a_l_unite(s):
    pid = s.product()
    assert s.sell([(pid, 1.5)], 1500).status_code == 400


def test_reception_et_correction_au_poids(s):
    pid, unit = s.product(stock=0, sold_by_weight=True), s.product(stock=0)
    supplier = s.call("POST", "/suppliers", json={"name": "F", "phone": "620000001"}).json()["id"]
    expires = (date.today() + timedelta(days=300)).isoformat()

    def body(product, qty):
        return {"supplier_id": supplier, "invoice_number": "F1", "items": [{"product_id": product, "quantity": qty, "unit_price": 500, "selling_price": 1000,
                                                    "expiration_date": expires, "date_peremption": expires, "lot_number": "L1"}]}
    assert s.call("POST", "/supplies", json=body(unit, 1.5)).status_code == 400
    r = s.call("POST", "/supplies", json=body(pid, 2.5))
    assert r.status_code == 200, r.text
    v = s.call("POST", f"/supplies/{r.json()['id']}/validate")
    assert v.status_code == 200, v.text
    assert s.stock(pid) == 2.5
    lots = s.call("GET", f"/stock-lots/product/{pid}/lots")
    assert lots.status_code == 200 and "2.5" in lots.text, lots.text


def test_perte_decimale(s):
    pid = s.product(stock=2, sold_by_weight=True)
    r = s.call("POST", f"/stock/losses?product_id={pid}&quantity=0.25&reason=broken&loss_type=broken")
    assert r.status_code == 200, r.text
    assert s.stock(pid) == 1.75


# ---------- Périmés et désactivés (point 10) ----------

def test_produit_desactive_non_vendable(s):
    pid = s.product()
    s.sql(f"UPDATE {s.schema}.products SET is_active = false WHERE id = '{pid}'")
    assert s.sell([(pid, 1)], 1000).status_code == 409


def test_produit_perime_sans_lot(s):
    pid = s.product()
    s.sql(f"UPDATE {s.schema}.products SET expiration_date = '{date.today() - timedelta(days=3)}' WHERE id = '{pid}'")
    assert s.sell([(pid, 1)], 1000).status_code == 409


def test_seule_la_partie_non_perimee_se_vend(s):
    pid = s.product(stock=10)
    s.receive(pid, 4, date.today() - timedelta(days=5), "VIEUX", days_ago=60)
    s.receive(pid, 3, date.today() + timedelta(days=200), "LOIN", days_ago=30)
    s.receive(pid, 3, date.today() + timedelta(days=20), "PROCHE", days_ago=30)
    info = s.call("GET", "/stock-lots/sellable").json()[pid]
    assert (info["sellable"], info["expired"], info["lot_number"]) == (6, 4, "PROCHE")
    assert s.sell([(pid, 7)], 7000).status_code == 409
    s.sold([(pid, 3)], 3000)
    info = s.call("GET", "/stock-lots/sellable").json()[pid]
    assert (info["sellable"], info["expired"], info["lot_number"]) == (3, 4, "LOIN")


# ---------- Inventaire (point 11) ----------

def test_inventaire_applique_l_ecart_du_comptage(s):
    pid = s.product(stock=10)
    session = s.call("POST", "/inventory/sessions", json={"name": "I"})
    assert session.status_code == 200, session.text
    sid = session.json()["id"]
    item = session.json()["items"][0]["id"] if session.json().get("items") else s.call("GET", f"/inventory/sessions/{sid}").json()["items"][0]["id"]
    s.sold([(pid, 1)], 1000)  # vendu avant le comptage
    r = s.call("PUT", f"/inventory/sessions/{sid}/items/{item}", json={"actual_quantity": 8})
    assert r.status_code == 200, r.text  # stock 9, compté 8 : écart -1
    s.sold([(pid, 3)], 3000)  # vendu après le comptage
    assert s.call("PUT", f"/inventory/sessions/{sid}/items/{item}", json={"note": "boîte abîmée"}).status_code == 200
    seen = s.call("GET", f"/inventory/sessions/{sid}").json()
    assert seen["items"][0]["discrepancy"] == -1 and seen["total_negative_discrepancy"] == 1
    r = s.call("POST", f"/inventory/sessions/{sid}/validate", json={"apply_adjustments": True})
    assert r.status_code == 200, r.text
    assert s.stock(pid) == 5


def test_inventaire_stock_nul_prerempli_et_ecart_sans_justificatif(s):
    vide, recu, trouve, plein = s.product(stock=0), s.product(stock=0), s.product(stock=0), s.product(stock=10)
    sid = s.call("POST", "/inventory/sessions", json={}).json()["id"]

    def seen():
        data = s.call("GET", f"/inventory/sessions/{sid}").json()
        return data["stats"]["counted_items"], {i["product_id"]: i for i in data["items"]}

    def count(pid, qty):
        r = s.call("PUT", f"/inventory/sessions/{sid}/items/{items[pid]['id']}", json={"actual_quantity": qty})
        assert r.status_code == 200, r.text
        return r.json()["discrepancy"]

    counted, items = seen()
    assert counted == 3 and items[plein]["actual_quantity"] is None
    assert [items[p]["actual_quantity"] for p in (vide, recu, trouve)] == [0, 0, 0]
    # Du stock entre pendant l'inventaire : l'article redevient à compter, et un vrai 0 saisi compte comme un manque
    s.sql(f"UPDATE {s.schema}.products SET stock = 5 WHERE id = '{recu}'")
    counted, items = seen()
    assert counted == 2 and items[recu]["actual_quantity"] is None and items[recu]["theoretical_quantity"] == 5
    assert (count(recu, 0), count(trouve, 2), count(plein, 8)) == (-5, 2, -2)
    # Un comptage saisi n'est plus remplacé par la valeur par défaut
    s.sql(f"UPDATE {s.schema}.products SET stock = 0 WHERE id = '{plein}'")
    counted, items = seen()
    assert counted == 4 and items[plein]["actual_quantity"] == 8
    s.sql(f"UPDATE {s.schema}.products SET stock = 10 WHERE id = '{plein}'")
    # Aucun justificatif saisi : la validation passe quand même
    r = s.call("POST", f"/inventory/sessions/{sid}/validate", json={"apply_adjustments": True})
    assert r.status_code == 200 and r.json()["adjustments_count"] == 3, r.text
    assert [s.stock(p) for p in (vide, recu, trouve, plein)] == [0, 0, 2, 8]


@pytest.fixture
def pharmacist(client, s):
    """Pharmacien du même commerce, avec la page Inventaire cochée."""
    slug = s.schema[2:]
    email, password = f"ph{uuid.uuid4().hex[:8]}@{slug}.gn", uuid.uuid4().hex
    r = s.call("POST", "/users", json={"email": email, "password": password, "first_name": "P", "last_name": "H", "employee_code": uuid.uuid4().hex[:8],
                                       "role": "admin", "tenant_id": slug, "permissions": ["/inventory"]})
    assert r.status_code == 200, r.text
    session = Session(client, email, password)  # le cloud n'ouvre qu'aux administrateurs : rôle posé après la connexion
    native = s.sql(f"SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='{s.schema}' AND t.typname='userrole'")
    s.sql(f"UPDATE {s.schema}.users SET role='PHARMACIST'{f'::{s.schema}.userrole' if native else ''} WHERE id='{r.json()['id']}'")
    assert session("POST", "/shifts/open", json={"opening_amount": 0}).status_code == 200  # hors shift, l'inventaire est fermé
    return session


def test_inventaire_du_pharmacien_attend_l_administrateur(s, pharmacist):
    pid, vide = s.product(stock=10), s.product(stock=0)
    r = pharmacist("POST", "/inventory/sessions", json={})
    assert r.status_code == 200, r.text
    url = f"/inventory/sessions/{r.json()['id']}"
    items = {i["product_id"]: i["id"] for i in r.json()["items"]}
    assert pharmacist("POST", f"{url}/validate", json={}).status_code == 400  # comptage incomplet
    assert pharmacist("PUT", f"{url}/items/{items[pid]}", json={"actual_quantity": 8}).status_code == 200
    r = pharmacist("POST", f"{url}/validate", json={"validation_notes": "RAS"})
    assert r.status_code == 200 and r.json()["status"] == "pending", r.text
    assert s.stock(pid) == 10  # rien n'a bougé
    assert s.call("GET", "/inventory/sessions/pending-count").json() == {"count": 1}
    assert pharmacist("GET", "/inventory/sessions/pending-count").status_code == 403

    # Le pharmacien ne peut plus rien changer, et aucun second inventaire ne démarre
    assert pharmacist("PUT", f"{url}/items/{items[pid]}", json={"actual_quantity": 1}).status_code == 403
    assert pharmacist("POST", f"{url}/validate", json={}).status_code == 403
    assert pharmacist("DELETE", url).status_code == 403
    assert pharmacist("POST", f"{url}/refresh-theoretical").status_code == 400
    assert s.call("POST", "/inventory/sessions", json={}).status_code == 400

    # Vente et entrée faites pendant l'attente : signalées, puis conservées
    s.sold([(pid, 3)], 3000)
    s.sql(f"UPDATE {s.schema}.products SET stock = 4 WHERE id = '{vide}'")
    seen = s.call("GET", "/inventory/sessions/active").json()
    by_id = {i["product_id"]: i for i in seen["items"]}
    assert seen["status"] == "pending" and (by_id[pid]["moved_since_count"], by_id[vide]["moved_since_count"]) == (-3, 4)
    r = s.call("PUT", f"{url}/items/{items[pid]}", json={"actual_quantity": 9})  # l'admin corrige le comptage : 9 sur 10
    assert r.status_code == 200 and r.json()["discrepancy"] == -1, r.text
    r = s.call("POST", f"{url}/validate", json={})
    assert r.status_code == 200 and r.json()["status"] == "completed", r.text
    assert (s.stock(pid), s.stock(vide)) == (6, 4)
    done = s.call("GET", url).json()
    assert done["status"] == "completed" and done["validation_notes"] == "RAS"
    assert s.call("GET", "/inventory/sessions/pending-count").json() == {"count": 0}
    assert s.call("POST", f"{url}/validate", json={}).status_code == 400  # pas de double ajustement


def test_admin_annule_l_inventaire_en_attente(s, pharmacist):
    pid = s.product(stock=10)
    session = pharmacist("POST", "/inventory/sessions", json={}).json()
    url = f"/inventory/sessions/{session['id']}"
    pharmacist("PUT", f"{url}/items/{session['items'][0]['id']}", json={"actual_quantity": 2})
    assert pharmacist("POST", f"{url}/validate", json={}).json()["status"] == "pending"
    assert s.call("DELETE", url).status_code == 200
    assert s.stock(pid) == 10 and s.call("GET", "/inventory/sessions/active").json() is None


def test_quantite_decimale_refusee_a_l_unite_en_perte_et_inventaire(s):
    pid = s.product()
    assert s.call("POST", f"/stock/losses?product_id={pid}&quantity=0.5&reason=broken").status_code == 400
    session = s.call("POST", "/inventory/sessions", json={}).json()["id"]
    item = s.call("GET", f"/inventory/sessions/{session}").json()["items"][0]["id"]
    assert s.call("PUT", f"/inventory/sessions/{session}/items/{item}", json={"actual_quantity": 9.5}).status_code == 400


# ---------- Remises (points 22, 23) ----------

def promo(s, **extra):
    r = s.call("POST", "/discounts/promo-codes", json={"code": "NOEL", "name": "Noël", "discount_type": "percent", "discount_value": 10, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def with_promo(s, pid, **extra):
    return s.sell([(pid, 1)], 900, promo_code="NOEL", promo_discount_amount=100, **extra)


def test_code_promo_une_fois_par_client(s):
    pid = s.product()
    promo(s)
    assert with_promo(s, pid, customer_id=s.customer).status_code == 200
    assert s.sql(f"SELECT count(*) FROM {s.schema}.promo_code_usages WHERE customer_id = '{s.customer}'") == 1
    assert with_promo(s, pid, customer_id=s.customer).status_code == 400
    check = s.call("POST", "/discounts/promo-codes/validate", json={"code": "NOEL", "cart_subtotal": 1000, "customer_id": s.customer})
    assert check.status_code == 400 or check.json().get("valid") is False


@pytest.mark.parametrize("extra", [
    {"end_date": "2020-01-01T00:00:00+00:00"}, {"start_date": "2090-01-01T00:00:00+00:00"}, {"min_purchase_amount": 5000}])
def test_code_promo_reverifie_a_la_vente(s, extra):
    pid = s.product()
    promo(s, **extra)
    assert with_promo(s, pid).status_code == 400


def test_code_promo_limite_globale(s):
    pid = s.product()
    promo(s, max_uses=1)
    assert with_promo(s, pid).status_code == 200
    assert with_promo(s, pid).status_code == 400


def test_remise_manuelle_gardee_avec_un_code_promo(s):
    pid = s.product()
    promo(s)
    s.sold([(pid, 1)], 850, promo_code="NOEL", promo_discount_amount=100, discount_type="amount", discount_value=50, discount_amount=50)
    rows = s.sql(f"SELECT string_agg(discount_amount::int::text, ',' ORDER BY discount_amount) FROM {s.schema}.discount_history")
    assert rows == "50,100"


def test_une_remise_par_jour_pour_un_caissier_meme_avec_un_code_promo(s):
    pid = s.product()
    s.sql(f"UPDATE {s.schema}.products SET price = 1000")
    promo(s)
    s.call("POST", "/shifts/open", json={"opening_amount": 0})
    s.sql(f"UPDATE {s.schema}.users SET role = 'CASHIER'")
    discounted = dict(promo_code="NOEL", promo_discount_amount=100, discount_type="amount", discount_value=50, discount_amount=50)
    assert s.sell([(pid, 1)], 850, **discounted).status_code == 200
    r = s.sell([(pid, 1)], 850, **discounted)
    assert r.status_code == 400 and "1 par jour" in r.text
    assert s.sell([(pid, 1)], 900, promo_code="NOEL", promo_discount_amount=100).status_code == 200
