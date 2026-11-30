"""Tests for persistent background jobs, retries, backoff, dead-letter visibility, and idempotency."""

from fastapi.testclient import TestClient
import pymupdf

from app.core.config import get_settings
from app.models.job import BackgroundJob
from app.services import job_service


def _login(client: TestClient, email: str = "ops.manager@cargoflow.demo") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "DemoPassword123!"})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_async_document_and_workflow_jobs_idempotency_retry_and_dead_letter(
    client: TestClient, db_session, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "job_store"))
    monkeypatch.setenv("WORKER_MAX_RETRIES", "2")
    monkeypatch.setenv("WORKER_BACKOFF_BASE_SECONDS", "1")
    get_settings.cache_clear()

    try:
        headers = _login(client)
        ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

        d = pymupdf.open()
        d.new_page().insert_text(
            (72, 72),
            "COMMERCIAL INVOICE\nShipment Reference: CF-DEMO-2026-1001\nTotal Quantity: 950 units",
        )
        pdf_bytes = d.tobytes()
        d.close()

        # Async upload enqueues background job instead of blocking on extraction
        up = client.post(
            f"/api/v1/shipments/{ship_id}/documents",
            headers=headers,
            data={"async_processing": "true"},
            files={"file": ("async_inv.pdf", pdf_bytes, "application/pdf")},
        )
        assert up.status_code == 201, up.text
        body = up.json()
        assert body["processing_status"] == "pending"
        assert body["job_id"] is not None
        doc_job_id = body["job_id"]

        # Execute queued job cleanly
        import uuid

        executed = job_service.execute_job(db_session, uuid.UUID(doc_job_id))
        assert executed.status == "completed"
        assert executed.attempts == 1
        assert executed.result["processing_status"] == "completed"

        doc_after = client.get(f"/api/v1/documents/{body['id']}", headers=headers).json()
        assert doc_after["processing_status"] == "completed"
        assert any(f["normalized_value"] == "950" for f in doc_after["extracted_fields"])

        # Idempotent enqueue on discrepancy workflow avoids duplicate active jobs
        j1 = client.post(
            "/api/v1/jobs/workflows/discrepancy",
            headers=headers,
            json={"shipment_id": ship_id},
        )
        j2 = client.post(
            "/api/v1/jobs/workflows/discrepancy",
            headers=headers,
            json={"shipment_id": ship_id},
        )
        assert j1.status_code == 202
        assert j1.json()["id"] == j2.json()["id"]

        wf_job = job_service.execute_job(db_session, uuid.UUID(j1.json()["id"]))
        assert wf_job.status == "completed"

        # Simulate failing job -> backoff -> dead_letter -> manual retry recovery
        org_id = uuid.UUID(wf_job.organization_id) if isinstance(wf_job.organization_id, str) else wf_job.organization_id
        failing = job_service.enqueue_job(
            db_session,
            organization_id=org_id,
            job_type="unsupported_test_type",
            entity_type="shipment",
            entity_id=ship_id,
            max_retries=2,
            push_to_redis=False,
        )
        first_fail = job_service.execute_job(db_session, failing.id)
        assert first_fail.status == "failed"
        assert first_fail.attempts == 1
        assert first_fail.next_run_at is not None

        # Make retry immediately due for deterministic test assertion -> exhausts retries -> dead_letter
        row = db_session.get(BackgroundJob, failing.id)
        assert row is not None
        row.next_run_at = row.started_at
        db_session.commit()

        second_fail = job_service.execute_job(db_session, failing.id)
        assert second_fail.status == "dead_letter"
        assert second_fail.attempts == 2

        dl_list = client.get("/api/v1/jobs?status=dead_letter", headers=headers).json()
        assert dl_list["total"] >= 1
        assert any(j["id"] == str(failing.id) for j in dl_list["items"])

        # Fix payload/type and manually retry via API
        row = db_session.get(BackgroundJob, failing.id)
        assert row is not None
        row.job_type = "discrepancy_workflow"
        user_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]
        row.payload = {"user_id": user_id, "force_new": False}
        db_session.commit()

        retried = client.post(f"/api/v1/jobs/{failing.id}/retry", headers=headers)
        assert retried.status_code == 200
        assert retried.json()["status"] == "queued"

        recovered = job_service.execute_job(db_session, failing.id)
        assert recovered.status == "completed"

        health = client.get("/api/v1/jobs/worker-health", headers=headers)
        assert health.status_code == 200
        assert health.json()["dead_letter_count"] == 0
    finally:
        get_settings.cache_clear()
