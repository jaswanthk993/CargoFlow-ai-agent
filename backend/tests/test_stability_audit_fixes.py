"""Regression tests for critical/high issues fixed during the stability audit."""

import hashlib
import hmac
import io
import json
import logging
import uuid
import zipfile
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy.orm import Session

from app.agents.base_agent import AgentInput, AgentOutput, BaseAgent
from app.agents.orchestrator import AgentOrchestrator
from app.tools.logistics_tools import build_default_tool_registry
from app.agents.verification_agent import EvaluateResolutionCriteriaTool
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, ConflictError
from app.core.logging import StructuredFormatter
from app.core.security import decode_access_token
from app.models.audit_event import AuditEvent
from app.models.agent import AgentRun, Workflow
from app.models.document import Document, ExtractedField
from app.models.exception import ShipmentException
from app.models.organization import Organization
from app.models.resolution import Approval, CommunicationDraft, CorrectiveAction, ResolutionPlan
from app.models.shipment import Shipment
from app.models.user import User
from app.services import document_service, job_service, resolution_service
from app.services.document_parser import validate_upload
from app.tools.base_tool import ToolContext


def _login(client: TestClient, email: str, password: str = "DemoPassword123!") -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_async_investigation_job_executes_without_attribute_error(
    client: TestClient, db_session: Session
) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ship = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={
            "shipment_reference": "CF-JOB-INV-001",
            "origin": "Shanghai, CN",
            "destination": "Dubai, AE",
            "transport_mode": "ocean",
        },
    ).json()
    exc = client.post(
        "/api/v1/exceptions",
        headers=_auth(coord_token),
        json={
            "shipment_id": ship["id"],
            "exception_type": "quantity_mismatch",
            "severity": "high",
            "title": "Async investigation test mismatch",
            "description": "Synthetic mismatch for worker investigation handler test.",
        },
    ).json()

    job_resp = client.post(
        f"/api/v1/jobs/exceptions/{exc['id']}/investigate",
        headers=_auth(coord_token),
    )
    assert job_resp.status_code == 202, job_resp.text
    job = job_service.execute_job(db_session, uuid.UUID(job_resp.json()["id"]))
    assert job.status == "completed", job.error_message
    assert job.result["exception_id"] == exc["id"]
    assert "investigation_id" in job.result


def test_demo_mutations_blocked_in_production(client: TestClient, monkeypatch) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    settings = get_settings()
    prod_settings = settings.model_copy(update={"app_env": "production"})
    monkeypatch.setattr("app.api.v1.demo.get_settings", lambda: prod_settings)

    assert client.post("/api/v1/demo/reset", headers=_auth(coord_token)).status_code == 403
    assert (
        client.post("/api/v1/demo/submit-corrected-evidence", headers=_auth(coord_token)).status_code
        == 403
    )


def test_comm_draft_cannot_be_edited_or_redispatched_after_approval(
    client: TestClient, db_session: Session
) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ops_token = _login(client, "ops.manager@cargoflow.demo")
    ship = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={
            "shipment_reference": "CF-COMM-GATE-001",
            "origin": "Rotterdam, NL",
            "destination": "Jebel Ali, AE",
            "transport_mode": "ocean",
        },
    ).json()
    exc = client.post(
        "/api/v1/exceptions",
        headers=_auth(coord_token),
        json={
            "shipment_id": ship["id"],
            "exception_type": "shipment_delay",
            "severity": "medium",
            "title": "Delay notice test",
            "description": "Synthetic delay.",
        },
    ).json()
    draft = client.post(
        f"/api/v1/exceptions/{exc['id']}/communications/draft",
        headers=_auth(coord_token),
        json={"channel": "customer_email", "recipient": "client@example.com"},
    ).json()

    # Approve via approval center -> dispatches simulated email
    approvals = client.get("/api/v1/approvals?status=pending", headers=_auth(ops_token)).json()
    comm_app = next(a for a in approvals if a["communication_draft_id"] == draft["id"])
    assert (
        client.post(
            f"/api/v1/approvals/{comm_app['id']}/approve",
            headers=_auth(ops_token),
            json={"comments": "OK"},
        ).status_code
        == 200
    )

    # Editing after approval/send must be rejected
    edit_resp = client.patch(
        f"/api/v1/communications/{draft['id']}",
        headers=_auth(coord_token),
        json={"subject": "Tampered subject"},
    )
    assert edit_resp.status_code == 409

    # Explicit authorized re-dispatch by ops_manager succeeds atomically
    resend_resp = client.post(
        f"/api/v1/communications/{draft['id']}/send",
        headers=_auth(ops_token),
    )
    assert resend_resp.status_code == 200
    assert resend_resp.json()["status"] == "sent_simulated"

    # Unapproved draft cannot be dispatched
    draft2 = client.post(
        f"/api/v1/exceptions/{exc['id']}/communications/draft",
        headers=_auth(coord_token),
        json={"channel": "customer_email", "recipient": "client2@example.com"},
    ).json()
    assert (
        client.post(f"/api/v1/communications/{draft2['id']}/send", headers=_auth(ops_token)).status_code
        == 409
    )

    # Even directly in approved status, edits must be blocked
    db_draft = db_session.get(CommunicationDraft, uuid.UUID(draft["id"]))
    assert db_draft is not None
    db_draft.status = "approved"
    db_session.commit()
    assert (
        client.patch(
            f"/api/v1/communications/{draft['id']}",
            headers=_auth(coord_token),
            json={"body": "Tampered body after approval"},
        ).status_code
        == 409
    )


