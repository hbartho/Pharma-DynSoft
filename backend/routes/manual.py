import os
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(prefix="/manual", tags=["manual"])

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
MANUALS = {
    "pharmacy": ("manuel_utilisation_dynpharma.pdf", "Manuel_Utilisation_DynPharma.pdf"),
    "shop": ("manuel_utilisation_dynshop.pdf", "Manuel_Utilisation_DynShop.pdf"),
}


@router.get("/download")
def download_manual(type: str = "pharmacy"):
    stored, filename = MANUALS.get(type, MANUALS["pharmacy"])
    path = os.path.join(STATIC_DIR, stored)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Manuel non disponible")
    return FileResponse(path, media_type="application/pdf", filename=filename)
