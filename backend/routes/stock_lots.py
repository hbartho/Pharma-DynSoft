"""
Routes Stock Lots - PostgreSQL Implementation
Gère les lots de stock via supply_items
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel
import uuid
import os

from auth import require_role, get_current_user

router = APIRouter(prefix="/stock-lots", tags=["stock-lots"])

class StockLotUpdate(BaseModel):
    """Mise à jour d'un lot de stock"""
    selling_price: Optional[float] = None
    purchase_price: Optional[float] = None
    lot_number: Optional[str] = None
    shelf_location: Optional[str] = None

class StockLotResponse(BaseModel):
    """Réponse lot de stock"""
    id: str
    product_id: str
    product_name: Optional[str] = None
    initial_quantity: float = 0
    current_quantity: float = 0
    purchase_price: float = 0
    selling_price: float = 0
    expiration_date: Optional[str] = None
    supply_date: Optional[str] = None
    supply_id: Optional[str] = None
    supplier_name: Optional[str] = None

DATABASE_TYPE = os.environ.get("DB_TYPE", "postgresql")
from database.tenant_context import get_current_tenant


if DATABASE_TYPE == "postgresql":
    from database.config import db_manager, USE_SUPABASE
    from database.models_tenant import SupplyItem, Supply, Product
    from services.lots import next_lot, product_lots
    from services.quantities import num_qty
    from services.price_history import record_price_change
    from services.pricing import DEFAULT_MARKUP, align_lot_selling_price
    from sqlalchemy import desc
    
    def get_session():
        if USE_SUPABASE:
            return db_manager.get_tenant_session(get_current_tenant())
        return db_manager.get_tenant_session(get_current_tenant())
    
    def lot_to_dict(item, supply=None, product=None, supplier=None) -> dict:
        """Convertir un supply_item en lot de stock"""
        category = product.category if product is not None else None
        coefficient = (category.markup_coefficient if category is not None and category.markup_coefficient else None) or DEFAULT_MARKUP
        return {
            "markup_coefficient": coefficient,
            "prix_public_base": round((item.purchase_price or 0) * coefficient),
            "category_name": category.name if category is not None else None,
            "id": str(item.id),
            "product_id": str(item.product_id),
            "product_name": item.product_name or (product.name if product else "Inconnu"),
            "initial_quantity": item.quantity,
            "current_quantity": item.quantity,  # Simplifié
            "purchase_price": item.purchase_price or 0,
            "selling_price": (product.price if product is not None and product.price else item.selling_price) or 0,
            "lot_selling_price": item.selling_price or 0,
            "expiration_date": item.expiration_date.isoformat() if item.expiration_date else None,
            "supply_date": supply.supply_date.isoformat() if supply and supply.supply_date else None,
            "supply_id": str(item.supply_id) if item.supply_id else None,
            "supplier_name": supplier.name if supplier else None,
            "supplier_id": str(supply.supplier_id) if supply and supply.supplier_id else None,
            "lot_number": item.lot_number,
            "tenant_id": get_current_tenant()
        }
    
    def with_remaining(lots: List[dict], session) -> List[dict]:
        """Quantité restante estimée par lot (voir services/lots.py),
        répartie à partir du stock réel du produit sur TOUS ses lots validés."""
        product_ids = {lot["product_id"] for lot in lots}
        if not product_ids:
            return lots
        info = product_lots(session, [uuid.UUID(pid) for pid in product_ids])
        remaining, stocks = {}, {}
        for pid, p in info.items():
            stocks[str(pid)] = num_qty(p["stock"])
            for lot in p["lots"]:
                remaining[str(lot["id"])] = lot["remaining"]
            surplus = p["stock"] - sum(lot["remaining"] for lot in p["lots"])
            if p["lots"] and surplus > 0:  # ajustements / inventaire : surplus sur le lot le plus récent
                remaining[str(p["lots"][-1]["id"])] += surplus
        for lot in lots:
            lot["current_quantity"] = num_qty(remaining.get(lot["id"], 0))
            lot["product_stock"] = stocks.get(lot["product_id"], 0)
        return lots

    @router.get("", response_model=List[dict])
    def get_stock_lots(
        product_id: Optional[str] = None,
        supply_id: Optional[str] = None,
        search: Optional[str] = None,
        include_empty: bool = False,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer tous les lots de stock (aucune troncature : chaque produit en stock doit apparaître dans Gestion des prix)"""
        from sqlalchemy import or_
        from sqlalchemy.orm import joinedload
        with get_session() as session:
            query = session.query(SupplyItem).join(Supply).join(Product).options(
                joinedload(SupplyItem.supply).joinedload(Supply.supplier),
                joinedload(SupplyItem.product).joinedload(Product.category),
            )
            
            if product_id:
                try:
                    query = query.filter(SupplyItem.product_id == uuid.UUID(product_id))
                except ValueError:
                    pass
            if supply_id:
                try:
                    query = query.filter(SupplyItem.supply_id == uuid.UUID(supply_id))
                except ValueError:
                    pass
            if search and search.strip():
                term = f"%{search.strip()}%"
                query = query.filter(or_(Product.name.ilike(term), SupplyItem.product_name.ilike(term), SupplyItem.lot_number.ilike(term), Product.barcode.ilike(term)))
            
            if not include_empty:
                query = query.filter(SupplyItem.quantity > 0)
            
            items = query.order_by(desc(Supply.supply_date), Product.name).all()
            
            # Récupérer les infos associées
            result = []
            for item in items:
                supply = item.supply
                product = item.product
                supplier = supply.supplier if supply else None
                result.append(lot_to_dict(item, supply, product, supplier))
            
            return with_remaining(result, session)
    
    @router.get("/sellable", response_model=dict)
    def get_sellable(current_user: dict = Depends(get_current_user)):
        """Caisse : par produit, quantité vendable (hors périmés) et lot à sortir en premier. Produits sans lot ni date : absents."""
        from sqlalchemy import or_
        with get_session() as session:
            with_lot = session.query(SupplyItem.product_id).join(Supply).filter(Supply.is_validated == True)  # noqa: E712
            ids = [pid for (pid,) in session.query(Product.id).filter(
                Product.is_active == True, Product.stock > 0,  # noqa: E712
                or_(Product.expiration_date != None, Product.id.in_(with_lot)))]  # noqa: E711
            out = {}
            for pid, info in product_lots(session, ids).items():
                lot = next_lot(info)
                out[str(pid)] = {"sellable": num_qty(info["sellable"]), "expired": num_qty(info["expired"]),
                                 "lot_number": lot["lot_number"] if lot else None,
                                 "expiration_date": lot["expiration_date"].isoformat() if lot and lot["expiration_date"] else None}
            return out

    @router.get("/paginated", response_model=dict)
    def get_stock_lots_paginated(
        page: int = 1,
        limit: int = 10,
        search: Optional[str] = None,
        supply_id: Optional[str] = None,
        include_empty: bool = False,
        current_user: dict = Depends(get_current_user)
    ):
        """Lots de stock page par page (Gestion des prix) : filtrage et découpage côté serveur."""
        from sqlalchemy import or_
        from sqlalchemy.orm import joinedload
        page, limit = max(1, page), max(1, min(limit, 200))
        with get_session() as session:
            query = session.query(SupplyItem).join(Supply).join(Product)
            if supply_id:
                try:
                    query = query.filter(SupplyItem.supply_id == uuid.UUID(supply_id))
                except ValueError:
                    pass
            if search and search.strip():
                term = f"%{search.strip()}%"
                query = query.filter(or_(Product.name.ilike(term), SupplyItem.product_name.ilike(term), SupplyItem.lot_number.ilike(term), Product.barcode.ilike(term)))
            if not include_empty:
                query = query.filter(SupplyItem.quantity > 0)
            total = query.count()
            items = query.options(
                joinedload(SupplyItem.supply).joinedload(Supply.supplier),
                joinedload(SupplyItem.product).joinedload(Product.category),
            ).order_by(desc(Supply.supply_date), Product.name, SupplyItem.id).offset((page - 1) * limit).limit(limit).all()
            lots = [lot_to_dict(it, it.supply, it.product, it.supply.supplier if it.supply else None) for it in items]
            return {"items": with_remaining(lots, session), "total": total, "page": page, "limit": limit,
                    "pages": max(1, (total + limit - 1) // limit)}

    @router.get("/expiring", response_model=List[dict])
    def get_expiring_lots(
        days: int = 90,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer les lots qui expirent bientôt"""
        from datetime import timedelta
        
        with get_session() as session:
            deadline = datetime.now().date() + timedelta(days=days)
            
            items = session.query(SupplyItem).filter(
                SupplyItem.expiration_date <= deadline,
                SupplyItem.expiration_date >= datetime.now().date(),
                SupplyItem.quantity > 0
            ).join(Supply).order_by(SupplyItem.expiration_date).all()
            
            return with_remaining([lot_to_dict(item, item.supply, item.product, item.supply.supplier if item.supply else None) for item in items], session)

    def _apply_lot_prices_to_product(session, item, selling_price, purchase_price, employee_code=None):
        """Le prix saisi dans Gestion des prix devient le prix courant du produit (utilisé par les ventes)."""
        if selling_price is None and purchase_price is None:
            return
        product = session.query(Product).filter(Product.id == item.product_id).with_for_update().first()
        if not product:
            return
        new_price = float(selling_price) if selling_price is not None and float(selling_price) > 0 else None
        new_purchase = float(purchase_price) if purchase_price is not None and float(purchase_price) > 0 else None
        record_price_change(session, product, new_purchase, new_price, "manual", employee_code,
                            reference_type="stock_lot", reference_id=item.id, notes=f"Gestion des prix - lot {item.lot_number or ''}".strip())
        if new_price is not None:
            product.price = new_price
            # Tous les lots du produit alignés sur le prix produit en vigueur (et renvoyés au cloud)
            session.flush()
            align_lot_selling_price(session, product.id, new_price)
        if new_purchase is not None:
            product.purchase_price = new_purchase

    @router.put("/bulk-update", response_model=dict)
    def bulk_update_lots(
        updates: List[dict],
        current_user: dict = Depends(require_role(["admin", "pharmacien"]))
    ):
        """Mettre à jour plusieurs lots en une seule requête"""
        updated = []
        errors = []
        
        with get_session() as session:
            for idx, update_data in enumerate(updates):
                try:
                    lot_id = update_data.get("id") or update_data.get("lot_id")
                    if not lot_id:
                        errors.append({"index": idx, "error": "ID manquant"})
                        continue
                    
                    item = session.query(SupplyItem).filter(
                        SupplyItem.id == uuid.UUID(lot_id)
                    ).first()
                    
                    if not item:
                        errors.append({"index": idx, "error": f"Lot {lot_id} non trouvé"})
                        continue
                    
                    # Mettre à jour les champs
                    if "lot_number" in update_data:
                        item.lot_number = update_data["lot_number"]
                    if "expiration_date" in update_data:
                        item.expiration_date = update_data["expiration_date"]
                    if "quantity" in update_data:
                        item.quantity = update_data["quantity"]
                    if update_data.get("selling_price") is not None:
                        item.selling_price = float(update_data["selling_price"])
                    if update_data.get("purchase_price") is not None:
                        item.purchase_price = float(update_data["purchase_price"])
                    _apply_lot_prices_to_product(session, item, update_data.get("selling_price"), update_data.get("purchase_price"), current_user.get("employee_code"))
                    
                    updated.append(str(lot_id))
                except Exception as e:
                    errors.append({"index": idx, "error": str(e)})
            
            session.commit()
        
        return {
            "message": f"{len(updated)} lot(s) mis à jour",
            "updated": updated,
            "updated_count": len(updated),
            "errors": errors
        }

    @router.get("/{lot_id}", response_model=dict)
    def get_stock_lot(
        lot_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer un lot par ID"""
        with get_session() as session:
            try:
                item = session.query(SupplyItem).filter(SupplyItem.id == uuid.UUID(lot_id)).first()
            except ValueError:
                raise HTTPException(status_code=404, detail="Lot non trouvé")
            
            if not item:
                raise HTTPException(status_code=404, detail="Lot non trouvé")
            
            return lot_to_dict(item, item.supply, item.product, item.supply.supplier if item.supply else None)
    
    @router.put("/{lot_id}", response_model=dict)
    def update_stock_lot(
        lot_id: str,
        update_data: StockLotUpdate,
        current_user: dict = Depends(require_role(["admin", "pharmacien"]))
    ):
        """Mettre à jour un lot"""
        with get_session() as session:
            try:
                item = session.query(SupplyItem).filter(SupplyItem.id == uuid.UUID(lot_id)).first()
            except ValueError:
                raise HTTPException(status_code=404, detail="Lot non trouvé")
            
            if not item:
                raise HTTPException(status_code=404, detail="Lot non trouvé")
            
            # Mettre à jour les champs
            if update_data.selling_price is not None:
                item.selling_price = update_data.selling_price
            if update_data.purchase_price is not None:
                item.purchase_price = update_data.purchase_price
            _apply_lot_prices_to_product(session, item, update_data.selling_price, update_data.purchase_price, current_user.get("employee_code"))
            
            session.commit()
            session.refresh(item)
            
            return lot_to_dict(item, item.supply, item.product, item.supply.supplier if item.supply else None)
    
    @router.get("/by-supply/{supply_id}", response_model=List[dict])
    def get_lots_by_supply(
        supply_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer tous les lots d'un approvisionnement"""
        with get_session() as session:
            try:
                items = session.query(SupplyItem).filter(
                    SupplyItem.supply_id == uuid.UUID(supply_id)
                ).join(Supply).all()
            except ValueError:
                return []
            
            return with_remaining([lot_to_dict(item, item.supply, item.product, item.supply.supplier if item.supply else None) for item in items], session)

    @router.get("/product/{product_id}/lots", response_model=List[dict])
    def get_product_lots(
        product_id: str,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer tous les lots d'un produit"""
        with get_session() as session:
            try:
                items = session.query(SupplyItem).filter(
                    SupplyItem.product_id == uuid.UUID(product_id)
                ).join(Supply).order_by(desc(Supply.supply_date)).all()
            except ValueError:
                return []
            
            return with_remaining([lot_to_dict(item, item.supply, item.product, item.supply.supplier if item.supply else None) for item in items], session)

