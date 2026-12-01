"""Phase 2 tests: In-app notifications and operational analytics."""

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_notifications_lifecycle_and_role_filtering(client: TestClient) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo", "DemoPassword123!")
    ops_token = _login(client, "ops.manager@cargoflow.demo", "DemoPassword123!")

    # Create a shipment and report a manual exception -> emits org-wide exception_detected notification
    ship_resp = client.post(
        "/api/v1/shipments",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={
            "shipment_reference": "SHP-NOTIF-001",
            "origin": "Shanghai, CN",
            "destination": "Dubai Jebel Ali, AE",
            "transport_mode": "ocean",
        },
    )
    assert ship_resp.status_code == 201
    shipment_id = ship_resp.json()["id"]

    exc_resp = client.post(
        "/api/v1/exceptions",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={
            "shipment_id": shipment_id,
            "exception_type": "quantity_mismatch",
            "severity": "critical",
            "title": "Critical quantity variance on SHP-NOTIF-001",
            "description": "Invoice shows 1000 units while packing list shows 900 units.",
        },
    )
    assert exc_resp.status_code == 201
    exc_id = exc_resp.json()["id"]

    # Ops manager and coordinator both see org-wide exception notification
    unread_resp = client.get(
        "/api/v1/notifications/unread-count",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert unread_resp.status_code == 200
    assert unread_resp.json()["unread_count"] >= 1

    list_resp = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert any(item["entity_id"] == exc_id and item["notification_type"] == "exception_detected" for item in items)

    # Generate resolution plan -> emits approval_requested notification targeted to ops_manager
    plan_resp = client.post(
        f"/api/v1/exceptions/{exc_id}/resolution-plan",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert plan_resp.status_code == 201

    ops_notifs = client.get(
        "/api/v1/notifications?unread_only=true",
        headers={"Authorization": f"Bearer {ops_token}"},
    ).json()
    coord_notifs = client.get(
        "/api/v1/notifications?unread_only=true",
        headers={"Authorization": f"Bearer {coord_token}"},
    ).json()
    assert any(n["notification_type"] == "approval_requested" for n in ops_notifs)
    assert not any(n["notification_type"] == "approval_requested" for n in coord_notifs)

    # Mark single notification read
    first_id = ops_notifs[0]["id"]
    mark_resp = client.post(
        f"/api/v1/notifications/{first_id}/read",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert mark_resp.status_code == 200
    assert mark_resp.json()["is_read"] is True

    # Mark all read
    mark_all = client.post(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert mark_all.status_code == 200
    assert client.get(
        "/api/v1/notifications/unread-count",
        headers={"Authorization": f"Bearer {ops_token}"},
    ).json()["unread_count"] == 0


def test_operational_analytics_endpoint(client: TestClient) -> None:
    ops_token = _login(client, "ops.manager@cargoflow.demo", "DemoPassword123!")

    resp = client.get(
        "/api/v1/dashboard/analytics",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert set(data["exceptions_by_severity"].keys()) == {"low", "medium", "high", "critical"}
    assert "agent_runs_total" in data
    assert "corrective_action_completion_rate" in data
    assert "approvals_total" in data
