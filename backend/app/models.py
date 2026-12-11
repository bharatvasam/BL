import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy import JSON
from sqlalchemy.orm import relationship
from .db import Base


def uid():
    return str(uuid.uuid4())


class TimestampMixin:
    id = Column(String, primary_key=True, default=uid)
    company_id = Column(String, index=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(String, nullable=True)
    version = Column(Integer, default=1, nullable=False)
    archived_at = Column(DateTime, nullable=True)


class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    name = Column(String(150), nullable=False)
    status = Column(String(20), default="Active")
    country = Column(String(80), nullable=False)
    state = Column(String(80), nullable=True)
    timezone = Column(String(80), default="Asia/Kolkata")
    base_currency = Column(String(3), default="INR")
    discount_limit_pct = Column(Numeric(5, 2), default=20)


class User(TimestampMixin, Base):
    __tablename__ = "users"
    company_id = Column(String, index=True, nullable=False)
    name = Column(String(150), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String, nullable=True)
    role = Column(String(20), nullable=False)
    manager_id = Column(String, nullable=True)
    status = Column(String(20), default="Active")


class AuthToken(TimestampMixin, Base):
    __tablename__ = "auth_tokens"
    company_id = Column(String, index=True, nullable=False)
    user_id = Column(String, nullable=False)
    type = Column(String(20), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)


class NumberSequence(TimestampMixin, Base):
    __tablename__ = "number_sequences"
    company_id = Column(String, index=True, nullable=False)
    record_type = Column(String(10), nullable=False)
    fin_year = Column(Integer, nullable=False)
    last_number = Column(Integer, default=0, nullable=False)
    __table_args__ = (
        UniqueConstraint("company_id", "record_type", "fin_year", name="uq_number_sequence_company_type_year"),
    )


class Lead(TimestampMixin, Base):
    __tablename__ = "leads"
    number = Column(String(40), nullable=True)
    name = Column(String(150), nullable=False)
    org_name = Column(String(150), nullable=True)
    email = Column(String(254), nullable=True)
    phone = Column(String(30), nullable=True)
    source = Column(String(30), nullable=False)
    requirement = Column(Text, nullable=False)
    status = Column(String(30), default="New")
    owner_id = Column(String, nullable=True)
    need = Column(Text, nullable=True)
    budget = Column(String(100), nullable=True)
    decision_maker = Column(String(150), nullable=True)
    timeline = Column(String(100), nullable=True)
    lost_reason = Column(String(500), nullable=True)
    consent_at = Column(DateTime, nullable=True)


class Client(TimestampMixin, Base):
    __tablename__ = "clients"
    number = Column(String(40), nullable=True)
    name = Column(String(150), nullable=False)
    status = Column(String(30), default="Prospect")
    industry = Column(String(100), nullable=True)
    website = Column(String(254), nullable=True)
    billing_address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    gstin = Column(String(30), nullable=True)
    currency = Column(String(3), default="INR")
    owner_id = Column(String, nullable=True)


class Contact(TimestampMixin, Base):
    __tablename__ = "contacts"
    client_id = Column(String, nullable=False)
    name = Column(String(150), nullable=False)
    designation = Column(String(150), nullable=True)
    email = Column(String(254), nullable=True)
    phone = Column(String(30), nullable=True)
    role = Column(String(30), default="Decision maker")
    is_primary = Column(Boolean, default=False)
    do_not_contact = Column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("company_id", "client_id", "is_primary", name="uq_one_primary_flag"),)


class Deal(TimestampMixin, Base):
    __tablename__ = "deals"
    number = Column(String(40), nullable=True)
    client_id = Column(String, nullable=False)
    contact_id = Column(String, nullable=True)
    lead_id = Column(String, nullable=True)
    title = Column(String(150), nullable=False)
    value = Column(Numeric(14, 2), nullable=False)
    currency = Column(String(3), nullable=False)
    stage = Column(String(30), default="Discovery")
    probability = Column(Integer, default=20)
    expected_close = Column(DateTime, nullable=False)
    owner_id = Column(String, nullable=True)
    lost_reason = Column(String(500), nullable=True)


class Activity(TimestampMixin, Base):
    __tablename__ = "activities"
    record_type = Column(String(30), nullable=False)
    record_id = Column(String, nullable=False)
    type = Column(String(30), nullable=False)
    direction = Column(String(20), nullable=True)
    subject = Column(String(150), nullable=True)
    body = Column(Text, nullable=True)
    occurred_at = Column(DateTime, default=datetime.utcnow)
    participants = Column(JSON, nullable=True)
    delivery_status = Column(String(30), nullable=True)


class FollowUp(TimestampMixin, Base):
    __tablename__ = "follow_ups"
    record_type = Column(String(30), nullable=False)
    record_id = Column(String, nullable=False)
    type = Column(String(30), nullable=False)
    subject = Column(String(150), nullable=False)
    owner_id = Column(String, nullable=False)
    due_at = Column(DateTime, nullable=False)
    status = Column(String(30), default="Open")
    outcome = Column(Text, nullable=True)


class Template(TimestampMixin, Base):
    __tablename__ = "templates"
    name = Column(String(150), nullable=False)
    doc_type = Column(String(30), nullable=False)
    content = Column(JSON, nullable=False)
    is_active = Column(Boolean, default=True)


