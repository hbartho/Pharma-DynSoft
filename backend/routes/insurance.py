"""Assurance : assureurs, entreprises, cartes d'assuré / ayants droit, créances, bordereaux et règlements."""
import uuid
from datetime import datetime, timezone, timedelta, date
from pydantic import BaseModel
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy import func, or_

from auth import get_current_user, require_role
from database.config import db_manager
from database.tenant_context import get_current_tenant
from database.models_tenant import (
    InsuranceCredit,
    Insurer, Employer, InsuredMember, InsuredDependent, InsuranceClaim, InsuranceStatement,
    Customer, Debt, DebtStatus,
)
from models.insurance import (
    InsurerIn, EmployerIn, MemberIn, MemberUpdate, DependentIn, StatementIn, StatementPaymentIn, ClaimRejectIn,
)
from services.quantities import num_qty
from services import insurance as svc

router = APIRouter(prefix="/insurance", tags=["Insurance"])

MANAGERS = ["admin", "pharmacien"]
ADMIN = ["admin"]


def _session():
    return db_manager.get_tenant_session(get_current_tenant())


def _uuid(value: str, label: str = "Identifiant") -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail=f"{label} invalide")


def _party_dict(obj, extra: Optional[dict] = None) -> dict:
    d = {
        "id": str(obj.id), "name": obj.name, "phone": obj.phone, "email": obj.email, "address": obj.address,
        "contact_name": obj.contact_name, "notes": obj.notes, "is_active": obj.is_active,
        "created_at": obj.created_at.isoformat() if obj.created_at else None,
    }
    d.update(extra or {})
    return d


def _claim_dict(c: InsuranceClaim) -> dict:
    return {
        "id": str(c.id), "sale_id": str(c.sale_id), "sale_number": c.sale_number,
        "insurer_id": str(c.insurer_id), "insurer_name": c.insurer.name if c.insurer else None,
        "member_id": str(c.member_id), "customer_name": c.member.customer.name if c.member and c.member.customer else None,
        "dependent_id": str(c.dependent_id) if c.dependent_id else None,
        "employer_id": str(c.employer_id) if c.employer_id else None,
        "statement_id": str(c.statement_id) if c.statement_id else None,
        "beneficiary_name": c.beneficiary_name, "card_number": c.card_number,
        "coverage_rate": float(c.coverage_rate), "eligible_amount": float(c.eligible_amount),
        "covered_amount": float(c.covered_amount), "patient_amount": float(c.patient_amount),
        "rejected_amount": float(c.rejected_amount or 0), "rejection_reason": c.rejection_reason,
        "net_amount": round(float(c.covered_amount) - float(c.rejected_amount or 0), 2),
        "status": c.status, "notes": c.notes, "sale_date": c.created_at.isoformat() if c.created_at else None,
    }


def _statement_dict(s: InsuranceStatement, with_claims: bool = False) -> dict:
    d = {
        "id": str(s.id), "insurer_id": str(s.insurer_id), "insurer_name": s.insurer.name if s.insurer else None,
        "statement_number": s.statement_number, "period_start": s.period_start.isoformat(),
        "period_end": s.period_end.isoformat(), "total_amount": float(s.total_amount or 0),
        "paid_amount": float(s.paid_amount or 0), "remaining_amount": 0.0 if s.status == "paid" else round(float(s.total_amount or 0) - float(s.paid_amount or 0), 2),
        "status": s.status, "payments": s.payments or [], "sent_at": s.sent_at.isoformat() if s.sent_at else None,
        "notes": s.notes, "created_by": s.created_by, "claims_count": len(s.claims),
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "credits_amount": round(sum(float(c.amount or 0) for c in (s.credits or [])), 2),
        "days_outstanding": _days_outstanding(s),
        "overdue": (_days_outstanding(s) or 0) > OVERDUE_DAYS,
    }
    if with_claims:
        d["claims"] = [_claim_dict(c) for c in sorted(s.claims, key=lambda c: c.created_at or datetime.min.replace(tzinfo=timezone.utc))]
        d["credits"] = [_credit_dict(c) for c in (s.credits or [])]
    return d


def _credit_dict(c: InsuranceCredit) -> dict:
    return {
        "id": str(c.id), "insurer_id": str(c.insurer_id), "sale_number": c.sale_number, "return_number": c.return_number,
        "return_id": str(c.return_id) if c.return_id else None,
        "beneficiary_name": c.beneficiary_name, "amount": float(c.amount or 0), "reason": c.reason, "status": c.status,
        "statement_id": str(c.statement_id) if c.statement_id else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "applied_at": c.applied_at.isoformat() if c.applied_at else None,
        "refund": c.refund,
    }


ROUNDING_TOLERANCE = 0.5  # reste inférieur à une unité monétaire (centimes issus du taux) = soldé
OVERDUE_DAYS = 30  # bordereau envoyé sans règlement complet depuis plus de 30 jours = en retard


def _days_outstanding(s: InsuranceStatement) -> Optional[int]:
    if s.status not in ("sent", "partial"):
        return None
    ref = s.sent_at or s.created_at
    return max(0, (datetime.now(timezone.utc) - ref).days) if ref else None


def _refresh_statement_status(s: InsuranceStatement):
    total = round(float(s.total_amount or 0), 2)
    paid = round(float(s.paid_amount or 0), 2)
    if s.status == "draft":
        return
    if total <= 0 or paid >= total - ROUNDING_TOLERANCE:
        s.status = "paid"
        for c in s.claims:
            if c.status not in ("rejected", "cancelled"):
                c.status = "paid"
    elif paid > 0:
        s.status = "partial"
    else:
        s.status = "sent"


# ============ Assureurs ============

@router.get("/insurers")
def list_insurers(include_inactive: bool = False, current_user: dict = Depends(get_current_user)):
    with _session() as session:
        q = session.query(Insurer)
        if not include_inactive:
            q = q.filter(Insurer.is_active == True)
        rows = q.order_by(Insurer.name).all()
        pending = dict(session.query(InsuranceClaim.insurer_id, func.sum(InsuranceClaim.covered_amount - InsuranceClaim.rejected_amount))
                       .filter(InsuranceClaim.status == "pending").group_by(InsuranceClaim.insurer_id).all())
        submitted = dict(session.query(InsuranceStatement.insurer_id, func.sum(InsuranceStatement.total_amount - InsuranceStatement.paid_amount))
                         .filter(InsuranceStatement.status.in_(["sent", "partial"])).group_by(InsuranceStatement.insurer_id).all())
        members = dict(session.query(InsuredMember.insurer_id, func.count(InsuredMember.id)).group_by(InsuredMember.insurer_id).all())
        credits = dict(session.query(InsuranceCredit.insurer_id, func.sum(InsuranceCredit.amount))
                       .filter(InsuranceCredit.status == "pending").group_by(InsuranceCredit.insurer_id).all())
        return [_party_dict(i, {
            "code": i.code, "members_count": int(members.get(i.id, 0)),
            "pending_amount": round(float(pending.get(i.id, 0) or 0), 2),
            "submitted_amount": round(float(submitted.get(i.id, 0) or 0), 2),
            "credits_pending": round(float(credits.get(i.id, 0) or 0), 2),
            "outstanding_amount": round(float(pending.get(i.id, 0) or 0) + float(submitted.get(i.id, 0) or 0) - float(credits.get(i.id, 0) or 0), 2),
        }) for i in rows]


