"""Quantités de stock : décimales (vente au poids), au gramme près."""
import math


def to_qty(value) -> float:
    """Quantité arrondie à 3 décimales. ValueError si ce n'est pas un nombre."""
    try:
        q = float(value)
    except (TypeError, ValueError):
        raise ValueError("Quantité invalide")
    if not math.isfinite(q):
        raise ValueError("Quantité invalide")
    return round(q, 3)


def fmt_qty(value) -> str:
    return f"{to_qty(value or 0):.3f}".rstrip("0").rstrip(".").replace(".", ",")


def num_qty(value):
    """Pour l'affichage et les exports : 2 plutôt que 2.0, 1.5 reste 1.5."""
    q = to_qty(value or 0)
    return int(q) if q == int(q) else q
