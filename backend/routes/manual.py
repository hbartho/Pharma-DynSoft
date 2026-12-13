import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from auth import get_current_user
from database.repositories import SettingsRepository

router = APIRouter(prefix="/manual", tags=["manual"])

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
MANUALS = {
    "pharmacy": ("manuel_utilisation_dynpharma.pdf", "Manuel_Utilisation_DynPharma.pdf"),
    "shop": ("manuel_utilisation_dynshop.pdf", "Manuel_Utilisation_DynShop.pdf"),
}


@router.get("/download")
def download_manual(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") == "super_admin":
        raise HTTPException(status_code=403, detail="Manuel réservé aux utilisateurs d'un commerce")
    business_type = SettingsRepository().get_all().get("business_type") or "pharmacy"
    stored, filename = MANUALS.get(business_type, MANUALS["pharmacy"])
    path = os.path.join(STATIC_DIR, stored)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Manuel non disponible")
    return FileResponse(path, media_type="application/pdf", filename=filename)
