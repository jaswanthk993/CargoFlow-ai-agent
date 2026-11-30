"""Tests for deterministic cross-document validation, monitoring, and exceptions."""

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


def test_hackathon_quantity_discrepancy_detection_and_monitoring(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "val_store"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = _login(client)
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

    # Upload 3 documents matching PRD Section 11: Invoice 1,000, Packing List 950, BOL 950
    docs = [
        (
            "commercial_invoice.pdf",
            [
                "COMMERCIAL INVOICE",
                "Invoice Number: INV-900",
                "Shipment Reference: CF-DEMO-2026-1001",
                "Total Quantity: 1,000 units",
                "Gross Weight: 4,000 kg",
            ],
        ),
        (
            "packing_list.pdf",
            [
                "PACKING LIST",
                "Shipment Reference: CF-DEMO-2026-1001",
                "Total Quantity: 950 units",
                "Gross Weight: 3,800 kg",
            ],
        ),
        (
            "bill_of_lading.pdf",
            [
                "BILL OF LADING",
                "B/L Number: BL-900",
                "Shipment Reference: CF-DEMO-2026-1001",
                "Total Quantity: 950 units",
                "Gross Weight: 3,800 kg",
            ],
        ),
    ]
    for name, lines in docs:
        res = client.post(
            f"/api/v1/shipments/{ship_id}/documents",
            headers=headers,
            files={"file": (name, _make_pdf(lines), "application/pdf")},
        )
        assert res.status_code == 201, res.text

    # Run deterministic validation
    val_resp = client.post(f"/api/v1/shipments/{ship_id}/validate", headers=headers)
    assert val_resp.status_code == 200, val_resp.text
    val_data = val_resp.json()
    assert val_data["documents_checked"] == 3
    assert val_data["discrepancies_found"] >= 2
    types = {d["exception_type"] for d in val_data["discrepancies"]}
    assert "quantity_mismatch" in types
    assert "weight_mismatch" in types

    qty_exc = next(e for e in val_data["created_exceptions"] if e["exception_type"] == "quantity_mismatch")
    assert qty_exc["severity"] == "critical"
    assert len(qty_exc["supporting_evidence"]) == 3

    # Re-running validation should not create duplicate open exceptions
    val_resp_2 = client.post(f"/api/v1/shipments/{ship_id}/validate", headers=headers)
    assert val_resp_2.status_code == 200
    assert len(val_resp_2.json()["created_exceptions"]) == 0

    # Exception cannot be marked resolved directly without verification
    bad_resolve = client.patch(
        f"/api/v1/exceptions/{qty_exc['id']}",
        headers=headers,
        json={"status": "resolved"},
    )
    assert bad_resolve.status_code == 409

    # Dashboard summary updates open and critical exception counts
    dash = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert dash["open_exceptions"] >= 2
    assert dash["critical_exceptions"] >= 1

    # Monitoring on delayed shipment CF-DEMO-2026-1002 creates shipment_delay exception
    shipments = client.get("/api/v1/shipments?status=delayed", headers=headers).json()["items"]
    delayed_id = shipments[0]["id"]
    mon = client.post(f"/api/v1/shipments/{delayed_id}/monitor", headers=headers)
    assert mon.status_code == 200
    assert any(e["exception_type"] == "shipment_delay" for e in mon.json())
