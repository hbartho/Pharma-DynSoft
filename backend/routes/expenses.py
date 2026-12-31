"""Dépenses courantes du commerce (électricité, internet, loyer, salaires…). Réservé aux administrateurs, comme la comptabilité."""
from datetime import date, datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_

from auth import require_role
from database.config import db_manager
from database.models_tenant import Expense, Shift, User
from database.tenant_context import get_current_tenant
from services import payroll
from services.expenses import CASH, CATEGORIES, MANUAL_CATEGORIES, PAYROLL, category_label, totals_by_category
from services.tz_service import get_pharmacy_tz, now_local

router = APIRouter(prefix="/expenses", tags=["Expenses"])
admin_only = require_role(["admin"])

NOT_A_PAYMENT = {"credit", "debt", "mixed", "insurance"}


class ExpenseIn(BaseModel):
    expense_date: date
    category: str
    amount: float = Field(..., gt=0, le=1e12, allow_inf_nan=False)
    payment_method: str = Field(default=CASH, min_length=1, max_length=50)
    shift_id: Optional[UUID] = None      # caisse ouverte d'où viennent les espèces ; vide : argent pris ailleurs
    description: Optional[str] = Field(default=None, max_length=255)
    beneficiary: Optional[str] = Field(default=None, max_length=255)
    reference: Optional[str] = Field(default=None, max_length=100)


def get_session():
    return db_manager.get_tenant_session(get_current_tenant())


def _clean(value: Optional[str]) -> Optional[str]:
    return (value or "").strip() or None


def _available_cash(session, shift: Shift, user: User) -> float:
    from routes.shifts import compute_shift_totals
    return compute_shift_totals(session, {
        "id": shift.id, "started_at": shift.started_at, "ended_at": shift.ended_at,
        "opening_amount": shift.opening_amount, "employee_code": user.employee_code,
    })["expected_closing_amount"]


def _to_dict(e: Expense, shift: Optional[Shift] = None, user: Optional[User] = None, from_payroll: bool = False) -> dict:
    return {
        "id": str(e.id),
        "expense_date": e.expense_date.isoformat(),
        "category": e.category,
        "category_label": category_label(e.category),
        "description": e.description,
        "beneficiary": e.beneficiary,
        "amount": e.amount,
        "payment_method": e.payment_method,
        "reference": e.reference,
        "shift_id": str(e.shift_id) if e.shift_id else None,
        "register_name": user.name if user else None,
        "register_closed": bool(shift and not shift.is_active),
        "from_payroll": bool(from_payroll),
        "created_by": e.created_by,
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "cancelled_at": e.cancelled_at.isoformat() if e.cancelled_at else None,
        "cancelled_by": e.cancelled_by,
    }


def _with_register(session, query):
    return query.outerjoin(Shift, Shift.id == Expense.shift_id).outerjoin(User, User.id == Shift.user_id).with_entities(
        Expense, Shift, User, payroll.owns_expense())


def _reload(session, expense: Expense) -> dict:
    return _to_dict(*_with_register(session, session.query(Expense).filter(Expense.id == expense.id)).one())


def _get_open(session, expense_id: UUID) -> Expense:
    expense = session.query(Expense).filter(Expense.id == expense_id).with_for_update().first()
    if not expense:
        raise HTTPException(status_code=404, detail="Dépense non trouvée")
    if expense.cancelled_at:
        raise HTTPException(status_code=400, detail="Cette dépense est déjà annulée")
    if session.query(Expense.id).filter(Expense.id == expense_id, payroll.owns_expense()).first():
        raise HTTPException(status_code=400, detail="Cette dépense vient de la Gestion de paie : c'est là qu'elle se corrige ou s'annule")
    return expense


def _check(session, data: ExpenseIn, current: Optional[Expense] = None):
    """Refuse une saisie incohérente ; `current` est la dépense modifiée."""
    if data.category not in CATEGORIES:
        raise HTTPException(status_code=400, detail="Choisissez une catégorie de la liste")
    if data.category == "other" and not _clean(data.description):
        raise HTTPException(status_code=400, detail="Précisez de quelle dépense il s'agit")
    if data.expense_date > now_local().date():
        raise HTTPException(status_code=400, detail="La date de la dépense ne peut pas être dans le futur")
    if data.payment_method in NOT_A_PAYMENT:
        raise HTTPException(status_code=400, detail="Choisissez le moyen avec lequel la dépense a été payée")
    if data.shift_id and data.payment_method != CASH:
        raise HTTPException(status_code=400, detail="Seule une dépense payée en espèces peut être prise dans la caisse")

    if current and current.shift_id:
        before = session.query(Shift).filter(Shift.id == current.shift_id).with_for_update().first()
        if before and not before.is_active:
            if (data.shift_id, data.payment_method, round(data.amount, 2)) != (current.shift_id, current.payment_method, current.amount):
                raise HTTPException(status_code=400, detail="La caisse qui a payé cette dépense est clôturée : le montant et le paiement ne changent plus. "
                                                            "Annulez la dépense et enregistrez-en une nouvelle.")
            _check_date(data, before)
            return
    if not data.shift_id:
        return
    # Caisse verrouillée : deux dépenses simultanées ne peuvent pas dépenser les mêmes espèces
    shift = session.query(Shift).filter(Shift.id == data.shift_id).with_for_update().first()
    if not shift or not shift.is_active:
        raise HTTPException(status_code=400, detail="Cette caisse n'est plus ouverte : choisissez une autre caisse, ou « hors caisse »")
    _check_date(data, shift)
    available = _available_cash(session, shift, session.query(User).filter(User.id == shift.user_id).one())
    if current and current.shift_id == shift.id:
        available += current.amount
    if data.amount > available + 0.01:
        raise HTTPException(status_code=400, detail=f"Il n'y a que {max(0, round(available)):,} en espèces dans cette caisse. ".replace(",", " ")
                                                    + "Si l'argent vient d'ailleurs, choisissez « hors caisse ».")


