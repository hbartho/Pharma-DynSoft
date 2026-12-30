"""Gestion de paie : taux horaire, avances, primes, validation et bulletin PDF. Réservée aux administrateurs."""
import io
from datetime import date, datetime, timezone
from typing import List, Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from auth import require_role
from database.config import db_manager
from database.models_tenant import Expense, PayrollProfile, Payslip, SalaryAdvance, Setting, User
from database.tenant_context import get_current_tenant
from routes.expenses import ExpenseIn, mark_cancelled, record_expense
from services.expenses import CASH
from services.payroll import CONTRIBUTIONS, compute, contribution_rules, declaration, money, month_label
from services.tz_service import get_pharmacy_tz, now_local

router = APIRouter(prefix="/payroll", tags=["Payroll"])
admin_only = require_role(["admin"])
Month = Query(..., pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")


class ProfileIn(BaseModel):
    hourly_rate: Optional[float] = Field(default=None, gt=0, le=1e9, allow_inf_nan=False)
    job_title: Optional[str] = Field(default=None, max_length=100)
    hired_on: Optional[date] = None
    registration_number: Optional[str] = Field(default=None, max_length=50)
    cnss_number: Optional[str] = Field(default=None, max_length=50)
    pension_number: Optional[str] = Field(default=None, max_length=50)
    birth_date: Optional[date] = None
    family_status: Optional[str] = Field(default=None, max_length=30)
    dependents: Optional[int] = Field(default=None, ge=0, le=50)
    exempt: List[str] = Field(default_factory=list, max_length=20)


class Bracket(BaseModel):
    up_to: Optional[float] = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)      # vide : sans limite
    rate: float = Field(..., ge=0, le=100, allow_inf_nan=False)


class Contribution(BaseModel):
    """Cotisation ou impôt : taux unique, ou tranches progressives pour la part de l'employé."""
    id: Optional[str] = Field(default=None, max_length=40)
    label: str = Field(..., max_length=60)
    base: Literal["gross", "salary", "after"] = "gross"
    employee_rate: float = Field(default=0, ge=0, le=100, allow_inf_nan=False)
    employer_rate: float = Field(default=0, ge=0, le=100, allow_inf_nan=False)
    floor: Optional[float] = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    ceiling: Optional[float] = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    brackets: List[Bracket] = Field(default_factory=list, max_length=15)

    @model_validator(mode="after")
    def coherent(self):
        self.label = self.label.strip()
        if not self.label:
            raise ValueError("Libellé obligatoire")
        if self.floor and self.ceiling and self.floor > self.ceiling:
            raise ValueError("Le plancher dépasse le plafond")
        limits = [b.up_to for b in self.brackets]
        if None in limits[:-1] or any(a >= b for a, b in zip(limits, limits[1:]) if b is not None):
            raise ValueError("Les tranches doivent être croissantes, seule la dernière peut être sans limite")
        return self


class ContributionsIn(BaseModel):
    items: List[Contribution] = Field(..., max_length=20)


class Line(BaseModel):
    label: str = Field(..., max_length=100)
    amount: float = Field(..., gt=0, le=1e12, allow_inf_nan=False)

    @field_validator("label")
    @classmethod
    def named(cls, value):
        if not value.strip():
            raise ValueError("Libellé obligatoire")
        return value.strip()


class SlipIn(BaseModel):
    adjust_minutes: int = Field(default=0, ge=-60000, le=60000)
    adjust_note: Optional[str] = Field(default=None, max_length=255)
    bonuses: List[Line] = Field(default_factory=list, max_length=20)
    deductions: List[Line] = Field(default_factory=list, max_length=20)
    notes: Optional[str] = Field(default=None, max_length=500)


class PaymentIn(BaseModel):
    payment_date: date
    payment_method: str = Field(default=CASH, min_length=1, max_length=50)
    shift_id: Optional[UUID] = None      # caisse ouverte d'où viennent les espèces ; vide : argent pris ailleurs
    reference: Optional[str] = Field(default=None, max_length=100)


class AdvanceIn(PaymentIn):
    amount: float = Field(..., gt=0, le=1e12, allow_inf_nan=False)
    note: Optional[str] = Field(default=None, max_length=200)


class ValidateIn(PaymentIn):
    expected_net: float      # net affiché à l'écran : refusé s'il a changé entre-temps


def get_session():
    return db_manager.get_tenant_session(get_current_tenant())


