"""Phase 4 tests: Enterprise multi-tenant admin, automation policies, and SLA analytics."""

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str = "DemoPassword123!") -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_automation_policy_rbac_and_approval_gate_invariant(client: TestClient) -> None:
    admin_token = _login(client, "admin@cargoflow.demo")
    ops_token = _login(client, "ops.manager@cargoflow.demo")

    # Ops manager can read policy but cannot update it
    read_resp = client.get(
        "/api/v1/enterprise/policy",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["sla_target_hours"] == 48

    forbidden = client.put(
        "/api/v1/enterprise/policy",
        headers={"Authorization": f"Bearer {ops_token}"},
        json={"delay_threshold_days": 7, "sla_target_hours": 24},
    )
    assert forbidden.status_code == 403

    # Admin updates policy; human approval gates remain enforced (True) even if False is sent
    upd = client.put(
        "/api/v1/enterprise/policy",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "delay_threshold_days": 7,
            "quantity_tolerance_pct": 10.0,
            "weight_tolerance_pct": 5.0,
            "sla_target_hours": 24,
            "auto_investigate_on_exception": False,
            "require_human_approval_for_plans": False,
            "require_human_approval_for_comms": False,
            "custom_workflow_steps": ["intake_validation", "investigation", "human_approval", "verification"],
        },
    )
    assert upd.status_code == 200
    data = upd.json()
    assert data["delay_threshold_days"] == 7
    assert data["quantity_tolerance_pct"] == 10.0
    assert data["sla_target_hours"] == 24
    assert data["require_human_approval_for_plans"] is True
    assert data["require_human_approval_for_comms"] is True
    assert data["custom_workflow_steps"] == [
        "intake_validation",
        "investigation",
        "human_approval",
        "verification",
    ]


def test_enterprise_user_management_and_analytics(client: TestClient) -> None:
    admin_token = _login(client, "admin@cargoflow.demo")
    ops_token = _login(client, "ops.manager@cargoflow.demo")

    # Ops manager cannot create users
    forbidden = client.post(
        "/api/v1/enterprise/users",
        headers={"Authorization": f"Bearer {ops_token}"},
        json={
            "name": "Unauthorized Invite",
            "email": "unauth@cargoflow.demo",
            "password": "StrongPassword123!",
            "role": "coordinator",
        },
    )
    assert forbidden.status_code == 403

    # Admin creates a new coordinator user
    created = client.post(
        "/api/v1/enterprise/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": "Nadia Al-Mansoor",
            "email": "nadia@cargoflow.demo",
            "password": "StrongPassword123!",
            "role": "coordinator",
        },
    )
    assert created.status_code == 201
    new_uid = created.json()["id"]

    # New user can log in
    new_token = _login(client, "nadia@cargoflow.demo", "StrongPassword123!")
    assert new_token

    # Admin deactivates user
    deactivated = client.patch(
        f"/api/v1/enterprise/users/{new_uid}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    # Enterprise analytics endpoint returns SLA & seat metrics
    analytics = client.get(
        "/api/v1/enterprise/analytics",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert analytics.status_code == 200
    adata = analytics.json()
    assert adata["total_users"] >= 5
    assert "sla_compliance_rate" in adata
    assert "shipments_by_mode" in adata
