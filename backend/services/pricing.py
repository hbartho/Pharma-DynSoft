"""Règles de prix communes : coefficient de référence et estimations."""

# Marge de référence : prix public = prix de cession × 1,4
DEFAULT_MARKUP = 1.4


def estimate_purchase_price(price, purchase_price=None) -> float:
    """Prix de cession connu, sinon estimé depuis le prix public via le coefficient de référence."""
    if purchase_price and purchase_price > 0:
        return float(purchase_price)
    if price and price > 0:
        return float(price) / DEFAULT_MARKUP
    return 0.0


def default_selling_price(unit_price, current_price=None, coefficient=None) -> float:
    """Prix public par défaut d'une ligne d'appro sans prix saisi : prix actuel du produit, sinon cession × coefficient."""
    if current_price and current_price > 0:
        return float(current_price)
    coef = coefficient if coefficient and coefficient > 0 else DEFAULT_MARKUP
    return round(float(unit_price or 0) * coef)


def align_lot_selling_price(session, product_id, price) -> int:
    """Aligne le prix public de TOUS les lots du produit et marque leurs approvisionnements comme modifiés.

    Les lignes d'approvisionnement n'ont pas de date de modification : sans cette marque, la synchro vers le cloud
    n'enverrait que le lot affiché et les autres lots garderaient l'ancien prix sur le cloud."""
    from datetime import datetime, timezone
    from database.models_tenant import SupplyItem, Supply
    if price is None or float(price) <= 0:
        return 0
    price = float(price)
    supply_ids = [r[0] for r in session.query(SupplyItem.supply_id).filter(
        SupplyItem.product_id == product_id, SupplyItem.selling_price.is_distinct_from(price)).distinct()]
    if not supply_ids:
        return 0
    changed = session.query(SupplyItem).filter(SupplyItem.product_id == product_id).update(
        {SupplyItem.selling_price: price}, synchronize_session=False)
    session.query(Supply).filter(Supply.id.in_(supply_ids)).update(
        {Supply.updated_at: datetime.now(timezone.utc)}, synchronize_session=False)
    return changed
