"""Calculs assurance : plafond par période, base remboursable, part assurance / part client."""
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func

from database.models_tenant import InsuredMember, InsuredDependent, InsuranceClaim, InsuranceCredit, Product


def period_start(period: Optional[str], today: Optional[date] = None) -> Optional[date]:
    today = today or datetime.now(timezone.utc).date()
    if period == "month":
        return today.replace(day=1)
    if period == "year":
        return today.replace(month=1, day=1)
    return None


def used_in_period(session, member: InsuredMember) -> float:
    """Montant déjà pris en charge sur la période du plafond (rejets déduits)."""
    q = session.query(func.coalesce(func.sum(InsuranceClaim.covered_amount - InsuranceClaim.rejected_amount), 0.0)).filter(
        InsuranceClaim.member_id == member.id
    )
    start = period_start(member.ceiling_period)
    credits = session.query(func.coalesce(func.sum(InsuranceCredit.amount), 0.0)).filter(InsuranceCredit.member_id == member.id)
    if start:
        since = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
        q = q.filter(InsuranceClaim.created_at >= since)
        credits = credits.filter(InsuranceCredit.created_at >= since)
    return max(0.0, float(q.scalar() or 0) - float(credits.scalar() or 0))


def remaining_ceiling(session, member: InsuredMember) -> Optional[float]:
    if not member.ceiling_amount:
        return None
    return max(0.0, float(member.ceiling_amount) - used_in_period(session, member))


def card_valid(member: InsuredMember, today: Optional[date] = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    if not member.is_active:
        return False
    if member.valid_from and member.valid_from > today:
        return False
    if member.valid_until and member.valid_until < today:
        return False
    return True


def dependent_dict(d: InsuredDependent) -> Dict[str, Any]:
    return {
        "id": str(d.id), "member_id": str(d.member_id), "name": d.name, "relationship_type": d.relationship_type,
        "birth_date": d.birth_date.isoformat() if d.birth_date else None, "is_active": d.is_active,
    }


def member_dict(session, m: InsuredMember, with_usage: bool = True) -> Dict[str, Any]:
    out = {
        "id": str(m.id), "customer_id": str(m.customer_id), "customer_name": m.customer.name if m.customer else None,
        "customer_phone": m.customer.phone if m.customer else None,
        "insurer_id": str(m.insurer_id), "insurer_name": m.insurer.name if m.insurer else None,
        "employer_id": str(m.employer_id) if m.employer_id else None, "employer_name": m.employer.name if m.employer else None,
        "card_number": m.card_number, "coverage_rate": float(m.coverage_rate or 0),
        "ceiling_amount": float(m.ceiling_amount) if m.ceiling_amount is not None else None, "ceiling_period": m.ceiling_period,
        "valid_from": m.valid_from.isoformat() if m.valid_from else None,
        "valid_until": m.valid_until.isoformat() if m.valid_until else None,
        "notes": m.notes, "is_active": m.is_active, "is_valid": card_valid(m),
        "dependents": [dependent_dict(d) for d in m.dependents if d.is_active],
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }
    if with_usage:
        out["used_in_period"] = round(used_in_period(session, m), 2)
        out["remaining_ceiling"] = remaining_ceiling(session, m)
    return out


def compute_coverage(session, member: InsuredMember, rate: float, items: List[Dict[str, Any]],
                     products: Dict[uuid.UUID, Product], sale_total: float) -> Dict[str, float]:
    """Base remboursable = lignes remboursables (rabais ligne déduits) × ratio du rabais global ; part assurance plafonnée."""
    if rate < 0 or rate > 100:
        raise ValueError("Le taux de prise en charge doit être compris entre 0 et 100")
    gross_after_item_discount = 0.0
    eligible = 0.0
    for it in items:
        product = products.get(uuid.UUID(str(it["product_id"])))
        line = float(it["quantity"]) * float(it["unit_price"]) - float(it.get("discount_amount") or 0)
        gross_after_item_discount += line
        if product is not None and not getattr(product, "non_refundable", False):
            eligible += line
    ratio = (sale_total / gross_after_item_discount) if gross_after_item_discount > 0 else 0.0
    eligible = round(min(eligible * ratio, sale_total), 2)
    covered = float(round(eligible * rate / 100.0))  # part assureur en unités entières (GNF) : pas de centimes sur les bordereaux
    remaining = remaining_ceiling(session, member)
    ceiling_applied = False
    if remaining is not None and covered > remaining:
        covered = float(round(remaining))
        ceiling_applied = True
    patient = round(sale_total - covered, 2)
    return {"eligible_amount": eligible, "covered_amount": covered, "patient_amount": patient,
            "ceiling_applied": ceiling_applied, "remaining_ceiling": remaining}
