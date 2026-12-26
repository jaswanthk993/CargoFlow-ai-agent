"""P1 Regression tests: Workflow linkage, idempotency, LLM evidence grounding, dates, download, delay verification."""

import json

from fastapi.testclient import TestClient
import httpx
import pymupdf

from app.agents.base_agent import AgentInput
from app.agents.resolution_agents import InvestigationAgent
from app.services.ai_provider import OllamaProvider
from app.tools.base_tool import ToolContext
from app.tools.logistics_tools import build_default_tool_registry


def _login(client: TestClient, email: str = "ops.manager@cargoflow.demo") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "DemoPassword123!"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


def test_workflow_idempotency_full_state_progression_and_download(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "p1_store"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = _login(client, "ops.manager@cargoflow.demo")
    shipments = client.get("/api/v1/shipments", headers=headers).json()["items"]
    ship_id = next(s["id"] for s in shipments if s["shipment_reference"] == "CF-DEMO-2026-1001")

    inv_pdf = _pdf([
        "COMMERCIAL INVOICE",
        "Shipment Reference: CF-DEMO-2026-1001",
        "Total Quantity: 1,000 units",
        "Date: 2026-10-01",
    ])
    pl_pdf = _pdf([
        "PACKING LIST",
        "Shipment Reference: CF-DEMO-2026-1001",
        "Total Quantity: 950 units",
        "Date: 2026-11-25",
    ])
    doc1 = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("commercial_invoice.pdf", inv_pdf, "application/pdf")},
    ).json()
    client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("packing_list.pdf", pl_pdf, "application/pdf")},
    )

    # Download endpoint returns stored bytes with nosniff & attachment header
    dl = client.get(f"/api/v1/documents/{doc1['id']}/download", headers=headers)
    assert dl.status_code == 200
    assert dl.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in dl.headers["content-disposition"]
    assert dl.content == inv_pdf

    # Discrepancy workflow idempotency + date discrepancy detected (>14 days gap)
    wf1 = client.post("/api/v1/workflows/discrepancy", headers=headers, json={"shipment_id": ship_id}).json()
    wf2 = client.post("/api/v1/workflows/discrepancy", headers=headers, json={"shipment_id": ship_id}).json()
    assert wf1["id"] == wf2["id"]
    assert wf1["current_state"] == "EXCEPTION_CREATED"

    excs = client.get(f"/api/v1/exceptions?shipment_id={ship_id}", headers=headers).json()["items"]
    assert any("date" in e["title"].lower() for e in excs)
    qty_exc = next(e for e in excs if e["exception_type"] == "quantity_mismatch")
    exc_id = qty_exc["id"]

    # Investigation -> Plan -> Approve -> Actions -> Corrected Doc -> Verify advances Workflow to RESOLVED
    client.post(f"/api/v1/exceptions/{exc_id}/investigate", headers=headers)
    assert client.get(f"/api/v1/workflows/{wf1['id']}", headers=headers).json()["current_state"] == "INVESTIGATION"

    client.post(f"/api/v1/exceptions/{exc_id}/resolution-plan", headers=headers)
    assert client.get(f"/api/v1/workflows/{wf1['id']}", headers=headers).json()["current_state"] == "PLAN_PENDING_APPROVAL"

    # Invalid recipient email on communication draft must return 422
    bad_comm = client.post(
        f"/api/v1/exceptions/{exc_id}/communications/draft",
        headers=headers,
        json={"channel": "customer_email", "recipient": "not-an-email"},
    )
    assert bad_comm.status_code == 422

    approvals = client.get("/api/v1/approvals?status=pending", headers=headers).json()
    plan_app = next(a for a in approvals if a["action_type"] == "resolution_plan")
    client.post(f"/api/v1/approvals/{plan_app['id']}/approve", headers=headers)
    assert client.get(f"/api/v1/workflows/{wf1['id']}", headers=headers).json()["current_state"] == "ACTION_IN_PROGRESS"

    for act in client.get(f"/api/v1/actions?exception_id={exc_id}", headers=headers).json():
        client.post(f"/api/v1/actions/{act['id']}/evidence", headers=headers, json={"note": "Verified"})
        client.patch(f"/api/v1/actions/{act['id']}", headers=headers, json={"status": "completed"})

    client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={
            "file": (
                "commercial_invoice_fixed.pdf",
                _pdf([
                    "COMMERCIAL INVOICE",
                    "Shipment Reference: CF-DEMO-2026-1001",
                    "Total Quantity: 950 units",
                    "Date: 2026-11-25",
                ]),
                "application/pdf",
            )
        },
    )
    ver = client.post(f"/api/v1/exceptions/{exc_id}/verify", headers=headers).json()
    assert ver["verified"] is True
    assert client.get(f"/api/v1/workflows/{wf1['id']}", headers=headers).json()["current_state"] == "RESOLVED"

    # Re-verifying already-resolved exception must be rejected with 409
    re_ver = client.post(f"/api/v1/exceptions/{exc_id}/verify", headers=headers)
    assert re_ver.status_code == 409

    # Every AgentRun during this lifecycle is linked to wf1['id']
    runs = client.get(f"/api/v1/agents/runs?workflow_id={wf1['id']}", headers=headers).json()["items"]
    run_agents = {r["agent_name"] for r in runs}
    assert {
        "document_intelligence_agent",
        "validation_agent",
        "investigation_agent",
        "resolution_planning_agent",
        "verification_agent",
    }.issubset(run_agents)


