"""Tests for shipment CRUD, timeline events, org isolation, RBAC, and dashboard."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import UserRole, hash_password
from app.models.audit_event import AuditEvent
from app.models.organization import Organization
from app.models.user import User


def _login(client: TestClient, email: str, password: str = "DemoPassword123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_shipment_crud_timeline_and_dashboard(client: TestClient, db_session: Session) -> None:
    headers = _login(client, "ops.manager@cargoflow.demo")

    # Seeded shipments should appear in summary and list
    summary_resp = client.get("/api/v1/dashboard/summary", headers=headers)
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_shipments"] == 3
    assert summary["active_shipments"] == 2
    assert summary["delayed_shipments"] == 1
    assert summary["delivered_shipments"] == 1

    # Create a new shipment
    eta = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    create_resp = client.post(
        "/api/v1/shipments",
        headers=headers,
        json={
            "shipment_reference": "CF-TEST-9001",
            "customer_reference": "PO-9001",
            "origin": "Busan, KR",
            "destination": "Seattle, US",
            "carrier_name": "Horizon Marine",
            "transport_mode": "ocean",
            "expected_arrival": eta,
            "status": "planned",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    shipment_id = created["id"]
    assert created["shipment_reference"] == "CF-TEST-9001"

    # Duplicate shipment reference in same org returns 409
    dup_resp = client.post(
        "/api/v1/shipments",
        headers=headers,
        json={
            "shipment_reference": "CF-TEST-9001",
            "origin": "Busan, KR",
            "destination": "Seattle, US",
        },
    )
    assert dup_resp.status_code == 409

    # Search and filter
    search_resp = client.get("/api/v1/shipments?search=Busan&status=planned", headers=headers)
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["id"] == shipment_id

    # Update shipment status
    patch_resp = client.patch(
        f"/api/v1/shipments/{shipment_id}",
        headers=headers,
        json={"status": "in_transit"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "in_transit"

    # Record simulated delay event with new ETA
    delayed_eta = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    event_resp = client.post(
        f"/api/v1/shipments/{shipment_id}/events",
        headers=headers,
        json={
            "event_type": "delay_reported",
            "title": "Port berth congestion delay",
            "description": "Simulated 3-day berth delay at Busan",
            "location": "Busan, KR",
            "source": "simulator",
            "new_status": "delayed",
            "new_expected_arrival": delayed_eta,
        },
    )
    assert event_resp.status_code == 201

    # Verify shipment status updated and timeline has 3 events
    detail_resp = client.get(f"/api/v1/shipments/{shipment_id}", headers=headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["status"] == "delayed"

    timeline_resp = client.get(f"/api/v1/shipments/{shipment_id}/timeline", headers=headers)
    assert timeline_resp.status_code == 200
    timeline = timeline_resp.json()
    assert len(timeline) == 3
    assert timeline[0]["event_type"] == "delay_reported"

    # Activity feed includes shipment events
    activity_resp = client.get("/api/v1/dashboard/activity?limit=10", headers=headers)
    assert activity_resp.status_code == 200
    event_types = [a["event_type"] for a in activity_resp.json()]
    assert "shipment.created" in event_types
    assert "shipment.updated" in event_types
    assert "shipment.event_recorded" in event_types

    audit_count = len(db_session.scalars(select(AuditEvent)).all())
    assert audit_count >= 4


def test_shipment_rbac_and_org_isolation(client: TestClient, db_session: Session) -> None:
    # Customer role can read shipments but cannot create/mutate shipments
    customer_headers = _login(client, "importer@cargoflow.demo")
    list_resp = client.get("/api/v1/shipments", headers=customer_headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 3

    create_denied = client.post(
        "/api/v1/shipments",
        headers=customer_headers,
        json={
            "shipment_reference": "CF-CUST-1",
            "origin": "Tokyo, JP",
            "destination": "Oakland, US",
        },
    )
    assert create_denied.status_code == 403

    # Create a second organization & user to verify strict data isolation
    other_org = Organization(name="Other Logistics Corp", organization_type="importer")
    db_session.add(other_org)
    db_session.flush()
    other_user = User(
        name="Other Manager",
        email="other@example.com",
        password_hash=hash_password("DemoPassword123!"),
        role=UserRole.OPS_MANAGER.value,
        organization_id=other_org.id,
        is_active=True,
    )
    db_session.add(other_user)
    db_session.commit()

    other_headers = _login(client, "other@example.com")
    other_list = client.get("/api/v1/shipments", headers=other_headers)
    assert other_list.status_code == 200
    assert other_list.json()["total"] == 0

    # Attempting to access first org's shipment by ID returns 404 (no leak)
    first_org_ship_id = list_resp.json()["items"][0]["id"]
    cross_org_get = client.get(f"/api/v1/shipments/{first_org_ship_id}", headers=other_headers)
    assert cross_org_get.status_code == 404
