# -*- coding: utf-8 -*-
"""Captures d'écran des manuels DynPharma / DynShop. Usage : MANUAL_EMAIL=… MANUAL_PASSWORD=… python3 capture.py <URL> pharmacy|shop"""
import asyncio
import os
import sys
from playwright.async_api import async_playwright

URL, KIND = sys.argv[1].rstrip("/"), sys.argv[2]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots", KIND)
# Compte de démonstration : variables MANUAL_EMAIL / MANUAL_PASSWORD (aucun identifiant dans le code)
ACCOUNTS = {KIND: (os.environ["MANUAL_EMAIL"], os.environ["MANUAL_PASSWORD"])}

COMMON = [
    ("dashboard", "/dashboard", None),
    ("sales", "/sales", None),
    ("sale_new", "/sales", "new_sale"),
    ("shift_schedules", "/shift-schedules", None),
    ("shifts", "/shifts", None),
    ("products", "/products", None),
    ("product_form", "/products", "product_form"),
    ("labels", "/products", "labels"),
    ("supplies", "/supplies", None),
    ("supply_form", "/supplies", "supply_form"),
    ("supply_import", "/supplies", "supply_import"),
    ("stock_movements", "/stock-movements", None),
    ("stock_losses", "/stock-losses", None),
    ("inventory", "/inventory", None),
    ("customers", "/customers", None),
    ("debts", "/debts", None),
    ("suppliers", "/suppliers", None),
    ("supplier_debts", "/supplier-debts", None),
    ("reports", "/reports", None),
    ("promo_codes", "/promo-codes", None),
    ("discount_rules", "/discount-rules", None),
    ("discount_history", "/discount-history", None),
    ("price_management", "/price-management", None),
    ("payment_methods", "/payment-methods", None),
    ("users", "/users", None),
    ("user_form", "/users", "user_form"),
    ("settings", "/settings", None),
]
EXTRA = {
    "pharmacy": [("insurance", "/insurance", None), ("insurance_claims", "/insurance-claims", None)],
    "shop": [("shop_import", "/products", "shop_import")],
}
SALE_PRODUCTS = {"pharmacy": ["parac", "ibup"], "shop": ["pommes", "riz"]}


async def action(page, name):
    if name == "new_sale":
        await page.get_by_test_id("new-sale-button").click()
        await page.wait_for_timeout(1200)
        inp = page.get_by_test_id("product-search-input")
        for q in SALE_PRODUCTS[KIND]:
            await inp.fill(q)
            await page.wait_for_timeout(1500)
            await page.locator("[data-testid^='add-to-cart-']").first.click()
            await page.wait_for_timeout(800)
        await inp.fill("")
        print("  panier :", (await page.get_by_test_id("cart-items").inner_text()).replace("\n", " ")[:160])
    elif name == "product_form":
        await page.get_by_test_id("add-product-button").click()
    elif name == "labels":
        await page.locator("[data-testid^='print-label-']").first.click()
    elif name == "supply_form":
        await page.get_by_test_id("add-supply-button").click()
    elif name == "supply_import":
        await page.get_by_test_id("import-supply-button").click()
    elif name == "user_form":
        await page.get_by_test_id("add-user-button").click()
    elif name == "shop_import":
        await page.get_by_test_id("shop-import-btn").click()
    await page.wait_for_timeout(1500)


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1440, "height": 860})
        await page.goto(f"{URL}/login")
        await page.wait_for_selector("[data-testid='login-form']", timeout=30000)
        await page.locator("[data-testid=%s]:visible" % ("switch-shop" if KIND == "shop" else "switch-pharmacy")).first.click()
        await page.wait_for_timeout(1500)
        await page.screenshot(path=f"{OUT}/login.jpg", type="jpeg", quality=72)
        email, pwd = ACCOUNTS[KIND]
        await page.get_by_test_id("email-input").fill(email)
        await page.get_by_test_id("password-input").fill(pwd)
        await page.get_by_test_id("login-button").click()
        await page.wait_for_url("**/dashboard", timeout=30000)
        await page.evaluate("sessionStorage.setItem('adminShiftModalDismissed','1')")
        ONLY = sys.argv[3].split(",") if len(sys.argv) > 3 else None
        for name, path, act in COMMON + EXTRA[KIND]:
            if ONLY and name not in ONLY:
                continue
            try:
                await page.goto(f"{URL}{path}")
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            await page.wait_for_timeout(2500)
            try:
                if act:
                    await action(page, act)
                await page.screenshot(path=f"{OUT}/{name}.jpg", type="jpeg", quality=72)
                print("OK", name)
            except Exception as e:
                print("ECHEC", name, str(e)[:120])
        await browser.close()

asyncio.run(main())