def test_tool_registry_fails_closed_on_empty_allowlist(db_session: Session) -> None:
    org = db_session.query(Organization).first()
    assert org is not None
    registry = build_default_tool_registry()
    ctx = ToolContext(db=db_session, organization_id=org.id, actor_id="empty_agent", allowed_tools=set())
    with pytest.raises(AuthorizationError):
        registry.execute("get_shipment_context", ctx, [], shipment_id=str(uuid.uuid4()))


def test_cross_shipment_exception_binding_and_strict_verification(
    client: TestClient, db_session: Session
) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ship_a = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={"shipment_reference": "CF-BIND-A", "origin": "Shanghai, CN", "destination": "Dubai, AE", "transport_mode": "ocean"},
    ).json()
    ship_b = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={"shipment_reference": "CF-BIND-B", "origin": "Busan, KR", "destination": "Rotterdam, NL", "transport_mode": "ocean"},
    ).json()
    exc_a = client.post(
        "/api/v1/exceptions",
        headers=_auth(coord_token),
        json={
            "shipment_id": ship_a["id"],
            "exception_type": "quantity_mismatch",
            "severity": "high",
            "title": "Mismatch A",
            "description": "Mismatch on shipment A",
        },
    ).json()

    org = db_session.query(Organization).first()
    assert org is not None
    tool = EvaluateResolutionCriteriaTool()
    ctx = ToolContext(
        db=db_session,
        organization_id=org.id,
        actor_id="verifier",
        allowed_tools={"evaluate_resolution_criteria"},
    )
    with pytest.raises(ConflictError):
        tool.run(ctx, shipment_id=ship_b["id"], exception_id=exc_a["id"])

    # Without any resolution plan, verification MUST fail resolution_plan_approved
    res = tool.run(ctx, shipment_id=ship_a["id"], exception_id=exc_a["id"])
    assert res["verified"] is False
    assert "resolution_plan_approved" in res["criteria_failed"]

    # Cancelling all actions must NOT pass corrective_actions_completed
    plan = ResolutionPlan(
        organization_id=org.id,
        exception_id=uuid.UUID(exc_a["id"]),
        plan_version=1,
        summary="Test plan",
        recommended_actions=[],
        verification_criteria=[],
        approval_status="approved",
    )
    db_session.add(plan)
    db_session.flush()
    action = CorrectiveAction(
        organization_id=org.id,
        exception_id=uuid.UUID(exc_a["id"]),
        resolution_plan_id=plan.id,
        title="Cancelled action",
        description="Cancelled",
        status="cancelled",
    )
    db_session.add(action)
    db_session.commit()

    res2 = tool.run(ctx, shipment_id=ship_a["id"], exception_id=exc_a["id"])
    assert res2["verified"] is False
    assert "corrective_actions_completed" in res2["criteria_failed"]


def test_orchestrator_preserves_failed_agent_run_on_non_transitionable_workflow_state(
    client: TestClient, db_session: Session
) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ship = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={"shipment_reference": "CF-ORCH-FAIL", "origin": "Shanghai, CN", "destination": "Dubai, AE", "transport_mode": "air"},
    ).json()
    org = db_session.query(Organization).first()
    assert org is not None
    wf = Workflow(
        organization_id=org.id,
        shipment_id=uuid.UUID(ship["id"]),
        workflow_type="discrepancy",
        current_state="PLAN_PENDING_APPROVAL",
    )
    db_session.add(wf)
    db_session.commit()

    class FailingAgent(BaseAgent):
        name = "failing_test_agent"
        allowed_tools: set[str] = set()

        def execute(self, input_data: AgentInput, **kwargs) -> AgentOutput:
            raise RuntimeError("boom-original-error")

    orch = AgentOrchestrator()
    orch.agent_registry.register(FailingAgent())

    with pytest.raises(RuntimeError, match="boom-original-error"):
        orch.execute_agent(
            db_session,
            agent_name="failing_test_agent",
            organization_id=org.id,
            shipment_id=uuid.UUID(ship["id"]),
            workflow=wf,
            task="Trigger failure",
        )

    failed_run = (
        db_session.query(AgentRun)
        .filter(AgentRun.agent_name == "failing_test_agent", AgentRun.status == "failed")
        .first()
    )
    assert failed_run is not None
    assert "boom-original-error" in (failed_run.error_message or "")


