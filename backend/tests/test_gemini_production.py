"""Tests for Gemini production AI configuration, retry/backoff, rate limits, latency/token metrics, and failure paths."""

import json
from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.metrics import metrics
from app.schemas.document import DocumentExtractionOutput
from app.services.ai_provider import GeminiProvider, OllamaProvider, get_ai_provider


class _FakeModelsAPI:
    def __init__(self, outcomes: list[object]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, object]] = []

    def generate_content(self, *, model: str, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_gemini_never_silently_falls_back_to_mock(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("AI_FALLBACK_PROVIDER", "none")
    get_settings.cache_clear()
    try:
        with pytest.raises(AppError) as exc_info:
            get_ai_provider()
        assert exc_info.value.code == "ai_provider_unconfigured"
    finally:
        get_settings.cache_clear()


def test_gemini_explicit_fallback_only_when_configured(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("AI_FALLBACK_PROVIDER", "ollama")
    get_settings.cache_clear()
    try:
        provider = get_ai_provider()
        assert isinstance(provider, OllamaProvider)
    finally:
        get_settings.cache_clear()


def test_gemini_provider_retries_rate_limit_and_records_metrics(monkeypatch) -> None:
    metrics.reset()
    monkeypatch.setattr("app.services.ai_provider.time.sleep", lambda _s: None)

    valid_payload = json.dumps(
        {
            "document_type": "commercial_invoice",
            "classification_confidence": 0.96,
            "fields": [
                {
                    "field_name": "total_quantity",
                    "extracted_value": "1,000 units",
                    "normalized_value": "1000",
                    "confidence": 0.97,
                    "page_number": 1,
                    "source_text": "Total Quantity: 1,000 units",
                }
            ],
            "warnings": [],
        }
    )
    ok_resp = SimpleNamespace(
        text=valid_payload,
        usage_metadata=SimpleNamespace(
            prompt_token_count=120,
            candidates_token_count=45,
            total_token_count=165,
        ),
    )
    fake_client = SimpleNamespace(
        models=_FakeModelsAPI(
            [
                RuntimeError("429 ResourceExhausted: rate limit exceeded"),
                ok_resp,
            ]
        )
    )

    provider = GeminiProvider(
        api_key="dummy-key",
        model_name="gemini-2.5-flash",
        max_retries=3,
        default_timeout_seconds=12.0,
        client=fake_client,
    )
    res = provider.generate_structured(
        task_name="document_extraction",
        prompt="Invoice Total Quantity: 1,000 units",
        schema=DocumentExtractionOutput,
        system_instruction="Extract structured logistics fields.",
        prompt_version="doc-extract-v1",
    )

    assert len(fake_client.models.calls) == 2
    assert res.model_name == "gemini-2.5-flash"
    assert res.data.fields[0].normalized_value == "1000"
    assert res.token_usage["total_tokens"] == 165
    assert res.latency_ms >= 0.0

    snap = metrics.snapshot()
    assert snap["counters"]["ai.calls.gemini"] == 1
    assert snap["counters"]["ai.tokens.total"] == 165


def test_gemini_provider_invalid_structured_output_fails_explicitly(monkeypatch) -> None:
    metrics.reset()
    monkeypatch.setattr("app.services.ai_provider.time.sleep", lambda _s: None)

    bad_resp = SimpleNamespace(text="{not valid json", usage_metadata=None)
    fake_client = SimpleNamespace(
        models=_FakeModelsAPI([bad_resp, bad_resp])
    )
    provider = GeminiProvider(
        api_key="dummy-key",
        model_name="gemini-2.5-flash",
        max_retries=2,
        client=fake_client,
    )
    with pytest.raises(RuntimeError, match="Gemini structured generation failed"):
        provider.generate_structured(
            task_name="document_extraction",
            prompt="test",
            schema=DocumentExtractionOutput,
            system_instruction="test",
        )
    snap = metrics.snapshot()
    assert snap["counters"]["ai.errors.gemini"] == 1
