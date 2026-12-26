"""Import de nouveaux produits (fiches seules) par fichier Excel / CSV.

Colonnes reconnues : CIP (→ code-barres), Description (→ nom du produit), DCI (→ description), Catégorie.
Les colonnes Quantité / Prix / Date péremption sont acceptées mais ignorées : le stock et les prix
entrent uniquement par les approvisionnements.
Un produit dont le CIP ou le nom existe déjà est ignoré et signalé.
"""
import io
import uuid
from typing import Dict, Any, List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse

from auth import require_role
from database.config import db_manager
from database.tenant_context import get_current_tenant
from services.text import normalize_product_name
from routes.supplies_import import norm, read_rows, MAX_IMPORT_BYTES

router = APIRouter(prefix="/products/import", tags=["Products Import"])

ROLES = ["admin", "pharmacien"]

TEMPLATE_HEADERS = ["CIP", "Description", "DCI", "Catégorie"]
TEMPLATE_EXAMPLES = [
    ["1416801", "3HP KIT GEL/2 + CP/4 KIT/14", "TINIDAZOLE, CLARITHROMYCINE, LANSOPRAZOLE", "Antibiotique"],
    ["8144282", "9 VIT INJ AMP 10ML B/1", "MULTIVITAMINES", "Vitamine"],
]

ALIASES = {
    "barcode": ["cip", "cip7", "cip13", "codecip", "codebarres", "codebarre", "barcode", "ean", "ean13"],
    "name": ["description", "designation", "produit", "nom", "nomproduit", "libelle", "product", "article"],
    "dci": ["dci", "molecule", "molecules", "principeactif", "denominationcommune", "generique"],
    "category": ["categorie", "category", "famille", "classe", "classetherapeutique"],
}
IGNORED_ALIASES = {
    "Quantité": ["quantite", "qte", "qty", "quantity", "stock"],
    "Prix cession HT": ["prixcessionht", "prixcession", "prixachat", "cession"],
    "Prix public": ["prixpublic", "prixvente", "prixpublicttc", "pv"],
    "Date péremption": ["dateperemption", "peremption", "expiration", "dlc"],
}


def _map_columns(headers: List[str]) -> Dict[str, int]:
    normalized = [norm(h) for h in headers]
    mapping = {}
    for key, aliases in ALIASES.items():
        for idx, h in enumerate(normalized):
            if h in aliases and key not in mapping and idx not in mapping.values():
                mapping[key] = idx
    return mapping


def _ignored_columns(headers: List[str]) -> List[str]:
    normalized = {norm(h) for h in headers}
    return [label for label, aliases in IGNORED_ALIASES.items() if normalized & set(aliases)]


def _cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return " ".join(str(v).split())


def _analyse(file: UploadFile) -> Dict[str, Any]:
    """Lit le fichier et classe chaque ligne : ok (à créer), duplicate (déjà existant) ou error."""
    from database.models_tenant import Product, Category

    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (2 Mo max)")
    try:
        rows = read_rows(file.filename, content)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Fichier illisible : utilisez un fichier Excel (.xlsx) ou CSV")
    rows = [r for r in rows if r and any(c not in (None, "") for c in r)]
    if len(rows) < 2:
        raise HTTPException(status_code=400, detail="Fichier vide : il faut une ligne d'en-tête et au moins une ligne de produit")
    headers = [str(c or "") for c in rows[0]]
    mapping = _map_columns(headers)
    if "name" not in mapping:
        raise HTTPException(status_code=400, detail="Colonne « Description » (nom du produit) introuvable. Téléchargez le modèle pour voir le format attendu.")

    def get(row, key):
        idx = mapping.get(key)
        return _cell_text(row[idx]) if idx is not None and idx < len(row) else ""

    with db_manager.get_tenant_session(get_current_tenant()) as session:
        existing = session.query(Product.name, Product.barcode).all()
        categories = session.query(Category.id, Category.name).all()
    known_barcodes = {norm(b) for _, b in existing if b}
    known_names = {normalize_product_name(n) for n, _ in existing if n}
    known_categories = {norm(n): (str(i), n) for i, n in categories if n}

    seen_barcodes, seen_names, new_cats = {}, {}, {}
    result = []
    for line_no, row in enumerate(rows[1:], start=2):
        barcode = get(row, "barcode")
        raw_name = get(row, "name")
        name = normalize_product_name(raw_name) if raw_name else ""
        dci = get(row, "dci")
        category = get(row, "category")
        status, reason = "ok", None
        if not name:
            status, reason = "error", "Description (nom du produit) manquante"
        elif len(name) > 255:
            status, reason = "error", "Description trop longue (255 caractères max)"
        elif len(barcode) > 100:
            status, reason = "error", "CIP trop long (100 caractères max)"
        elif barcode and norm(barcode) in known_barcodes:
            status, reason = "duplicate", f"CIP {barcode} déjà existant"
        elif name in known_names:
            status, reason = "duplicate", "Produit du même nom déjà existant"
        elif barcode and norm(barcode) in seen_barcodes:
            status, reason = "duplicate", f"CIP en double dans le fichier (ligne {seen_barcodes[norm(barcode)]})"
        elif name in seen_names:
            status, reason = "duplicate", f"Nom en double dans le fichier (ligne {seen_names[name]})"
        if status == "ok":
            if barcode:
                seen_barcodes[norm(barcode)] = line_no
            seen_names[name] = line_no
        cat_match = known_categories.get(norm(category)) if category else None
        if category and not cat_match:
            category = new_cats.setdefault(norm(category), category)  # même catégorie écrite autrement = une seule
        result.append({
            "line": line_no,
            "status": status,
            "reason": reason,
            "barcode": barcode or None,
            "name": name or raw_name or None,
            "dci": dci or None,
            "category": (cat_match[1] if cat_match else category) or None,
            "new_category": bool(category) and not cat_match,
        })

    ok = [r for r in result if r["status"] == "ok"]
    new_categories = sorted({r["category"] for r in ok if r["new_category"]})
    return {
        "filename": file.filename,
        "columns_detected": list(mapping.keys()),
        "ignored_columns": _ignored_columns(headers),
        "rows": result,
        "new_categories": new_categories,
        "summary": {
            "total": len(result),
            "ok": len(ok),
            "duplicates": sum(1 for r in result if r["status"] == "duplicate"),
            "errors": sum(1 for r in result if r["status"] == "error"),
        },
    }


