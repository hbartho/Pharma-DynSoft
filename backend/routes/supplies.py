"""
Routes - PostgreSQL Implementation
"""
from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional
from datetime import datetime, timezone, timedelta
import uuid
import os

from auth import require_role, get_current_user, require_open_shift
from models.supply import SupplyCreate

DATABASE_TYPE = os.environ.get("DATABASE_TYPE", "postgresql")
from database.tenant_context import get_current_tenant


router = APIRouter(prefix="/supplies", tags=["Supplies"])

if DATABASE_TYPE == "postgresql":
    # ============ PostgreSQL Implementation ============
    from database.config import db_manager, USE_SUPABASE
    from database.models_tenant import Supply as SupplyModel, SupplyItem as SupplyItemModel, Product, Supplier, StockMovement, StockMovementType
    ProductModel = Product
    from services.price_history import record_price_change
    from services.quantities import fmt_qty, to_qty
    from services.pricing import default_selling_price, align_lot_selling_price
    from database.repositories import ProductRepository, CategoryRepository, SupplierRepository
    from sqlalchemy import desc, or_, func
    from sqlalchemy.orm import joinedload, selectinload
    
    def received_quantity(value, name: str, sold_by_weight: bool) -> float:
        """Quantité reçue : supérieure à 0, décimale seulement pour un produit vendu au poids."""
        try:
            qty = to_qty(value or 0)
        except ValueError:
            qty = 0
        if qty <= 0:
            raise HTTPException(status_code=400, detail=f"Quantité invalide pour {name}")
        if not sold_by_weight and qty != int(qty):
            raise HTTPException(status_code=400, detail=f"{name} se vend à l'unité : la quantité reçue doit être un nombre entier")
        return qty
    
    def get_session():
        if USE_SUPABASE:
            return db_manager.get_tenant_session(get_current_tenant())
        return db_manager.get_tenant_session(get_current_tenant())
    
    def count_items(session, supplies) -> dict:
        """Nombre de lignes par approvisionnement, sans charger les lignes."""
        return dict(session.query(SupplyItemModel.supply_id, func.count(SupplyItemModel.id)).filter(
            SupplyItemModel.supply_id.in_([s.id for s in supplies])).group_by(SupplyItemModel.supply_id).all())

    def supply_to_dict(s, include_items=True, items_count=None) -> dict:
        if s is None:
            return None
        
        # Compter les items même si on ne les inclut pas dans le résultat
        if items_count is None:
            items_count = len(s.items) if s.items else 0
        
        result = {
            "id": str(s.id),
            "supply_number": s.supply_number,
            "supplier_id": str(s.supplier_id) if s.supplier_id else None,
            "supplier_name": None,
            "total_amount": s.total_amount,
            "items_count": items_count,  # Toujours inclure le comptage
            "is_validated": s.is_validated,
            "delivery_note_number": s.delivery_note_number,
            "invoice_number": s.invoice_number,
            "purchase_order_ref": s.purchase_order_ref,
            "notes": s.notes,
            "created_by": s.created_by,
            "created_by_name": s.created_by,
            "validated_by": s.validated_by,
            "validated_by_name": s.validated_by,
            "supply_date": s.supply_date,
            "created_at": s.created_at,
            "validated_at": s.validated_at,
            "tenant_id": get_current_tenant(),
        }
        
        if include_items and s.items:
            result["items"] = [
                {
                    "id": str(item.id),
                    "product_id": str(item.product_id),
                    "product_name": item.product_name or (item.product.name if item.product else "Produit inconnu"),
                    "quantity": item.quantity,
                    "unit_price": item.purchase_price,
                    "purchase_price": item.purchase_price,
                    "selling_price": item.selling_price,
                    "prix_public_modifie": item.selling_price,
                    "current_price": item.product.price if item.product else None,
                    "total_price": item.subtotal or (item.purchase_price * item.quantity if item.purchase_price and item.quantity else 0),
                    "subtotal": item.subtotal,
                    "lot_number": item.lot_number,
                    "date_peremption": item.expiration_date.isoformat() if item.expiration_date else None,
                    "expiration_date": item.expiration_date.isoformat() if item.expiration_date else None,
                    "shelf_location": item.shelf_location,
                    "rayon": item.shelf_location,
                    "tax_rate": item.tax_rate or 0,
                    "tva": item.tax_rate or 0,
                    "tva_rate": item.tax_rate or 0,
                }
                for item in s.items
            ]
        else:
            result["items"] = []
        
        return result
    
    @router.get("/paginated")
    def get_supplies_paginated(
        page: int = Query(default=1, ge=1),
        limit: int = Query(default=20, ge=1, le=100),
        search: str = Query(default=""),
        status: Optional[str] = Query(default=None, description="all, validated, pending"),
        supplier_id: Optional[str] = Query(default=None),
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer les approvisionnements avec pagination pour infinite scroll"""
        with get_session() as session:
            query = session.query(SupplyModel).outerjoin(Supplier, SupplyModel.supplier_id == Supplier.id)
            
            if search:
                search_term = f"%{search}%"
                query = query.filter(
                    or_(
                        SupplyModel.supply_number.ilike(search_term),
                        SupplyModel.invoice_number.ilike(search_term),
                        Supplier.name.ilike(search_term)
                    )
                )
            
            if supplier_id:
                try:
                    query = query.filter(SupplyModel.supplier_id == uuid.UUID(supplier_id))
                except ValueError:
                    pass
            
            if status == 'validated':
                query = query.filter(SupplyModel.is_validated == True)
            elif status == 'pending':
                query = query.filter(SupplyModel.is_validated == False)
            
            total = query.count()
            query = query.order_by(desc(SupplyModel.created_at))
            
            offset = (page - 1) * limit
            supplies_orm = query.offset(offset).limit(limit).all()
            
            # Charger les noms des fournisseurs
            supplier_repo = SupplierRepository()
            suppliers = {str(s['id']): s['name'] for s in supplier_repo.get_all(include_inactive=True)}
            
            supplies = []
            counts = count_items(session, supplies_orm)
            for s in supplies_orm:
                data = supply_to_dict(s, include_items=False, items_count=counts.get(s.id, 0))
                data['supplier_name'] = suppliers.get(data['supplier_id'], 'Fournisseur inconnu')
                supplies.append(data)
            
            pages = (total + limit - 1) // limit if total > 0 else 1
            
            return {
                "items": supplies,
                "total": total,
                "page": page,
                "limit": limit,
                "pages": pages,
                "has_next": page < pages,
                "has_prev": page > 1
            }
    
    @router.post("", response_model=dict)
    def create_supply(
        supply_data: SupplyCreate,
        current_user: dict = Depends(require_open_shift)
    ):
        """Créer un nouvel approvisionnement"""
        employee_code = current_user.get("employee_code", "N/A")
        product_repo = ProductRepository()
        category_repo = CategoryRepository()
        
        with get_session() as session:
            if not supply_data.supplier_id:
                raise HTTPException(status_code=400, detail="Le fournisseur est obligatoire")
            if not (supply_data.invoice_number or "").strip():
                raise HTTPException(status_code=400, detail="Le N° facture est obligatoire")
            # Vérifier l'unicité de la combinaison (Fournisseur + Bon de livraison + Facture)
            if supply_data.supplier_id and (supply_data.delivery_note_number or supply_data.invoice_number):
                existing_query = session.query(SupplyModel).filter(
                    SupplyModel.supplier_id == uuid.UUID(supply_data.supplier_id)
                )
                
                # Vérifier le bon de livraison si fourni
                if supply_data.delivery_note_number:
                    duplicate_bl = existing_query.filter(
                        SupplyModel.delivery_note_number == supply_data.delivery_note_number
                    ).first()
                    if duplicate_bl:
                        raise HTTPException(
                            status_code=400, 
                            detail=f"Un approvisionnement avec ce fournisseur et ce numéro de bon de livraison ({supply_data.delivery_note_number}) existe déjà (Réf: {duplicate_bl.supply_number})"
                        )
                
                # Vérifier la facture si fournie
                if supply_data.invoice_number:
                    duplicate_inv = existing_query.filter(
                        SupplyModel.invoice_number == supply_data.invoice_number
                    ).first()
                    if duplicate_inv:
                        raise HTTPException(
                            status_code=400, 
                            detail=f"Un approvisionnement avec ce fournisseur et ce numéro de facture ({supply_data.invoice_number}) existe déjà (Réf: {duplicate_inv.supply_number})"
                        )
            
            # Préparer les items
            items_data = []
            total_amount = 0
            
            for item_data in supply_data.items:
                product = product_repo.get_by_id_str(item_data.product_id)
                if not product:
                    raise HTTPException(status_code=400, detail=f"Produit {item_data.product_id} non trouvé")
                if not (item_data.date_peremption or item_data.expiration_date):
                    raise HTTPException(status_code=400, detail=f"Date de péremption obligatoire pour {product.get('name')}")
                
                item_data.quantity = received_quantity(item_data.quantity, product.get('name'), product.get('sold_by_weight'))
                item_total = item_data.unit_price * item_data.quantity
                total_amount += item_total
                
                # Gérer la TVA - accepter tva, tva_rate ou tax_rate (sans condition != 0)
                tax_rate_value = 0
                if item_data.tva_rate is not None:
                    tax_rate_value = float(item_data.tva_rate)
                elif item_data.tva is not None:
                    tax_rate_value = float(item_data.tva)
                elif item_data.tax_rate is not None:
                    tax_rate_value = float(item_data.tax_rate)
                
                selling = item_data.selling_price or item_data.prix_public_modifie
                if not selling or selling <= 0:
                    cat = category_repo.get_by_id_str(product.get("category_id")) if product.get("category_id") else None
                    selling = default_selling_price(item_data.unit_price, product.get("price"), (cat or {}).get("markup_coefficient"))
                items_data.append({
                    "product_id": item_data.product_id,
                    "product_name": product.get("name"),
                    "quantity": item_data.quantity,
                    "unit_price": item_data.unit_price,
                    "selling_price": selling,
                    "lot_number": item_data.lot_number,
                    "expiration_date": item_data.date_peremption or item_data.expiration_date,
                    "shelf_location": item_data.shelf_location or item_data.rayon,
                    "tax_rate": tax_rate_value,
                })
            
            # Créer l'approvisionnement
            supply_id = uuid.uuid4()
            supply_number = f"APP-{str(supply_id)[:8].upper()}"
            
            supply = SupplyModel(
                id=supply_id,
                supply_number=supply_number,
                supplier_id=uuid.UUID(supply_data.supplier_id) if supply_data.supplier_id else None,
                total_amount=total_amount,
                is_validated=False,
                delivery_note_number=supply_data.delivery_note_number,
                invoice_number=supply_data.invoice_number,
                purchase_order_ref=supply_data.purchase_order_ref,
                notes=supply_data.notes,
                created_by=employee_code,
                supply_date=supply_data.supply_date or datetime.now(timezone.utc),
                created_at=datetime.now(timezone.utc)
            )
            session.add(supply)
            session.flush()
            
            # Ajouter les items (repère automatique si pas de numéro de lot)
            for idx, item_data in enumerate(items_data, start=1):
                # Gérer selling_price avec fallback sur prix_public_modifie
                selling_price = item_data.get("selling_price") or item_data.get("prix_public_modifie") or 0
                
                # Gérer shelf_location avec fallback sur rayon
                shelf_location = item_data.get("shelf_location") or item_data.get("rayon")
                
                # Gérer tax_rate - la valeur est déjà calculée correctement
                tax_rate = item_data.get("tax_rate", 0)
                
                item = SupplyItemModel(
                    id=uuid.uuid4(),
                    supply_id=supply_id,
                    product_id=uuid.UUID(item_data["product_id"]),
                    product_name=item_data.get("product_name"),
                    quantity=item_data["quantity"],
                    purchase_price=item_data.get("unit_price", item_data.get("purchase_price", 0)),
                    selling_price=selling_price,
                    subtotal=item_data["quantity"] * item_data.get("unit_price", item_data.get("purchase_price", 0)),
                    lot_number=(item_data.get("lot_number") or "").strip() or f"{supply_number}-{idx}",
                    expiration_date=item_data.get("date_peremption") or item_data.get("expiration_date") or item_data.get("expiry_date"),
                    shelf_location=shelf_location,
                    tax_rate=tax_rate
                )
                session.add(item)
            
            session.commit()
            session.refresh(supply)
            
            from services import cloud_sync
            cloud_sync.sync_soon()  # serveur local : l'approvisionnement est visible tout de suite sur le cloud
            return supply_to_dict(supply)
    
    @router.get("")
    def get_supplies(
        status: Optional[str] = None,
        include_items: bool = True,
        current_user: dict = Depends(get_current_user)
    ):
        """Récupérer tous les approvisionnements (include_items=false : sans le détail des lignes)"""
        with get_session() as session:
            query = session.query(SupplyModel).options(joinedload(SupplyModel.supplier))
            if include_items:
                query = query.options(selectinload(SupplyModel.items).joinedload(SupplyItemModel.product))
            
            if status == "pending":
                query = query.filter(SupplyModel.is_validated == False)
            elif status == "validated":
                query = query.filter(SupplyModel.is_validated == True)
            
            supplies = query.order_by(
                SupplyModel.is_validated,
                desc(SupplyModel.created_at)
            ).all()
            
            counts = None if include_items else count_items(session, supplies)
            result = []
            for s in supplies:
                data = supply_to_dict(s, include_items, None if counts is None else counts.get(s.id, 0))
                if s.supplier:
                    data["supplier_name"] = s.supplier.name
                result.append(data)
            
            return result
    
    @router.get("/pending-count")
    def get_pending_supplies_count(current_user: dict = Depends(get_current_user)):
        """Récupérer le nombre d'approvisionnements en attente"""
        with get_session() as session:
            count = session.query(SupplyModel).filter(
                SupplyModel.is_validated == False
            ).count()
            return {"count": count}
    
    @router.get("/{supply_id}")
    def get_supply(supply_id: str, current_user: dict = Depends(get_current_user)):
        """Récupérer un approvisionnement par ID"""
        with get_session() as session:
            supply = session.query(SupplyModel).filter(
                SupplyModel.id == uuid.UUID(supply_id)
            ).first()
            
            if not supply:
                raise HTTPException(status_code=404, detail="Approvisionnement non trouvé")
            
            data = supply_to_dict(supply)
            
            if supply.supplier_id:
                supplier_repo = SupplierRepository()
                supplier = supplier_repo.get_by_id(supply.supplier_id)
                if supplier:
                    data["supplier_name"] = supplier.get("name")
            
            return data
    
    @router.put("/{supply_id}")
    def update_supply(
        supply_id: str,
        supply_data: dict,
        current_user: dict = Depends(require_role(["admin", "pharmacien"]))
    ):
        """Mettre à jour un approvisionnement non validé"""
        with get_session() as session:
            supply = session.query(SupplyModel).filter(
                SupplyModel.id == uuid.UUID(supply_id)
            ).first()
            
            if not supply:
                raise HTTPException(status_code=404, detail="Approvisionnement non trouvé")
            
            if supply.is_validated:
                raise HTTPException(status_code=400, detail="Impossible de modifier un approvisionnement validé")
            
            # Vérifier l'unicité si les numéros changent
            new_supplier_id = supply_data.get("supplier_id") or str(supply.supplier_id) if supply.supplier_id else None
            new_delivery_note = supply_data.get("delivery_note_number")
            new_invoice = supply_data.get("invoice_number")
            
            if new_supplier_id:
                # Vérifier doublon BL
                if new_delivery_note and new_delivery_note != supply.delivery_note_number:
                    existing = session.query(SupplyModel).filter(
                        SupplyModel.supplier_id == uuid.UUID(new_supplier_id),
                        SupplyModel.delivery_note_number == new_delivery_note,
                        SupplyModel.id != uuid.UUID(supply_id)
                    ).first()
                    if existing:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Un approvisionnement avec ce fournisseur et ce BL ({new_delivery_note}) existe déjà"
                        )
                
                # Vérifier doublon Facture
                if new_invoice and new_invoice != supply.invoice_number:
                    existing = session.query(SupplyModel).filter(
                        SupplyModel.supplier_id == uuid.UUID(new_supplier_id),
                        SupplyModel.invoice_number == new_invoice,
                        SupplyModel.id != uuid.UUID(supply_id)
                    ).first()
                    if existing:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Un approvisionnement avec ce fournisseur et cette facture ({new_invoice}) existe déjà"
                        )
            
            # Mettre à jour les champs principaux
            if "supplier_id" in supply_data and supply_data["supplier_id"]:
                supply.supplier_id = uuid.UUID(supply_data["supplier_id"])
            if "delivery_note_number" in supply_data:
                supply.delivery_note_number = supply_data["delivery_note_number"]
            if "invoice_number" in supply_data:
                supply.invoice_number = supply_data["invoice_number"]
            if not supply.supplier_id:
                raise HTTPException(status_code=400, detail="Le fournisseur est obligatoire")
            if not (supply.invoice_number or "").strip():
                raise HTTPException(status_code=400, detail="Le N° facture est obligatoire")
            if "notes" in supply_data:
                supply.notes = supply_data["notes"]
            
            # Mettre à jour les items si fournis
            if "items" in supply_data:
                # Supprimer les anciens items
                session.query(SupplyItemModel).filter(
                    SupplyItemModel.supply_id == uuid.UUID(supply_id)
                ).delete()
                
                # Créer les nouveaux items
                total_amount = 0
                for idx, item_data in enumerate(supply_data["items"], start=1):
                    line_product = session.query(Product).filter(Product.id == uuid.UUID(item_data["product_id"])).first()
                    item_data["quantity"] = received_quantity(item_data.get("quantity"), item_data.get("product_name") or "une ligne",
                                                              line_product is not None and line_product.sold_by_weight)
                    subtotal = item_data["quantity"] * item_data.get("unit_price", item_data.get("purchase_price", 0))
                    total_amount += subtotal
                    
                    expiration = item_data.get("date_peremption") or item_data.get("expiration_date")
                    if not expiration:
                        raise HTTPException(status_code=400, detail=f"Date de péremption obligatoire pour {item_data.get('product_name') or item_data['product_id']}")
                    
                    # Prix public : saisi, sinon prix actuel du produit, sinon cession × coefficient catégorie
                    selling_price = item_data.get("selling_price") or item_data.get("prix_public_modifie")
                    if not selling_price or selling_price <= 0:
                        prod = session.query(Product).filter(Product.id == uuid.UUID(item_data["product_id"])).first()
                        coef = prod.category.markup_coefficient if prod is not None and prod.category is not None else None
                        selling_price = default_selling_price(item_data.get("unit_price", item_data.get("purchase_price", 0)), prod.price if prod else None, coef)
                    
                    # Gérer shelf_location avec fallback sur rayon
                    shelf_location = item_data.get("shelf_location") or item_data.get("rayon")
                    
                    
                    # Gérer tax_rate - vérifier tous les noms possibles (sans exiger != 0)
                    tax_rate = 0
                    if item_data.get("tva_rate") is not None:
                        tax_rate = float(item_data.get("tva_rate"))
                    elif item_data.get("tva") is not None:
                        tax_rate = float(item_data.get("tva"))
                    elif item_data.get("tax_rate") is not None:
                        tax_rate = float(item_data.get("tax_rate"))
                    
                    item = SupplyItemModel(
                        id=uuid.uuid4(),
                        supply_id=uuid.UUID(supply_id),
                        product_id=uuid.UUID(item_data["product_id"]),
                        product_name=item_data.get("product_name"),
                        quantity=item_data["quantity"],
                        purchase_price=item_data.get("unit_price", item_data.get("purchase_price", 0)),
                        selling_price=selling_price,
                        subtotal=subtotal,
                        lot_number=(item_data.get("lot_number") or "").strip() or f"{supply.supply_number}-{idx}",
                        expiration_date=expiration,
                        shelf_location=shelf_location,
                        tax_rate=tax_rate
                    )
                    session.add(item)
                
                supply.total_amount = total_amount
                supply.updated_at = datetime.now(timezone.utc)  # les lignes remontent avec leur approvisionnement
            
            session.commit()
            from services import cloud_sync
            cloud_sync.sync_soon()  # serveur local : changement visible tout de suite sur le cloud
            session.refresh(supply)
            
            return supply_to_dict(supply)

    @router.put("/{supply_id}/correct")
    def correct_validated_supply(
        supply_id: str,
        supply_data: dict,
        current_user: dict = Depends(require_role(["admin"]))
    ):
        """Corriger un approvisionnement validé (admin) : stock, prix, dette fournisseur recalculés par différence"""
        from database.models_tenant import SupplierDebt, DebtStatus, StockMovement, StockMovementType
        
        reason = (supply_data.get("correction_reason") or "").strip()
        if not reason:
            raise HTTPException(status_code=400, detail="Le motif de correction est obligatoire")
        new_items = supply_data.get("items") or []
        if not new_items:
            raise HTTPException(status_code=400, detail="Un approvisionnement doit contenir au moins une ligne")
        employee_code = current_user.get("employee_code", "N/A")
        now = datetime.now(timezone.utc)
        
        with get_session() as session:
            supply = session.query(SupplyModel).filter(
                SupplyModel.id == uuid.UUID(supply_id)
            ).with_for_update().first()
            if not supply:
                raise HTTPException(status_code=404, detail="Approvisionnement non trouvé")
            if not supply.is_validated:
                raise HTTPException(status_code=400, detail="Cet approvisionnement n'est pas validé : utilisez la modification normale")
            
            # --- En-tête ---
            new_supplier_id = supply_data.get("supplier_id") or (str(supply.supplier_id) if supply.supplier_id else None)
            if not new_supplier_id:
                raise HTTPException(status_code=400, detail="Le fournisseur est obligatoire")
            new_invoice = (supply_data.get("invoice_number") if "invoice_number" in supply_data else supply.invoice_number) or ""
            if not new_invoice.strip():
                raise HTTPException(status_code=400, detail="Le N° facture est obligatoire")
            new_delivery_note = supply_data.get("delivery_note_number") if "delivery_note_number" in supply_data else supply.delivery_note_number
            for field, value, label in (("invoice_number", new_invoice, "cette facture"), ("delivery_note_number", new_delivery_note, "ce BL")):
                if value:
                    dup = session.query(SupplyModel).filter(
                        SupplyModel.supplier_id == uuid.UUID(new_supplier_id),
                        getattr(SupplyModel, field) == value,
                        SupplyModel.id != supply.id
                    ).first()
                    if dup:
                        raise HTTPException(status_code=400, detail=f"Un approvisionnement avec ce fournisseur et {label} ({value}) existe déjà")
            supply.supplier_id = uuid.UUID(new_supplier_id)
            supply.invoice_number = new_invoice
            supply.delivery_note_number = new_delivery_note
            if "purchase_order_ref" in supply_data:
                supply.purchase_order_ref = supply_data.get("purchase_order_ref")
            if supply_data.get("supply_date"):
                supply.supply_date = datetime.fromisoformat(str(supply_data["supply_date"])[:10]).date()
            
            # --- Lignes : rapprochement par id ---
            old_items = {str(i.id): i for i in supply.items}
            old_qty_by_product = {}
            for i in supply.items:
                old_qty_by_product[i.product_id] = to_qty(old_qty_by_product.get(i.product_id, 0) + i.quantity)
            
            kept_ids = set()
            new_qty_by_product = {}
            price_updates = {}  # product_id -> (old_item or None, purchase, selling)
            total_amount = 0.0
            next_idx = len(supply.items)
            for idx, item_data in enumerate(new_items, start=1):
                unit_price = float(item_data.get("unit_price", item_data.get("purchase_price", 0)) or 0)
                expiration = item_data.get("date_peremption") or item_data.get("expiration_date")
                if not expiration:
                    raise HTTPException(status_code=400, detail=f"Date de péremption obligatoire pour {item_data.get('product_name') or item_data['product_id']}")
                product_id = uuid.UUID(item_data["product_id"])
                prod = session.query(Product).filter(Product.id == product_id).first()
                if not prod:
                    raise HTTPException(status_code=400, detail=f"Produit {item_data['product_id']} non trouvé")
                quantity = received_quantity(item_data.get("quantity"), prod.name, prod.sold_by_weight)
                
                old = old_items.get(str(item_data.get("id") or ""))
                selling = item_data.get("selling_price") or item_data.get("prix_public_modifie")
                if not selling or selling <= 0:
                    if old is not None and old.product_id == product_id:
                        selling = old.selling_price
                    else:
                        coef = prod.category.markup_coefficient if prod.category is not None else None
                        selling = default_selling_price(unit_price, prod.price, coef)
                selling = float(selling)
                
                tax_rate = 0.0
                for key in ("tva_rate", "tva", "tax_rate"):
                    if item_data.get(key) is not None:
                        tax_rate = float(item_data.get(key))
                        break
                subtotal = unit_price * quantity
                total_amount += subtotal
                shelf_location = item_data.get("shelf_location") or item_data.get("rayon")
                
                # Prix : appliqué au produit si la ligne est nouvelle ou si un prix a changé (comparé AVANT mise à jour de la ligne)
                changed = old is None or old.product_id != product_id or float(old.purchase_price or 0) != unit_price or float(old.selling_price or 0) != selling
                
                if old is not None:
                    kept_ids.add(str(old.id))
                    lot_number = (item_data.get("lot_number") or "").strip() or old.lot_number or f"{supply.supply_number}-{idx}"
                    old.product_id = product_id
                    old.product_name = item_data.get("product_name") or prod.name
                    old.quantity = quantity
                    old.purchase_price = unit_price
                    old.selling_price = selling
                    old.subtotal = subtotal
                    old.lot_number = lot_number
                    old.expiration_date = expiration
                    old.shelf_location = shelf_location
                    old.tax_rate = tax_rate
                else:
                    next_idx += 1
                    session.add(SupplyItemModel(
                        id=uuid.uuid4(), supply_id=supply.id, product_id=product_id,
                        product_name=item_data.get("product_name") or prod.name,
                        quantity=quantity, purchase_price=unit_price, selling_price=selling, subtotal=subtotal,
                        lot_number=(item_data.get("lot_number") or "").strip() or f"{supply.supply_number}-{next_idx}",
                        expiration_date=expiration, shelf_location=shelf_location, tax_rate=tax_rate,
                    ))
                new_qty_by_product[product_id] = to_qty(new_qty_by_product.get(product_id, 0) + quantity)
                
                if changed:
                    price_updates[product_id] = (prod, unit_price, selling)
            
            # Lignes supprimées
            for item_id, old in old_items.items():
                if item_id not in kept_ids:
                    session.delete(old)
            
            # --- Stock par différence, refus si déjà vendu ---
            movements = []
            for product_id in set(old_qty_by_product) | set(new_qty_by_product):
                delta = to_qty(new_qty_by_product.get(product_id, 0) - old_qty_by_product.get(product_id, 0))
                if delta == 0:
                    continue
                prod = session.query(Product).filter(Product.id == product_id).with_for_update().first()
                current_stock = to_qty(prod.stock or 0)
                if current_stock + delta < 0:
                    sold = to_qty(old_qty_by_product.get(product_id, 0) - current_stock)
                    raise HTTPException(
                        status_code=400,
                        detail=(f"{prod.name} : stock actuel {fmt_qty(current_stock)}, impossible de retirer {fmt_qty(abs(delta))} unité(s) "
                                f"({fmt_qty(max(sold, 0))} déjà vendue(s) ou sortie(s) sur cet approvisionnement). "
                                f"Quantité totale minimale pour ce produit : {fmt_qty(max(sold, 0))}")
                    )
                prod.stock = to_qty(current_stock + delta)
                movements.append(StockMovement(
                    id=uuid.uuid4(), product_id=product_id,
                    movement_type=StockMovementType.ADJUSTMENT, quantity=delta, stock_after=prod.stock,
                    reference_type="supply_correction", reference_id=supply.id, agent_code=employee_code,
                    reason=f"Correction appro {supply.supply_number} : {reason}",
                    validation_status="validated", validated_by=employee_code, validated_at=now,
                ))
            for m in movements:
                session.add(m)
            
            # --- Prix ---
            for product_id, (prod, purchase, selling) in price_updates.items():
                record_price_change(
                    session, prod, purchase if purchase > 0 else None, selling if selling > 0 else None,
                    "supply", employee_code, reference_type="supply_correction", reference_id=supply.id,
                    notes=f"Correction appro {supply.supply_number} : {reason}",
                )
                if purchase > 0:
                    prod.purchase_price = purchase
                if selling > 0:
                    prod.price = selling
                    session.flush()
                    align_lot_selling_price(session, product_id, selling)
            
            # --- Dette fournisseur ---
            old_total = float(supply.total_amount or 0)
            supply.total_amount = total_amount
            debt = session.query(SupplierDebt).filter(SupplierDebt.supply_id == supply.id).first()
            if debt is not None:
                paid = float(debt.original_amount or 0) - float(debt.remaining_amount or 0)
                debt.supplier_id = supply.supplier_id
                debt.original_amount = total_amount
                debt.remaining_amount = max(total_amount - paid, 0)
                if debt.remaining_amount <= 0:
                    debt.status = DebtStatus.PAID
                elif paid > 0:
                    debt.status = DebtStatus.PARTIAL
                else:
                    debt.status = DebtStatus.PENDING
                if abs(total_amount - old_total) > 0.009:
                    debt.notes = f"{debt.notes or ''}\n[Correction {now.strftime('%d/%m/%Y %H:%M')} par {employee_code}] montant {old_total:.0f} → {total_amount:.0f} : {reason}".strip()
                debt.updated_at = now
            elif total_amount > 0:
                session.add(SupplierDebt(
                    id=uuid.uuid4(), supplier_id=supply.supplier_id, supply_id=supply.id,
                    original_amount=total_amount, remaining_amount=total_amount, status=DebtStatus.PENDING,
                    due_date=(now + timedelta(days=30)).date(), payments=[],
                    notes=f"Créée lors de la correction de l'appro {supply.supply_number} : {reason}",
                    created_at=now, updated_at=now,
                ))
            
            # --- Trace sur l'approvisionnement ---
            base_notes = supply_data.get("notes") if "notes" in supply_data else supply.notes
            supply.notes = f"{(base_notes or '').rstrip()}\n[Correction {now.strftime('%d/%m/%Y %H:%M')} par {employee_code}] {reason}".strip()
            
            session.commit()
            from services import cloud_sync
            cloud_sync.sync_soon()  # serveur local : changement visible tout de suite sur le cloud
            session.refresh(supply)
            result = supply_to_dict(supply)
            result["stock_adjustments"] = [{"product_id": str(m.product_id), "quantity": m.quantity, "stock_after": m.stock_after} for m in movements]
            result["price_updates"] = len(price_updates)
            return result

    @router.post("/{supply_id}/validate")
    def validate_supply(
        supply_id: str,
        current_user: dict = Depends(require_role(["admin", "pharmacien"]))
    ):
        """Valider un approvisionnement et mettre à jour les stocks"""
        employee_code = current_user.get("employee_code", "N/A")
        
        with get_session() as session:
            supply = session.query(SupplyModel).filter(
                SupplyModel.id == uuid.UUID(supply_id)
            ).first()
            
            if not supply:
                raise HTTPException(status_code=404, detail="Approvisionnement non trouvé")
            
            if supply.is_validated:
                raise HTTPException(status_code=400, detail="Approvisionnement déjà validé")
            
            # Verrou sur l'approvisionnement : empêche une double validation concurrente
            supply = session.query(SupplyModel).filter(
                SupplyModel.id == supply.id, SupplyModel.is_validated == False  # noqa: E712
            ).with_for_update().first()
            if not supply:
                raise HTTPException(status_code=400, detail="Approvisionnement déjà validé")
            
            # Stocks et prix mis à jour dans la même transaction (incrément SQL atomique)
            for item in supply.items:
                if (item.purchase_price and item.purchase_price > 0) or (item.selling_price and item.selling_price > 0):
                    prod = session.query(ProductModel).filter(ProductModel.id == item.product_id).first()
                    if prod:
                        record_price_change(
                            session, prod,
                            item.purchase_price if item.purchase_price and item.purchase_price > 0 else None,
                            item.selling_price if item.selling_price and item.selling_price > 0 else None,
                            "supply", employee_code, reference_type="supply", reference_id=supply.id,
                            notes=f"Approvisionnement {supply.supply_number or ''}".strip(),
                        )
                update_data = {ProductModel.stock: func.coalesce(ProductModel.stock, 0) + to_qty(item.quantity)}
                if item.purchase_price and item.purchase_price > 0:
                    update_data[ProductModel.purchase_price] = item.purchase_price
                if item.selling_price and item.selling_price > 0:
                    update_data[ProductModel.price] = item.selling_price
                    # Tous les lots du produit alignés sur le nouveau prix public
                    align_lot_selling_price(session, item.product_id, item.selling_price)
                session.query(ProductModel).filter(ProductModel.id == item.product_id).update(
                    update_data, synchronize_session=False
                )
                stock_after = session.query(ProductModel.stock).filter(ProductModel.id == item.product_id).scalar() or 0
                session.add(StockMovement(
                    id=uuid.uuid4(), product_id=item.product_id,
                    movement_type=StockMovementType.IN, quantity=to_qty(item.quantity), stock_after=stock_after,
                    reference_type="supply", reference_id=supply.id, agent_code=employee_code,
                    reason=f"Appro {supply.supply_number or ''}".strip() + (f" - Lot {item.lot_number}" if item.lot_number else ""),
                    validation_status="validated", validated_by=employee_code, validated_at=datetime.now(timezone.utc),
                ))
            
            # Marquer comme validé
            supply.is_validated = True
            supply.validated_at = datetime.now(timezone.utc)
            supply.validated_by = employee_code
            
            # Créer une dette fournisseur si le fournisseur est défini
            supplier_debt_created = False
            if supply.supplier_id and supply.total_amount > 0:
                from database.models_tenant import SupplierDebt, DebtStatus
                
                # Calculer la date d'échéance (30 jours par défaut)
                due_date = (datetime.now(timezone.utc) + timedelta(days=30)).date()
                
                supplier_debt = SupplierDebt(
                    id=uuid.uuid4(),
                    supplier_id=supply.supplier_id,
                    supply_id=supply.id,
                    original_amount=supply.total_amount,
                    remaining_amount=supply.total_amount,
                    status=DebtStatus.PENDING,
                    due_date=due_date,
                    payments=[],
                    notes=f"Créée automatiquement lors de la validation de l'appro {supply.supply_number}",
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                session.add(supplier_debt)
                supplier_debt_created = True
            
            session.commit()
            from services import cloud_sync
            cloud_sync.sync_soon()  # serveur local : changement visible tout de suite sur le cloud
            
            return {
                "message": "Approvisionnement validé",
                "supply_id": supply_id,
                "items_count": len(supply.items),
                "supplier_debt_created": supplier_debt_created
            }
    
    @router.delete("/{supply_id}")
    def delete_supply(
        supply_id: str,
        current_user: dict = Depends(require_role(["admin"]))
    ):
        """Supprimer un approvisionnement (admin seulement, non validé uniquement)"""
        with get_session() as session:
            supply = session.query(SupplyModel).filter(
                SupplyModel.id == uuid.UUID(supply_id)
            ).first()
            
            if not supply:
                raise HTTPException(status_code=404, detail="Approvisionnement non trouvé")
            
            if supply.is_validated:
                raise HTTPException(status_code=400, detail="Impossible de supprimer un approvisionnement validé")
            
            # Supprimer les items d'abord
            session.query(SupplyItemModel).filter(
                SupplyItemModel.supply_id == uuid.UUID(supply_id)
            ).delete()
            
            session.delete(supply)
            session.commit()
            
            return {"message": "Approvisionnement supprimé", "id": supply_id}

