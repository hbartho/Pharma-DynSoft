# -*- coding: utf-8 -*-
"""Données de démonstration de la Boutique Test (captures du manuel DynShop). Idempotent."""
import os
import sys
import unicodedata
from datetime import date, timedelta
import requests

API = sys.argv[1] if len(sys.argv) > 1 else os.environ["API_URL"]
EMAIL, PWD = "admin@boutique-test.com", "BoutiqueTest#2026"

s = requests.Session()
tok = s.post(f"{API}/api/auth/login", json={"email": EMAIL, "password": PWD}).json()["access_token"]
s.headers["Authorization"] = f"Bearer {tok}"


def norm(n):
    return unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().upper()


def get(path):
    r = s.get(f"{API}/api/{path}")
    r.raise_for_status()
    return r.json()


def post(path, body=None):
    r = s.post(f"{API}/api/{path}", json=body or {})
    if r.status_code >= 400:
        print("ERREUR", path, r.status_code, r.text[:300])
    return r.json() if r.content else {}


units = {u["name"]: u["id"] for u in get("units")}
for name, abbr in [("Kilogramme", "kg"), ("Pièce", "pce"), ("Litre", "L"), ("Paquet", "pqt")]:
    if name not in units:
        units[name] = post("units", {"name": name, "abbreviation": abbr})["id"]

cats = {c["name"]: c["id"] for c in get("categories")}
for name, dept, color, coef in [
    ("Fruits & Légumes", "Alimentaire", "#22c55e", 1.4), ("Épicerie", "Alimentaire", "#f59e0b", 1.25),
    ("Boissons", "Alimentaire", "#0ea5e9", 1.3), ("Hygiène", "Droguerie", "#a855f7", 1.35),
    ("Entretien", "Droguerie", "#64748b", 1.3), ("Papeterie", "Bazar", "#ef4444", 1.5)]:
    if name not in cats:
        cats[name] = post("categories", {"name": name, "department": dept, "color": color, "markup_coefficient": coef})["id"]

CATALOG = [
    ("POMMES", "Fruits & Légumes", "Kilogramme", True, None, 60, 9000),
    ("Bananes plantain", "Fruits & Légumes", "Kilogramme", True, "2000000000011", 80, 5000),
    ("Oignons", "Fruits & Légumes", "Kilogramme", True, "2000000000028", 100, 4000),
    ("Riz parfumé 25 kg", "Épicerie", "Paquet", False, "6191234500017", 30, 260000),
    ("Huile végétale 1 L", "Épicerie", "Litre", False, "6191234500024", 48, 18000),
    ("Sucre en poudre 1 kg", "Épicerie", "Paquet", False, "6191234500031", 40, 9500),
    ("Lait en poudre 400 g", "Épicerie", "Paquet", False, "6191234500048", 36, 32000),
    ("Eau minérale 1,5 L", "Boissons", "Pièce", False, "6191234500055", 120, 4500),
    ("Jus d'orange 1 L", "Boissons", "Pièce", False, "6191234500062", 40, 12000),
    ("Savon de toilette", "Hygiène", "Pièce", False, "6191234500079", 90, 3500),
    ("Dentifrice 75 ml", "Hygiène", "Pièce", False, "6191234500086", 4, 11000),
    ("Lessive en poudre 1 kg", "Entretien", "Paquet", False, "6191234500093", 25, 21000),
    ("Eau de Javel 1 L", "Entretien", "Litre", False, "6191234500109", 3, 7000),
    ("Cahier 100 pages", "Papeterie", "Pièce", False, "6191234500116", 150, 4000),
    ("Stylo à bille bleu", "Papeterie", "Pièce", False, "6191234500123", 200, 1500),
]
prods = {norm(p["name"]): p for p in get("products")}
for name, cat, unit, weight, bc, _, _ in CATALOG:
    if norm(name) not in prods:
        prods[norm(name)] = post("products", {"name": name, "category_id": cats[cat], "unit_id": units[unit],
                                        "sold_by_weight": weight, "barcode": bc})
    else:
        s.put(f"{API}/api/products/{prods[norm(name)]['id']}", json={"unit_id": units[unit], "barcode": bc})

