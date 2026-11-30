"""Tests for Investigation, Resolution Planning, Communication Drafts, Approvals, and Actions."""

from fastapi.testclient import TestClient
import pymupdf


def _login(client: TestClient, email: str = "ops.manager@cargoflow.demo") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "DemoPassword123!"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _make_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


def test_investigation_plan_comms_approval_and_actions(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "res_store"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    mgr_headers = _login(client, "ops.manager@cargoflow.demo")
    coord_headers = _login(client, "coordinator@cargoflow.demo")
    ship_id = client.get("/api/v1/shipments", headers=mgr_headers).json()["items"][0]["id"]

    # Create quantity discrepancy (1000 vs 950)
    for fname, qty in [("commercial_invoice.pdf", "1000"), ("packing_list.pdf", "950")]:
        up = client.post(
            f"/api/v1/shipments/{ship_id}/documents",
            headers=coord_headers,
            files={
                "file": (
                    fname,
                    _make_pdf([fname.replace("_", " ").upper(), "Shipment Reference: CF-DEMO-2026-1001", f"Total Quantity: {qty} units"]),
                    "application/pdf",
                )
            },
        )
        assert up.status_code == 201

    val = client.post(f"/api/v1/shipments/{ship_id}/validate", headers=coord_headers).json()
    exc_id = next(e["id"] for e in val["created_exceptions"] if e["exception_type"] == "quantity_mismatch")

    # 1. Investigate
    inv_resp = client.post(f"/api/v1/exceptions/{exc_id}/investigate", headers=coord_headers)
    assert inv_resp.status_code == 201, inv_resp.text
    inv = inv_resp.json()
    assert len(inv["confirmed_facts"]) == 2
    assert len(inv["hypotheses"]) >= 1
    assert len(inv["missing_information"]) >= 1

    # 2. Generate Resolution Plan (creates pending approval)
    plan_resp = client.post(f"/api/v1/exceptions/{exc_id}/resolution-plan", headers=coord_headers)
    assert plan_resp.status_code == 201, plan_resp.text
    plan = plan_resp.json()
    assert plan["approval_status"] == "pending"
    assert len(plan["recommended_actions"]) >= 1
    assert len(plan["verification_criteria"]) >= 1

    # 3. Draft Communication and edit it before approval
    comm_resp = client.post(
        f"/api/v1/exceptions/{exc_id}/communications/draft",
        headers=coord_headers,
        json={"channel": "customer_email", "recipient": "buyer@importer.demo"},
    )
    assert comm_resp.status_code == 201
    draft = comm_resp.json()
    assert draft["status"] == "pending_approval"

    edit_comm = client.patch(
        f"/api/v1/communications/{draft['id']}",
        headers=coord_headers,
        json={"subject": "Updated Subject: Quantity Review Required"},
    )
    assert edit_comm.status_code == 200
    assert edit_comm.json()["subject"] == "Updated Subject: Quantity Review Required"

    # Coordinator cannot approve (RBAC requires admin or ops_manager)
    approvals = client.get("/api/v1/approvals?status=pending", headers=mgr_headers).json()
    assert len(approvals) == 2
    plan_approval = next(a for a in approvals if a["action_type"] == "resolution_plan")
    comm_approval = next(a for a in approvals if a["action_type"] == "external_communication")

    coord_approve = client.post(f"/api/v1/approvals/{plan_approval['id']}/approve", headers=coord_headers)
    assert coord_approve.status_code == 403

    # Ops manager approves plan -> spawns corrective actions
    app_plan = client.post(
        f"/api/v1/approvals/{plan_approval['id']}/approve",
        headers=mgr_headers,
        json={"comments": "Approved for immediate reconciliation"},
    )
    assert app_plan.status_code == 200
    assert app_plan.json()["status"] == "approved"

    # Ops manager approves communication -> marks sent_simulated
    app_comm = client.post(f"/api/v1/approvals/{comm_approval['id']}/approve", headers=mgr_headers)
    assert app_comm.status_code == 200
    comms = client.get(f"/api/v1/exceptions/{exc_id}/communications", headers=mgr_headers).json()
    assert comms[0]["status"] == "sent_simulated"

    # Attach evidence and complete corrective actions
    actions = client.get(f"/api/v1/actions?exception_id={exc_id}", headers=coord_headers).json()
    assert len(actions) >= 1
    for action in actions:
        ev = client.post(
            f"/api/v1/actions/{action['id']}/evidence",
            headers=coord_headers,
            json={"note": "Supplier confirmed 950 units shipped"},
        )
        assert ev.status_code == 200
        done = client.patch(
            f"/api/v1/actions/{action['id']}",
            headers=coord_headers,
            json={"status": "completed"},
        )
        assert done.status_code == 200
        assert done.json()["status"] == "completed"
