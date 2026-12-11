import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import re

from . import models
from .db import SessionLocal
from .main import next_number, model_dict


RESETTABLE_MODELS = (
    models.OnboardingTask,
    models.Onboarding,
    models.Payment,
    models.QuotationItem,
    models.Activity,
    models.FollowUp,
    models.Approval,
    models.Invoice,
    models.Quotation,
    models.Proposal,
    models.Ticket,
    models.Contract,
    models.Deal,
    models.Contact,
    models.Client,
    models.Lead,
    models.Notification,
    models.Template,
)

NUMBERED_MODELS = {
    "LD": models.Lead,
    "DL": models.Deal,
    "CL": models.Client,
    "PR": models.Proposal,
    "QT": models.Quotation,
    "IN": models.Invoice,
    "TK": models.Ticket,
    "MC": models.Contract,
}


def nested_strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from nested_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from nested_strings(item)
    elif isinstance(value, str):
        yield value


def preserve_number_sequences(db, company_id):
    year = datetime.utcnow().year
    if datetime.utcnow().month < 4:
        year -= 1
    audit_rows = db.query(models.AuditLog).filter(models.AuditLog.company_id == company_id).all()
    audit_numbers = {prefix: [] for prefix in NUMBERED_MODELS}
    for row in audit_rows:
        for value in list(nested_strings(row.old)) + list(nested_strings(row.new)):
            for prefix in NUMBERED_MODELS:
                match = re.fullmatch(rf"{prefix}-{year}-(\d+)", value)
                if match:
                    audit_numbers[prefix].append(int(match.group(1)))

    lead_high_water = max(audit_numbers["LD"], default=0)
    lead_numbers = db.query(models.Lead.number).filter(models.Lead.company_id == company_id).all()
    lead_high_water = max(
        lead_high_water,
        max((int(value.rsplit("-", 1)[-1]) for (value,) in lead_numbers if value), default=0),
    )

    for prefix, model in NUMBERED_MODELS.items():
        existing_numbers = db.query(model.number).filter(model.company_id == company_id).all()
        high_water = max(
            max(audit_numbers[prefix], default=0),
            max((int(value.rsplit("-", 1)[-1]) for (value,) in existing_numbers if value), default=0),
        )
        has_existing_records = db.query(model.id).filter(model.company_id == company_id).first() is not None
        if prefix != "LD" and has_existing_records:
            high_water = max(high_water, lead_high_water + 1)
        if high_water == 0:
            continue

        sequence = db.query(models.NumberSequence).filter(
            models.NumberSequence.company_id == company_id,
            models.NumberSequence.record_type == prefix,
            models.NumberSequence.fin_year == year,
        ).first()
        if sequence:
            sequence.last_number = max(sequence.last_number, high_water)
        else:
            db.add(models.NumberSequence(
                company_id=company_id,
                record_type=prefix,
                fin_year=year,
                last_number=high_water,
            ))
    db.flush()


