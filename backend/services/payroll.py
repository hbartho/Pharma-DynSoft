"""Calcul de la paie d'un employé pour un mois.

Heures : shifts de caisse clôturés, corrigés à la main. Aucun taux légal n'est fourni : l'administrateur règle lui-même ses cotisations
et impôts (paramètre payroll_contributions) et saisit les primes et retenues.
Les cotisations retenues ne sont pas une dépense à la validation : elles le deviennent quand le commerce les verse à l'organisme.
Une avance est une dépense dès qu'elle est versée ; la paie validée ne crée une dépense que pour le reste à payer."""
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import or_, select

from database.models_tenant import Expense, PayrollProfile, Payslip, SalaryAdvance, Setting, Shift, User
from services.tz_service import get_pharmacy_tz, local_day_bounds

MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
NO_CENTS = {"GNF", "XOF", "XAF"}
CONTRIBUTIONS = "payroll_contributions"
LONG_SHIFT_MINUTES = 12 * 60     # au-delà, la clôture a sans doute été oubliée : signalé, jamais corrigé d'office


def owns_expense():
    """Condition SQL : la dépense vient d'une avance ou d'une paie."""
    return or_(select(SalaryAdvance.id).where(SalaryAdvance.expense_id == Expense.id).exists(),
               select(Payslip.id).where(Payslip.expense_id == Expense.id).exists())


def month_label(month: date) -> str:
    return f"{MONTHS[month.month - 1]} {month.year}"


def next_month(month: date) -> date:
    return (month + timedelta(days=32)).replace(day=1)


def hours_text(minutes: int) -> str:
    sign, minutes = ("-" if minutes < 0 else ""), abs(minutes)
    return f"{sign}{minutes // 60} h {minutes % 60:02d}"


def _setting(session, key: str):
    return session.query(Setting.value).filter(Setting.key == key).scalar()


def money(session, value: float) -> float:
    currency = _setting(session, "currency") or "GNF"
    return float(round(value)) if currency in NO_CENTS else round(value, 2)


def contribution_rules(session) -> list:
    return _setting(session, CONTRIBUTIONS) or []


def _contributions(session, exempt: list, salary: float, gross: float) -> list:
    """Cotisations et impôts retenus, dans l'ordre réglé : « after » est le brut moins les retenues des lignes précédentes."""
    lines, after = [], gross
    for rule in contribution_rules(session):
        base = {"salary": salary, "after": after}.get(rule["base"], gross)
        if rule["id"] in exempt or base <= 0:
            continue
        base = max(base, rule["floor"] or 0)
        if rule["ceiling"]:
            base = min(base, rule["ceiling"])
        if rule["brackets"]:
            amount, low = 0, 0
            for b in rule["brackets"]:
                top = base if b["up_to"] is None else min(base, b["up_to"])
                amount += max(0, top - low) * b["rate"] / 100
                low = max(low, top)
        else:
            amount = base * rule["employee_rate"] / 100
        amount = money(session, amount)
        after = round(after - amount, 2)
        lines.append({"id": rule["id"], "label": rule["label"], "base": round(base, 2), "rate": None if rule["brackets"] else rule["employee_rate"],
                      "amount": amount, "employer_rate": rule["employer_rate"], "employer_amount": money(session, base * rule["employer_rate"] / 100)})
    return lines


def declaration(pays: list) -> list:
    """Totaux à déclarer par cotisation, d'après les paies validées."""
    totals = {}
    for pay in pays:
        for c in pay["contributions"] if pay["validated"] else []:
            t = totals.setdefault(c["id"], {"id": c["id"], "label": c["label"], "employees": 0, "base": 0, "employee": 0, "employer": 0})
            t["employees"] += 1
            for key, value in (("base", c["base"]), ("employee", c["amount"]), ("employer", c["employer_amount"])):
                t[key] = round(t[key] + value, 2)
    return list(totals.values())


def _worked(session, user: User, month: date, slips: list, tz) -> tuple:
    """(shifts à payer, shift encore ouvert ?). Un shift fait après la validation de son mois est payé avec la paie suivante."""
    others = [s for s in slips if s.validated_at and s.month != month]
    paid = {row["id"] for s in others for row in s.snapshot["shifts"]}
    months = {month} | {s.month for s in others if s.month < month}
    rows = session.query(Shift).filter(
        Shift.user_id == user.id, Shift.started_at >= local_day_bounds(min(months), tz)[0],
        Shift.started_at < local_day_bounds(next_month(month), tz)[0]).order_by(Shift.started_at).all()
    shifts, still_open = [], False
    for s in rows:
        start = s.started_at.astimezone(tz)
        if start.date().replace(day=1) not in months or str(s.id) in paid:
            continue
        if s.is_active or not s.ended_at:
            still_open = True
            continue
        minutes = max(0, round((s.ended_at - s.started_at).total_seconds() / 60))
        shifts.append({"id": str(s.id), "date": start.date().isoformat(), "start": start.strftime("%H:%M"),
                       "end": s.ended_at.astimezone(tz).strftime("%H:%M"), "minutes": minutes,
                       "late": start.date() < month, "long": minutes > LONG_SHIFT_MINUTES})
    return shifts, still_open


