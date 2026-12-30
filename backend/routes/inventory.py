from database.tenant_context import get_current_tenant
"""
Inventory Routes - PostgreSQL Implementation with Database Persistence
"""
from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional
from datetime import datetime, timezone
import uuid

from auth import get_current_user, require_role
from models.inventory import (
    InventorySessionCreate, 
    InventoryItemUpdate,
    InventoryValidation
)

router = APIRouter(prefix="/inventory", tags=["Inventory"])

# PostgreSQL Implementation
from database.config import db_manager, USE_SUPABASE
from database.models_tenant import (
    Product, StockMovement as StockMovementModel, 
    StockMovementType, InventorySession as InventorySessionModel,
    InventoryItem as InventoryItemModel
)
from database.repositories import ProductRepository, CategoryRepository
from services.quantities import fmt_qty, num_qty, to_qty
from sqlalchemy import desc, func

def get_session():
    if USE_SUPABASE:
        return db_manager.get_tenant_session(get_current_tenant())
    return db_manager.get_tenant_session(get_current_tenant())


# Un seul inventaire ouvert à la fois : en cours de comptage, ou validé par un pharmacien et en attente de l'administrateur
OPEN_STATUSES = ('in_progress', 'pending')


def lock_session(db_session, session_id: str) -> InventorySessionModel:
    """Verrouille la session avant tout changement : comptage, envoi, validation et annulation passent l'un après l'autre"""
    session = db_session.query(InventorySessionModel).filter(
        InventorySessionModel.id == uuid.UUID(session_id)
    ).with_for_update().populate_existing().first()
    if not session:
        raise HTTPException(status_code=404, detail="Session non trouvée")
    return session


def ensure_editable(session: InventorySessionModel, current_user: dict):
    """En attente de validation, seul l'administrateur peut encore agir"""
    if session.status == 'pending' and current_user.get('role') != 'admin':
        raise HTTPException(status_code=403, detail="Cet inventaire attend la décision de l'administrateur")
    if session.status not in OPEN_STATUSES:
        raise HTTPException(status_code=400, detail="Cette session n'est plus modifiable")


def session_to_dict(session: InventorySessionModel, include_items: bool = True) -> dict:
    """Convertir une session en dictionnaire"""
    result = {
        "id": str(session.id),
        "name": session.name,
        "status": session.status,
        "stats": {
            "total_items": session.total_items,
            "counted_items": session.counted_items,
            "items_with_discrepancy": session.items_with_discrepancy,
            "total_discrepancy_value": session.total_discrepancy_value or 0
        },
        # Recalculé : les colonnes de la session sont entières, pas les quantités vendues au poids
        "total_positive_discrepancy": num_qty(sum(i.discrepancy for i in session.items if i.actual_quantity is not None and (i.discrepancy or 0) > 0)),
        "total_negative_discrepancy": num_qty(-sum(i.discrepancy for i in session.items if i.actual_quantity is not None and (i.discrepancy or 0) < 0)),
        "products_with_discrepancy": session.items_with_discrepancy or 0,
        "validated_at": session.validated_at.isoformat() if session.validated_at else None,
        "validated_by": session.validated_by,
        "validation_notes": session.validation_notes,
        "adjustments_applied": session.adjustments_applied,
        "created_by": session.created_by,
        "created_at": session.created_at.isoformat() if session.created_at else None
    }
    
    if include_items and session.items:
        result["items"] = [item_to_dict(item) for item in session.items]
    
    return result


def item_to_dict(item: InventoryItemModel) -> dict:
    """Convertir un item en dictionnaire"""
    return {
        "id": str(item.id),
        "product_id": str(item.product_id),
        "product_name": item.product_name,
        "product_code": item.product_code,
        "category_name": item.category_name,
        "theoretical_quantity": item.theoretical_quantity,
        "original_theoretical_quantity": item.original_theoretical_quantity,
        "actual_quantity": item.actual_quantity,
        "discrepancy": item.discrepancy,
        "unit_cost": item.unit_cost,
        "discrepancy_value": item.discrepancy_value,
        "notes": item.notes,
        "theoretical_movement_note": item.theoretical_movement_note,
        "counted_at": item.counted_at.isoformat() if item.counted_at else None
    }


def is_prefilled(item: InventoryItemModel) -> bool:
    """Stock réel mis à 0 par défaut (stock théorique nul), que personne n'a encore saisi : pas d'heure de comptage"""
    return item.counted_at is None and item.actual_quantity == 0


