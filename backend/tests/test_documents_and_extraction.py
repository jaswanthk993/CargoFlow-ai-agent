"""Tests for multi-format document upload, extraction, provenance, review, and security."""

import io

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
import openpyxl
from PIL import Image
import pymupdf


def _login(client: TestClient, email: str = "ops.manager@cargoflow.demo") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "DemoPassword123!"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _make_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx_bytes(lines: list[str]) -> bytes:
    doc = DocxDocument()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_xlsx_bytes(rows: list[tuple[str, str]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "PackingList"
    for row in rows:
        ws.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_multiformat_upload_extraction_and_field_review(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "doc_store"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = _login(client)
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

    # 1. PDF Commercial Invoice
    pdf_bytes = _make_pdf_bytes([
        "COMMERCIAL INVOICE",
        "Invoice Number: INV-2026-001",
        "Shipment Reference: CF-DEMO-2026-1001",
        "Origin: Shanghai, CN",
        "Destination: Los Angeles, US",
        "Product: Lithium Battery Packs",
        "Total Quantity: 1,000 units",
        "Gross Weight: 4,250 kg",
        "Date: 2026-11-10",
    ])
    up_pdf = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("commercial_invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201, up_pdf.text
    pdf_doc = up_pdf.json()
    assert pdf_doc["document_type"] == "commercial_invoice"
    assert pdf_doc["processing_status"] == "completed"
    fields_by_name = {f["field_name"]: f for f in pdf_doc["extracted_fields"]}
    assert fields_by_name["total_quantity"]["normalized_value"] == "1000"
    assert fields_by_name["total_quantity"]["page_number"] == 1
    assert fields_by_name["invoice_number"]["extracted_value"] == "INV-2026-001"

    # Human review/correction of an extracted field
    qty_field_id = fields_by_name["total_quantity"]["id"]
    patch_field = client.patch(
        f"/api/v1/documents/{pdf_doc['id']}/fields/{qty_field_id}",
        headers=headers,
        json={"extracted_value": "950 units", "normalized_value": "950", "review_status": "corrected"},
    )
    assert patch_field.status_code == 200
    assert patch_field.json()["review_status"] == "corrected"
    assert patch_field.json()["normalized_value"] == "950"

    # 2. XLSX Packing List
    xlsx_bytes = _make_xlsx_bytes([
        ("Document", "PACKING LIST"),
        ("Shipment Reference", "CF-DEMO-2026-1001"),
        ("Total Quantity", "950 units"),
        ("Gross Weight", "4050 kg"),
    ])
    up_xlsx = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={
            "file": (
                "packing_list.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_xlsx.status_code == 201
    assert up_xlsx.json()["document_type"] == "packing_list"
    xlsx_fields = {f["field_name"]: f for f in up_xlsx.json()["extracted_fields"]}
    assert xlsx_fields["total_quantity"]["normalized_value"] == "950"

    # 3. DOCX Bill of Lading
    docx_bytes = _make_docx_bytes([
        "BILL OF LADING",
        "B/L Number: BL-99881",
        "Shipment Reference: CF-DEMO-2026-1001",
        "Total Quantity: 950 units",
    ])
    up_docx = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={
            "file": (
                "bill_of_lading.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_docx.status_code == 201
    assert up_docx.json()["document_type"] == "bill_of_lading"

    # 4. PNG image upload
    png_up = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("scan.png", _make_png_bytes(), "image/png")},
    )
    assert png_up.status_code == 201
    assert png_up.json()["processing_status"] == "completed"


def test_corrupted_and_unsupported_documents_fail_safely(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "doc_store_2"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    headers = _login(client)
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

    # Unsupported extension rejected
    bad_ext = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Corrupted PDF must be marked failed, never silently completed
    corrupt_pdf = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("corrupt.pdf", b"%PDF-not-actually-valid", "application/pdf")},
    )
    assert corrupt_pdf.status_code == 201
    assert corrupt_pdf.json()["processing_status"] == "failed"
    assert corrupt_pdf.json()["processing_error"] is not None
