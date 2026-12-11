from fastapi.testclient import TestClient
from datetime import datetime, timedelta
from uuid import uuid4
from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_registration_login_and_lead_tenant_flow():
    suffix = uuid4().hex
    email = f"owner-{suffix}@example.com"
    register = client.post("/api/v1/auth/register", json={
        "company_name": "Asha Logistics",
        "name": "Asha Admin",
        "email": email,
        "password": "LongSecurePassword123",
        "country": "India",
        "state": "Karnataka",
        "timezone": "Asia/Kolkata",
        "base_currency": "INR",
    })
    assert register.status_code in (201, 200)
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "LongSecurePassword123"})
    assert login.status_code == 200
    old_refresh_token = client.cookies.get("refresh_token")
    assert old_refresh_token
    token = login.json()["access_token"]
    refresh = client.post("/api/v1/auth/refresh")
    assert refresh.status_code == 200
    assert refresh.json()["access_token"]
    assert client.cookies.get("refresh_token") != old_refresh_token
    headers = {"Authorization": f"Bearer {token}"}
    lead = client.post("/api/v1/leads", json={
        "name": "Ravi Kumar",
        "org_name": "Kumar Industries",
        "email": f"ravi-{suffix}@example.com",
        "source": "Web",
        "requirement": "CRM implementation",
    }, headers=headers)
    assert lead.status_code == 201
    assert lead.json()["status"] == "New"

    missing_contact = client.post("/api/v1/leads", json={
        "name": "No Contact",
        "source": "Referral",
        "requirement": "Needs a callback",
    }, headers=headers)
    assert missing_contact.status_code == 422

    phone_lead = client.post("/api/v1/leads", json={
        "name": "Phone Contact",
        "phone": "+91 98765-43210",
        "source": "Referral",
        "requirement": "Needs a callback",
    }, headers=headers)
    assert phone_lead.status_code == 201
    assert phone_lead.json()["phone"] == "+919876543210"

    my_day = client.get("/api/v1/my-day", headers=headers)
    follow_up = next(item for item in my_day.json()["items"] if item["record_id"] == lead.json()["id"])
    done = client.post(
        f"/api/v1/follow-ups/{follow_up['id']}/done",
        json={"outcome": "Reached the prospect and agreed to a discovery call."},
        headers=headers,
    )
    assert done.status_code == 200
    refreshed_my_day = client.get("/api/v1/my-day", headers=headers).json()
    assert all(item["id"] != follow_up["id"] for item in refreshed_my_day["items"])
    assert refreshed_my_day["completed"][0]["outcome"] == "Reached the prospect and agreed to a discovery call."

    client_record = client.post("/api/v1/clients", json={
        "name": f"Archive Test Client {suffix}",
        "currency": "INR",
    }, headers=headers)
    deal = client.post("/api/v1/deals", json={
        "client_id": client_record.json()["id"],
        "title": "Archive test deal",
        "value": 5000,
        "currency": "INR",
        "expected_close": (datetime.utcnow() + timedelta(days=30)).isoformat(),
    }, headers=headers)
    assert deal.status_code == 201

    archived = client.post(
        f"/api/v1/deals/{deal.json()['id']}/archive",
        json={"version": deal.json()["version"]},
        headers=headers,
    )
    assert archived.status_code == 200
    active_deals = client.get("/api/v1/deals", headers=headers).json()
    assert all(item["id"] != deal.json()["id"] for item in active_deals["items"])
    archived_deals = client.get("/api/v1/deals?include_archived=true", headers=headers).json()
    assert any(item["id"] == deal.json()["id"] for item in archived_deals["items"])

    restored = client.post(
        f"/api/v1/deals/{deal.json()['id']}/restore",
        json={"version": archived.json()["version"]},
        headers=headers,
    )
    assert restored.status_code == 200
    assert client.get("/api/v1/deals", headers=headers).json()["total"] == 1