def is_waiting(item: InventoryItemModel) -> bool:
    return item.actual_quantity is None or is_prefilled(item)


def apply_default_count(item: InventoryItemModel):
    """Stock théorique nul : stock réel à 0 par défaut. Si du stock est entré depuis, l'article redevient à compter."""
    if item.actual_quantity is None and item.theoretical_quantity == 0:
        item.actual_quantity = item.discrepancy = item.discrepancy_value = 0
    elif is_prefilled(item) and item.theoretical_quantity != 0:
        item.actual_quantity = item.discrepancy = item.discrepancy_value = None


def lock_waiting_items(db_session, items: list) -> list:
    """Verrouille et relit ces articles : un comptage enregistré entre-temps n'est pas écrasé"""
    if not items:
        return []
    locked = db_session.query(InventoryItemModel).filter(
        InventoryItemModel.id.in_([i.id for i in items])
    ).order_by(InventoryItemModel.id).with_for_update().populate_existing().all()
    return [i for i in locked if is_waiting(i)]


def update_theoretical_quantities(db_session, session: InventorySessionModel):
    """Suit le stock des articles pas encore comptés. Un article compté garde son écart, constaté au moment du comptage :
    les ventes et réceptions faites ensuite ne le changent pas."""
    if session.status != 'in_progress':
        return
    
    waiting = [i for i in session.items if is_waiting(i)]
    stocks = dict(db_session.query(Product.id, Product.stock).filter(Product.id.in_([i.product_id for i in waiting])).all()) if waiting else {}
    stocks = {pid: to_qty(stock or 0) for pid, stock in stocks.items()}
    outdated = [
        i for i in waiting if i.product_id in stocks
        and (stocks[i.product_id] != i.theoretical_quantity or (i.actual_quantity is None) == (stocks[i.product_id] == 0))
    ]
    if not outdated:
        return
    # L'inventaire a pu être envoyé ou clôturé entre-temps : ses quantités ne bougent plus
    if lock_session(db_session, str(session.id)).status != 'in_progress':
        return
    
    for item in lock_waiting_items(db_session, outdated):
        current_stock = stocks[item.product_id]
        diff = to_qty(current_stock - (item.original_theoretical_quantity or 0))
        if current_stock != item.theoretical_quantity:
            item.theoretical_quantity = current_stock
            item.theoretical_movement_note = f"Stock modifié: {fmt_qty(abs(diff))} {'entrées' if diff > 0 else 'sorties'}" if diff else None
        apply_default_count(item)
    
    recalculate_session_stats(db_session, session)


def recalculate_session_stats(db_session, session: InventorySessionModel):
    """Recalculer les statistiques de la session"""
    counted = 0
    with_discrepancy = 0
    positive_disc = 0
    negative_disc = 0
    total_value = 0
    
    for item in session.items:
        if item.actual_quantity is not None:
            counted += 1
            if item.discrepancy and item.discrepancy != 0:
                with_discrepancy += 1
                if item.discrepancy > 0:
                    positive_disc += item.discrepancy
                else:
                    negative_disc += abs(item.discrepancy)
                total_value += item.discrepancy_value or 0
    
    session.counted_items = counted
    session.items_with_discrepancy = with_discrepancy
    session.total_positive_discrepancy = round(positive_disc)
    session.total_negative_discrepancy = round(negative_disc)
    session.total_discrepancy_value = total_value
    
    db_session.commit()


@router.get("/movements")
def get_stock_movements(
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
    product_id: Optional[str] = None,
    current_user: dict = Depends(get_current_user)
):
    """Récupérer les mouvements de stock"""
    with get_session() as db_session:
        query = db_session.query(StockMovementModel).order_by(desc(StockMovementModel.created_at))
        
        if product_id:
            try:
                query = query.filter(StockMovementModel.product_id == uuid.UUID(product_id))
            except ValueError:
                pass
        
        total = query.count()
        movements = query.offset(skip).limit(limit).all()
        
        return {
            "items": [
                {
                    "id": str(m.id),
                    "product_id": str(m.product_id),
                    "movement_type": m.movement_type.value if m.movement_type else None,
                    "quantity": m.quantity,
                    "stock_after": m.stock_after,
                    "reference_type": m.reference_type,
                    "reference_id": str(m.reference_id) if m.reference_id else None,
                    "reason": m.reason,
                    "agent_code": m.agent_code,
                    "created_at": m.created_at.isoformat() if m.created_at else None
                }
                for m in movements
            ],
            "total": total,
            "limit": limit,
            "skip": skip
        }