@router.post("/insurers")
def create_insurer(data: InsurerIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        obj = Insurer(id=uuid.uuid4(), **data.model_dump())
        session.add(obj)
        session.flush()
        return _party_dict(obj, {"code": obj.code})


@router.put("/insurers/{insurer_id}")
def update_insurer(insurer_id: str, data: InsurerIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        obj = session.query(Insurer).filter(Insurer.id == _uuid(insurer_id)).first()
        if not obj:
            raise HTTPException(status_code=404, detail="Assureur non trouvé")
        for k, v in data.model_dump().items():
            setattr(obj, k, v)
        session.flush()
        return _party_dict(obj, {"code": obj.code})


@router.delete("/insurers/{insurer_id}")
def delete_insurer(insurer_id: str, current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        obj = session.query(Insurer).filter(Insurer.id == _uuid(insurer_id)).first()
        if not obj:
            raise HTTPException(status_code=404, detail="Assureur non trouvé")
        used = session.query(InsuredMember.id).filter(InsuredMember.insurer_id == obj.id).first() or \
            session.query(InsuranceClaim.id).filter(InsuranceClaim.insurer_id == obj.id).first()
        if used:
            obj.is_active = False
            return {"message": "Assureur désactivé (des assurés ou créances y sont rattachés)", "deactivated": True}
        session.delete(obj)
        return {"message": "Assureur supprimé", "deactivated": False}


# ============ Entreprises ============

@router.get("/employers")
def list_employers(include_inactive: bool = False, current_user: dict = Depends(get_current_user)):
    with _session() as session:
        q = session.query(Employer)
        if not include_inactive:
            q = q.filter(Employer.is_active == True)
        counts = dict(session.query(InsuredMember.employer_id, func.count(InsuredMember.id)).group_by(InsuredMember.employer_id).all())
        return [_party_dict(e, {
            "insurer_id": str(e.insurer_id) if e.insurer_id else None, "insurer_name": e.insurer.name if e.insurer else None,
            "members_count": int(counts.get(e.id, 0)),
        }) for e in q.order_by(Employer.name).all()]


@router.post("/employers")
def create_employer(data: EmployerIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        payload = data.model_dump()
        payload["insurer_id"] = _uuid(payload["insurer_id"], "Assureur") if payload.get("insurer_id") else None
        obj = Employer(id=uuid.uuid4(), **payload)
        session.add(obj)
        session.flush()
        return _party_dict(obj, {"insurer_id": str(obj.insurer_id) if obj.insurer_id else None})


@router.put("/employers/{employer_id}")
def update_employer(employer_id: str, data: EmployerIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        obj = session.query(Employer).filter(Employer.id == _uuid(employer_id)).first()
        if not obj:
            raise HTTPException(status_code=404, detail="Entreprise non trouvée")
        payload = data.model_dump()
        payload["insurer_id"] = _uuid(payload["insurer_id"], "Assureur") if payload.get("insurer_id") else None
        for k, v in payload.items():
            setattr(obj, k, v)
        session.flush()
        return _party_dict(obj, {"insurer_id": str(obj.insurer_id) if obj.insurer_id else None})


@router.delete("/employers/{employer_id}")
def delete_employer(employer_id: str, current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        obj = session.query(Employer).filter(Employer.id == _uuid(employer_id)).first()
        if not obj:
            raise HTTPException(status_code=404, detail="Entreprise non trouvée")
        if session.query(InsuredMember.id).filter(InsuredMember.employer_id == obj.id).first():
            obj.is_active = False
            return {"message": "Entreprise désactivée (des assurés y sont rattachés)", "deactivated": True}
        session.delete(obj)
        return {"message": "Entreprise supprimée", "deactivated": False}


# ============ Assurés & ayants droit ============

@router.get("/members")
def list_members(search: str = "", insurer_id: Optional[str] = None, employer_id: Optional[str] = None,
                 include_inactive: bool = False, current_user: dict = Depends(get_current_user)):
    with _session() as session:
        q = session.query(InsuredMember).join(Customer, Customer.id == InsuredMember.customer_id)
        if search:
            term = f"%{search}%"
            q = q.filter(or_(Customer.name.ilike(term), Customer.phone.ilike(term), InsuredMember.card_number.ilike(term)))
        if insurer_id:
            q = q.filter(InsuredMember.insurer_id == _uuid(insurer_id))
        if employer_id:
            q = q.filter(InsuredMember.employer_id == _uuid(employer_id))
        if not include_inactive:
            q = q.filter(InsuredMember.is_active == True)
        return [svc.member_dict(session, m) for m in q.order_by(Customer.name).limit(500).all()]


@router.get("/members/by-customer/{customer_id}")
def member_by_customer(customer_id: str, current_user: dict = Depends(get_current_user)):
    """Carte d'assuré d'un client (utilisé par l'écran de vente). 404 si le client n'est pas assuré."""
    with _session() as session:
        m = session.query(InsuredMember).filter(InsuredMember.customer_id == _uuid(customer_id)).first()
        if not m:
            raise HTTPException(status_code=404, detail="Ce client n'a pas de carte d'assuré")
        return svc.member_dict(session, m)


@router.get("/members/{member_id}/history")
def member_history(member_id: str, start: Optional[str] = None, end: Optional[str] = None,
                   current_user: dict = Depends(get_current_user)):
    """Historique d'une carte d'assuré sur une période : ventes (avec produits), retours et plafond consommé."""
    from database.models_tenant import SaleItem, SaleReturn
    with _session() as session:
        m = session.query(InsuredMember).filter(InsuredMember.id == _uuid(member_id, "Carte")).first()
        if not m:
            raise HTTPException(status_code=404, detail="Carte d'assuré non trouvée")
        today = datetime.now(timezone.utc).date()
        default_start = svc.period_start(m.ceiling_period) or (today - timedelta(days=365))
        try:
            d_start = date.fromisoformat(start) if start else default_start
            d_end = date.fromisoformat(end) if end else today
        except ValueError:
            raise HTTPException(status_code=400, detail="Dates invalides (AAAA-MM-JJ)")
        if d_end < d_start:
            raise HTTPException(status_code=400, detail="La date de fin est antérieure à la date de début")
        since = datetime(d_start.year, d_start.month, d_start.day, tzinfo=timezone.utc)
        until = datetime(d_end.year, d_end.month, d_end.day, tzinfo=timezone.utc) + timedelta(days=1)

        claims = session.query(InsuranceClaim).filter(InsuranceClaim.member_id == m.id, InsuranceClaim.created_at >= since,
                                                       InsuranceClaim.created_at < until).order_by(InsuranceClaim.created_at.desc()).all()
        sale_ids = [c.sale_id for c in claims]
        items_by_sale: dict = {}
        if sale_ids:
            for it in session.query(SaleItem).filter(SaleItem.sale_id.in_(sale_ids)).all():
                items_by_sale.setdefault(str(it.sale_id), []).append({
                    "product_name": it.product_name, "quantity": num_qty(it.quantity or 0), "unit_price": float(it.unit_price or 0),
                    "amount": float(it.final_subtotal if it.final_subtotal is not None else it.subtotal or 0),
                    "refundable": not bool(getattr(it.product, "non_refundable", False)) if it.product else True,
                })
        statements = {str(s.id): s.statement_number for s in session.query(InsuranceStatement).filter(
            InsuranceStatement.id.in_([c.statement_id for c in claims if c.statement_id])).all()} if any(c.statement_id for c in claims) else {}
        sales = []
        for c in claims:
            d = _claim_dict(c)
            d["sale_total"] = round(float(c.covered_amount) + float(c.patient_amount), 2)
            d["statement_number"] = statements.get(str(c.statement_id)) if c.statement_id else None
            d["items"] = items_by_sale.get(str(c.sale_id), [])
            sales.append(d)

        returns = []
        all_member_sale_ids = [r[0] for r in session.query(InsuranceClaim.sale_id).filter(InsuranceClaim.member_id == m.id).all()]
        if all_member_sale_ids:
            sale_numbers = {str(c.sale_id): c.sale_number for c in session.query(InsuranceClaim).filter(InsuranceClaim.sale_id.in_(all_member_sale_ids)).all()}
            for r in session.query(SaleReturn).filter(SaleReturn.sale_id.in_(all_member_sale_ids), SaleReturn.created_at >= since,
                                                       SaleReturn.created_at < until).order_by(SaleReturn.created_at.desc()).all():
                items = r.items or []
                insurer_part = round(sum(float(i.get("insurer_refund") or 0) for i in items), 2)
                returns.append({
                    "id": str(r.id), "return_number": r.return_number, "sale_number": sale_numbers.get(str(r.sale_id)),
                    "date": r.created_at.isoformat() if r.created_at else None, "reason": r.reason,
                    "client_refund": float(r.total_refund or 0), "insurer_refund": insurer_part,
                    "items": [{"product_name": i.get("product_name"), "quantity": num_qty(i.get("quantity") or 0), "unit_price": float(i.get("unit_price") or 0),
                               "client_refund": float(i.get("refund_amount") or 0), "insurer_refund": float(i.get("insurer_refund") or 0)} for i in items],
                })

        credits_in_period = float(session.query(func.coalesce(func.sum(InsuranceCredit.amount), 0.0)).filter(
            InsuranceCredit.member_id == m.id, InsuranceCredit.created_at >= since, InsuranceCredit.created_at < until).scalar() or 0)
        covered = sum(float(c.covered_amount) for c in claims)
        rejected = sum(float(c.rejected_amount or 0) for c in claims)
        return {
            "member": svc.member_dict(session, m),
            "period": {"start": d_start.isoformat(), "end": d_end.isoformat(), "ceiling_period": m.ceiling_period,
                       "ceiling_period_start": (svc.period_start(m.ceiling_period) or d_start).isoformat() if m.ceiling_amount else None},
            "totals": {
                "sales_count": len(claims), "sales_total": round(sum(s["sale_total"] for s in sales), 2),
                "covered": round(covered, 2), "patient": round(sum(float(c.patient_amount) for c in claims), 2),
                "rejected": round(rejected, 2), "returns_count": len(returns),
                "returns_client": round(sum(r["client_refund"] for r in returns), 2),
                "returns_insurer": round(sum(r["insurer_refund"] for r in returns), 2),
                "credits": round(credits_in_period, 2),
                "net_insurer": round(covered - rejected - credits_in_period, 2),
                "ceiling_amount": float(m.ceiling_amount) if m.ceiling_amount is not None else None,
                "ceiling_used": round(svc.used_in_period(session, m), 2) if m.ceiling_amount else None,
                "ceiling_remaining": svc.remaining_ceiling(session, m),
            },
            "sales": sales, "returns": returns,
        }


@router.get("/members/{member_id}/history/pdf")
def member_history_pdf(member_id: str, start: Optional[str] = None, end: Optional[str] = None,
                       current_user: dict = Depends(get_current_user)):
    """Relevé imprimable de la carte d'assuré (à remettre au patient ou à l'entreprise)."""
    import io
    from fastapi.responses import StreamingResponse
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from database.repositories import SettingsRepository

    h = member_history(member_id, start, end, current_user)
    m, t, period = h["member"], h["totals"], h["period"]
    settings = SettingsRepository().get_all()
    pharmacy = {k: (settings.get(k) or "").strip() for k in ("pharmacy_name", "pharmacy_address", "pharmacy_phone", "pharmacy_email")}
    pharmacy["pharmacy_name"] = pharmacy["pharmacy_name"] or "DynPharma"

    def gnf(v) -> str:
        return f"{float(v or 0):,.0f}".replace(",", " ") + " GNF"

    def d(v) -> str:
        if not v:
            return ""
        return (datetime.fromisoformat(v) if isinstance(v, str) else v).strftime("%d/%m/%Y")

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontSize=14, alignment=0, spaceAfter=2, textColor=colors.HexColor("#0f172a"))
    small = ParagraphStyle("sm", parent=styles["Normal"], fontSize=8.5, leading=11, textColor=colors.HexColor("#334155"))
    muted = ParagraphStyle("mu", parent=small, textColor=colors.HexColor("#64748b"))
    bold = ParagraphStyle("b", parent=small, fontName="Helvetica-Bold", textColor=colors.HexColor("#0f172a"))
    cell = ParagraphStyle("c", parent=styles["Normal"], fontSize=8, leading=10)
    item = ParagraphStyle("ic", parent=cell, fontSize=7.2, leading=9, textColor=colors.HexColor("#475569"))
    item_ok = ParagraphStyle("iok", parent=item, textColor=colors.HexColor("#0f766e"))
    item_no = ParagraphStyle("ino", parent=item, textColor=colors.HexColor("#b91c1c"))
    grid = colors.HexColor("#cbd5e1")
    status_label = {"pending": "En attente", "submitted": "Sur bordereau", "paid": "Réglée", "rejected": "Rejetée", "cancelled": "Annulée (retour)"}

    header = Table([[
        [Paragraph(pharmacy["pharmacy_name"], h1)] + [Paragraph(v, muted) for v in (pharmacy["pharmacy_address"], pharmacy["pharmacy_phone"], pharmacy["pharmacy_email"]) if v],
        [Paragraph("Assuré", muted), Paragraph(m["customer_name"] or "", bold)] + [Paragraph(x, small) for x in (
            f"Carte n° {m['card_number']}", m.get("insurer_name") or "", m.get("employer_name") or "", m.get("customer_phone") or "") if x],
    ]], colWidths=[10 * cm, 8 * cm])
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    meta = Table([[Paragraph("<b>RELEVÉ DE CARTE D'ASSURÉ</b>", ParagraphStyle("t", parent=small, fontSize=11, leading=14)),
                   Paragraph(f"Période : <b>{d(period['start'])} → {d(period['end'])}</b>", small),
                   Paragraph(f"Taux : <b>{m['coverage_rate']:.0f} %</b>", small)]], colWidths=[8 * cm, 6.5 * cm, 3.5 * cm])
    meta.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")), ("BOX", (0, 0), (-1, -1), 0.5, grid),
                              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))

    summary_rows = [[f"Ventes assurées ({t['sales_count']})", gnf(t["sales_total"])], ["Part prise en charge par l'assurance", gnf(t["covered"])],
                    ["Part payée par l'assuré", gnf(t["patient"])]]
    if t["rejected"]:
        summary_rows.append(["Rejets de l'assureur", f"- {gnf(t['rejected'])}"])
    if t["returns_count"]:
        summary_rows.append([f"Retours ({t['returns_count']}) : remboursé à l'assuré / part assureur", f"{gnf(t['returns_client'])} / {gnf(t['returns_insurer'])}"])
    if t["ceiling_amount"] is not None:
        label = {"month": "ce mois", "year": "cette année"}.get(period.get("ceiling_period"), "")
        summary_rows += [[f"Plafond {label}".strip(), gnf(t["ceiling_amount"])], [f"Plafond consommé {label}".strip(), gnf(t["ceiling_used"])], ["Reste disponible", gnf(t["ceiling_remaining"])]]
    summary = Table(summary_rows, colWidths=[11 * cm, 7 * cm])
    summary.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("GRID", (0, 0), (-1, -1), 0.3, grid),
                                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8fafc")), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                                 ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))

    rows = [["Date", "N° vente", "Bénéficiaire", "Montant", "Assurance", "Assuré", "Statut"]]
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
             ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (3, 1), (5, -1), "RIGHT"),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("GRID", (0, 0), (-1, -1), 0.3, grid)]
    for s_ in h["sales"]:
        r = len(rows)
        rows.append([d(s_["sale_date"]), s_["sale_number"] or "", Paragraph(s_["beneficiary_name"] or "", cell), gnf(s_["sale_total"]), gnf(s_["covered_amount"]),
                     gnf(s_["patient_amount"]), Paragraph(status_label.get(s_["status"], s_["status"]) + (f"<br/>{s_['statement_number']}" if s_.get("statement_number") else ""), cell)])
        style += [("BACKGROUND", (0, r), (-1, r), colors.HexColor("#f1f5f9")), ("FONTNAME", (0, r), (-1, r), "Helvetica-Bold")]
        for it in s_["items"]:
            r = len(rows)
            rows.append(["", Paragraph(f"• {it['product_name']}", item), Paragraph(f"{it['quantity']} × {gnf(it['unit_price'])}", item), Paragraph(gnf(it["amount"]), item),
                         Paragraph("Remboursable" if it["refundable"] else "Non remboursable", item_ok if it["refundable"] else item_no), "", ""])
            style += [("SPAN", (1, r), (1, r)), ("SPAN", (4, r), (6, r)), ("ALIGN", (4, r), (6, r), "LEFT"), ("TOPPADDING", (0, r), (-1, r), 1), ("BOTTOMPADDING", (0, r), (-1, r), 1)]
    if len(rows) == 1:
        rows.append([Paragraph("Aucune vente assurée sur la période", muted), "", "", "", "", "", ""])
        style.append(("SPAN", (0, 1), (-1, 1)))
    sales_table = Table(rows, colWidths=[1.9 * cm, 2.6 * cm, 3.6 * cm, 2.3 * cm, 2.3 * cm, 2.1 * cm, 3.2 * cm], repeatRows=1)
    sales_table.setStyle(TableStyle(style))

    elements = [header, Spacer(1, 0.4 * cm), meta, Spacer(1, 0.4 * cm), summary, Spacer(1, 0.4 * cm),
                Paragraph("<b>Ventes assurées</b>", small), Spacer(1, 0.1 * cm), sales_table]
    if h["returns"]:
        rrows = [["Date", "Retour", "Vente", "Produits", "Remb. assuré", "Part assureur"]]
        rstyle = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#b45309")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                  ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (4, 1), (5, -1), "RIGHT"),
                  ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.3, grid)]
        for r_ in h["returns"]:
            prods = "<br/>".join(f"• {i['product_name']} × {i['quantity']} — assuré {gnf(i['client_refund'])}" + (f" · assureur {gnf(i['insurer_refund'])}" if i["insurer_refund"] else "") for i in r_["items"])
            if r_.get("reason"):
                prods += f"<br/><i>{r_['reason']}</i>"
            rrows.append([d(r_["date"]), r_["return_number"] or "", r_["sale_number"] or "", Paragraph(prods, item), gnf(r_["client_refund"]), gnf(r_["insurer_refund"])])
        rt = Table(rrows, colWidths=[1.9 * cm, 2.6 * cm, 2.6 * cm, 6.3 * cm, 2.3 * cm, 2.3 * cm], repeatRows=1)
        rt.setStyle(TableStyle(rstyle))
        elements += [Spacer(1, 0.4 * cm), Paragraph("<b>Retours</b>", small), Spacer(1, 0.1 * cm), rt]
    elements += [Spacer(1, 0.6 * cm), Paragraph(f"Document généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')} par {current_user.get('employee_code') or 'DynPharma'} — "
                                                 "les montants « Assurance » sont ceux facturés à l'assureur, les montants « Assuré » ceux réglés par le patient.", muted)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.2 * cm, bottomMargin=1.2 * cm,
                      title=f"Relevé carte {m['card_number']}").build(elements)
    buf.seek(0)
    safe_card = "".join(ch for ch in (m["card_number"] or "carte") if ch.isalnum() or ch in "-_")
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="releve_assure_{safe_card}_{period["start"]}_{period["end"]}.pdf"'})


