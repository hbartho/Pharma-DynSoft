"""Assurance : assureurs, entreprises, cartes d'assuré / ayants droit, créances, bordereaux et règlements."""
import uuid
from datetime import datetime, timezone, timedelta, date
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy import func, or_

from auth import get_current_user, require_role
from database.config import db_manager
from database.tenant_context import get_current_tenant
from database.models_tenant import (
    Insurer, Employer, InsuredMember, InsuredDependent, InsuranceClaim, InsuranceStatement,
    Customer, Debt, DebtStatus, Sale,
)
from models.insurance import (
    InsurerIn, EmployerIn, MemberIn, MemberUpdate, DependentIn, StatementIn, StatementPaymentIn, ClaimRejectIn,
)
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
    }
    if with_claims:
        d["claims"] = [_claim_dict(c) for c in sorted(s.claims, key=lambda c: c.created_at or datetime.min.replace(tzinfo=timezone.utc))]
    return d


ROUNDING_TOLERANCE = 0.5  # reste inférieur à une unité monétaire (centimes issus du taux) = soldé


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
        return [_party_dict(i, {
            "code": i.code, "members_count": int(members.get(i.id, 0)),
            "pending_amount": round(float(pending.get(i.id, 0) or 0), 2),
            "submitted_amount": round(float(submitted.get(i.id, 0) or 0), 2),
            "outstanding_amount": round(float(pending.get(i.id, 0) or 0) + float(submitted.get(i.id, 0) or 0), 2),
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
        return {"pending": round(pending, 2), "submitted": round(submitted, 2), "outstanding": round(pending + submitted, 2),
                "paid": round(paid, 2), "rejected": round(rejected, 2),
                "claims_count": session.query(func.count(InsuranceClaim.id)).scalar() or 0}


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
        number = f"BRD-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
        s = InsuranceStatement(
            id=uuid.uuid4(), insurer_id=insurer_id, statement_number=number, period_start=data.period_start,
            period_end=data.period_end, status="sent", sent_at=datetime.now(timezone.utc), payments=[],
            notes=data.notes, created_by=current_user.get("employee_code"),
            total_amount=round(sum(float(c.covered_amount) - float(c.rejected_amount or 0) for c in claims), 2),
        )
        session.add(s)
        session.flush()
        for c in claims:
            c.statement_id = s.id
            c.status = "submitted"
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
            if c.status == "submitted":
                c.status = "pending"
        session.delete(s)
        return {"message": "Bordereau annulé"}
