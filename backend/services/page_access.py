"""Droits par page (« Configuration Accès »), contrôlés par le serveur à chaque appel.

Reflet de frontend/src/config/pagesAccess.js et des rôles exigés par frontend/src/App.js.
Une adresse de l'API est autorisée si le compte a accès à au moins une des pages qui s'en servent.
Les contrôles de rôle des routes restent en place et s'ajoutent à celui-ci.
"""
import re
from typing import List, Optional, Set

ADMIN_ONLY = {"/debts", "/supplier-debts", "/expenses", "/insurance-claims", "/promo-codes", "/discount-rules", "/discount-history",
              "/shift-schedules", "/shifts", "/price-management", "/payment-methods", "/payroll", "/users", "/settings"}
ADMIN_PHARMACIST = {"/products", "/suppliers", "/reports"}
EVERY_ROLE = {"/dashboard", "/sales", "/supplies", "/customers", "/insurance", "/stock-movements", "/inventory", "/stock-losses"}
ALL_PAGES = ADMIN_ONLY | ADMIN_PHARMACIST | EVERY_ROLE

ROLE_DEFAULTS = {
    "admin": set(ALL_PAGES),
    "pharmacien": {"/dashboard", "/sales", "/supplies", "/customers", "/suppliers", "/products", "/stock-movements",
                   "/stock-losses", "/reports", "/insurance"},
    "caissier": {"/dashboard", "/sales", "/supplies", "/customers", "/stock-losses", "/insurance"},
}
ROLE_PAGES = {"admin": ALL_PAGES, "pharmacien": EVERY_ROLE | ADMIN_PHARMACIST, "caissier": EVERY_ROLE}

OPEN = None          # commun à tous les comptes connectés (le rôle reste contrôlé par la route)
DENIED = "Accès refusé : cette page n'est pas activée pour votre compte. Demandez à l'administrateur."


def _p(*names: str) -> Set[str]:
    return {f"/{n}" for n in names}


_CATALOG = _p("products", "supplies", "inventory", "stock-losses", "stock-movements", "price-management", "discount-rules", "promo-codes")