def _check_date(data: ExpenseIn, shift: Shift):
    if data.expense_date < shift.started_at.astimezone(get_pharmacy_tz()).date():
        raise HTTPException(status_code=400, detail="Cette caisse n'était pas encore ouverte à cette date : corrigez la date, ou choisissez « hors caisse »")


def _fill(expense: Expense, data: ExpenseIn):
    expense.expense_date = data.expense_date
    expense.category = data.category
    expense.amount = round(data.amount, 2)
    expense.payment_method = data.payment_method
    expense.shift_id = data.shift_id
    expense.description = _clean(data.description)
    expense.beneficiary = _clean(data.beneficiary)
    expense.reference = _clean(data.reference)


def record_expense(session, data: ExpenseIn, current_user: dict) -> Expense:
    _check(session, data)
    expense = Expense(created_by=current_user.get("employee_code") or current_user.get("user_id"))
    _fill(expense, data)
    session.add(expense)
    session.flush()
    return expense


def mark_cancelled(expense: Expense, current_user: dict):
    expense.cancelled_at = datetime.now(timezone.utc)
    expense.cancelled_by = current_user.get("employee_code") or current_user.get("user_id")


@router.get("")
def list_expenses(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category: Optional[str] = None,
    search: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict = Depends(admin_only),
):
    """Dépenses de la période (mois en cours par défaut) ; les annulées sont listées mais jamais comptées."""
    today = now_local().date()
    start, end = start_date or today.replace(day=1), end_date or today
    with get_session() as session:
        query = session.query(Expense).filter(Expense.expense_date >= start, Expense.expense_date <= end)
        if category:
            query = query.filter(Expense.category == category)
        if search.strip():
            query = query.filter(or_(*(c.icontains(search.strip(), autoescape=True)
                                       for c in (Expense.description, Expense.beneficiary, Expense.reference))))
        by_category = totals_by_category(query)
        from_registers = totals_by_category(query.filter(Expense.shift_id.isnot(None)))
        total = query.count()
        rows = _with_register(session, query).order_by(
            Expense.expense_date.desc(), Expense.created_at.desc(), Expense.id).offset((page - 1) * limit).limit(limit).all()
        return {
            "items": [_to_dict(*row) for row in rows],
            "total": total,
            "page": page,
            "has_next": page * limit < total,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "stats": {
                "count": sum(c["count"] for c in by_category),
                "total": round(sum(c["amount"] for c in by_category), 2),
                "from_registers": round(sum(c["amount"] for c in from_registers), 2),
                "by_category": by_category,
            },
            "categories": [{"code": code, "label": label} for code, label in MANUAL_CATEGORIES.items()],
        }


@router.get("/registers")
def open_registers(current_user: dict = Depends(admin_only)):
    """Caisses ouvertes où des espèces peuvent être prises."""
    with get_session() as session:
        rows = session.query(Shift, User).join(User, User.id == Shift.user_id).filter(Shift.is_active.is_(True)).order_by(Shift.started_at).all()
        return [{
            "shift_id": str(shift.id),
            "name": user.name,
            "opened_at": shift.started_at.isoformat(),
            "is_mine": str(user.id) == str(current_user["user_id"]),
            "available": _available_cash(session, shift, user),
        } for shift, user in rows]


def _no_manual_salary(data: ExpenseIn, current: Optional[Expense] = None):
    """Les salaires, primes et avances se saisissent dans Gestion de paie (ancienne dépense déjà classée ainsi : gardée telle quelle)."""
    if data.category == PAYROLL and not (current and current.category == PAYROLL):
        raise HTTPException(status_code=400, detail="Les salaires, primes et avances se saisissent dans « Gestion de paie »")


@router.post("")
def create_expense(data: ExpenseIn, current_user: dict = Depends(admin_only)):
    _no_manual_salary(data)
    with get_session() as session:
        return _reload(session, record_expense(session, data, current_user))


@router.put("/{expense_id}")
def update_expense(expense_id: UUID, data: ExpenseIn, current_user: dict = Depends(admin_only)):
    with get_session() as session:
        expense = _get_open(session, expense_id)
        _no_manual_salary(data, expense)
        _check(session, data, expense)
        _fill(expense, data)
        session.flush()
        return _reload(session, expense)


@router.post("/{expense_id}/cancel")
def cancel_expense(expense_id: UUID, current_user: dict = Depends(admin_only)):
    """Annule sans effacer : la ligne reste visible, et l'annulation remonte vers le cloud (la synchro ne porte pas les suppressions)."""
    with get_session() as session:
        expense = _get_open(session, expense_id)
        mark_cancelled(expense, current_user)
        session.flush()
        return _reload(session, expense)
