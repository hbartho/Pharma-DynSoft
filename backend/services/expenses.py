"""Dépenses courantes du commerce : catégories et calculs communs à la page Dépenses, à la comptabilité et à la caisse.

Les achats de marchandises n'en font pas partie : ils sont suivis dans Approvisionnements et Solde Fournisseurs."""
from sqlalchemy import func, or_

from database.models_tenant import Expense

CATEGORIES = {
    "electricity": "Électricité",
    "water": "Eau",
    "internet": "Internet et téléphone",
    "rent": "Loyer du local",
    "salaries": "Salaires et primes",
    "transport": "Transport et carburant",
    "supplies": "Fournitures et entretien",
    "repairs": "Réparations et matériel",
    "taxes": "Impôts et taxes",
    "bank": "Frais bancaires",
    "other": "Autre dépense",
}
CASH = "cash"
PAYROLL = "salaries"     # réservée aux paies et avances de Gestion de paie : jamais choisie à la main dans Dépenses
MANUAL_CATEGORIES = {code: label for code, label in CATEGORIES.items() if code != PAYROLL}


def category_label(code: str) -> str:
    return CATEGORIES.get(code, code)


def totals_by_category(query) -> list:
    """Totaux par catégorie des dépenses non annulées de `query`, de la plus forte à la plus faible."""
    rows = query.filter(Expense.cancelled_at.is_(None)).with_entities(
        Expense.category, func.count(Expense.id), func.sum(Expense.amount)).group_by(Expense.category).all()
    return sorted(({"category": c, "label": category_label(c), "count": n, "amount": round(float(a or 0), 2)} for c, n, a in rows),
                  key=lambda x: -x["amount"])


def shift_expenses(session, shift_id, ended_at=None) -> tuple:
    """(nombre, total) des dépenses payées avec les espèces de cette caisse.
    Une dépense annulée après la clôture reste comptée : la caisse a été comptée avec elle."""
    counted = Expense.cancelled_at.is_(None)
    if ended_at:
        counted = or_(counted, Expense.cancelled_at > ended_at)
    n, total = session.query(func.count(Expense.id), func.coalesce(func.sum(Expense.amount), 0)).filter(
        Expense.shift_id == shift_id, counted).one()
    return n, round(float(total), 2)