@router.post("/members")
def create_member(data: MemberIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        customer_id = _uuid(data.customer_id, "Client")
        if not session.query(Customer.id).filter(Customer.id == customer_id).first():
            raise HTTPException(status_code=404, detail="Client non trouvé")
        if session.query(InsuredMember.id).filter(InsuredMember.customer_id == customer_id).first():
            raise HTTPException(status_code=400, detail="Ce client possède déjà une carte d'assuré")
        if data.ceiling_period not in (None, "", "month", "year"):
            raise HTTPException(status_code=400, detail="Période de plafond invalide (month | year)")
        payload = data.model_dump(exclude={"dependents"})
        payload["customer_id"] = customer_id
        payload["insurer_id"] = _uuid(payload["insurer_id"], "Assureur")
        payload["employer_id"] = _uuid(payload["employer_id"], "Entreprise") if payload.get("employer_id") else None
        payload["ceiling_period"] = payload["ceiling_period"] or None
        m = InsuredMember(id=uuid.uuid4(), **payload)
        for dep in data.dependents or []:
            m.dependents.append(InsuredDependent(id=uuid.uuid4(), **dep.model_dump()))
        session.add(m)
        session.flush()
        session.refresh(m)
        return svc.member_dict(session, m)


@router.put("/members/{member_id}")
def update_member(member_id: str, data: MemberUpdate, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        m = session.query(InsuredMember).filter(InsuredMember.id == _uuid(member_id)).first()
        if not m:
            raise HTTPException(status_code=404, detail="Assuré non trouvé")
        payload = data.model_dump(exclude_unset=True)
        if payload.get("ceiling_period") not in (None, "", "month", "year"):
            raise HTTPException(status_code=400, detail="Période de plafond invalide (month | year)")
        if "insurer_id" in payload and payload["insurer_id"]:
            payload["insurer_id"] = _uuid(payload["insurer_id"], "Assureur")
        if "employer_id" in payload:
            payload["employer_id"] = _uuid(payload["employer_id"], "Entreprise") if payload["employer_id"] else None
        if "ceiling_period" in payload:
            payload["ceiling_period"] = payload["ceiling_period"] or None
        for k, v in payload.items():
            setattr(m, k, v)
        session.flush()
        return svc.member_dict(session, m)


@router.delete("/members/{member_id}")
def delete_member(member_id: str, current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        m = session.query(InsuredMember).filter(InsuredMember.id == _uuid(member_id)).first()
        if not m:
            raise HTTPException(status_code=404, detail="Assuré non trouvé")
        if session.query(InsuranceClaim.id).filter(InsuranceClaim.member_id == m.id).first():
            m.is_active = False
            return {"message": "Carte désactivée (des créances y sont rattachées)", "deactivated": True}
        session.delete(m)
        return {"message": "Carte d'assuré supprimée", "deactivated": False}


@router.post("/members/{member_id}/dependents")
def add_dependent(member_id: str, data: DependentIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        m = session.query(InsuredMember).filter(InsuredMember.id == _uuid(member_id)).first()
        if not m:
            raise HTTPException(status_code=404, detail="Assuré non trouvé")
        d = InsuredDependent(id=uuid.uuid4(), member_id=m.id, **data.model_dump())
        session.add(d)
        session.flush()
        return svc.dependent_dict(d)


@router.put("/dependents/{dependent_id}")
def update_dependent(dependent_id: str, data: DependentIn, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        d = session.query(InsuredDependent).filter(InsuredDependent.id == _uuid(dependent_id)).first()
        if not d:
            raise HTTPException(status_code=404, detail="Ayant droit non trouvé")
        for k, v in data.model_dump().items():
            setattr(d, k, v)
        session.flush()
        return svc.dependent_dict(d)


@router.delete("/dependents/{dependent_id}")
def delete_dependent(dependent_id: str, current_user: dict = Depends(require_role(MANAGERS))):
    with _session() as session:
        d = session.query(InsuredDependent).filter(InsuredDependent.id == _uuid(dependent_id)).first()
        if not d:
            raise HTTPException(status_code=404, detail="Ayant droit non trouvé")
        if session.query(InsuranceClaim.id).filter(InsuranceClaim.dependent_id == d.id).first():
            d.is_active = False
            return {"message": "Ayant droit désactivé", "deactivated": True}
        session.delete(d)
        return {"message": "Ayant droit supprimé", "deactivated": False}


# ============ Créances ============

@router.get("/summary")
def summary(current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        pending = float(session.query(func.coalesce(func.sum(InsuranceClaim.covered_amount - InsuranceClaim.rejected_amount), 0))
                        .filter(InsuranceClaim.status == "pending").scalar() or 0)
        submitted = float(session.query(func.coalesce(func.sum(InsuranceStatement.total_amount - InsuranceStatement.paid_amount), 0))
                          .filter(InsuranceStatement.status.in_(["sent", "partial"])).scalar() or 0)
        paid = float(session.query(func.coalesce(func.sum(InsuranceStatement.paid_amount), 0)).scalar() or 0)
        rejected = float(session.query(func.coalesce(func.sum(InsuranceClaim.rejected_amount), 0)).scalar() or 0)
        credits_pending = float(session.query(func.coalesce(func.sum(InsuranceCredit.amount), 0)).filter(InsuranceCredit.status == "pending").scalar() or 0)
        overdue = _overdue_statements(session)
        return {"pending": round(pending, 2), "submitted": round(submitted, 2), "outstanding": round(pending + submitted - credits_pending, 2),
                "credits_pending": round(credits_pending, 2),
                "overdue_count": len(overdue), "overdue_amount": round(sum(float(x.total_amount or 0) - float(x.paid_amount or 0) for x in overdue), 2),
                "overdue_days": OVERDUE_DAYS,
                "paid": round(paid, 2), "rejected": round(rejected, 2),
                "claims_count": session.query(func.count(InsuranceClaim.id)).scalar() or 0}


def _overdue_statements(session):
    limit = datetime.now(timezone.utc) - timedelta(days=OVERDUE_DAYS)
    return session.query(InsuranceStatement).filter(
        InsuranceStatement.status.in_(["sent", "partial"]),
        func.coalesce(InsuranceStatement.sent_at, InsuranceStatement.created_at) < limit,
    ).all()


def overdue_summary() -> dict:
    """Pour le tableau de bord : bordereaux en retard de règlement (> OVERDUE_DAYS jours)."""
    with _session() as session:
        rows = _overdue_statements(session)
        return {"count": len(rows), "amount": round(sum(float(x.total_amount or 0) - float(x.paid_amount or 0) for x in rows), 2), "days": OVERDUE_DAYS}


@router.get("/credits")
def list_credits(insurer_id: Optional[str] = None, status: Optional[str] = None, current_user: dict = Depends(require_role(ADMIN))):
    """Avoirs dus aux assureurs (retours sur ventes déjà réglées)."""
    with _session() as session:
        q = session.query(InsuranceCredit)
        if insurer_id:
            q = q.filter(InsuranceCredit.insurer_id == _uuid(insurer_id, "Assureur"))
        if status and status != "all":
            q = q.filter(InsuranceCredit.status == status)
        return [_credit_dict(c) for c in q.order_by(InsuranceCredit.created_at.desc()).limit(300).all()]


class CreditRefundIn(BaseModel):
    method: str = "transfer"
    reference: Optional[str] = None
    notes: Optional[str] = None
    date: Optional[date] = None


@router.post("/credits/{credit_id}/refund")
def refund_credit(credit_id: str, data: CreditRefundIn, current_user: dict = Depends(require_role(ADMIN))):
    """Solde un avoir par remboursement direct à l'assureur (virement, chèque…) au lieu de le déduire du prochain bordereau."""
    with _session() as session:
        c = session.query(InsuranceCredit).filter(InsuranceCredit.id == _uuid(credit_id, "Avoir")).with_for_update().first()
        if not c:
            raise HTTPException(status_code=404, detail="Avoir non trouvé")
        if c.status != "pending":
            raise HTTPException(status_code=400, detail="Cet avoir est déjà soldé (déduit d'un bordereau ou remboursé)")
        c.status = "refunded"
        c.refund = {
            "date": (data.date or datetime.now(timezone.utc).date()).isoformat(), "method": data.method,
            "reference": data.reference, "notes": data.notes, "amount": float(c.amount or 0),
            "recorded_by": current_user.get("employee_code"), "created_at": datetime.now(timezone.utc).isoformat(),
        }
        session.flush()
        return _credit_dict(c)


@router.get("/claims")
def list_claims(insurer_id: Optional[str] = None, status: Optional[str] = None, member_id: Optional[str] = None,
                date_from: Optional[date] = None, date_to: Optional[date] = None,
                page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
                current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        q = session.query(InsuranceClaim)
        if insurer_id:
            q = q.filter(InsuranceClaim.insurer_id == _uuid(insurer_id))
        if member_id:
            q = q.filter(InsuranceClaim.member_id == _uuid(member_id))
        if status and status != "all":
            q = q.filter(InsuranceClaim.status == status)
        if date_from:
            q = q.filter(InsuranceClaim.created_at >= datetime(date_from.year, date_from.month, date_from.day, tzinfo=timezone.utc))
        if date_to:
            q = q.filter(InsuranceClaim.created_at < datetime(date_to.year, date_to.month, date_to.day, tzinfo=timezone.utc) + timedelta(days=1))
        total = q.count()
        rows = q.order_by(InsuranceClaim.created_at.desc()).offset((page - 1) * limit).limit(limit).all()
        return {"items": [_claim_dict(c) for c in rows], "total": total, "page": page, "limit": limit,
                "pages": (total + limit - 1) // limit if total else 1}


@router.post("/claims/{claim_id}/reject")
def reject_claim(claim_id: str, data: ClaimRejectIn, current_user: dict = Depends(require_role(ADMIN))):
    """Rejet (total ou partiel) par l'assureur : le montant rejeté devient dû par le client (dette)."""
    with _session() as session:
        c = session.query(InsuranceClaim).filter(InsuranceClaim.id == _uuid(claim_id)).with_for_update().first()
        if not c:
            raise HTTPException(status_code=404, detail="Créance non trouvée")
        if c.status == "paid":
            raise HTTPException(status_code=400, detail="Cette créance est déjà réglée")
        remaining = round(float(c.covered_amount) - float(c.rejected_amount or 0), 2)
        amount = round(float(data.amount) if data.amount is not None else remaining, 2)
        if amount <= 0 or amount > remaining + 0.01:
            raise HTTPException(status_code=400, detail=f"Montant rejeté invalide (max {remaining:,.0f})")
        c.rejected_amount = round(float(c.rejected_amount or 0) + amount, 2)
        c.rejection_reason = ((c.rejection_reason + " | ") if c.rejection_reason else "") + data.reason.strip()
        if c.rejected_amount >= float(c.covered_amount) - 0.01:
            c.status = "rejected"
        if c.statement_id:
            s = session.query(InsuranceStatement).filter(InsuranceStatement.id == c.statement_id).with_for_update().first()
            if s:
                s.total_amount = round(max(0.0, float(s.total_amount or 0) - amount), 2)
                _refresh_statement_status(s)
        debt_id = None
        if data.create_customer_debt:
            debt = Debt(
                id=uuid.uuid4(), customer_id=c.member.customer_id, sale_id=None,
                original_amount=amount, remaining_amount=amount, status=DebtStatus.PENDING,
                due_date=(datetime.now(timezone.utc) + timedelta(days=30)).date(), payments=[],
                notes=f"Rejet assurance sur la vente {c.sale_number or ''} : {data.reason.strip()}",
            )
            session.add(debt)
            session.flush()
            debt_id = str(debt.id)
        session.flush()
        return {"claim": _claim_dict(c), "debt_id": debt_id}


# ============ Bordereaux & règlements ============

@router.get("/statements")
def list_statements(insurer_id: Optional[str] = None, status: Optional[str] = None,
                    current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        q = session.query(InsuranceStatement)
        if insurer_id:
            q = q.filter(InsuranceStatement.insurer_id == _uuid(insurer_id))
        if status and status != "all":
            q = q.filter(InsuranceStatement.status == status)
        rows = q.order_by(InsuranceStatement.created_at.desc()).limit(300).all()
        for st in rows:  # auto-correction des bordereaux soldés à quelques centimes près (anciens arrondis)
            if st.status in ("sent", "partial") and float(st.paid_amount or 0) > 0 and float(st.total_amount or 0) - float(st.paid_amount or 0) < ROUNDING_TOLERANCE:
                _refresh_statement_status(st)
        session.flush()
        return [_statement_dict(s) for s in rows]


@router.get("/statements/{statement_id}")
def get_statement(statement_id: str, current_user: dict = Depends(require_role(ADMIN))):
    with _session() as session:
        s = session.query(InsuranceStatement).filter(InsuranceStatement.id == _uuid(statement_id)).first()
        if not s:
            raise HTTPException(status_code=404, detail="Bordereau non trouvé")
        return _statement_dict(s, with_claims=True)


@router.get("/statements/{statement_id}/pdf")
def statement_pdf(statement_id: str, current_user: dict = Depends(require_role(ADMIN))):
    """Bordereau imprimable (PDF) à transmettre à l'assureur : ventes, bénéficiaires, montants, règlements."""
    import io
    from fastapi.responses import StreamingResponse
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from database.repositories import SettingsRepository

    settings = SettingsRepository().get_all()
    pharmacy = {k: (settings.get(k) or "").strip() for k in ("pharmacy_name", "pharmacy_address", "pharmacy_phone", "pharmacy_email")}
    pharmacy["pharmacy_name"] = pharmacy["pharmacy_name"] or "DynPharma"

    def gnf(v) -> str:
        return f"{float(v or 0):,.0f}".replace(",", " ") + " GNF"

    def d(v) -> str:
        if not v:
            return ""
        return (datetime.fromisoformat(v) if isinstance(v, str) else v).strftime("%d/%m/%Y")

    with _session() as session:
        s = session.query(InsuranceStatement).filter(InsuranceStatement.id == _uuid(statement_id)).first()
        if not s:
            raise HTTPException(status_code=404, detail="Bordereau non trouvé")
        st = _statement_dict(s, with_claims=True)
        insurer = s.insurer
        insurer_lines = [insurer.name if insurer else (st["insurer_name"] or "")]
        if insurer:
            insurer_lines += [x for x in (insurer.contact_name, insurer.address, insurer.phone, insurer.email) if x]
        # Détail des produits de chaque vente : remboursables / non remboursables
        from database.models_tenant import SaleItem, SaleReturn
        return_items: dict = {}
        credit_return_ids = [_uuid(c["return_id"]) for c in st.get("credits", []) if c.get("return_id")]
        if credit_return_ids:
            for r in session.query(SaleReturn).filter(SaleReturn.id.in_(credit_return_ids)).all():
                return_items[str(r.id)] = [{"name": i.get("product_name"), "qty": num_qty(i.get("quantity") or 0), "unit_price": float(i.get("unit_price") or 0),
                                            "client": float(i.get("refund_amount") or 0), "insurer": float(i.get("insurer_refund") or 0)} for i in (r.items or [])]
        sale_ids = [_uuid(c["sale_id"]) for c in st["claims"]]
        items_by_sale: dict = {}
        if sale_ids:
            for it in session.query(SaleItem).filter(SaleItem.sale_id.in_(sale_ids)).all():
                amount = float(it.final_subtotal if it.final_subtotal is not None else it.subtotal or 0)
                items_by_sale.setdefault(str(it.sale_id), []).append({
                    "name": it.product_name, "qty": num_qty(it.quantity or 0), "unit_price": float(it.unit_price or 0),
                    "amount": amount, "refundable": not bool(getattr(it.product, "non_refundable", False)) if it.product else True,
                })

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontSize=15, alignment=0, spaceAfter=2, textColor=colors.HexColor("#0f172a"))
    small = ParagraphStyle("sm", parent=styles["Normal"], fontSize=8.5, leading=11, textColor=colors.HexColor("#334155"))
    muted = ParagraphStyle("mu", parent=small, textColor=colors.HexColor("#64748b"))
    bold = ParagraphStyle("b", parent=small, fontName="Helvetica-Bold", textColor=colors.HexColor("#0f172a"))
    cell = ParagraphStyle("c", parent=styles["Normal"], fontSize=8, leading=10)
    status_label = {"sent": "Envoyé — en attente de règlement", "partial": "Partiellement réglé", "paid": "Réglé", "draft": "Brouillon"}.get(st["status"], st["status"])

    header = Table([[
        [Paragraph(pharmacy["pharmacy_name"], h1)] + [Paragraph(v, muted) for v in (pharmacy["pharmacy_address"], pharmacy["pharmacy_phone"], pharmacy["pharmacy_email"]) if v],
        [Paragraph("Destinataire", muted)] + [Paragraph(x, bold if i == 0 else small) for i, x in enumerate(insurer_lines)],
    ]], colWidths=[14 * cm, 11 * cm])
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))

    meta = Table([[
        Paragraph(f"<b>BORDEREAU DE CRÉANCES N° {st['statement_number']}</b>", ParagraphStyle("t", parent=small, fontSize=11, leading=14)),
        Paragraph(f"Période : <b>{d(st['period_start'])} → {d(st['period_end'])}</b>", small),
        Paragraph(f"Émis le : <b>{d(st['sent_at'] or st['created_at'])}</b>", small),
        Paragraph(f"Statut : <b>{status_label}</b>", small),
    ]], colWidths=[9.5 * cm, 6 * cm, 4.5 * cm, 5 * cm])
    meta.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))

    rows = [["Date", "N° vente", "Bénéficiaire", "Assuré / Carte", "Taux", "Montant vente", "Part assurance", "Rejeté", "Net dû"]]
    item_cell = ParagraphStyle("ic", parent=cell, fontSize=7.2, leading=9, textColor=colors.HexColor("#475569"))
    item_ok = ParagraphStyle("iok", parent=item_cell, textColor=colors.HexColor("#0f766e"))
    item_no = ParagraphStyle("ino", parent=item_cell, textColor=colors.HexColor("#b91c1c"))
    item_rows, sale_rows, subtotal_rows = [], [], []
    tot_sale = tot_cov = tot_rej = tot_net = 0.0
    for c in st["claims"]:
        sale_total = float(c["covered_amount"]) + float(c["patient_amount"])
        tot_sale += sale_total; tot_cov += float(c["covered_amount"]); tot_rej += float(c["rejected_amount"]); tot_net += float(c["net_amount"])
        assured = " / ".join(x for x in (c.get("customer_name"), c.get("card_number")) if x)
        sale_rows.append(len(rows))
        rows.append([d(c["sale_date"]), c["sale_number"] or "", Paragraph(c["beneficiary_name"] or "", cell), Paragraph(assured, cell),
                     f"{float(c['coverage_rate']):.0f} %", gnf(sale_total), gnf(c["covered_amount"]), gnf(c["rejected_amount"]) if c["rejected_amount"] else "—", gnf(c["net_amount"])])
        items = items_by_sale.get(c["sale_id"], [])
        refundable_sum = sum(i["amount"] for i in items if i["refundable"])
        non_refundable_sum = sum(i["amount"] for i in items if not i["refundable"])
        for it in items:
            item_rows.append(len(rows))
            rows.append(["", "", Paragraph(f"• {it['name']}", item_cell), Paragraph(f"{it['qty']} × {gnf(it['unit_price'])}", item_cell), "",
                         Paragraph(gnf(it["amount"]), item_cell),
                         Paragraph("Remboursable" if it["refundable"] else "Non remboursable", item_ok if it["refundable"] else item_no), "", ""])
        if items:
            subtotal_rows.append(len(rows))
            rows.append(["", "", Paragraph(f"Remboursable : <b>{gnf(refundable_sum)}</b>" + (f" &nbsp;·&nbsp; Non remboursable : <b>{gnf(non_refundable_sum)}</b>" if non_refundable_sum else ""), item_cell),
                         "", "", Paragraph(f"Base remboursable : <b>{gnf(c['eligible_amount'])}</b>", item_cell), "", "", ""])
    rows.append(["", "", f"TOTAL ({len(st['claims'])} vente(s))", "", "", gnf(tot_sale), gnf(tot_cov), gnf(tot_rej) if tot_rej else "—", gnf(tot_net)])
    table = Table(rows, colWidths=[1.9 * cm, 2.6 * cm, 4.6 * cm, 4.6 * cm, 1.3 * cm, 2.6 * cm, 2.6 * cm, 2.1 * cm, 2.7 * cm], repeatRows=1)
    table_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (4, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#ccfbf1")), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("SPAN", (2, -1), (4, -1)),
    ]
    for r in sale_rows:
        table_style += [("BACKGROUND", (0, r), (-1, r), colors.HexColor("#f1f5f9")), ("FONTNAME", (0, r), (-1, r), "Helvetica-Bold")]
    for r in item_rows:
        table_style += [("TOPPADDING", (0, r), (-1, r), 1), ("BOTTOMPADDING", (0, r), (-1, r), 1), ("SPAN", (6, r), (8, r)), ("ALIGN", (6, r), (8, r), "LEFT")]
    for r in subtotal_rows:
        table_style += [("SPAN", (2, r), (4, r)), ("SPAN", (5, r), (8, r)), ("TOPPADDING", (0, r), (-1, r), 1), ("BOTTOMPADDING", (0, r), (-1, r), 3),
                        ("LINEBELOW", (0, r), (-1, r), 0.6, colors.HexColor("#94a3b8"))]
    table.setStyle(TableStyle(table_style))

    credit_item_rows, credit_head_rows = [], []
    if st.get("credits"):
        elements_credits = [["Date", "Retour", "Vente d'origine", "Bénéficiaire", "Motif", "Avoir"]]
        for cr in st["credits"]:
            credit_head_rows.append(len(elements_credits))
            elements_credits.append([d(cr["created_at"]), cr["return_number"] or "", cr["sale_number"] or "", Paragraph(cr["beneficiary_name"] or "", cell), Paragraph(cr["reason"] or "", cell), f"- {gnf(cr['amount'])}"])
            for it in return_items.get(str(cr.get("return_id") or ""), []):
                credit_item_rows.append(len(elements_credits))
                elements_credits.append(["", "", Paragraph(f"• {it['name']}", item_cell), Paragraph(f"{it['qty']} × {gnf(it['unit_price'])}", item_cell),
                                         Paragraph(f"Remboursé au client : <b>{gnf(it['client'])}</b> &nbsp;·&nbsp; Part assureur : <b>{gnf(it['insurer'])}</b>", item_cell), ""])
        elements_credits.append(["TOTAL AVOIRS (déduits du bordereau)", "", "", "", "", f"- {gnf(st['credits_amount'])}"])
    summary_rows = [["Total des créances", gnf(float(st["total_amount"]) + float(st.get("credits_amount") or 0))]]
    if st.get("credits_amount"):
        summary_rows.append(["Avoirs déduits (retours après règlement)", f"- {gnf(st['credits_amount'])}"])
    summary_rows += [["Total du bordereau", gnf(st["total_amount"])], ["Réglé à ce jour", gnf(st["paid_amount"])], ["Reste à régler", gnf(st["remaining_amount"])]]
    summary = Table(summary_rows, colWidths=[6 * cm, 4 * cm], hAlign="RIGHT")
    summary.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTSIZE", (0, 0), (-1, -1), 9), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                                 ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#0f766e")), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))

    elements = [header, Spacer(1, 0.4 * cm), meta, Spacer(1, 0.4 * cm), table]
    if st.get("credits"):
        ct = Table(elements_credits, colWidths=[2 * cm, 2.8 * cm, 2.8 * cm, 4.5 * cm, 10.2 * cm, 2.7 * cm], repeatRows=1)
        ct.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#b45309")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (5, 1), (5, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#fef3c7")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("SPAN", (0, -1), (4, -1)), ("ALIGN", (0, -1), (4, -1), "RIGHT"),
        ] + [("FONTNAME", (0, r), (-1, r), "Helvetica-Bold") for r in credit_head_rows]
          + [x for r in credit_item_rows for x in (("TOPPADDING", (0, r), (-1, r), 1), ("BOTTOMPADDING", (0, r), (-1, r), 1))]))
        elements += [Spacer(1, 0.3 * cm), Paragraph("<b>Avoirs — retours effectués sur des ventes déjà réglées</b>", small), Spacer(1, 0.1 * cm), ct]
    elements += [Spacer(1, 0.3 * cm), summary]
    if st["payments"]:
        methods = {"transfer": "Virement", "check": "Chèque", "cash": "Espèces", "mobile_money": "Mobile Money", "card": "Carte"}
        elements += [Spacer(1, 0.4 * cm), Paragraph("<b>Règlements reçus</b>", small)]
        prow = [["Date", "Mode", "Référence", "Montant"]] + [[d(p.get("date")), methods.get(p.get("method"), p.get("method") or ""), p.get("reference") or "—", gnf(p.get("amount"))] for p in st["payments"]]
        pt = Table(prow, colWidths=[3 * cm, 4 * cm, 8 * cm, 4 * cm], hAlign="LEFT")
        pt.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")), ("ALIGN", (3, 1), (3, -1), "RIGHT")]))
        elements.append(pt)
    if st.get("notes"):
        elements += [Spacer(1, 0.3 * cm), Paragraph(f"Observations : {st['notes']}", small)]
    sig = Table([[Paragraph("Pour la pharmacie<br/><br/><br/><br/>Cachet et signature", small), Paragraph("Pour l'assureur<br/><br/><br/><br/>Date, cachet et signature", small)]], colWidths=[12 * cm, 12 * cm])
    sig.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 10)]))
    elements += [Spacer(1, 0.8 * cm), sig, Spacer(1, 0.3 * cm),
                 Paragraph(f"Document généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')} par {current_user.get('employee_code') or 'DynPharma'}", muted)]

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.2 * cm, bottomMargin=1.2 * cm,
                      title=f"Bordereau {st['statement_number']}").build(elements)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="bordereau_{st["statement_number"]}.pdf"'})


