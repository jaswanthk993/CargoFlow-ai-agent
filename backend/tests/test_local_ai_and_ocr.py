"""Tests for 100% local AI providers (RapidOCR, Ollama, LocalOpenAI, LocalDeterministic)."""

import io
import json

from fastapi.testclient import TestClient
import httpx
from PIL import Image, ImageDraw, ImageFont
import pymupdf

from app.core.config import get_settings
from app.schemas.document import DocumentExtractionOutput
from app.services.ai_provider import (
    LocalDeterministicProvider,
    LocalOpenAIProvider,
    OllamaProvider,
    get_ai_provider,
)


def _login(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _render_invoice_png(lines: list[str]) -> bytes:
    img = Image.new("RGB", (900, 420), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in (
        "arial.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            font = ImageFont.truetype(candidate, 26)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    y = 30
    for line in lines:
        draw.text((30, y), line, fill=(0, 0, 0), font=font)
        y += 45
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_local_rapidocr_on_png_and_scanned_pdf(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "local_ocr_store"))
    monkeypatch.setenv("AI_PROVIDER", "local")
    get_settings.cache_clear()

    assert isinstance(get_ai_provider(), LocalDeterministicProvider)

    headers = _login(client)
    ship_id = client.get("/api/v1/shipments", headers=headers).json()["items"][0]["id"]

    # 1. Upload PNG image containing invoice text (no embedded text layer)
    png_bytes = _render_invoice_png([
        "COMMERCIAL INVOICE",
        "Invoice Number: INV-OCR-501",
        "Shipment Reference: CF-DEMO-2026-1001",
        "Total Quantity: 950 units",
        "Gross Weight: 3800 kg",
    ])
    png_up = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("scanned_invoice.png", png_bytes, "image/png")},
    )
    assert png_up.status_code == 201, png_up.text
    png_doc = png_up.json()
    assert png_doc["processing_status"] == "completed"
    assert png_doc["document_type"] == "commercial_invoice"
    fields = {f["field_name"]: f for f in png_doc["extracted_fields"]}
    assert fields["total_quantity"]["normalized_value"] == "950"

    # 2. Upload scanned PDF (image embedded on page, zero selectable text)
    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page(width=900, height=420)
    page.insert_image(page.rect, stream=png_bytes)
    scanned_pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    pdf_up = client.post(
        f"/api/v1/shipments/{ship_id}/documents",
        headers=headers,
        files={"file": ("scanned_packing_list.pdf", scanned_pdf_bytes, "application/pdf")},
    )
    assert pdf_up.status_code == 201, pdf_up.text
    assert pdf_up.json()["processing_status"] == "completed"
    pdf_fields = {f["field_name"]: f for f in pdf_up.json()["extracted_fields"]}
    assert pdf_fields["total_quantity"]["normalized_value"] == "950"


def test_ollama_and_local_openai_providers_structured_output() -> None:
    sample_output = {
        "document_type": "packing_list",
        "classification_confidence": 0.96,
        "fields": [
            {
                "field_name": "total_quantity",
                "extracted_value": "950 units",
                "normalized_value": "950",
                "confidence": 0.95,
                "page_number": 1,
                "source_text": "Total Quantity: 950 units",
            }
        ],
        "warnings": [],
    }

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content.decode("utf-8"))
        assert payload["model"] == "qwen2.5:7b"
        assert "properties" in payload["format"]
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(sample_output)},
                "prompt_eval_count": 120,
                "eval_count": 45,
            },
        )

    ollama = OllamaProvider(
        base_url="http://127.0.0.1:11434",
        model_name="qwen2.5:7b",
        http_client=httpx.Client(transport=httpx.MockTransport(ollama_handler)),
    )
    ol_res = ollama.generate_structured(
        task_name="doc_extract",
        prompt="PACKING LIST Total Quantity: 950 units",
        schema=DocumentExtractionOutput,
        system_instruction="Extract fields.",
    )
    assert ol_res.model_name == "ollama/qwen2.5:7b"
    assert ol_res.data.document_type.value == "packing_list"
    assert ol_res.data.fields[0].normalized_value == "950"
    assert ol_res.token_usage["total_tokens"] == 165

    def openai_local_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(sample_output)}}],
                "usage": {"prompt_tokens": 90, "completion_tokens": 30, "total_tokens": 120},
            },
        )

    local_oai = LocalOpenAIProvider(
        base_url="http://127.0.0.1:8080/v1",
        model_name="qwen2.5-7b-instruct.gguf",
        http_client=httpx.Client(transport=httpx.MockTransport(openai_local_handler)),
    )
    oai_res = local_oai.generate_structured(
        task_name="doc_extract",
        prompt="PACKING LIST Total Quantity: 950 units",
        schema=DocumentExtractionOutput,
        system_instruction="Extract fields.",
    )
    assert oai_res.model_name == "local-openai/qwen2.5-7b-instruct.gguf"
    assert oai_res.data.fields[0].normalized_value == "950"