def _letterhead() -> dict:
    """Paramètres pour l'en-tête du bulletin ; adresse et contacts laissés vides : ceux de la fiche du commerce."""
    from database.models_master import Tenant
    from database.repositories import SettingsRepository
    settings = SettingsRepository().get_all()
    with db_manager.get_master_session() as session:
        tenant = session.query(Tenant).filter(Tenant.slug == get_current_tenant()).first()
        for key in ("address", "phone", "email"):
            settings[f"pharmacy_{key}"] = (settings.get(f"pharmacy_{key}") or "").strip() or getattr(tenant, key, None)
    return settings


def _clean(value: Optional[str]) -> Optional[str]:
    return (value or "").strip() or None


def _month(value: str) -> date:
    month = date.fromisoformat(f"{value}-01")
    if month > now_local().date():
        raise HTTPException(status_code=400, detail="Ce mois n'a pas encore commencé")
    return month


def _employee(session, user_id: UUID, lock: bool = False) -> User:
    """Verrouillé pendant une écriture : une avance et une validation simultanées ne se croisent pas."""
    query = session.query(User).filter(User.id == user_id)
    user = (query.with_for_update() if lock else query).first()
    if not user:
        raise HTTPException(status_code=404, detail="Employé non trouvé")
    return user


def _slip(session, user: User, month: date, create: bool = False) -> Optional[Payslip]:
    slip = session.query(Payslip).filter(Payslip.user_id == user.id, Payslip.month == month).first()
    if slip and slip.validated_at:
        raise HTTPException(status_code=400, detail=f"La paie de {month_label(month)} est déjà validée")
    if not slip and create:
        slip = Payslip(user_id=user.id, month=month, adjust_minutes=0, bonuses=[], deductions=[], carry_in=0, carry_out=0)
        session.add(slip)
        session.flush()
    return slip


def _pay(session, user: User, data: PaymentIn, amount: float, description: str, current_user: dict) -> Expense:
    return record_expense(session, ExpenseIn(
        expense_date=data.payment_date, category="salaries", amount=amount, payment_method=data.payment_method, shift_id=data.shift_id,
        description=description[:255], beneficiary=user.name, reference=data.reference), current_user)


def _month_pays(session, first: date) -> list:
    """Paies du mois ; un compte désactivé n'apparaît que s'il lui reste quelque chose à payer ou à déduire."""
    tz = get_pharmacy_tz()
    pays = [(user, compute(session, user, first, tz)) for user in session.query(User).order_by(User.name).all()]
    return [p for user, p in pays if user.is_active or p["validated"] or p["gross"] or p["shift_minutes"] or p["advances_total"] or p["carry_in"]]


@router.get("/contributions")
def get_contributions(current_user: dict = Depends(admin_only)):
    with get_session() as session:
        return {"items": contribution_rules(session)}


@router.put("/contributions")
def save_contributions(data: ContributionsIn, current_user: dict = Depends(admin_only)):
    """Vaut pour les paies pas encore validées : celles déjà validées gardent leurs montants."""
    items = [{**c.model_dump(), "id": c.id or uuid4().hex} for c in data.items]
    if len({c["id"] for c in items}) != len(items):
        raise HTTPException(status_code=400, detail="La même cotisation est envoyée deux fois")
    with get_session() as session:
        setting = session.query(Setting).filter(Setting.key == CONTRIBUTIONS).first()
        if not setting:
            setting = Setting(key=CONTRIBUTIONS)
            session.add(setting)
        setting.value = items
        session.flush()
    return {"items": items}


