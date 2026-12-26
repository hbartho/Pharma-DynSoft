"""Une même vente envoyée plusieurs fois n'est enregistrée qu'une fois."""
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text


@pytest.fixture
def product(shop):
    slug, admin = shop
    pid = admin("POST", "/products", json={"name": "Doliprane", "price": 1000, "purchase_price": 500}).json()["id"]
    from database.config import db_manager
    with db_manager.schema_engine("public").begin() as conn:
        conn.execute(text(f"UPDATE t_{slug}.products SET stock = 10"))
    return pid


def stock(admin, pid):
    return admin("GET", f"/products/{pid}").json()["stock"]


def sale(pid, qty=1, **extra):
    return {"items": [{"product_id": pid, "quantity": qty, "unit_price": 1000}], "total": qty * 1000,
            "payment_method": "cash", **extra}


def test_second_envoi_renvoie_la_meme_vente(shop, product):
    _, admin = shop
    body = sale(product, client_id=str(uuid.uuid4()))
    first, second = admin("POST", "/sales", json=body), admin("POST", "/sales", json=body)
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["id"] == second.json()["id"] == body["client_id"]
    assert second.json()["already_recorded"] is True
    assert stock(admin, product) == 9


def test_envois_simultanes(shop, product):
    _, admin = shop
    body = sale(product, client_id=str(uuid.uuid4()))
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(lambda _: admin("POST", "/sales", json=body), range(6)))
    assert {r.status_code for r in replies} == {200}
    assert len({r.json()["sale_number"] for r in replies}) == 1
    assert stock(admin, product) == 9


def test_le_renvoi_marche_meme_si_le_stock_est_epuise(shop, product):
    _, admin = shop
    body = sale(product, qty=10, client_id=str(uuid.uuid4()))
    assert admin("POST", "/sales", json=body).status_code == 200
    assert admin("POST", "/sales", json=body).status_code == 200
    assert stock(admin, product) == 0


def test_meme_identifiant_contenu_different_refuse(shop, product):
    _, admin = shop
    key = str(uuid.uuid4())
    assert admin("POST", "/sales", json=sale(product, client_id=key)).status_code == 200
    assert admin("POST", "/sales", json=sale(product, qty=3, client_id=key)).status_code == 409
    assert stock(admin, product) == 9


def test_sans_identifiant_deux_ventes_distinctes(shop, product):
    _, admin = shop
    assert admin("POST", "/sales", json=sale(product)).json()["id"] != admin("POST", "/sales", json=sale(product)).json()["id"]
    assert stock(admin, product) == 8


def test_identifiant_invalide(shop, product):
    _, admin = shop
    assert admin("POST", "/sales", json=sale(product, client_id="abc")).status_code == 400