def create_demo_data(db, user):
    company_id = user.company_id
    now = datetime.utcnow()
    lead = models.Lead(
        company_id=company_id,
        number=next_number(db, company_id, "LD"),
        name="Aarav Mehta",
        org_name="Asha Logistics",
        email="aarav.mehta@asha-logistics.example",
        phone="+919876543210",
        source="Referral",
        requirement="Explore a sales CRM and improve customer follow-up tracking.",
        status="Qualified",
        owner_id=user.id,
        need="Track the sales pipeline and customer communications",
        budget="INR 1,00,000",
        decision_maker="Aarav Mehta",
        timeline="This quarter",
        created_by=user.id,
    )
    db.add(lead)
    db.flush()

    client = models.Client(
        company_id=company_id,
        number=next_number(db, company_id, "CL"),
        name="Asha Logistics",
        status="Prospect",
        industry="Logistics",
        billing_address="12 Market Road",
        city="Bengaluru",
        state="Karnataka",
        country="India",
        postal_code="560001",
        currency="INR",
        owner_id=user.id,
        created_by=user.id,
    )
    db.add(client)
    db.flush()

    contact = models.Contact(
        company_id=company_id,
        client_id=client.id,
        name="Aarav Mehta",
        designation="Operations Director",
        email="aarav.mehta@asha-logistics.example",
        phone="+919876543210",
        role="Decision maker",
        is_primary=True,
        created_by=user.id,
    )
    db.add(contact)
    db.flush()

    deal = models.Deal(
        company_id=company_id,
        number=next_number(db, company_id, "DL"),
        client_id=client.id,
        contact_id=contact.id,
        lead_id=lead.id,
        title="Asha Logistics CRM rollout",
        value=Decimal("1180.00"),
        currency="INR",
        stage="Discovery",
        probability=20,
        expected_close=now + timedelta(days=30),
        owner_id=user.id,
        created_by=user.id,
    )
    db.add(deal)
    db.flush()

    quotation = models.Quotation(
        company_id=company_id,
        number=next_number(db, company_id, "QT"),
        version_no=1,
        deal_id=deal.id,
        client_id=client.id,
        contact_id=contact.id,
        title="CRM implementation quotation",
        doc_date=now,
        valid_until=now + timedelta(days=30),
        currency="INR",
        overall_discount_pct=Decimal("0"),
        subtotal=Decimal("1000.00"),
        discount_total=Decimal("0.00"),
        tax_total=Decimal("180.00"),
        grand_total=Decimal("1180.00"),
        terms="Payment due within 15 days of invoice.",
        delivery_terms="Kickoff scheduled after acceptance.",
        notes="Example draft quotation. No email has been sent.",
        status="Draft",
        owner_id=user.id,
        created_by=user.id,
    )
    db.add(quotation)
    db.flush()

    db.add(models.QuotationItem(
        company_id=company_id,
        quotation_id=quotation.id,
        name="CRM setup and onboarding",
        description="Initial workspace setup and team onboarding.",
        quantity=Decimal("1.000"),
        unit_price=Decimal("1000.00"),
        discount_pct=Decimal("0.00"),
        tax_pct=Decimal("18.00"),
        taxable_amount=Decimal("1000.00"),
        tax_amount=Decimal("180.00"),
        line_total=Decimal("1180.00"),
        position=1,
        created_by=user.id,
    ))
    db.add(models.FollowUp(
        company_id=company_id,
        record_type="lead",
        record_id=lead.id,
        type="Call",
        subject="First contact with Aarav",
        owner_id=user.id,
        due_at=now + timedelta(days=1),
        status="Open",
        created_by=user.id,
    ))

    seeded = [
        ("lead", lead),
        ("client", client),
        ("deal", deal),
        ("quotation", quotation),
    ]
    for record_type, record in seeded:
        db.add(models.AuditLog(
            company_id=company_id,
            user_id=user.id,
            action="SEED_DEMO",
            record_type=record_type,
            record_id=record.id,
            old=None,
            new=model_dict(record),
        ))

    return {
        "lead": lead.number,
        "client": client.number,
        "deal": deal.number,
        "quotation": quotation.number,
        "follow_up": "First contact with Aarav",
    }


def main():
    parser = argparse.ArgumentParser(description="Replace one company's CRM records with a small connected demo.")
    parser.add_argument("--email", required=True, help="Existing Company Admin email to target.")
    parser.add_argument("--reset", action="store_true", help="Confirm replacing tenant business records.")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        user = db.query(models.User).filter(
            models.User.email == args.email.lower(),
            models.User.status == "Active",
            models.User.role.in_(("ADMIN", "COMPANY_ADMIN")),
        ).first()
        if not user:
            raise SystemExit("No active Company Admin found for that email; no records were changed.")

        counts = {
            model.__tablename__: db.query(model).filter(model.company_id == user.company_id).count()
            for model in RESETTABLE_MODELS
        }
        print(f"Target company: {user.company_id} (admin {user.email})")
        print(f"Business records to replace: {sum(counts.values())}")
        if not args.reset:
            print("Dry run only. Re-run with --reset to replace these records.")
            return

        preserve_number_sequences(db, user.company_id)
        for model in RESETTABLE_MODELS:
            db.query(model).filter(model.company_id == user.company_id).delete(synchronize_session=False)

        sample = create_demo_data(db, user)
        db.commit()
        print("Demo data created:")
        for kind, number in sample.items():
            print(f"  {kind}: {number}")
        print("Company, users, login sessions, and immutable audit history were retained.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
