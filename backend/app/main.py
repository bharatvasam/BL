from datetime import datetime, date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional
import hashlib
import re
import secrets

from fastapi import FastAPI, Depends, HTTPException, Header, Request, Response, Cookie
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_, func
from sqlalchemy.orm import Session

from .config import settings
from .db import Base, engine, get_db
from . import models
from .security import current_user, create_access_token, hash_password, verify_password
from .schemas import (
    RegisterRequest, LoginRequest, LeadCreate, LeadPatch, LeadAction, ConvertLead,
    ClientCreate, DealCreate, StageChange, QuotationCreate, InvoiceCreate,
    PaymentCreate, TicketCreate, RecordVersion,
)


Base.metadata.create_all(bind=engine)
app = FastAPI(title="Client Lifecycle CRM", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[v.strip() for v in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def error(status: int, code: str, message: str, fields: dict | None = None):
    raise HTTPException(
        status_code=status,
        detail={"code": code, "message": message, "fields": fields or {}, "request_id": "local-request"},
    )


def model_dict(obj):
    if obj is None:
        return None
    out = {}
    for col in obj.__table__.columns:
        value = getattr(obj, col.name)
        if isinstance(value, Decimal):
            value = float(value)
        if isinstance(value, (datetime, date)):
            value = value.isoformat()
        out[col.name] = value
    return out


def tenant_query(db: Session, model, user: models.User):
    return db.query(model).filter(model.company_id == user.company_id)


def can_edit_record(user: models.User, record_owner_id: str | None) -> bool:
    if user.role in ("ADMIN", "COMPANY_ADMIN"):
        return True
    if user.role == "MANAGER":
        if record_owner_id == user.id:
            return True
        rep_ids = {u.id for u in user.__dict__.get("_sa_instance_state", None).object_session.query(models.User).filter(
            models.User.company_id == user.company_id,
            models.User.manager_id == user.id,
        )} if False else set()
        return False
    return record_owner_id == user.id


def audit(db: Session, user: models.User | None, action: str, record_type: str, record_id: str, old=None, new=None, ip=None):
    db.add(models.AuditLog(
        company_id=user.company_id if user else None,
        user_id=user.id if user else None,
        action=action,
        record_type=record_type,
        record_id=record_id,
        old=old,
        new=new,
        ip=ip,
    ))


def next_number(db: Session, company_id: str, prefix: str) -> str:
    year = datetime.utcnow().year
    if datetime.utcnow().month < 4:
        year -= 1
    sequence = db.query(models.NumberSequence).filter(
        models.NumberSequence.company_id == company_id,
        models.NumberSequence.record_type == prefix,
        models.NumberSequence.fin_year == year,
    ).first()
    if not sequence:
        record_models = {
            "LD": models.Lead,
            "DL": models.Deal,
            "CL": models.Client,
            "PR": models.Proposal,
            "QT": models.Quotation,
            "IN": models.Invoice,
            "TK": models.Ticket,
            "MC": models.Contract,
        }
        record_model = record_models[prefix]
        existing_numbers = db.query(record_model.number).filter(
            record_model.company_id == company_id,
            record_model.number.like(f"{prefix}-{year}-%"),
        ).all()
        last_number = max(
            (int(value.rsplit("-", 1)[-1]) for (value,) in existing_numbers if value),
            default=0,
        )
        sequence = models.NumberSequence(
            company_id=company_id,
            record_type=prefix,
            fin_year=year,
            last_number=last_number,
        )
        db.add(sequence)
        db.flush()
    sequence.last_number += 1
    db.flush()
    return f"{prefix}-{year}-{sequence.last_number:05d}"


def issue_refresh_token(db: Session, user: models.User) -> str:
    raw_token = secrets.token_urlsafe(48)
    db.add(models.AuthToken(
        company_id=user.company_id,
        user_id=user.id,
        type="refresh",
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=datetime.utcnow() + timedelta(days=settings.refresh_token_days),
    ))
    return raw_token


def set_refresh_cookie(response: Response, token: str):
    response.set_cookie(
        key="refresh_token",
        value=token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        path="/api/v1/auth",
    )


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/auth/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(func.lower(models.User.email) == payload.email.lower()).first()
    if existing:
        return {"message": "Check your email"}
    company = models.Company(
        name=payload.company_name.strip(),
        status="Active",
        country=payload.country.strip(),
        state=payload.state.strip() if payload.state else None,
        timezone=payload.timezone,
        base_currency=payload.base_currency,
    )
    db.add(company)
    db.flush()
    user = models.User(
        company_id=company.id,
        name=payload.name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role="ADMIN",
        status="Active",
    )
    db.add(user)
    db.commit()
    audit(db, user, "REGISTER", "company", company.id, new=model_dict(company))
    db.commit()
    return {"message": "Check your email", "company_id": company.id}


@app.post("/api/v1/auth/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(func.lower(models.User.email) == payload.email.lower()).first()
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        error(401, "UNAUTHORIZED", "Invalid email or password.")
    company = db.get(models.Company, user.company_id)
    if not company or company.status != "Active" or user.status != "Active":
        error(403, "FORBIDDEN", "Your access is disabled. Contact your administrator.")
    audit(db, user, "LOGIN", "user", user.id)
    refresh_token = issue_refresh_token(db, user)
    db.commit()
    set_refresh_cookie(response, refresh_token)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": model_dict(user)}


@app.post("/api/v1/auth/refresh")
def refresh_session(response: Response, refresh_token: Optional[str] = Cookie(default=None), db: Session = Depends(get_db)):
    if not refresh_token:
        error(401, "UNAUTHORIZED", "Please log in again.")
    token_hash = hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()
    token_row = db.query(models.AuthToken).filter(
        models.AuthToken.token_hash == token_hash,
        models.AuthToken.type == "refresh",
        models.AuthToken.used_at.is_(None),
        models.AuthToken.expires_at > datetime.utcnow(),
    ).first()
    if not token_row:
        error(401, "UNAUTHORIZED", "Please log in again.")
    user = db.query(models.User).filter(
        models.User.id == token_row.user_id,
        models.User.company_id == token_row.company_id,
        models.User.status == "Active",
    ).first()
    company = db.get(models.Company, token_row.company_id)
    if not user or not company or company.status != "Active":
        error(403, "FORBIDDEN", "Your access is disabled. Contact your administrator.")
    token_row.used_at = datetime.utcnow()
    next_refresh_token = issue_refresh_token(db, user)
    db.commit()
    set_refresh_cookie(response, next_refresh_token)
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@app.post("/api/v1/auth/logout")
def logout(response: Response, refresh_token: Optional[str] = Cookie(default=None), db: Session = Depends(get_db)):
    if refresh_token:
        token_hash = hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()
        token_row = db.query(models.AuthToken).filter(models.AuthToken.token_hash == token_hash).first()
        if token_row and token_row.used_at is None:
            token_row.used_at = datetime.utcnow()
            db.commit()
    response.delete_cookie("refresh_token", path="/api/v1/auth", httponly=True, secure=settings.secure_cookies, samesite="lax")
    return {"message": "Logged out"}


@app.get("/api/v1/leads")
def list_leads(page: int = 1, page_size: int = 25, q: str = "", status: str = "", db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    query = tenant_query(db, models.Lead, user)
    if status:
        query = query.filter(models.Lead.status == status)
    if len(q) >= 2:
        query = query.filter(or_(models.Lead.name.ilike(f"%{q}%"), models.Lead.org_name.ilike(f"%{q}%")))
    total = query.count()
    items = query.order_by(models.Lead.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [model_dict(x) for x in items], "page": page, "page_size": page_size, "total": total}


@app.post("/api/v1/leads", status_code=201)
def create_lead(payload: LeadCreate, request: Request, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if not payload.email and not payload.phone:
        error(422, "VALIDATION_FAILED", "Enter a valid email or phone.", {"email": "An email or phone is required."})
    owner_id = payload.owner_id or user.id
    if payload.email:
        duplicate = tenant_query(db, models.Lead, user).filter(func.lower(models.Lead.email) == payload.email.lower()).first()
        if duplicate:
            error(409, "CONFLICT", "A lead with this email already exists.")
    lead = models.Lead(
        company_id=user.company_id,
        number=next_number(db, user.company_id, "LD"),
        name=payload.name.strip(),
        org_name=payload.org_name.strip() if payload.org_name else None,
        email=payload.email.lower() if payload.email else None,
        phone=payload.phone,
        source=payload.source,
        requirement=payload.requirement.strip(),
        owner_id=owner_id,
        status="New",
        created_by=user.id,
    )
    db.add(lead)
    db.flush()
    follow_up = models.FollowUp(
        company_id=user.company_id,
        record_type="lead",
        record_id=lead.id,
        type="Call",
        subject="First contact",
        owner_id=owner_id,
        due_at=datetime.utcnow() + timedelta(days=1),
        created_by=user.id,
    )
    db.add(follow_up)
    audit(db, user, "CREATE", "lead", lead.id, new=model_dict(lead), ip=request.client.host if request.client else None)
    db.commit()
    db.refresh(lead)
    return model_dict(lead)


@app.patch("/api/v1/leads/{lead_id}")
def patch_lead(lead_id: str, payload: LeadPatch, request: Request, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    lead = tenant_query(db, models.Lead, user).filter(models.Lead.id == lead_id).first()
    if not lead:
        error(404, "NOT_FOUND", "Record not found.")
    if lead.version != payload.version:
        error(409, "CONFLICT", "This record was changed by another user. Reload to continue.")
    old = model_dict(lead)
    for field in ("name", "org_name", "email", "phone", "requirement", "owner_id"):
        value = getattr(payload, field)
        if value is not None:
            setattr(lead, field, value.strip() if isinstance(value, str) else value)
    lead.version += 1
    audit(db, user, "UPDATE", "lead", lead.id, old=old, new=model_dict(lead), ip=request.client.host if request.client else None)
    db.commit()
    db.refresh(lead)
    return model_dict(lead)


@app.post("/api/v1/leads/{lead_id}/qualify")
def qualify_lead(lead_id: str, payload: LeadAction, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    lead = tenant_query(db, models.Lead, user).filter(models.Lead.id == lead_id).first()
    if not lead or lead.status not in ("New", "Contacted"):
        error(404 if not lead else 409, "NOT_FOUND" if not lead else "CONFLICT", "Record not found." if not lead else "Invalid status transition.")
    if not all((payload.need, payload.budget, payload.decision_maker, payload.timeline)):
        error(422, "VALIDATION_FAILED", "Need, budget, decision maker and timeline are required.", {})
    lead.need, lead.budget, lead.decision_maker, lead.timeline = payload.need, payload.budget, payload.decision_maker, payload.timeline
    lead.status = "Qualified"
    lead.version += 1
    audit(db, user, "STATUS_CHANGE", "lead", lead.id, new={"status": "Qualified"})
    db.commit()
    return model_dict(lead)


@app.post("/api/v1/leads/{lead_id}/disqualify")
def disqualify_lead(lead_id: str, payload: LeadAction, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    lead = tenant_query(db, models.Lead, user).filter(models.Lead.id == lead_id).first()
    if not lead:
        error(404, "NOT_FOUND", "Record not found.")
    lead.status = "Disqualified"
    lead.lost_reason = payload.reason
    lead.version += 1
    audit(db, user, "STATUS_CHANGE", "lead", lead.id, new={"status": "Disqualified", "reason": payload.reason})
    db.commit()
    return model_dict(lead)


@app.post("/api/v1/leads/{lead_id}/convert", status_code=201)
def convert_lead(lead_id: str, payload: ConvertLead, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    lead = tenant_query(db, models.Lead, user).filter(models.Lead.id == lead_id).first()
    if not lead or lead.status != "Qualified":
        error(404 if not lead else 409, "NOT_FOUND" if not lead else "CONFLICT", "Record not found." if not lead else "Only a qualified lead can be converted.")
    try:
        client = db.get(models.Client, payload.client_id) if payload.client_id else None
        if payload.client_id and (not client or client.company_id != user.company_id):
            error(404, "NOT_FOUND", "Record not found.")
        if not client:
            client = models.Client(
                company_id=user.company_id,
                number=next_number(db, user.company_id, "CL"),
                name=payload.client_name or lead.org_name or lead.name,
                status="Prospect",
                currency=payload.currency,
                owner_id=user.id,
                created_by=user.id,
            )
            db.add(client)
            db.flush()
        contact = None
        if payload.contact_name:
            contact = models.Contact(
                company_id=user.company_id,
                client_id=client.id,
                name=payload.contact_name,
                email=payload.contact_email.lower() if payload.contact_email else lead.email,
                role="Decision maker",
                is_primary=True,
                created_by=user.id,
            )
            db.add(contact)
            db.flush()
        deal = models.Deal(
            company_id=user.company_id,
            number=next_number(db, user.company_id, "DL"),
            client_id=client.id,
            contact_id=contact.id if contact else None,
            lead_id=lead.id,
            title=payload.deal_title,
            value=Decimal(str(payload.value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            currency=payload.currency,
            stage="Discovery",
            probability=20,
            expected_close=payload.expected_close,
            owner_id=user.id,
            created_by=user.id,
        )
        db.add(deal)
        lead.status = "Converted"
        lead.version += 1
        db.flush()
        audit(db, user, "CONVERT", "lead", lead.id, new={"client_id": client.id, "deal_id": deal.id})
        db.commit()
        db.refresh(deal)
        return model_dict(deal)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        error(500, "SERVER_ERROR", "Something went wrong.")


@app.get("/api/v1/clients")
def list_clients(page: int = 1, page_size: int = 25, q: str = "", db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    query = tenant_query(db, models.Client, user)
    if len(q) >= 2:
        query = query.filter(models.Client.name.ilike(f"%{q}%"))
    total = query.count()
    items = query.order_by(models.Client.created_at.desc()).offset((page - 1) * min(page_size, 100)).limit(min(page_size, 100)).all()
    return {"items": [model_dict(x) for x in items], "page": page, "page_size": page_size, "total": total}


@app.post("/api/v1/clients", status_code=201)
def create_client(payload: ClientCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    client = models.Client(company_id=user.company_id, number=next_number(db, user.company_id, "CL"), created_by=user.id, owner_id=payload.owner_id or user.id, **payload.model_dump(exclude={"owner_id"}))
    db.add(client)
    db.commit()
    db.refresh(client)
    return model_dict(client)


@app.get("/api/v1/deals")
def list_deals(include_archived: bool = False, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    query = tenant_query(db, models.Deal, user)
    if include_archived:
        if user.role not in ("ADMIN", "COMPANY_ADMIN"):
            error(403, "FORBIDDEN", "You do not have permission to do this.")
        query = query.filter(models.Deal.archived_at.is_not(None))
    else:
        query = query.filter(models.Deal.archived_at.is_(None))
    items = query.order_by(models.Deal.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items], "page": 1, "page_size": 25, "total": len(items)}


@app.post("/api/v1/deals", status_code=201)
def create_deal(payload: DealCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    client = db.get(models.Client, payload.client_id)
    if not client or client.company_id != user.company_id:
        error(404, "NOT_FOUND", "Record not found.")
    deal = models.Deal(company_id=user.company_id, number=next_number(db, user.company_id, "DL"), created_by=user.id, owner_id=user.id, value=Decimal(str(payload.value)), probability=20, stage="Discovery", **payload.model_dump(exclude={"value"}))
    db.add(deal)
    db.commit()
    db.refresh(deal)
    return model_dict(deal)


def can_manage_deal(db: Session, user: models.User, owner_id: Optional[str]) -> bool:
    if user.role in ("ADMIN", "COMPANY_ADMIN"):
        return True
    if user.role == "SALES":
        return owner_id == user.id
    if user.role == "MANAGER":
        if owner_id == user.id:
            return True
        return db.query(models.User.id).filter(
            models.User.id == owner_id,
            models.User.company_id == user.company_id,
            models.User.manager_id == user.id,
            models.User.status == "Active",
        ).first() is not None
    return False


@app.post("/api/v1/deals/{deal_id}/archive")
def archive_deal(deal_id: str, payload: RecordVersion, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    deal = tenant_query(db, models.Deal, user).filter(
        models.Deal.id == deal_id,
        models.Deal.archived_at.is_(None),
    ).first()
    if not deal:
        error(404, "NOT_FOUND", "Record not found.")
    if not can_manage_deal(db, user, deal.owner_id):
        error(403, "FORBIDDEN", "You do not have permission to do this.")
    if deal.version != payload.version:
        error(409, "CONFLICT", "This record was changed by another user. Reload to continue.")

    now = datetime.utcnow()
    old = model_dict(deal)
    deal.archived_at = now
    deal.version += 1
    tenant_query(db, models.FollowUp, user).filter(
        models.FollowUp.record_type == "deal",
        models.FollowUp.record_id == deal.id,
        models.FollowUp.status == "Open",
    ).update({"status": "Cancelled", "updated_at": now}, synchronize_session=False)
    audit(db, user, "ARCHIVE", "deal", deal.id, old=old, new=model_dict(deal))
    db.commit()
    db.refresh(deal)
    return model_dict(deal)


@app.post("/api/v1/deals/{deal_id}/restore")
def restore_deal(deal_id: str, payload: RecordVersion, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role not in ("ADMIN", "COMPANY_ADMIN"):
        error(403, "FORBIDDEN", "You do not have permission to do this.")
    deal = tenant_query(db, models.Deal, user).filter(
        models.Deal.id == deal_id,
        models.Deal.archived_at.is_not(None),
    ).first()
    if not deal:
        error(404, "NOT_FOUND", "Record not found.")
    if deal.version != payload.version:
        error(409, "CONFLICT", "This record was changed by another user. Reload to continue.")
    old = model_dict(deal)
    deal.archived_at = None
    deal.version += 1
    audit(db, user, "RESTORE", "deal", deal.id, old=old, new=model_dict(deal))
    db.commit()
    db.refresh(deal)
    return model_dict(deal)


@app.post("/api/v1/deals/{deal_id}/stage")
def stage_deal(deal_id: str, payload: StageChange, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    deal = tenant_query(db, models.Deal, user).filter(models.Deal.id == deal_id).first()
    if not deal:
        error(404, "NOT_FOUND", "Record not found.")
    if deal.archived_at is not None:
        error(409, "CONFLICT", "Archived deals cannot change stage. Restore the deal first.")
    if deal.version != payload.version:
        error(409, "CONFLICT", "This record was changed by another user. Reload to continue.")
    allowed = {"Discovery": 20, "Proposal": 40, "Negotiation": 70, "Won": 100, "Lost": 0}
    if payload.stage not in allowed:
        error(409, "CONFLICT", "Invalid status transition.")
    if payload.stage == "Won" and not db.query(models.Quotation).filter(models.Quotation.company_id == user.company_id, models.Quotation.deal_id == deal.id, models.Quotation.status == "Accepted").first():
        error(409, "CONFLICT", "A won deal requires an accepted quotation.")
    if payload.stage == "Lost" and not payload.reason:
        error(422, "VALIDATION_FAILED", "A lost reason is required.")
    deal.stage = payload.stage
    deal.probability = allowed[payload.stage]
    deal.lost_reason = payload.reason
    deal.version += 1
    audit(db, user, "STAGE_CHANGE", "deal", deal.id, new={"stage": payload.stage})
    db.commit()
    return model_dict(deal)


@app.get("/api/v1/my-day")
def my_day(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = tenant_query(db, models.FollowUp, user).filter(
        models.FollowUp.owner_id == user.id,
        models.FollowUp.status == "Open",
    ).order_by(models.FollowUp.due_at.asc()).all()
    completed = tenant_query(db, models.FollowUp, user).filter(
        models.FollowUp.owner_id == user.id,
        models.FollowUp.status == "Done",
    ).order_by(models.FollowUp.updated_at.desc()).limit(25).all()
    return {"items": [model_dict(x) for x in items], "completed": [model_dict(x) for x in completed]}


@app.post("/api/v1/follow-ups/{follow_up_id}/done")
def complete_follow_up(follow_up_id: str, payload: dict[str, Any], db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    follow_up = tenant_query(db, models.FollowUp, user).filter(models.FollowUp.id == follow_up_id).first()
    if not follow_up:
        error(404, "NOT_FOUND", "Record not found.")
    if follow_up.status != "Open":
        error(409, "CONFLICT", "This follow-up is already complete.")
    if not payload.get("outcome", "").strip():
        error(422, "VALIDATION_FAILED", "An outcome note is required.", {"outcome": "Enter an outcome note."})
    follow_up.status = "Done"
    follow_up.outcome = payload["outcome"].strip()
    follow_up.version += 1
    db.add(models.Activity(
        company_id=user.company_id,
        record_type=follow_up.record_type,
        record_id=follow_up.record_id,
        type=follow_up.type,
        subject=follow_up.subject,
        body=follow_up.outcome,
        occurred_at=datetime.utcnow(),
        created_by=user.id,
    ))
    audit(db, user, "UPDATE", "follow_up", follow_up.id, new={"status": "Done", "outcome": follow_up.outcome})
    db.commit()
    return model_dict(follow_up)


@app.post("/api/v1/follow-ups/{follow_up_id}/snooze")
def snooze_follow_up(follow_up_id: str, payload: dict[str, Any], db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    follow_up = tenant_query(db, models.FollowUp, user).filter(models.FollowUp.id == follow_up_id).first()
    if not follow_up:
        error(404, "NOT_FOUND", "Record not found.")
    try:
        due_at = datetime.fromisoformat(payload["due_at"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        error(422, "VALIDATION_FAILED", "A valid future date is required.", {"due_at": "Enter a valid future date."})
    if due_at <= datetime.now(due_at.tzinfo):
        error(422, "VALIDATION_FAILED", "Snooze date must be in the future.", {"due_at": "Enter a future date."})
    follow_up.due_at = due_at
    follow_up.version += 1
    audit(db, user, "UPDATE", "follow_up", follow_up.id, new={"due_at": due_at.isoformat()})
    db.commit()
    return model_dict(follow_up)


@app.post("/api/v1/activities")
def create_activity(payload: dict[str, Any], db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    activity = models.Activity(company_id=user.company_id, created_by=user.id, occurred_at=datetime.fromisoformat(payload["occurred_at"]) if payload.get("occurred_at") else datetime.utcnow(), **{k: v for k, v in payload.items() if k != "occurred_at"})
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return model_dict(activity)


@app.get("/api/v1/quotations")
def list_quotations(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = tenant_query(db, models.Quotation, user).order_by(models.Quotation.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items], "page": 1, "page_size": 25, "total": len(items)}


@app.post("/api/v1/quotations", status_code=201)
def create_quotation(payload: QuotationCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if len(payload.items) < 1 or len(payload.items) > 100:
        error(422, "VALIDATION_FAILED", "A quotation must contain 1 to 100 lines.")
    subtotal = Decimal("0")
    calculated_items = []
    for item in payload.items:
        quantity = Decimal(str(item["quantity"]))
        unit_price = Decimal(str(item["unit_price"]))
        discount_pct = Decimal(str(item.get("discount_pct", 0)))
        tax_pct = Decimal(str(item.get("tax_pct", 0)))
        line_amount = (quantity * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        line_discount = (line_amount * discount_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        taxable = line_amount - line_discount
        tax = (taxable * tax_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        line_total = taxable + tax
        subtotal += taxable
        calculated_items.append((item, taxable, tax, line_total))
    overall_discount = (subtotal * Decimal(str(payload.overall_discount_pct)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    discounted_subtotal = subtotal - overall_discount
    tax_total = sum((i[2] for i in calculated_items), Decimal("0"))
    grand_total = discounted_subtotal + tax_total
    quotation = models.Quotation(
        company_id=user.company_id,
        number=next_number(db, user.company_id, "QT"),
        created_by=user.id,
        owner_id=user.id,
        deal_id=payload.deal_id,
        proposal_id=payload.proposal_id,
        client_id=payload.client_id,
        contact_id=payload.contact_id,
        title=payload.title,
        doc_date=payload.doc_date,
        valid_until=payload.valid_until,
        currency=payload.currency,
        overall_discount_pct=Decimal(str(payload.overall_discount_pct)),
        subtotal=subtotal,
        discount_total=overall_discount,
        tax_total=tax_total,
        grand_total=grand_total,
        terms=payload.terms,
        delivery_terms=payload.delivery_terms,
        notes=payload.notes,
    )
    db.add(quotation)
    db.flush()
    for position, (item, taxable, tax, line_total) in enumerate(calculated_items, start=1):
        db.add(models.QuotationItem(
            company_id=user.company_id,
            quotation_id=quotation.id,
            name=item["name"],
            description=item.get("description"),
            quantity=Decimal(str(item["quantity"])),
            unit_price=Decimal(str(item["unit_price"])),
            discount_pct=Decimal(str(item.get("discount_pct", 0))),
            tax_pct=Decimal(str(item.get("tax_pct", 0))),
            taxable_amount=taxable,
            tax_amount=tax,
            line_total=line_total,
            position=position,
        ))
    db.commit()
    db.refresh(quotation)
    return model_dict(quotation)


@app.get("/api/v1/invoices")
def list_invoices(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = tenant_query(db, models.Invoice, user).order_by(models.Invoice.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items], "page": 1, "page_size": 25, "total": len(items)}


@app.post("/api/v1/invoices", status_code=201)
def create_invoice(payload: InvoiceCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if payload.quotation_id:
        existing = db.query(models.Invoice).filter(
            models.Invoice.company_id == user.company_id,
            models.Invoice.quotation_id == payload.quotation_id,
            models.Invoice.status != "Cancelled",
        ).first()
        if existing:
            error(409, "CONFLICT", "A non-cancelled invoice already exists for this quotation.")
    invoice = models.Invoice(company_id=user.company_id, created_by=user.id, status="Draft", number=None, **payload.model_dump())
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return model_dict(invoice)


@app.post("/api/v1/invoices/{invoice_id}/issue")
def issue_invoice(invoice_id: str, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    invoice = tenant_query(db, models.Invoice, user).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        error(404, "NOT_FOUND", "Record not found.")
    if invoice.status != "Draft":
        error(409, "CONFLICT", "Invalid status transition.")
    invoice.number = next_number(db, user.company_id, "IN")
    invoice.status = "Issued"
    invoice.version += 1
    audit(db, user, "ISSUE", "invoice", invoice.id, new={"status": "Issued", "number": invoice.number})
    db.commit()
    return model_dict(invoice)


@app.post("/api/v1/invoices/{invoice_id}/payments", status_code=201)
def record_payment(invoice_id: str, payload: PaymentCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    invoice = tenant_query(db, models.Invoice, user).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        error(404, "NOT_FOUND", "Record not found.")
    amount = Decimal(str(payload.amount))
    tds = Decimal(str(payload.tds_amount))
    balance = Decimal(str(invoice.grand_total))
    paid = sum((Decimal(str(p.amount)) + Decimal(str(p.tds_amount)) for p in db.query(models.Payment).filter(models.Payment.invoice_id == invoice.id, models.Payment.reversed_at.is_(None)).all()), Decimal("0"))
    if amount <= 0 or amount + tds + paid > balance:
        error(422, "VALIDATION_FAILED", "Payment is invalid or exceeds the outstanding balance.")
    if payload.method != "Cash" and not payload.reference:
        error(422, "VALIDATION_FAILED", "A payment reference is required.", {"reference": "Enter a payment reference."})
    payment = models.Payment(company_id=user.company_id, created_by=user.id, invoice_id=invoice.id, paid_on=payload.paid_on, amount=amount, tds_amount=tds, method=payload.method, reference=payload.reference)
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return model_dict(payment)


@app.get("/api/v1/tickets")
def list_tickets(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = tenant_query(db, models.Ticket, user).order_by(models.Ticket.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items], "page": 1, "page_size": 25, "total": len(items)}


@app.post("/api/v1/tickets", status_code=201)
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    ticket = models.Ticket(company_id=user.company_id, created_by=user.id, number=next_number(db, user.company_id, "TK"), **payload.model_dump())
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return model_dict(ticket)


@app.get("/api/v1/onboardings")
def list_onboardings(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = tenant_query(db, models.Onboarding, user).order_by(models.Onboarding.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items], "page": 1, "page_size": 25, "total": len(items)}


@app.get("/api/v1/contracts")
def list_contracts(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = tenant_query(db, models.Contract, user).order_by(models.Contract.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items], "page": 1, "page_size": 25, "total": len(items)}


@app.get("/api/v1/reports/{name}")
def report(name: str, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if name == "pipeline":
        rows = db.query(models.Deal.stage, func.count(models.Deal.id), func.sum(models.Deal.value)).filter(models.Deal.company_id == user.company_id).group_by(models.Deal.stage).all()
        return {"items": [{"stage": r[0], "count": r[1], "value": float(r[2] or 0)} for r in rows]}
    if name == "lead_funnel":
        total = tenant_query(db, models.Lead, user).count()
        converted = tenant_query(db, models.Lead, user).filter(models.Lead.status == "Converted").count()
        return {"items": [{"created": total, "converted": converted, "conversion_pct": round(converted * 100 / total, 2) if total else 0}]}
    if name == "receivables":
        rows = tenant_query(db, models.Invoice, user).filter(models.Invoice.status == "Issued").all()
        return {"items": [model_dict(x) for x in rows]}
    return {"items": [], "message": "No data"}


@app.get("/api/v1/search")
def search(q: str = "", db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if len(q) < 2:
        return {"items": []}
    results = []
    for model, route in ((models.Lead, "leads"), (models.Client, "clients"), (models.Deal, "deals"), (models.Invoice, "invoices"), (models.Ticket, "tickets")):
        name_col = getattr(model, "title", getattr(model, "name", getattr(model, "subject", None)))
        if name_col is not None:
            rows = tenant_query(db, model, user).filter(name_col.ilike(f"%{q}%")).limit(5).all()
            results.extend({"id": x.id, "title": getattr(x, "title", getattr(x, "name", getattr(x, "subject", ""))), "type": model.__tablename__, "route": f"/app/{route}/{x.id}"} for x in rows)
    return {"items": results}


@app.get("/api/v1/notifications")
def notifications(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    items = db.query(models.Notification).filter(models.Notification.company_id == user.company_id, models.Notification.user_id == user.id).order_by(models.Notification.created_at.desc()).all()
    return {"items": [model_dict(x) for x in items]}


@app.get("/api/v1/settings")
def get_settings(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    company = db.get(models.Company, user.company_id)
    if not company:
        error(404, "NOT_FOUND", "Record not found.")
    return model_dict(company)


@app.patch("/api/v1/settings")
def update_settings(payload: dict[str, Any], db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role not in ("ADMIN", "COMPANY_ADMIN"):
        error(403, "FORBIDDEN", "You do not have permission to do this.")
    company = db.get(models.Company, user.company_id)
    if not company:
        error(404, "NOT_FOUND", "Record not found.")
    if "version" not in payload:
        error(422, "VALIDATION_FAILED", "Version is required.")
    if company.version != payload["version"]:
        error(409, "CONFLICT", "This record was changed by another user. Reload to continue.")
    old = model_dict(company)
    allowed = {"name", "country", "state", "timezone", "base_currency"}
    for field in allowed:
        if field in payload:
            setattr(company, field, str(payload[field]).strip())
    company.version += 1
    audit(db, user, "UPDATE", "company", company.id, old=old, new=model_dict(company))
    db.commit()
    db.refresh(company)
    return model_dict(company)