@router.get("/sessions/active")
def get_active_session(
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Récupérer la session d'inventaire active"""
    with get_session() as db_session:
        session = db_session.query(InventorySessionModel).filter(
            InventorySessionModel.status.in_(OPEN_STATUSES)
        ).first()
        
        if not session:
            return None
        
        update_theoretical_quantities(db_session, session)
        result = session_to_dict(session)
        if session.status == 'pending':
            # Mouvements faits depuis le comptage : montrés à l'administrateur, conservés à la validation
            stocks = dict(db_session.query(Product.id, Product.stock).filter(Product.id.in_([i.product_id for i in session.items])).all())
            theoretical = {str(i.product_id): i.theoretical_quantity or 0 for i in session.items}
            stocks = {str(pid): to_qty(stock or 0) for pid, stock in stocks.items()}
            for item in result.get("items", []):
                if item["product_id"] in stocks:
                    item["moved_since_count"] = to_qty(stocks[item["product_id"]] - theoretical[item["product_id"]])
        return result


@router.get("/sessions/pending-count")
def get_pending_inventory_count(current_user: dict = Depends(require_role(["admin"]))):
    """Nombre d'inventaires qui attendent la validation de l'administrateur (pastille du menu)"""
    with get_session() as db_session:
        return {"count": db_session.query(InventorySessionModel).filter(InventorySessionModel.status == 'pending').count()}


@router.get("/sessions/history")
def get_inventory_history(
    limit: int = Query(20, ge=1, le=100),
    skip: int = Query(0, ge=0),
    year: Optional[int] = Query(None, description="Filtrer par année"),
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Récupérer l'historique des sessions d'inventaire avec pagination et filtre par année"""
    with get_session() as db_session:
        query = db_session.query(InventorySessionModel).filter(
            InventorySessionModel.status.in_(['completed', 'cancelled'])
        )
        
        # Filtre par année
        if year:
            query = query.filter(
                func.extract('year', InventorySessionModel.created_at) == year
            )
        
        # Compter le total
        total = query.count()
        
        # Appliquer pagination et tri
        sessions = query.order_by(desc(InventorySessionModel.created_at)).offset(skip).limit(limit).all()
        
        # Récupérer les années disponibles pour le filtre
        years_query = db_session.query(
            func.distinct(func.extract('year', InventorySessionModel.created_at))
        ).filter(
            InventorySessionModel.status.in_(['completed', 'cancelled'])
        ).all()
        available_years = sorted([int(y[0]) for y in years_query if y[0]], reverse=True)
        
        return {
            "items": [session_to_dict(s, include_items=True) for s in sessions],
            "total": total,
            "limit": limit,
            "skip": skip,
            "has_more": skip + len(sessions) < total,
            "available_years": available_years
        }


@router.post("/sessions")
def create_inventory_session(
    session_data: InventorySessionCreate,
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Créer une nouvelle session d'inventaire"""
    with get_session() as db_session:
        # Vérifier s'il existe déjà une session active
        existing = db_session.query(InventorySessionModel).filter(
            InventorySessionModel.status.in_(OPEN_STATUSES)
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=400, 
                detail="Un inventaire attend la validation de l'administrateur" if existing.status == 'pending' else "Une session d'inventaire est déjà en cours"
            )
        
        product_repo = ProductRepository()
        category_repo = CategoryRepository()
        
        # Récupérer les produits à inventorier
        products = product_repo.get_all()
        
        # Filtrer par catégorie(s) si spécifié
        wanted = set(session_data.category_ids or [])
        if session_data.category_id:
            wanted.add(session_data.category_id)
        if wanted:
            products = [p for p in products if p.get('category_id') in wanted]
        
        if not products:
            raise HTTPException(status_code=400, detail="Aucun produit à inventorier")
        
        # Créer la session
        session_id = uuid.uuid4()
        inventory_session = InventorySessionModel(
            id=session_id,
            name=session_data.name or f"Inventaire du {datetime.now().strftime('%d/%m/%Y')}",
            status='in_progress',
            total_items=len(products),
            counted_items=sum(1 for p in products if not p.get('stock')),
            items_with_discrepancy=0,
            created_by=current_user.get('employee_code', 'N/A')
        )
        db_session.add(inventory_session)
        
        # Créer les items
        for product in products:
            category = category_repo.get_by_id(product.get('category_id')) if product.get('category_id') else None
            unit_cost = product.get('purchase_price') or product.get('unit_price') or 0
            stock = product.get('stock', 0) or 0
            
            item = InventoryItemModel(
                id=uuid.uuid4(),
                session_id=session_id,
                product_id=uuid.UUID(product['id']),
                product_name=product.get('name'),
                product_code=product.get('internal_reference'),
                category_name=category.get('name') if category else None,
                theoretical_quantity=stock,
                original_theoretical_quantity=stock,
                unit_cost=unit_cost
            )
            apply_default_count(item)
            db_session.add(item)
        
        db_session.commit()
        db_session.refresh(inventory_session)
        
        return session_to_dict(inventory_session)


@router.get("/sessions/{session_id}")
def get_inventory_session(
    session_id: str,
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Récupérer une session d'inventaire par ID"""
    with get_session() as db_session:
        session = db_session.query(InventorySessionModel).filter(
            InventorySessionModel.id == uuid.UUID(session_id)
        ).first()
        
        if not session:
            raise HTTPException(status_code=404, detail="Session non trouvée")
        
        if session.status == 'in_progress':
            update_theoretical_quantities(db_session, session)
        
        return session_to_dict(session)


@router.put("/sessions/{session_id}/items/{item_id}")
def update_inventory_item(
    session_id: str,
    item_id: str,
    item_update: InventoryItemUpdate,
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Mettre à jour un item d'inventaire (comptage)"""
    with get_session() as db_session:
        session = lock_session(db_session, session_id)
        ensure_editable(session, current_user)
        
        item = db_session.query(InventoryItemModel).filter(
            InventoryItemModel.id == uuid.UUID(item_id),
            InventoryItemModel.session_id == uuid.UUID(session_id)
        ).with_for_update().first()
        
        if not item:
            raise HTTPException(status_code=404, detail="Item non trouvé")
        
        # Mettre à jour le comptage : l'écart se mesure avec le stock de cet instant
        if item_update.actual_quantity is not None:
            counted = to_qty(item_update.actual_quantity)
            product = db_session.query(Product).filter(Product.id == item.product_id).with_for_update().first()
            if product and not product.sold_by_weight and counted != int(counted):
                raise HTTPException(status_code=400, detail=f"{product.name} se vend à l'unité : la quantité comptée doit être un nombre entier")
        # Même quantité renvoyée (seule la note a changé) : l'écart déjà constaté est conservé
        if item_update.actual_quantity is not None and (counted != item.actual_quantity or is_prefilled(item)):
            # En attente de validation, l'administrateur corrige le comptage déjà fait : le stock théorique de ce moment-là reste la référence
            if session.status == 'in_progress':
                item.theoretical_quantity = to_qty((product.stock if product else 0) or 0)
            item.actual_quantity = counted
            item.discrepancy = to_qty(item.actual_quantity - item.theoretical_quantity)
            item.discrepancy_value = round(item.discrepancy * (item.unit_cost or 0), 2)
            if session.status == 'in_progress' or item.counted_at is None:
                item.counted_at = datetime.now(timezone.utc)
        
        if item_update.note is not None:
            item.notes = item_update.note
        
        db_session.commit()
        
        # Recalculer les stats
        recalculate_session_stats(db_session, session)
        
        return item_to_dict(item)


def submit_for_approval(db_session, session: InventorySessionModel, notes: Optional[str]) -> dict:
    """Fige le comptage du pharmacien ; le stock ne changera qu'à la validation de l'administrateur"""
    session_id = str(session.id)
    update_theoretical_quantities(db_session, session)
    session = lock_session(db_session, session_id)  # la mise à jour ci-dessus a pu libérer le verrou
    if session.status != 'in_progress':
        raise HTTPException(status_code=400, detail="Cette session n'est plus modifiable")
    remaining = sum(1 for i in session.items if i.actual_quantity is None)
    if remaining:
        raise HTTPException(status_code=400, detail=f"Il reste {remaining} produit(s) à compter avant l'envoi à l'administrateur")
    now = datetime.now(timezone.utc)
    for item in session.items:
        item.counted_at = item.counted_at or now  # les 0 par défaut sont confirmés par l'envoi
    session.status = 'pending'
    session.validation_notes = notes
    db_session.commit()
    return {"message": "Inventaire envoyé à l'administrateur", "status": "pending", "session_id": session_id, "adjustments_count": 0, "adjustments": []}


@router.post("/sessions/{session_id}/validate")
def validate_inventory_session(
    session_id: str,
    validation: InventoryValidation,
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Administrateur : applique les écarts et clôture. Pharmacien : met l'inventaire en attente de l'administrateur, sans toucher au stock."""
    with get_session() as db_session:
        session = lock_session(db_session, session_id)
        ensure_editable(session, current_user)
        
        if current_user.get('role') != 'admin':
            return submit_for_approval(db_session, session, validation.validation_notes)
        
        adjustments = []
        
        if validation.apply_adjustments:
            counted = [i.product_id for i in session.items if i.actual_quantity is not None and i.discrepancy]
            products = {p.id: p for p in db_session.query(Product).filter(Product.id.in_(counted)).order_by(Product.id).with_for_update()}
            for item in session.items:
                if item.actual_quantity is not None and item.discrepancy:
                    # L'écart constaté au comptage est appliqué au stock actuel : les mouvements faits depuis sont conservés
                    product = products.get(item.product_id)
                    if product is None:
                        continue
                    old_stock = to_qty(product.stock or 0)
                    new_stock = to_qty(max(0.0, old_stock + item.discrepancy))
                    product.stock = new_stock
                    
                    # Créer mouvement de stock
                    adjustment_type = "Excédent" if item.discrepancy > 0 else "Manque"
                    justification = item.notes or 'Non spécifié'
                    
                    movement = StockMovementModel(
                        id=uuid.uuid4(),
                        product_id=item.product_id,
                        movement_type=StockMovementType.ADJUSTMENT,
                        quantity=to_qty(new_stock - old_stock),
                        stock_after=new_stock,
                        reference_type="inventory",
                        reference_id=uuid.UUID(session_id),
                        agent_code=current_user.get('employee_code', 'N/A'),
                        reason=f"[{adjustment_type}] {justification} | Au comptage : {fmt_qty(item.theoretical_quantity)} théorique, {fmt_qty(item.actual_quantity)} compté | Stock : {fmt_qty(old_stock)} → {fmt_qty(new_stock)}"
                    )
                    db_session.add(movement)
                    
                    adjustments.append({
                        "product_id": str(item.product_id),
                        "product_name": item.product_name,
                        "old_stock": old_stock,
                        "new_stock": new_stock,
                        "adjustment": item.discrepancy,
                        "justification": justification
                    })
        
        # Mettre à jour la session
        session.status = 'completed'
        session.validated_at = datetime.now(timezone.utc)
        session.validated_by = current_user.get('employee_code', 'N/A')
        # Sans note de l'administrateur, celle laissée par le pharmacien est gardée
        session.validation_notes = validation.validation_notes or session.validation_notes
        session.adjustments_applied = validation.apply_adjustments
        
        db_session.commit()
        
        return {
            "message": "Session d'inventaire validée",
            "status": "completed",
            "session_id": session_id,
            "adjustments_count": len(adjustments),
            "adjustments": adjustments
        }


@router.delete("/sessions/{session_id}")
def cancel_inventory_session(
    session_id: str,
    current_user: dict = Depends(require_role(["admin"]))
):
    """Annuler une session d'inventaire"""
    with get_session() as db_session:
        session = lock_session(db_session, session_id)
        
        if session.status not in OPEN_STATUSES:
            raise HTTPException(status_code=400, detail="Seuls les inventaires en cours ou en attente peuvent être annulés")
        
        session.status = 'cancelled'
        db_session.commit()
        
        return {"message": "Session annulée", "session_id": session_id}


@router.post("/sessions/{session_id}/refresh-theoretical")
def refresh_theoretical_stock(
    session_id: str,
    current_user: dict = Depends(require_role(["admin", "pharmacien"]))
):
    """Recalculer tous les stocks théoriques depuis le stock actuel"""
    with get_session() as db_session:
        session = lock_session(db_session, session_id)
        
        if session.status != 'in_progress':
            raise HTTPException(status_code=400, detail="Cette session n'est plus modifiable")
        
        # Articles non comptés seulement : l'écart d'un article compté date de son comptage
        waiting = lock_waiting_items(db_session, [i for i in session.items if is_waiting(i)])
        stocks = dict(db_session.query(Product.id, Product.stock).filter(Product.id.in_([i.product_id for i in waiting])).all()) if waiting else {}
        updated_count = 0
        for item in waiting:
            if item.product_id in stocks:
                item.theoretical_quantity = item.original_theoretical_quantity = to_qty(stocks[item.product_id] or 0)
                item.theoretical_movement_note = None
                apply_default_count(item)
                updated_count += 1
        
        db_session.commit()
        recalculate_session_stats(db_session, session)
        
        return {
            "message": f"{updated_count} stocks théoriques recalculés",
            "session_id": session_id
        }
