"""P0 Security, upload-hardening, cross-tenant isolation, and concurrency tests."""

from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import UserRole, hash_password
from app.models.organization import Organization
from app.models.user import User


def _login(client: TestClient, email: str, password: str = "DemoPassword123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _pdf(lines: list[str], pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


def test_security_headers_and_login_rate_limit(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["cache-control"] == "no-store"

    # Trigger brute-force rate limit (default 20/min)
    for _ in range(20):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "ops.manager@cargoflow.demo", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limit_exceeded"


def test_upload_magic_bytes_stream_size_and_pdf_page_limits(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "sec_store"))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    monkeypatch.setenv("MAX_PDF_PAGES", "3")
    get_settings.cache_clear()

    headers = _login(client, "ops.manager@cargoflow.demo")
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

    # 1. Executable disguised as .pdf with application/pdf MIME rejected
    spoof_pdf = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("invoice.pdf", b"MZ\x90\x00not-a-pdf", "application/pdf")},
    )
    assert spoof_pdf.status_code == 400
    assert spoof_pdf.json()["error"]["code"] == "invalid_file_signature"

    # 2. Fake PNG rejected
    spoof_png = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("scan.png", b"<html><script>alert(1)</script></html>", "image/png")},
    )
    assert spoof_png.status_code == 400
    assert spoof_png.json()["error"]["code"] == "invalid_file_signature"

    # 3. Streamed size limit > 1 MB aborted with 413
    oversized = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 50))
    too_big = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "file_too_large"

    # 4. PDF exceeding page limit marked failed safely
    many_pages = _pdf(["COMMERCIAL INVOICE"], pages=4)
    page_limit_doc = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("many_pages.pdf", many_pages, "application/pdf")},
    )
    assert page_limit_doc.status_code == 201
    assert page_limit_doc.json()["processing_status"] == "failed"
    assert "page limit" in (page_limit_doc.json()["processing_error"] or "")

    get_settings.cache_clear()


def test_cross_tenant_isolation_across_all_resources(
    client: TestClient, db_session: Session, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "iso_store"))
    get_settings.cache_clear()

    org_a_headers = _login(client, "ops.manager@cargoflow.demo")
    ship_id = client.get("/api/v1/shipments", headers=org_a_headers).json()["items"][0]["id"]

    # Populate full Org A workflow state
    doc_a = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=org_a_headers,
        files={
            "file": (
                "commercial_invoice.pdf",
                _pdf(["COMMERCIAL INVOICE", "Shipment Reference: CF-DEMO-2026-1001", "Total Quantity: 1000 units"]),
                "application/pdf",
            )
        },
    ).json()
    client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=org_a_headers,
        files={
            "file": (
                "packing_list.pdf",
                _pdf(["PACKING LIST", "Shipment Reference: CF-DEMO-2026-1001", "Total Quantity: 950 units"]),
                "application/pdf",
            )
        },
    )
    wf = client.post(
        "/api/v1/workflows/discrepancy",
        headers=org_a_headers,
        json={"shipment_id": ship_id},
    ).json()
    exc_id = wf["exception_id"]
    client.post(f"/api/v1/exceptions/{exc_id}/investigate", headers=org_a_headers)
    client.post(f"/api/v1/exceptions/{exc_id}/resolution-plan", headers=org_a_headers)
    draft = client.post(
        f"/api/v1/exceptions/{exc_id}/communications/draft",
        headers=org_a_headers,
        json={"channel": "customer_email"},
    ).json()
    approvals = client.get("/api/v1/approvals?status=pending", headers=org_a_headers).json()
    plan_app = next(a for a in approvals if a["action_type"] == "resolution_plan")
    client.post(f"/api/v1/approvals/{plan_app['id']}/approve", headers=org_a_headers)

    # Second approval on already-decided approval must fail with 409 (atomic guard)
    dup_approve = client.post(f"/api/v1/approvals/{plan_app['id']}/approve", headers=org_a_headers)
    assert dup_approve.status_code == 409

    actions = client.get(f"/api/v1/actions?exception_id={exc_id}", headers=org_a_headers).json()
    runs = client.get("/api/v1/agents/runs", headers=org_a_headers).json()["items"]

    # Create Org B user (Ops Manager)
    org_b = Organization(name="Competitor Freight LLC", organization_type="freight_forwarder")
    db_session.add(org_b)
    db_session.flush()
    db_session.add(
        User(
            name="Org B Manager",
            email="manager@competitor.example.com",
            password_hash=hash_password("DemoPassword123!"),
            role=UserRole.OPS_MANAGER.value,
            organization_id=org_b.id,
            is_active=True,
        )
    )
    db_session.commit()
    org_b_headers = _login(client, "manager@competitor.example.com")

    # Verify Org B cannot read or mutate ANY Org A resource
    field_id = doc_a["extracted_fields"][0]["id"]
    action_id = actions[0]["id"]
    run_id = runs[0]["id"]

    assert client.get(f"/api/v1/shipments/{ship_id}", headers=org_b_headers).status_code == 404
    assert client.get(f"/api/v1/shipments/{ship_id}/documents", headers=org_b_headers).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_a['id']}", headers=org_b_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/documents/{doc_a['id']}/fields/{field_id}",
            headers=org_b_headers,
            json={"review_status": "confirmed"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/exceptions/{exc_id}", headers=org_b_headers).status_code == 404
    assert client.post(f"/api/v1/exceptions/{exc_id}/investigate", headers=org_b_headers).status_code == 404
    assert client.post(f"/api/v1/exceptions/{exc_id}/verify", headers=org_b_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/communications/{draft['id']}",
            headers=org_b_headers,
            json={"subject": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.post(f"/api/v1/approvals/{plan_app['id']}/approve", headers=org_b_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/actions/{action_id}",
            headers=org_b_headers,
            json={"status": "completed"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/workflows/{wf['id']}", headers=org_b_headers).status_code == 404
    assert client.get(f"/api/v1/agents/runs/{run_id}", headers=org_b_headers).status_code == 404
    assert client.get("/api/v1/audit-events", headers=org_b_headers).json() == [
        e for e in client.get("/api/v1/audit-events", headers=org_b_headers).json() if e["actor_id"] != "nonexistent"
    ]
    # Specifically: Org B audit events must contain ONLY Org B's own login event, zero Org A events
    org_b_audit = client.get("/api/v1/audit-events", headers=org_b_headers).json()
    assert len(org_b_audit) == 1
    assert org_b_audit[0]["event_type"] == "auth.login_succeeded"