def test_exception_dismiss_rbac_and_webhook_audit_entity_id(
    client: TestClient, db_session: Session
) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ops_token = _login(client, "ops.manager@cargoflow.demo")
    cust_token = _login(client, "importer@cargoflow.demo")

    ship = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={"shipment_reference": "CF-SEC-AUDIT", "origin": "CN", "destination": "AE", "transport_mode": "ocean"},
    ).json()
    exc = client.post(
        "/api/v1/exceptions",
        headers=_auth(coord_token),
        json={
            "shipment_id": ship["id"],
            "exception_type": "quantity_mismatch",
            "severity": "high",
            "title": "Dismiss check",
            "description": "Coordinator must not dismiss.",
        },
    ).json()

    assert (
        client.patch(
            f"/api/v1/exceptions/{exc['id']}",
            headers=_auth(coord_token),
            json={"status": "dismissed"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/exceptions/{exc['id']}",
            headers=_auth(ops_token),
            json={"status": "dismissed"},
        ).status_code
        == 200
    )

    # customer cannot trigger carrier sync
    assert (
        client.post(f"/api/v1/integrations/sync-carrier/{ship['id']}", headers=_auth(cust_token)).status_code
        == 403
    )

    # Webhook audit event must record real UUID entity_id, not "None"
    ep = client.post(
        "/api/v1/integrations/endpoints",
        headers=_auth(ops_token),
        json={"name": "Audit WH", "provider_type": "webhook", "provider_name": "audit_carrier"},
    ).json()
    body = json.dumps(
        {
            "external_event_id": "evt-audit-001",
            "event_type": "in_transit",
            "shipment_reference": "CF-SEC-AUDIT",
        }
    ).encode("utf-8")
    sig = hmac.new(ep["signing_secret"].encode("utf-8"), body, hashlib.sha256).hexdigest()
    wh_resp = client.post(
        f"/api/v1/integrations/webhooks/{ep['id']}",
        content=body,
        headers={"Content-Type": "application/json", "X-CargoFlow-Signature": sig},
    )
    assert wh_resp.status_code == 200
    audit = (
        db_session.query(AuditEvent)
        .filter(AuditEvent.event_type == "webhook.ingested", AuditEvent.entity_id == wh_resp.json()["id"])
        .first()
    )
    assert audit is not None
    assert audit.entity_id != "None"


def test_security_hardening_helpers_and_review_normalization(
    client: TestClient, db_session: Session
) -> None:
    # 1. ZIP bomb entry count rejected
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", b"<doc/>")
        for i in range(1005):
            zf.writestr(f"word/f{i}.xml", b"x")
    with pytest.raises(Exception, match="too many entries"):
        validate_upload("bomb.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", buf.getvalue())

    # 2. CRLF stripped from filename
    clean_name, _ = validate_upload("inv\r\nX-Injected: evil.pdf", "application/pdf", b"%PDF-1.4\n%EOF")
    assert "\r" not in clean_name and "\n" not in clean_name

    # 3. Structured log redaction recurses into nested dicts
    fmt = StructuredFormatter()
    rec = logging.LogRecord("test", logging.INFO, "", 1, "msg", (), None)
    rec.extra_fields = {"signing_secret": "abc", "nested": {"smtp_password": "pw", "ok": 1}}
    parsed = json.loads(fmt.format(rec))
    assert parsed["signing_secret"] == "[REDACTED]"
    assert parsed["nested"]["smtp_password"] == "[REDACTED]"
    assert parsed["nested"]["ok"] == 1

    # 4. JWT missing jti rejected
    settings = get_settings()
    bad_tok = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp())},
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(Exception):
        decode_access_token(bad_tok)

    # 5. Wildcard CORS rejected in production
    with pytest.raises(ValueError, match="Wildcard CORS_ORIGINS"):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            secret_key="x" * 40,
            ai_provider="gemini",
            gemini_api_key="test-key",
            redis_url="redis://localhost:6379/0",
            rate_limit_backend="redis",
            cors_origins="*",
        )

    # 6. SQL LIKE wildcard escaping in shipment search
    coord_token = _login(client, "coordinator@cargoflow.demo")
    res = client.get("/api/v1/shipments?search=%25", headers=_auth(coord_token))
    assert res.status_code == 200
    assert res.json()["total"] == 0

    # 7. review_extracted_field normalizes numeric strings with units/commas
    ship = client.post(
        "/api/v1/shipments",
        headers=_auth(coord_token),
        json={"shipment_reference": "CF-NORM-001", "origin": "CN", "destination": "AE", "transport_mode": "ocean"},
    ).json()
    doc_resp = client.post(
        f"/api/v1/shipments/{ship['id']}/documents",
        headers=_auth(coord_token),
        files={"file": ("norm.pdf", b"%PDF-1.4\n%EOF", "application/pdf")},
        data={"document_type": "commercial_invoice", "auto_process": "false"},
    ).json()
    field = ExtractedField(
        document_id=uuid.UUID(doc_resp["id"]),
        field_name="total_quantity",
        extracted_value="950 units",
        normalized_value="950",
        confidence=0.9,
        review_status="auto_extracted",
    )
    db_session.add(field)
    db_session.commit()
    patch_resp = client.patch(
        f"/api/v1/documents/{doc_resp['id']}/fields/{field.id}",
        headers=_auth(coord_token),
        json={"extracted_value": "1,200 units", "review_status": "corrected"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["normalized_value"] == "1200"