def _advances(session, user: User, *conditions) -> list:
    rows = session.query(SalaryAdvance, Expense).join(Expense, Expense.id == SalaryAdvance.expense_id).filter(
        SalaryAdvance.user_id == user.id, *conditions).order_by(Expense.expense_date, Expense.created_at).all()
    return [{"id": str(a.id), "date": e.expense_date.isoformat(), "amount": e.amount, "payment_method": e.payment_method, "note": a.note,
             "in_register": e.shift_id is not None, "cancelled": e.cancelled_at is not None, "deducted": a.payslip_id is not None} for a, e in rows]


def compute(session, user: User, month: date, tz=None) -> dict:
    """Paie du mois : figée si elle est validée, sinon calculée à l'instant."""
    tz = tz or get_pharmacy_tz()
    slips = session.query(Payslip).filter(Payslip.user_id == user.id).all()
    slip: Optional[Payslip] = next((s for s in slips if s.month == month), None)
    profile = session.query(PayrollProfile).filter(PayrollProfile.user_id == user.id).first()
    cancelled = _advances(session, user, SalaryAdvance.month == month, Expense.cancelled_at.isnot(None))
    if slip and slip.validated_at:
        return {"contributions": [], "contributions_total": 0, "employer_total": 0, "year": None, **slip.snapshot, "validated": True, "validated_at": slip.validated_at.isoformat(), "validated_by": slip.validated_by,
                "problem": None, "open_shift": False, "cancelled_advances": cancelled}

    shifts, still_open = _worked(session, user, month, slips, tz)
    advances = _advances(session, user, SalaryAdvance.payslip_id.is_(None), Expense.cancelled_at.is_(None), SalaryAdvance.month <= month)
    bonuses, deductions = (slip.bonuses, slip.deductions) if slip else ([], [])
    rate = profile.hourly_rate if profile else None
    shift_minutes = sum(s["minutes"] for s in shifts)
    adjust = slip.adjust_minutes if slip else 0
    minutes = shift_minutes + adjust
    base = money(session, minutes * (rate or 0) / 60)
    bonuses_total, deductions_total = sum(b["amount"] for b in bonuses), sum(d["amount"] for d in deductions)
    gross = round(base + bonuses_total, 2)
    contributions = _contributions(session, (profile.exempt if profile else None) or [], base, gross)
    contributions_total = round(sum(c["amount"] for c in contributions), 2)
    available = round(gross - contributions_total - deductions_total, 2)
    advances_total = round(sum(a["amount"] for a in advances), 2)
    carry_in = round(sum(s.carry_out - s.carry_in for s in slips if s.validated_at), 2)
    deducted = min(max(available, 0), advances_total + carry_in)

    problem = None
    if minutes < 0:
        problem = "Vous retirez plus d'heures que l'employé n'en a fait."
    elif minutes and not rate:
        problem = "Indiquez le taux horaire de l'employé."
    elif available < 0:
        problem = "Les cotisations et retenues dépassent le salaire brut."
    elif gross == 0:
        problem = "Rien à payer : aucune heure ni prime pour ce mois."
    net = round(available - deducted, 2)
    earlier = [s.snapshot for s in slips if s.validated_at and s.month.year == month.year and s.month < month]
    year = {key: round(value + sum(e.get(key) or 0 for e in earlier), 2) for key, value in
            (("total_minutes", minutes), ("gross", gross), ("contributions_total", contributions_total), ("net", net))}
    return {
        "month": month.isoformat()[:7], "month_label": month_label(month),
        "employee": {
            "id": str(user.id), "name": user.name, "employee_code": user.employee_code, "role": user.role.value,
            "phone": user.phone, "email": user.email, "is_active": user.is_active,
            "job_title": profile.job_title if profile else None,
            "hired_on": profile.hired_on.isoformat() if profile and profile.hired_on else None,
            "birth_date": profile.birth_date.isoformat() if profile and profile.birth_date else None,
            **{k: getattr(profile, k) if profile else None for k in ("registration_number", "cnss_number", "pension_number", "family_status", "dependents")},
            "exempt": (profile.exempt if profile else None) or [],
        },
        "hourly_rate": rate, "shifts": shifts, "shift_minutes": shift_minutes,
        "adjust_minutes": adjust, "adjust_note": slip.adjust_note if slip else None, "total_minutes": minutes,
        "base": base, "bonuses": bonuses, "bonuses_total": round(bonuses_total, 2), "gross": gross,
        "contributions": contributions, "contributions_total": contributions_total,
        "employer_total": round(sum(c["employer_amount"] for c in contributions), 2), "year": year,
        "deductions": deductions, "deductions_total": round(deductions_total, 2),
        "advances": advances, "advances_total": advances_total, "carry_in": carry_in,
        "advances_deducted": round(deducted, 2), "carry_out": round(advances_total + carry_in - deducted, 2),
        "net": net, "notes": slip.notes if slip else None, "payment": None,
        "validated": False, "validated_at": None, "validated_by": None,
        "problem": problem, "open_shift": still_open, "cancelled_advances": cancelled,
    }