@router.get("/declaration")
def export_declaration(month: str = Month, current_user: dict = Depends(admin_only)):
    """État mensuel des cotisations (Excel) : une ligne par employé et par cotisation, puis les totaux. Paies validées seulement."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    from database.repositories import SettingsRepository
    first = _month(month)
    with get_session() as session:
        pays = [p for p in _month_pays(session, first) if p["validated"]]
    settings = SettingsRepository().get_all()
    # Une saisie qui commence par = + - @ serait lue comme une formule par Excel
    safe = lambda v: f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v
    wb = Workbook()
    ws = wb.active
    ws.title = "Cotisations"

    def row(values, bold=False, head=False):
        ws.append([safe(v) for v in values])
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=bold or head, color="FFFFFF" if head else None)
            if head:
                cell.fill = PatternFill("solid", start_color="0F766E")
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.##"

    row([settings.get("pharmacy_name") or ""], bold=True)
    row([f"Cotisations à déclarer - {month_label(first)} - montants en {settings.get('currency') or 'GNF'}"])
    row([])
    row(["Employé", "Matricule", "N° CNSS", "Salaire brut", "Cotisation", "Base", "Part employé", "Part employeur", "Total"], head=True)
    for p in pays:
        e = p["employee"]
        for c in p["contributions"]:
            row([e["name"], e.get("registration_number") or e["employee_code"], e.get("cnss_number") or "", p["gross"], c["label"], c["base"],
                 c["amount"], c["employer_amount"], round(c["amount"] + c["employer_amount"], 2)])
    row([])
    row(["Total par cotisation", "", "", "Employés", "Cotisation", "Base", "Part employé", "Part employeur", "Total"], head=True)
    for t in declaration(pays):
        row(["", "", "", t["employees"], t["label"], t["base"], t["employee"], t["employer"], round(t["employee"] + t["employer"], 2)], bold=True)
    for letter, width in zip("ABCDEFGHI", (28, 16, 18, 16, 24, 16, 16, 16, 16)):
        ws.column_dimensions[letter].width = width
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="cotisations_{month}.xlsx"'})


@router.get("")
def list_payroll(month: str = Month, current_user: dict = Depends(admin_only)):
    first = _month(month)
    with get_session() as session:
        pays = _month_pays(session, first)
    rows = [{k: p[k] for k in ("employee", "hourly_rate", "total_minutes", "gross", "bonuses_total", "contributions_total", "deductions_total",
                               "advances_total", "net", "validated", "problem")} for p in pays]
    return {
        "month": month, "month_label": month_label(first), "items": rows,
        "to_pay": round(sum(r["net"] for r in rows if not r["validated"] and not r["problem"]), 2),
        "paid": round(sum(r["net"] for r in rows if r["validated"]), 2),
        "advances": round(sum(r["advances_total"] for r in rows), 2),
        "declaration": declaration(pays),
    }


@router.get("/{user_id}")
def get_payroll(user_id: UUID, month: str = Month, current_user: dict = Depends(admin_only)):
    first = _month(month)
    with get_session() as session:
        return compute(session, _employee(session, user_id), first)


@router.put("/{user_id}/profile")
def update_profile(user_id: UUID, data: ProfileIn, current_user: dict = Depends(admin_only)):
    """Le nouveau taux vaut pour les paies à venir : celles déjà validées gardent le leur."""
    with get_session() as session:
        user = _employee(session, user_id, lock=True)
        profile = session.query(PayrollProfile).filter(PayrollProfile.user_id == user.id).first()
        if not profile:
            profile = PayrollProfile(user_id=user.id)
            session.add(profile)
        profile.hourly_rate, profile.job_title, profile.hired_on = data.hourly_rate, _clean(data.job_title), data.hired_on
        for key in ("registration_number", "cnss_number", "pension_number", "family_status"):
            setattr(profile, key, _clean(getattr(data, key)))
        profile.birth_date, profile.dependents, profile.exempt = data.birth_date, data.dependents, data.exempt
        session.flush()
        return {"hourly_rate": profile.hourly_rate, "job_title": profile.job_title,
                "hired_on": profile.hired_on.isoformat() if profile.hired_on else None}


@router.put("/{user_id}")
def save_payroll(user_id: UUID, data: SlipIn, month: str = Month, current_user: dict = Depends(admin_only)):
    """Enregistre la préparation (heures corrigées, primes, retenues) et rend la paie recalculée."""
    first = _month(month)
    with get_session() as session:
        user = _employee(session, user_id, lock=True)
        slip = _slip(session, user, first, create=True)
        slip.adjust_minutes, slip.adjust_note, slip.notes = data.adjust_minutes, _clean(data.adjust_note), _clean(data.notes)
        slip.bonuses = [{"label": x.label, "amount": money(session, x.amount)} for x in data.bonuses]
        slip.deductions = [{"label": x.label, "amount": money(session, x.amount)} for x in data.deductions]
        session.flush()
        return compute(session, user, first)


@router.post("/{user_id}/advances")
def add_advance(user_id: UUID, data: AdvanceIn, month: str = Month, current_user: dict = Depends(admin_only)):
    """Avance versée : comptée en dépense tout de suite, déduite de la paie du mois."""
    first = _month(month)
    with get_session() as session:
        user = _employee(session, user_id, lock=True)
        _slip(session, user, first)
        note = _clean(data.note)
        amount = money(session, data.amount)
        if amount <= 0:
            raise HTTPException(status_code=400, detail="Entrez un montant supérieur à 0")
        expense = _pay(session, user, data, amount, f"Avance sur salaire {month_label(first)}" + (f" : {note}" if note else ""), current_user)
        session.add(SalaryAdvance(user_id=user.id, month=first, note=note, expense_id=expense.id))
        session.flush()
        return compute(session, user, first)


@router.post("/advances/{advance_id}/cancel")
def cancel_advance(advance_id: UUID, current_user: dict = Depends(admin_only)):
    with get_session() as session:
        found = session.query(SalaryAdvance.user_id).filter(SalaryAdvance.id == advance_id).first()
        if not found:
            raise HTTPException(status_code=404, detail="Avance non trouvée")
        user = _employee(session, found.user_id, lock=True)
        advance = session.query(SalaryAdvance).filter(SalaryAdvance.id == advance_id).one()
        if advance.payslip_id:
            raise HTTPException(status_code=400, detail="Cette avance est déjà déduite d'une paie validée : rouvrez d'abord cette paie")
        expense = session.query(Expense).filter(Expense.id == advance.expense_id).with_for_update().one()
        if expense.cancelled_at:
            raise HTTPException(status_code=400, detail="Cette avance est déjà annulée")
        mark_cancelled(expense, current_user)
        session.flush()
        return compute(session, user, advance.month)


@router.post("/{user_id}/validate")
def validate_payroll(user_id: UUID, data: ValidateIn, month: str = Month, current_user: dict = Depends(admin_only)):
    """Fige la paie et enregistre le net payé en dépense ; les avances y sont déjà depuis leur versement."""
    first = _month(month)
    with get_session() as session:
        user = _employee(session, user_id, lock=True)
        slip = _slip(session, user, first, create=True)
        pay = compute(session, user, first)
        if pay["problem"]:
            raise HTTPException(status_code=400, detail=pay["problem"])
        if abs(pay["net"] - data.expected_net) > 0.01:
            raise HTTPException(status_code=409, detail="Le montant a changé depuis l'affichage (heures ou avances) : vérifiez la paie puis validez de nouveau")
        if not first <= data.payment_date <= now_local().date():
            raise HTTPException(status_code=400, detail="La date de paiement doit être comprise entre le début du mois payé et aujourd'hui")
        expense = _pay(session, user, data, pay["net"], f"Paie {pay['month_label']}", current_user) if pay["net"] > 0 else None
        pay["payment"] = {"date": data.payment_date.isoformat(), "method": data.payment_method if expense else None,
                          "reference": _clean(data.reference) if expense else None, "in_register": bool(expense and expense.shift_id)}
        slip.snapshot = {k: v for k, v in pay.items() if k not in ("validated", "validated_at", "validated_by", "problem", "open_shift", "cancelled_advances")}
        slip.net_amount, slip.carry_in, slip.carry_out = pay["net"], pay["carry_in"], pay["carry_out"]
        slip.expense_id = expense.id if expense else None
        slip.validated_at = datetime.now(timezone.utc)
        slip.validated_by = current_user.get("employee_code") or current_user.get("user_id")
        session.query(SalaryAdvance).filter(SalaryAdvance.id.in_([UUID(a["id"]) for a in pay["advances"]])).update(
            {"payslip_id": slip.id}, synchronize_session=False)
        session.flush()
        return compute(session, user, first)


@router.post("/{user_id}/reopen")
def reopen_payroll(user_id: UUID, month: str = Month, current_user: dict = Depends(admin_only)):
    """Annule la validation : la dépense du net est annulée, les avances (toujours versées) sont de nouveau à déduire."""
    first = _month(month)
    with get_session() as session:
        user = _employee(session, user_id, lock=True)
        slip = session.query(Payslip).filter(Payslip.user_id == user.id, Payslip.month == first).first()
        if not slip or not slip.validated_at:
            raise HTTPException(status_code=400, detail="Cette paie n'est pas validée")
        later = session.query(Payslip).filter(Payslip.user_id == user.id, Payslip.validated_at > slip.validated_at).order_by(Payslip.validated_at.desc()).first()
        if later:
            raise HTTPException(status_code=400, detail=f"La paie de {month_label(later.month)} a été validée après celle-ci : rouvrez-la d'abord")
        if slip.expense_id:
            expense = session.query(Expense).filter(Expense.id == slip.expense_id).with_for_update().one()
            if not expense.cancelled_at:
                mark_cancelled(expense, current_user)
        session.query(SalaryAdvance).filter(SalaryAdvance.payslip_id == slip.id).update({"payslip_id": None}, synchronize_session=False)
        slip.snapshot = slip.net_amount = slip.expense_id = slip.validated_at = slip.validated_by = None
        slip.carry_in = slip.carry_out = 0
        session.flush()
        return compute(session, user, first)


@router.get("/{user_id}/pdf")
def payslip_pdf(user_id: UUID, month: str = Month, current_user: dict = Depends(admin_only)):
    from services.payroll_pdf import build
    first = _month(month)
    with get_session() as session:
        pay = compute(session, _employee(session, user_id), first)
    name = "".join(c if c.isascii() and c.isalnum() else "_" for c in pay["employee"]["employee_code"])
    return StreamingResponse(io.BytesIO(build(pay, _letterhead())), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="bulletin_{month}_{name}.pdf"'})