@router.post("/statements")
def create_statement(data: StatementIn, current_user: dict = Depends(require_role(ADMIN))):
    """Regroupe les créances en attente de l'assureur sur la période dans un bordereau (statut « envoyé »)."""
    if data.period_end < data.period_start:
        raise HTTPException(status_code=400, detail="La fin de période doit être postérieure au début")
    with _session() as session:
        insurer_id = _uuid(data.insurer_id, "Assureur")
        if not session.query(Insurer.id).filter(Insurer.id == insurer_id).first():
            raise HTTPException(status_code=404, detail="Assureur non trouvé")
        start = datetime(data.period_start.year, data.period_start.month, data.period_start.day, tzinfo=timezone.utc)
        end = datetime(data.period_end.year, data.period_end.month, data.period_end.day, tzinfo=timezone.utc) + timedelta(days=1)
        claims = session.query(InsuranceClaim).filter(
            InsuranceClaim.insurer_id == insurer_id, InsuranceClaim.status == "pending",
            InsuranceClaim.statement_id == None, InsuranceClaim.created_at >= start, InsuranceClaim.created_at < end,
            InsuranceClaim.covered_amount - InsuranceClaim.rejected_amount > 0.009,
        ).with_for_update().all()
        if not claims:
            raise HTTPException(status_code=400, detail="Aucune créance en attente sur cette période pour cet assureur")
        # Avoirs en attente (retours après règlement) : déduits du bordereau
        credits = session.query(InsuranceCredit).filter(
            InsuranceCredit.insurer_id == insurer_id, InsuranceCredit.status == "pending", InsuranceCredit.created_at < end,
        ).with_for_update().all()
        gross = round(sum(float(c.covered_amount) - float(c.rejected_amount or 0) for c in claims), 2)
        credits_total = round(sum(float(c.amount or 0) for c in credits), 2)
        applied = []
        if credits_total > gross:  # l'avoir dépasse le bordereau : on n'applique que ce qui peut être déduit
            acc = 0.0
            for c in credits:
                if acc + float(c.amount) <= gross + 0.009:
                    applied.append(c); acc += float(c.amount)
            credits_total = round(acc, 2)
        else:
            applied = credits
        number = f"BRD-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
        s = InsuranceStatement(
            id=uuid.uuid4(), insurer_id=insurer_id, statement_number=number, period_start=data.period_start,
            period_end=data.period_end, status="sent", sent_at=datetime.now(timezone.utc), payments=[],
            notes=data.notes, created_by=current_user.get("employee_code"),
            total_amount=round(gross - credits_total, 2),
        )
        session.add(s)
        session.flush()
        for c in claims:
            c.statement_id = s.id
            c.status = "submitted"
        for c in applied:
            c.statement_id, c.status, c.applied_at = s.id, "applied", datetime.now(timezone.utc)
        session.flush()
        if s.total_amount <= 0.009:
            s.paid_amount = s.total_amount
            _refresh_statement_status(s)
            session.flush()
        session.refresh(s)
        return _statement_dict(s, with_claims=True)


