"""Tests for AgentRegistry, ToolRegistry permissions, stateful Workflows, and AgentRuns."""

from fastapi.testclient import TestClient
import pymupdf
import pytest

from app.core.exceptions import AuthorizationError, ConflictError
from app.models.agent import Workflow
from app.tools.base_tool import ToolContext
from app.tools.logistics_tools import build_default_tool_registry
from app.workflows.workflow_engine import WorkflowState, transition_workflow


def _login(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _make_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


def test_discrepancy_workflow_and_agent_runs(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "wf_store"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = _login(client)
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

    # Upload invoice (1000) and packing list (950)
    for fname, qty in [("commercial_invoice.pdf", "1000"), ("packing_list.pdf", "950")]:
        up = client.post(
            f"/api/v1/shipments/{ship_id}/documents",
            headers=headers,
            files={
                "file": (
                    fname,
                    _make_pdf([fname.replace("_", " ").upper(), "Shipment Reference: CF-DEMO-2026-1001", f"Total Quantity: {qty} units"]),
                    "application/pdf",
                )
            },
        )
        assert up.status_code == 201

    wf_resp = client.post(
        "/api/v1/workflows/discrepancy",
        headers=headers,
        json={"shipment_id": ship_id},
    )
    assert wf_resp.status_code == 201, wf_resp.text
    wf = wf_resp.json()
    assert wf["current_state"] == "EXCEPTION_CREATED"
    assert wf["exception_id"] is not None
    assert len(wf["state_history"]) >= 4

    runs = client.get(f"/api/v1/agents/runs?workflow_id={wf['id']}", headers=headers).json()["items"]
    agent_names = {r["agent_name"] for r in runs}
    assert agent_names == {"document_intelligence_agent", "validation_agent"}
    assert all(r["status"] == "completed" for r in runs)
    assert all(len(r["tool_calls"]) >= 1 for r in runs)


def test_tool_authorization_and_invalid_workflow_transition(db_session) -> None:
    registry = build_default_tool_registry()
    ctx = ToolContext(
        db=db_session,
        organization_id=db_session.query(
            __import__("app.models.organization", fromlist=["Organization"]).Organization
        ).first().id,
        actor_id="restricted_agent",
        allowed_tools={"get_shipment_context"},
    )
    with pytest.raises(AuthorizationError):
        registry.execute("run_document_validation", ctx, [], shipment_id="00000000-0000-0000-0000-000000000000")

    wf = Workflow(
        organization_id=ctx.organization_id,
        shipment_id=ctx.organization_id,
        workflow_type="discrepancy",
        current_state=WorkflowState.CREATED.value,
    )
    with pytest.raises(ConflictError):
        transition_workflow(wf, WorkflowState.RESOLVED, "Cannot jump straight from CREATED to RESOLVED")