def test_llm_hallucinated_evidence_id_filtered_and_retry_recovery(
    client: TestClient, db_session, monkeypatch
) -> None:
    headers = _login(client)
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]
    exc = client.post(
        "/api/v1/exceptions",
        headers=headers,
        json={
            "shipment_id": ship_id,
            "exception_type": "document_discrepancy",
            "severity": "medium",
            "title": "Test grounding check",
            "description": "Testing hallucinated evidence citation filtering",
            "supporting_evidence": [{"evidence_id": "real-ev-1", "field_name": "qty", "extracted_value": "100"}],
        },
    ).json()

    attempts = {"count": 0}

    def flaky_ollama(request: httpx.Request) -> httpx.Response:
        del request
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, text="Temporary busy")
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "summary": "LLM synthesis",
                            "confirmed_facts": [
                                {"statement": "Real fact", "evidence_id": "real-ev-1"},
                                {"statement": "Hallucinated fact", "evidence_id": "fake-999"},
                            ],
                            "hypotheses": [],
                            "missing_information": ["Supplier confirmation"],
                            "recommended_next_action": "Verify with supplier",
                        }
                    )
                },
                "prompt_eval_count": 50,
                "eval_count": 40,
            },
        )

    fake_provider = OllamaProvider(
        base_url="http://127.0.0.1:11434",
        model_name="qwen2.5:7b",
        http_client=httpx.Client(transport=httpx.MockTransport(flaky_ollama)),
    )
    monkeypatch.setattr("app.agents.resolution_agents.get_ai_provider", lambda: fake_provider)

    agent = InvestigationAgent()
    org_id = db_session.query(
        __import__("app.models.organization", fromlist=["Organization"]).Organization
    ).first().id
    tool_ctx = ToolContext(
        db=db_session,
        organization_id=org_id,
        actor_id="test_agent",
        allowed_tools=set(agent.allowed_tools),
    )
    out = agent.execute(
        AgentInput(
            run_id="r1",
            workflow_id="w1",
            shipment_id=ship_id,
            exception_id=exc["id"],
            task="Investigate",
        ),
        tool_registry=build_default_tool_registry(),
        tool_ctx=tool_ctx,
        tool_calls_log=[],
    )
    assert attempts["count"] == 2
    confirmed_ids = [f["evidence_id"] for f in out.result["confirmed_facts"]]
    assert confirmed_ids == ["real-ev-1"]
    assert any("fake-999" in h["statement"] for h in out.result["hypotheses"])
