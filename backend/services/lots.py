"""Quantité restante de chaque lot et quantité vendable d'un produit (hors lots périmés).

Le stock est tenu par produit, pas par lot : le reste de chaque lot est estimé.
- Sans lot périmé : les lots qui expirent le plus tôt sont réputés sortis en premier.
- Avec un lot périmé : les mouvements sont rejoués. Une vente faite après la péremption d'un lot ne le vide pas ;
  une perte ou un inventaire en baisse retire d'abord les périmés.
"""
from datetime import date, datetime, time, timezone
from typing import Any, Dict, Iterable, List, Optional

from database.models_tenant import Product, StockMovement, StockMovementType, Supply, SupplyItem
from services.quantities import to_qty
from services.tz_service import get_pharmacy_tz, now_local

FAR = date.max


def _take(lots: List[dict], quantity: float) -> float:
    """Retire `quantity` des lots dans l'ordre donné ; renvoie ce qui n'a pas pu être retiré."""
    for lot in lots:
        if quantity <= 0:
            break
        taken = min(lot["remaining"], quantity)
        lot["remaining"] = to_qty(lot["remaining"] - taken)
        quantity = to_qty(quantity - taken)
    return max(0.0, quantity)


def _by_expiry(lot: dict):
    return (lot["expiration_date"] or FAR, lot["received_at"])


def _estimate(lots: List[dict], stock: float):
    received = to_qty(sum(l["remaining"] for l in lots))
    if received > stock:
        _take(sorted(lots, key=_by_expiry), to_qty(received - max(stock, 0)))


def _replay(lots: List[dict], movements: list, stock: float, tz):
    undated = {"remaining": 0.0, "expiration_date": None, "received_at": datetime.max.replace(tzinfo=timezone.utc)}
    pending = sorted(lots, key=lambda l: l["received_at"])
    present: List[dict] = [undated]
    for m in movements:
        while pending and pending[0]["received_at"] <= m.created_at:
            present.append(pending.pop(0))
        if m.reference_type in ("supply", "supply_correction") or m.validation_status == "rejected":
            continue  # la quantité du lot (corrigée) fait foi ; une perte rejetée a été remise en stock
        if m.quantity > 0:
            undated["remaining"] = to_qty(undated["remaining"] + m.quantity)
            continue
        day = m.created_at.astimezone(tz).date()
        valid_first = m.movement_type == StockMovementType.OUT
        _take(sorted(present, key=lambda l: (((l["expiration_date"] or FAR) < day) == valid_first, *_by_expiry(l))), abs(m.quantity))
    known = to_qty(undated["remaining"] + sum(l["remaining"] for l in lots))
    if known > stock:
        _take([undated] + sorted(lots, key=_by_expiry), to_qty(known - max(stock, 0)))


def product_lots(session, product_ids: Iterable, today: Optional[date] = None) -> Dict[Any, dict]:
    """{product_id: {stock, expired, sellable, lots: [{id, lot_number, expiration_date, remaining, expired}]}}"""
    ids = list(product_ids)
    if not ids:
        return {}
    tz = get_pharmacy_tz()
    today = today or now_local(tz).date()
    out: Dict[Any, dict] = {}
    for pid, stock, expiration in session.query(Product.id, Product.stock, Product.expiration_date).filter(Product.id.in_(ids)):
        out[pid] = {"stock": to_qty(stock or 0), "expiration_date": expiration, "lots": []}
    rows = session.query(SupplyItem.id, SupplyItem.product_id, SupplyItem.quantity, SupplyItem.expiration_date, SupplyItem.lot_number,
                         Supply.supply_date, Supply.validated_at, Supply.created_at).join(Supply, Supply.id == SupplyItem.supply_id).filter(
        SupplyItem.product_id.in_(ids), Supply.is_validated == True).all()  # noqa: E712
    for r in rows:
        received_at = r.validated_at or r.created_at or datetime.combine(r.supply_date or date.min, time.min)
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=timezone.utc)
        out[r.product_id]["lots"].append({"id": r.id, "lot_number": r.lot_number, "expiration_date": r.expiration_date,
                                          "remaining": to_qty(r.quantity or 0), "received_at": received_at})

    with_expired = [pid for pid, p in out.items() if p["stock"] > 0 and any((l["expiration_date"] or FAR) < today for l in p["lots"])]
    movements: Dict[Any, list] = {pid: [] for pid in with_expired}
    if with_expired:
        for m in session.query(StockMovement.product_id, StockMovement.movement_type, StockMovement.quantity, StockMovement.reference_type,
                               StockMovement.validation_status, StockMovement.created_at).filter(
                StockMovement.product_id.in_(with_expired)).order_by(StockMovement.created_at):
            movements[m.product_id].append(m)

    for pid, p in out.items():
        if pid in movements:
            _replay(p["lots"], movements[pid], p["stock"], tz)
        else:
            _estimate(p["lots"], p["stock"])
        p["lots"].sort(key=_by_expiry)
        for lot in p["lots"]:
            lot["expired"] = (lot["expiration_date"] or FAR) < today
        if p["lots"]:
            p["expired"] = to_qty(sum(l["remaining"] for l in p["lots"] if l["expired"]))
        else:  # pas de lot : date saisie sur la fiche produit
            p["expired"] = p["stock"] if (p["expiration_date"] or FAR) < today else 0.0
        p["sellable"] = to_qty(max(0.0, p["stock"] - p["expired"]))
    return out


def next_lot(info: dict) -> Optional[dict]:
    """Lot à sortir en premier : celui qui expire le plus tôt parmi ceux encore bons."""
    return next((l for l in info["lots"] if l["remaining"] > 0 and not l["expired"]), None)
