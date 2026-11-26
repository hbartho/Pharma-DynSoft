from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import date
from datetime import date as DateType


class InsurerIn(BaseModel):
    name: str
    code: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    contact_name: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = True


class EmployerIn(BaseModel):
    name: str
    insurer_id: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    contact_name: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = True


class DependentIn(BaseModel):
    name: str
    relationship_type: str = "enfant"
    birth_date: Optional[date] = None
    is_active: Optional[bool] = True


class MemberIn(BaseModel):
    customer_id: str
    insurer_id: str
    employer_id: Optional[str] = None
    card_number: str
    coverage_rate: float = Field(80, ge=0, le=100)
    ceiling_amount: Optional[float] = None
    ceiling_period: Optional[str] = None  # month | year
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = True
    dependents: Optional[List[DependentIn]] = None


class MemberUpdate(BaseModel):
    insurer_id: Optional[str] = None
    employer_id: Optional[str] = None
    card_number: Optional[str] = None
    coverage_rate: Optional[float] = Field(None, ge=0, le=100)
    ceiling_amount: Optional[float] = None
    ceiling_period: Optional[str] = None
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class SaleInsurance(BaseModel):
    """Bloc assurance envoyé avec une vente."""
    member_id: str
    dependent_id: Optional[str] = None
    coverage_rate: float = Field(..., ge=0, le=100)


class StatementIn(BaseModel):
    insurer_id: str
    period_start: date
    period_end: date
    notes: Optional[str] = None


class StatementPaymentIn(BaseModel):
    amount: float
    method: str = "transfer"
    reference: Optional[str] = None
    date: Optional[DateType] = None
    notes: Optional[str] = None


class ClaimRejectIn(BaseModel):
    amount: Optional[float] = None  # défaut : tout le montant couvert restant
    reason: str
    create_customer_debt: bool = True