class DocumentBase(TimestampMixin, Base):
    __abstract__ = True
    number = Column(String(40), nullable=True)
    version_no = Column(Integer, default=1)
    deal_id = Column(String, nullable=True)
    client_id = Column(String, nullable=False)
    contact_id = Column(String, nullable=True)
    title = Column(String(150), nullable=False)
    doc_date = Column(DateTime, nullable=False)
    status = Column(String(30), default="Draft")
    owner_id = Column(String, nullable=False)


class Proposal(DocumentBase):
    __tablename__ = "proposals"
    expiry_date = Column(DateTime, nullable=False)
    content = Column(JSON, nullable=False)


class Quotation(DocumentBase):
    __tablename__ = "quotations"
    proposal_id = Column(String, nullable=True)
    valid_until = Column(DateTime, nullable=False)
    currency = Column(String(3), nullable=False)
    overall_discount_pct = Column(Numeric(5, 2), default=0)
    subtotal = Column(Numeric(14, 2), default=0)
    discount_total = Column(Numeric(14, 2), default=0)
    tax_total = Column(Numeric(14, 2), default=0)
    grand_total = Column(Numeric(14, 2), default=0)
    terms = Column(Text, nullable=True)
    delivery_terms = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)


class QuotationItem(TimestampMixin, Base):
    __tablename__ = "quotation_items"
    quotation_id = Column(String, nullable=False)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    quantity = Column(Numeric(12, 3), nullable=False)
    unit_price = Column(Numeric(14, 2), nullable=False)
    discount_pct = Column(Numeric(5, 2), default=0)
    tax_pct = Column(Numeric(5, 2), default=0)
    taxable_amount = Column(Numeric(14, 2), default=0)
    tax_amount = Column(Numeric(14, 2), default=0)
    line_total = Column(Numeric(14, 2), default=0)
    position = Column(Integer, default=1)


class Approval(TimestampMixin, Base):
    __tablename__ = "approvals"
    doc_type = Column(String(30), nullable=False)
    doc_id = Column(String, nullable=False)
    version_no = Column(Integer, nullable=False)
    submitter_id = Column(String, nullable=False)
    approver_id = Column(String, nullable=False)
    decision = Column(String(30), nullable=True)
    comment = Column(Text, nullable=True)
    decided_at = Column(DateTime, nullable=True)


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"
    number = Column(String(40), nullable=True)
    client_id = Column(String, nullable=False)
    quotation_id = Column(String, nullable=True)
    contract_id = Column(String, nullable=True)
    period_start = Column(DateTime, nullable=True)
    doc_date = Column(DateTime, nullable=False)
    due_date = Column(DateTime, nullable=False)
    currency = Column(String(3), nullable=False)
    billing_snapshot = Column(JSON, nullable=False)
    subtotal = Column(Numeric(14, 2), default=0)
    discount_total = Column(Numeric(14, 2), default=0)
    tax_total = Column(Numeric(14, 2), default=0)
    grand_total = Column(Numeric(14, 2), default=0)
    status = Column(String(30), default="Draft")


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"
    invoice_id = Column(String, nullable=False)
    paid_on = Column(DateTime, nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    tds_amount = Column(Numeric(14, 2), default=0)
    method = Column(String(30), nullable=False)
    reference = Column(String(150), nullable=True)
    reversed_at = Column(DateTime, nullable=True)
    reversal_reason = Column(Text, nullable=True)


class Ticket(TimestampMixin, Base):
    __tablename__ = "tickets"
    number = Column(String(40), nullable=True)
    client_id = Column(String, nullable=True)
    contact_id = Column(String, nullable=True)
    requester_email = Column(String(254), nullable=False)
    subject = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    priority = Column(String(20), default="Medium")
    status = Column(String(30), default="Open")
    assignee_id = Column(String, nullable=True)
    breached = Column(Boolean, default=False)
    resolution = Column(Text, nullable=True)


class Contract(TimestampMixin, Base):
    __tablename__ = "contracts"
    number = Column(String(40), nullable=True)
    client_id = Column(String, nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    value = Column(Numeric(14, 2), nullable=False)
    currency = Column(String(3), nullable=False)
    billing_cycle = Column(String(20), nullable=False)
    services = Column(Text, nullable=True)
    visit_frequency = Column(String(50), nullable=True)
    status = Column(String(30), default="Draft")
    owner_id = Column(String, nullable=False)


class Onboarding(TimestampMixin, Base):
    __tablename__ = "onboardings"
    client_id = Column(String, nullable=False)
    deal_id = Column(String, nullable=True)
    status = Column(String(30), default="In Progress")
    owner_id = Column(String, nullable=False)
    completed_at = Column(DateTime, nullable=True)


class OnboardingTask(TimestampMixin, Base):
    __tablename__ = "onboarding_tasks"
    onboarding_id = Column(String, nullable=False)
    title = Column(String(150), nullable=False)
    owner_id = Column(String, nullable=False)
    due_date = Column(DateTime, nullable=False)
    mandatory = Column(Boolean, default=True)
    status = Column(String(30), default="Pending")
    skip_reason = Column(Text, nullable=True)


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"
    user_id = Column(String, nullable=False)
    event = Column(String(100), nullable=False)
    text = Column(Text, nullable=False)
    record_type = Column(String(30), nullable=True)
    record_id = Column(String, nullable=True)
    read_at = Column(DateTime, nullable=True)


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"
    user_id = Column(String, nullable=True)
    action = Column(String(100), nullable=False)
    record_type = Column(String(30), nullable=False)
    record_id = Column(String, nullable=False)
    old = Column(JSON, nullable=True)
    new = Column(JSON, nullable=True)
    ip = Column(String(100), nullable=True)
