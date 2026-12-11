from datetime import datetime
from typing import Any, Optional
import re
from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=150)
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    country: str
    state: Optional[str] = None
    timezone: str = "Asia/Kolkata"
    base_currency: str = "INR"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LeadCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    org_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    source: str
    requirement: str
    owner_id: Optional[str] = None

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        if value is None:
            return None
        normalized = re.sub(r"[\s-]", "", value.strip())
        if not re.fullmatch(r"\+?\d{8,15}", normalized):
            raise ValueError("Enter a valid phone number.")
        return normalized


class LeadPatch(BaseModel):
    version: int
    name: Optional[str] = None
    org_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    requirement: Optional[str] = None
    owner_id: Optional[str] = None


class LeadAction(BaseModel):
    reason: Optional[str] = None
    need: Optional[str] = None
    budget: Optional[str] = None
    decision_maker: Optional[str] = None
    timeline: Optional[str] = None


class ConvertLead(BaseModel):
    client_id: Optional[str] = None
    client_name: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[EmailStr] = None
    deal_title: str
    value: float
    currency: str
    expected_close: datetime


class ClientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    industry: Optional[str] = None
    website: Optional[str] = None
    billing_address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    gstin: Optional[str] = None
    currency: str = "INR"
    owner_id: Optional[str] = None


class DealCreate(BaseModel):
    client_id: str
    contact_id: Optional[str] = None
    lead_id: Optional[str] = None
    title: str
    value: float
    currency: str
    expected_close: datetime


class StageChange(BaseModel):
    stage: str
    reason: Optional[str] = None
    version: int


class RecordVersion(BaseModel):
    version: int


class QuotationCreate(BaseModel):
    deal_id: Optional[str] = None
    proposal_id: Optional[str] = None
    client_id: str
    contact_id: Optional[str] = None
    title: str
    doc_date: datetime
    valid_until: datetime
    currency: str
    overall_discount_pct: float = 0
    terms: Optional[str] = None
    delivery_terms: Optional[str] = None
    notes: Optional[str] = None
    items: list[dict[str, Any]]


class InvoiceCreate(BaseModel):
    client_id: str
    quotation_id: Optional[str] = None
    contract_id: Optional[str] = None
    period_start: Optional[datetime] = None
    doc_date: datetime
    due_date: datetime
    currency: str
    billing_snapshot: dict[str, Any]
    subtotal: float
    discount_total: float = 0
    tax_total: float = 0
    grand_total: float


class PaymentCreate(BaseModel):
    invoice_id: str
    paid_on: datetime
    amount: float
    tds_amount: float = 0
    method: str
    reference: Optional[str] = None


class TicketCreate(BaseModel):
    client_id: Optional[str] = None
    contact_id: Optional[str] = None
    requester_email: EmailStr
    subject: str
    description: str
    priority: str = "Medium"
