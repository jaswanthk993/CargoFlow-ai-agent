"""Tests for operational metrics, correlation context logging, and secret redaction."""

import json
import logging

from fastapi.testclient import TestClient

from app.core.logging import StructuredFormatter, job_id_ctx, request_id_ctx, workflow_id_ctx
from app.core.metrics import metrics


def test_structured_logging_correlation_ids_and_redaction() -> None:
    formatter = StructuredFormatter()
    t_req = request_id_ctx.set("req-123")
    t_wf = workflow_id_ctx.set("wf-456")
    t_job = job_id_ctx.set("job-789")
    try:
        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Telemetry check",
            args=(),
            exc_info=None,
        )
        record.extra_fields = {
            "gemini_api_key": "super-secret-key",
            "password": "my-password",
            "latency_ms": 42.5,
        }
        parsed = json.loads(formatter.format(record))
        assert parsed["request_id"] == "req-123"
        assert parsed["workflow_id"] == "wf-456"
        assert parsed["job_id"] == "job-789"
        assert parsed["gemini_api_key"] == "[REDACTED]"
        assert parsed["password"] == "[REDACTED]"
        assert parsed["latency_ms"] == 42.5
    finally:
        request_id_ctx.reset(t_req)
        workflow_id_ctx.reset(t_wf)
        job_id_ctx.reset(t_job)


def test_metrics_endpoint_enforces_rbac_and_reports_telemetry(client: TestClient) -> None:
    metrics.reset()
    metrics.record_ai_call(
        provider="gemini",
        latency_ms=110.0,
        token_usage={"prompt_tokens": 50, "candidates_tokens": 25, "total_tokens": 75},
    )

    coord = client.post(
        "/api/v1/auth/login",
        json={"email": "coordinator@cargoflow.demo", "password": "DemoPassword123!"},
    ).json()["access_token"]
    forbid = client.get("/api/v1/metrics", headers={"Authorization": f"Bearer {coord}"})
    assert forbid.status_code == 403

    mgr = client.post(
        "/api/v1/auth/login",
        json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
    ).json()["access_token"]
    ok = client.get("/api/v1/metrics", headers={"Authorization": f"Bearer {mgr}"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["database"]["status"] == "ok"
    assert body["counters"]["ai.calls.gemini"] == 1
    assert body["avg_latency_ms"]["ai.gemini"] == 110.0