# (méthode ou "*", début de l'adresse sans /api, pages) : la première ligne qui correspond l'emporte.
RULES = [
    ("*", "/auth/register", _p("users")),
    ("*", "/auth", OPEN),
    ("*", "/subscription", OPEN),
    ("*", "/manual", OPEN),
    ("GET", "/settings", OPEN),
    ("*", "/settings", _p("settings")),
    ("GET", "/setup/backup/status", OPEN),           # bandeau d'alerte affiché aux admins sur toutes les pages
    ("*", "/setup", _p("settings")),
    ("*", "/cloud-sync", _p("settings")),
    ("*", "/users/{user_id}", _p("users")),
    ("GET", "/users", _p("users", "shifts", "shift-schedules")),
    ("*", "/users", _p("users")),
    # Caisse : le shift s'ouvre et se ferme depuis le menu, quelle que soit la page
    ("GET", "/shifts/current", OPEN),
    ("GET", "/shifts/calculate-expected", OPEN),
    ("POST", "/shifts/open", OPEN),
    ("POST", "/shifts/close", OPEN),
    ("POST", "/shifts/extend", OPEN),
    ("PATCH", "/shifts/mark-alert", OPEN),
    ("*", "/shifts", _p("shifts")),
    ("GET", "/shift-schedules/check-eligibility", OPEN),
    ("GET", "/shift-schedules/my-schedule", OPEN),
    ("*", "/shift-schedules", _p("shift-schedules")),
    # Ventes
    ("*", "/sales", _p("sales")),
    ("*", "/pending-sales", _p("sales")),
    ("*", "/returns", _p("sales")),
    ("*", "/payment-methods/sale", _p("sales", "debts")),
    ("GET", "/payment-methods", _p("sales", "debts", "shifts", "payment-methods", "supplier-debts", "insurance-claims", "expenses", "payroll")),
    ("*", "/payment-methods", _p("payment-methods")),
    ("POST", "/discounts/calculate", _p("sales")),
    ("POST", "/discounts/promo-codes/validate", _p("sales")),
    ("*", "/discounts/promo-codes", _p("promo-codes")),
    ("*", "/discounts/rules", _p("discount-rules")),
    ("*", "/discounts/history", _p("discount-history")),
    # Clients, dettes, assurance
    ("GET", "/customers", _p("customers", "sales", "debts", "insurance", "insurance-claims")),
    ("*", "/customers", _p("customers", "sales")),
    ("GET", "/debts/customer/{customer_id}/available-credit", _p("sales", "debts", "customers")),
    ("GET", "/debts/customers-summary", _p("customers", "debts")),
    ("*", "/debts", _p("debts")),
    ("*", "/prescriptions", _p("customers", "sales")),
    ("GET", "/insurance/members/by-customer", _p("sales", "customers", "insurance")),
    ("GET", "/insurance/insurers", _p("insurance", "insurance-claims")),
    ("*", "/insurance/insurers", _p("insurance")),
    ("*", "/insurance/employers", _p("insurance")),
    ("*", "/insurance/members", _p("insurance")),
    ("*", "/insurance/dependents", _p("insurance")),
    ("*", "/insurance", _p("insurance-claims")),
    # Approvisionnements et fournisseurs
    ("GET", "/supplies/pending-count", OPEN),
    ("GET", "/supplies", _p("supplies", "price-management")),
    ("*", "/supplies", _p("supplies")),
    ("GET", "/suppliers", _p("suppliers", "supplies", "supplier-debts")),
    ("POST", "/suppliers", _p("suppliers", "supplies")),
    ("*", "/suppliers", _p("suppliers")),
    ("*", "/supplier-debts", _p("supplier-debts")),
    ("GET", "/expenses/registers", _p("expenses", "payroll")),
    ("*", "/expenses", _p("expenses")),
    ("*", "/payroll", _p("payroll")),
    # Produits, stock, prix
    ("GET", "/products", _CATALOG | _p("sales")),
    ("POST", "/products", _p("products", "supplies")),
    ("*", "/products", _p("products")),
    ("GET", "/categories", _CATALOG | _p("sales")),
    ("*", "/categories", _p("products", "supplies")),
    ("GET", "/units", _CATALOG | _p("sales")),
    ("*", "/units", _p("products", "supplies")),
    ("GET", "/stock-lots/sellable", _p("sales")),
    ("GET", "/stock-lots", _p("price-management", "supplies", "products")),
    ("*", "/stock-lots", _p("price-management")),
    ("*", "/stock/losses", _p("stock-losses")),
    ("GET", "/stock/valuation", _p("settings", "dashboard", "reports")),
    ("GET", "/stock/movements", _p("stock-movements", "dashboard")),
    ("GET", "/stock/alerts", _p("products", "dashboard", "reports")),
    ("GET", "/stock/summary", _p("products", "dashboard", "reports")),
    ("*", "/stock/movement", _p("stock-movements")),
    ("GET", "/inventory/movements", _p("inventory", "stock-movements")),
    ("*", "/inventory", _p("inventory")),
    ("GET", "/prices/history", _p("price-management", "dashboard")),
    ("*", "/prices", _p("price-management")),
    # Tableau de bord et rapports
    ("GET", "/reports/dashboard", _p("dashboard", "reports")),
    ("GET", "/reports/today-sales-by-payment", _p("dashboard", "reports")),
    ("GET", "/reports/weekly", _p("dashboard", "reports")),
    ("GET", "/reports/stock-alerts", _p("dashboard", "reports", "products")),
    ("GET", "/reports/accounting-summary", _p("dashboard", "reports")),
    ("*", "/reports", _p("reports")),
]


# Créations, modifications et suppressions que la file hors ligne peut envoyer après la fin du shift (frontend/src/services/offlineQueue.js)
OFFLINE_WRITES = re.compile(r"/(products|categories|customers|suppliers|prescriptions|sales|supplies|returns|units)(/\{[^/]+\})?")


def needs_presence(method: str, template: str) -> bool:
    """Écriture refusée à un pharmacien ou un caissier sans caisse ouverte (voir services/shift_presence.py)."""
    path = template[4:] if template.startswith("/api/") else template
    return method not in ("GET", "HEAD", "OPTIONS") and rule_for(method, template) is not OPEN and not OFFLINE_WRITES.fullmatch(path)


def user_pages(role: str, permissions: Optional[List[str]]) -> Set[str]:
    """Pages réellement accessibles : liste cochée par l'admin (vide = défauts du rôle), dans la limite du rôle."""
    chosen = set(permissions) if isinstance(permissions, list) and permissions else ROLE_DEFAULTS.get(role, set())
    return chosen & ROLE_PAGES.get(role, set())


def rule_for(method: str, template: str):
    """Règle d'une adresse (modèle de route, ex. /api/users/{user_id}) ; LookupError si aucune ne la couvre."""
    path = template[4:] if template.startswith("/api/") else template
    for verb, prefix, pages in RULES:
        if verb in ("*", method) and (path == prefix or path.startswith(prefix + "/")):
            return pages
    raise LookupError(template)


def allowed(method: str, template: str, role: str, permissions: Optional[List[str]]) -> bool:
    try:
        pages = rule_for(method, template)
    except LookupError:
        return False     # adresse non déclarée ici : fermée par défaut (voir autotests/test_acces.py)
    return pages is OPEN or bool(pages & user_pages(role, permissions))
