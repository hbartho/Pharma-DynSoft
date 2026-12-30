"""
Routes - PostgreSQL Implementation
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from auth import get_current_user
from models.settings import SettingsUpdate
import os

DATABASE_TYPE = os.environ.get("DATABASE_TYPE", "postgresql")
from database.tenant_context import FORCED_SCHEMA, get_current_tenant, set_current_tenant


router = APIRouter(prefix="/settings", tags=["Settings"])

if DATABASE_TYPE == "postgresql":
    # ============ PostgreSQL Implementation ============
    from database.repositories import SettingsRepository

    DEFAULT_VALUATION = "weighted_average"

    async def settings_user(commerce: str = "", current_user: dict = Depends(get_current_user)):
        """Le super-admin n'a pas de commerce : celui du serveur local, ou sur le cloud celui passé en paramètre."""
        if current_user["role"] == "super_admin" and not FORCED_SCHEMA:
            await run_in_threadpool(_check_commerce, commerce)
            set_current_tenant(commerce)
        return current_user

    def _check_commerce(commerce: str):
        from database.config import db_manager
        from database.models_master import Tenant
        if not commerce:
            raise HTTPException(status_code=403, detail="Compte plateforme : choisissez d'abord un commerce")
        with db_manager.get_master_session() as session:
            if not session.query(Tenant.id).filter(Tenant.slug == commerce).first():
                raise HTTPException(status_code=404, detail="Commerce introuvable")

    @router.get("/public")
    def get_public_settings():
        """Get public settings - No authentication required"""
        repo = SettingsRepository()
        settings = repo.get_all()
        return {
            "pharmacy_name": settings.get("pharmacy_name", "DynPharma"),
            "currency": settings.get("currency", "GNF")
        }
    
    @router.get("/agencies")
    def get_all_agencies(current_user: dict = Depends(get_current_user)):
        """Get all available agencies (authentification requise)"""
        repo = SettingsRepository()
        settings = repo.get_all()
        
        # Récupérer le nom de la pharmacie - utiliser une valeur par défaut si vide
        pharmacy_name = settings.get("pharmacy_name", "").strip()
        if not pharmacy_name:
            pharmacy_name = "DynPharma"
        
        # Pour PostgreSQL multi-tenant, chaque base = une agence
        return [{
            "tenant_id": get_current_tenant(),
            "pharmacy_name": pharmacy_name,
            "currency": settings.get("currency", "GNF")
        }]
    
    @router.get("")
    def get_settings(current_user: dict = Depends(settings_user)):
        """Get application settings"""
        repo = SettingsRepository()
        settings = repo.get_all()
        
        # Ajouter les valeurs par défaut
        defaults = {
            "currency": "GNF",
            "stock_valuation_method": DEFAULT_VALUATION,
            "low_stock_threshold": 10,
            "expiration_alert_days": 30,
            "shift_max_duration": 12,
            "pending_sale_expiration_hours": 24,
            "timezone": "Africa/Conakry",
            "debt_overdue_days": 90,
            "pharmacy_address": "",
            "pharmacy_phone": "",
            "receipt_footer": "Merci de votre visite",
            "receipt_print_prompt": True,
        }
        
        for key, default in defaults.items():
            if key not in settings:
                settings[key] = default
        
        return settings
    
    @router.put("")
    def update_settings(settings_data: SettingsUpdate, current_user: dict = Depends(settings_user)):
        """Paramètres du commerce (admin) ; la méthode de valorisation du stock ne change que par le super-admin."""
        if current_user["role"] not in ("admin", "super_admin"):
            raise HTTPException(status_code=403, detail="Permission denied. Required role: admin")
        repo = SettingsRepository()
        update_data = {k: v for k, v in settings_data.model_dump().items() if v is not None}
        if current_user["role"] == "super_admin":
            from database.directory import is_mirror_tenant
            if not FORCED_SCHEMA and is_mirror_tenant(get_current_tenant()):
                raise HTTPException(status_code=423, detail="MIRROR_READONLY: modifiez ces paramètres sur le serveur local de ce commerce.")
        else:
            method = update_data.pop("stock_valuation_method", None)
            if method is not None and method != repo.get("stock_valuation_method", DEFAULT_VALUATION):
                raise HTTPException(status_code=403, detail="La méthode de valorisation du stock est réservée au super-admin DynSoft")
        if "opening_hours" in update_data:
            from services.opening_hours import clean_hours
            try:
                update_data["opening_hours"] = clean_hours(update_data["opening_hours"])
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e))
        
        for key, value in update_data.items():
            repo.set(key, value)
        
        return repo.get_all()