@router.post("/statements/{statement_id}/payments")
def add_statement_payment(statement_id: str, data: StatementPaymentIn, current_user: dict = Depends(require_role(ADMIN))):
    """Règlement (partiel ou total) de l'assureur sur un bordereau."""
    if data.amount <= 0:
        raise HTTPException(status_code=400, detail="Le montant doit être positif")
    with _session() as session:
        s = session.query(InsuranceStatement).filter(InsuranceStatement.id == _uuid(statement_id)).with_for_update().first()
        if not s:
            raise HTTPException(status_code=404, detail="Bordereau non trouvé")
        remaining = round(float(s.total_amount or 0) - float(s.paid_amount or 0), 2)
        if s.status == "paid" or remaining <= 0:
            raise HTTPException(status_code=400, detail="Ce bordereau est déjà soldé")
        if data.amount > remaining + ROUNDING_TOLERANCE:
            raise HTTPException(status_code=400, detail=f"Le montant dépasse le reste dû ({remaining:,.0f})")
        payment = {
            "id": str(uuid.uuid4()), "amount": round(float(data.amount), 2), "method": data.method,
            "reference": data.reference, "notes": data.notes,
            "date": (data.date or datetime.now(timezone.utc).date()).isoformat(),
            "created_at": datetime.now(timezone.utc).isoformat(), "recorded_by": current_user.get("employee_code"),
        }
        s.payments = list(s.payments or []) + [payment]
        s.paid_amount = round(float(s.paid_amount or 0) + payment["amount"], 2)
        _refresh_statement_status(s)
        session.flush()
        return _statement_dict(s, with_claims=True)


@router.delete("/statements/{statement_id}")
def delete_statement(statement_id: str, current_user: dict = Depends(require_role(ADMIN))):
    """Annule un bordereau sans règlement : les créances redeviennent « en attente »."""
    with _session() as session:
        s = session.query(InsuranceStatement).filter(InsuranceStatement.id == _uuid(statement_id)).with_for_update().first()
        if not s:
            raise HTTPException(status_code=404, detail="Bordereau non trouvé")
        if float(s.paid_amount or 0) > 0:
            raise HTTPException(status_code=400, detail="Impossible d'annuler un bordereau ayant reçu un règlement")
        for c in s.claims:
            c.statement_id = None
            if c.status in ("submitted", "paid"):  # « paid » possible sans règlement si des avoirs ont soldé le bordereau
                c.status = "pending"
        for c in list(s.credits or []):
            c.statement_id, c.status, c.applied_at = None, "pending", None
        session.delete(s)
        return {"message": "Bordereau annulé"}