sups = {x["name"]: x["id"] for x in get("suppliers")}
for name, phone in [("Grossiste Madina", "+224 622 11 22 33"), ("Distribution Kaloum", "+224 664 44 55 66")]:
    if name not in sups:
        sups[name] = post("suppliers", {"name": name, "phone": phone, "address": "Conakry"})["id"]

custs = {c["name"]: c["id"] for c in get("customers")}
for name, phone, limit in [("Mariama Bah", "+224 621 00 11 22", 500000), ("Ibrahima Camara", "+224 655 33 44 55", 300000),
                           ("Restaurant Le Baobab", "+224 628 77 88 99", 2000000), ("Fatoumata Diallo", "+224 662 12 34 56", 0)]:
    if name not in custs:
        custs[name] = post("customers", {"name": name, "phone": phone, "max_debt_limit": limit})["id"]

emails = {u["email"] for u in get("users")}
for email, fn, ln, code, role in [("vendeur@boutique-test.com", "Aïssatou", "Sow", "VEN-001", "pharmacien"),
                                  ("caissier@boutique-test.com", "Mamadou", "Barry", "CAI-001", "caissier")]:
    if email not in emails:
        post("users", {"email": email, "password": "Boutique#2026", "first_name": fn, "last_name": ln,
                       "employee_code": code, "role": role, "tenant_id": "default"})

prods = {norm(p["name"]): p for p in get("products")}
if not any(p.get("stock", 0) > 5 for k, p in prods.items() if k == norm("Riz parfumé 25 kg")):
    items = [{"product_id": prods[norm(n)]["id"], "quantity": q, "unit_price": pa, "shelf_location": cat,
              "date_peremption": str(date.today() + timedelta(days=20 if cat == "Fruits & Légumes" else 540))}
             for n, cat, _, _, _, q, pa in CATALOG]
    sup = post("supplies", {"supplier_id": sups["Grossiste Madina"], "invoice_number": "FAC-2026-118",
                            "delivery_note_number": "BL-0457", "items": items})
    post(f"supplies/{sup['id']}/validate")
    post("supplies", {"supplier_id": sups["Distribution Kaloum"], "invoice_number": "FAC-2026-131",
                      "items": [{"product_id": prods[norm("Jus d'orange 1 L")]["id"], "quantity": 24, "unit_price": 12000,
                                 "date_peremption": str(date.today() + timedelta(days=200))}]})

prods = {norm(p["name"]): p for p in get("products")}
if not get("shifts/current"):
    post("shifts/open", {"opening_amount": 200000})
if get("sales?limit=1")["total"] < 6:
    BASKETS = [
        ([("POMMES", 1.5), ("Eau minérale 1,5 L", 6)], "cash", None),
        ([("Riz parfumé 25 kg", 1), ("Huile végétale 1 L", 2)], "orange_money", "Mariama Bah"),
        ([("Bananes plantain", 2.25), ("Oignons", 0.75), ("Sucre en poudre 1 kg", 2)], "cash", None),
        ([("Lessive en poudre 1 kg", 3), ("Savon de toilette", 10), ("Eau de Javel 1 L", 2)], "credit", "Restaurant Le Baobab"),
        ([("Cahier 100 pages", 12), ("Stylo à bille bleu", 20)], "cash", "Ibrahima Camara"),
        ([("Lait en poudre 400 g", 2), ("Jus d'orange 1 L", 3)], "card", None),
    ]
    for lines, pm, cust in BASKETS:
        items = [{"product_id": prods[norm(n)]["id"], "product_name": prods[norm(n)]["name"], "unit_price": prods[norm(n)]["price"],
                  "quantity": q, "subtotal": round(prods[norm(n)]["price"] * q)} for n, q in lines]
        total = sum(i["subtotal"] for i in items)
        post("sales", {"customer_id": custs.get(cust), "items": items, "subtotal": total, "total": total,
                       "payment_method": pm, "amount_paid": 0 if pm == "credit" else total})
print("Boutique Test prête :", len(get("products")), "articles,", get("sales?limit=1")["total"], "ventes")
