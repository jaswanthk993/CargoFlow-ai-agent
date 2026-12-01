"""Phase 7 tests: Dubai CF-DXB-2026-001 demo, action execution, verification criteria, and analytics."""

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str = "DemoPassword123!") -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_dubai_demo_end_to_end_negative_and_positive_verification(client: TestClient) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ops_token = _login(client, "ops.manager@cargoflow.demo")

    # Create a real shipment that MUST survive demo reset
    real_ship = client.post(
        "/api/v1/shipments",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={
            "shipment_reference": "REAL-SHIP-999",
            "origin": "Busan, KR",
            "destination": "Dubai Jebel Ali, AE",
            "transport_mode": "ocean",
        },
    )
    assert real_ship.status_code == 201
    real_ship_id = real_ship.json()["id"]

    # Upload a doc to REAL-SHIP-999 to verify cross-shipment evidence rejection later
    other_doc = client.post(
        f"/api/v1/shipments/{real_ship_id}/documents",
        headers={"Authorization": f"Bearer {coord_token}"},
        files={"file": ("other.pdf", b"%PDF-1.4\n%EOF", "application/pdf")},
        data={"document_type": "commercial_invoice", "auto_process": "false"},
    )
    assert other_doc.status_code == 201
    other_doc_id = other_doc.json()["id"]

    # One-click reset of Dubai CF-DXB-2026-001 demo
    reset_resp = client.post(
        "/api/v1/demo/reset",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert reset_resp.status_code == 200
    reset_data = reset_resp.json()
    assert reset_data["shipment_reference"] == "CF-DXB-2026-001"
    assert len(reset_data["exception_ids"]) >= 1
    exc_id = reset_data["exception_ids"][0]

    # Real shipment still exists after demo reset
    real_check = client.get(
        f"/api/v1/shipments/{real_ship_id}",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert real_check.status_code == 200

    # Coordinate Investigation -> Resolution Planning (stops at human approval)
    coord_res = client.post(
        f"/api/v1/exceptions/{exc_id}/coordinate",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert coord_res.status_code == 201
    assert coord_res.json()["approval_status"] == "pending"

    # Coordinator cannot approve
    approvals = client.get(
        "/api/v1/approvals?status=pending",
        headers={"Authorization": f"Bearer {ops_token}"},
    ).json()
    plan_approval = next(a for a in approvals if a["exception_id"] == exc_id and a["resolution_plan_id"])
    forbidden_app = client.post(
        f"/api/v1/approvals/{plan_approval['id']}/approve",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={"comments": "Trying to self-approve"},
    )
    assert forbidden_app.status_code == 403

    # Ops manager approves plan -> creates CorrectiveActions with approval_reference
    approved = client.post(
        f"/api/v1/approvals/{plan_approval['id']}/approve",
        headers={"Authorization": f"Bearer {ops_token}"},
        json={"comments": "Approved for supplier reconciliation"},
    )
    assert approved.status_code == 200

    actions = client.get(
        f"/api/v1/actions?exception_id={exc_id}",
        headers={"Authorization": f"Bearer {coord_token}"},
    ).json()
    assert len(actions) >= 1
    first_action = actions[0]
    assert first_action["approval_reference"] == plan_approval["id"]

    # Execute approved action (simulated)
    exec_resp = client.post(
        f"/api/v1/actions/{first_action['id']}/execute",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert exec_resp.status_code == 200
    exec_data = exec_resp.json()
    assert exec_data["execution_status"] == "executed"
    assert exec_data["is_simulated"] is True
    assert exec_data["assigned_agent"] in {"communication_agent", "monitoring_agent"}
    assert len(exec_data["output_evidence"]) == 1

    # Duplicate execution is blocked (409)
    dup_exec = client.post(
        f"/api/v1/actions/{first_action['id']}/execute",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert dup_exec.status_code == 409

    # Cross-shipment document evidence is rejected (409)
    bad_ev = client.post(
        f"/api/v1/actions/{first_action['id']}/evidence",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={"note": "Wrong shipment doc", "document_id": other_doc_id},
    )
    assert bad_ev.status_code == 409

    # Negative verification: premature verify fails with structured criteria_failed
    neg_ver = client.post(
        f"/api/v1/exceptions/{exc_id}/verify",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert neg_ver.status_code == 200
    neg_data = neg_ver.json()
    assert neg_data["verified"] is False
    assert neg_data["new_status"] != "resolved"
    assert len(neg_data["criteria_failed"]) >= 1

    # Submit corrected 450-unit Commercial Invoice + supplier confirmation
    corr = client.post(
        "/api/v1/demo/submit-corrected-evidence",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert corr.status_code == 200

    # Positive verification: all criteria pass -> exception resolved
    pos_ver = client.post(
        f"/api/v1/exceptions/{exc_id}/verify",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert pos_ver.status_code == 200
    pos_data = pos_ver.json()
    assert pos_data["verified"] is True
    assert pos_data["new_status"] == "resolved"
    assert pos_data["criteria_failed"] == []
    assert len(pos_data["criteria_passed"]) >= 3
    assert len(pos_data["evidence_references"]) >= 1

    # Operational analytics reports failed verification attempt & honest financial impact
    analytics = client.get(
        "/api/v1/dashboard/analytics",
        headers={"Authorization": f"Bearer {ops_token}"},
    ).json()
    assert analytics["failed_verification_attempts"] >= 1
    assert analytics["financial_impact"]["has_measured_values"] is False