@router.get("/template")
def download_template(current_user: dict = Depends(require_role(ROLES))):
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Produits"
    ws.append(TEMPLATE_HEADERS)
    for row in TEMPLATE_EXAMPLES:
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F766E")
    for col, width in zip("ABCD", (14, 40, 50, 20)):
        ws.column_dimensions[col].width = width
    notes = wb.create_sheet("Aide")
    for line in [
        "Une ligne par nouveau produit. Colonne obligatoire : Description (nom du produit).",
        "CIP = code-barres du produit. DCI = rangée dans la description du produit. Catégorie inconnue = créée automatiquement.",
        "Un produit dont le CIP ou le nom existe déjà est ignoré et signalé (sa fiche n'est pas modifiée).",
        "Les colonnes Quantité, Prix cession HT, Prix public et Date péremption sont ignorées : ajoutez le stock via Approvisionnements.",
        "Astuce : mettez la colonne CIP au format Texte dans Excel pour garder les zéros du début.",
        "Les lignes d'exemple sont à remplacer par vos produits.",
    ]:
        notes.append([line])
    notes.column_dimensions["A"].width = 120
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="modele_import_produits.xlsx"'})


@router.post("/preview")
def preview_import(file: UploadFile = File(...), current_user: dict = Depends(require_role(ROLES))):
    """Aperçu sans rien enregistrer."""
    return _analyse(file)


@router.post("/commit")
def commit_import(file: UploadFile = File(...), current_user: dict = Depends(require_role(ROLES))):
    """Crée les fiches produits des lignes valides (et les catégories manquantes) en une seule transaction."""
    from database.models_tenant import Product, Category

    analysis = _analyse(file)
    ok_rows = [r for r in analysis["rows"] if r["status"] == "ok"]
    created_categories = []
    with db_manager.get_tenant_session(get_current_tenant()) as session:
        cat_ids = {norm(n): i for i, n in session.query(Category.id, Category.name).all() if n}
        for r in ok_rows:
            cat_id = None
            if r["category"]:
                key = norm(r["category"])
                if key not in cat_ids:
                    cat = Category(id=uuid.uuid4(), name=r["category"][:255])
                    session.add(cat)
                    session.flush()
                    cat_ids[key] = cat.id
                    created_categories.append(cat.name)
                cat_id = cat_ids[key]
            session.add(Product(
                id=uuid.uuid4(),
                name=r["name"],
                barcode=r["barcode"],
                description=r["dci"],
                purchase_price=0.0,
                price=0.0,
                stock=0.0,
                is_active=True,
                non_refundable=False,
                sold_by_weight=False,
                category_id=cat_id,
            ))
        session.commit()

    summary = dict(analysis["summary"], created=len(ok_rows), categories_created=len(created_categories))
    return {
        "summary": summary,
        "created_categories": created_categories,
        "skipped": [r for r in analysis["rows"] if r["status"] != "ok"],
    }
