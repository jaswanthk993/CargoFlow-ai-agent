"""AI provider abstraction supporting 100% local providers (Deterministic, Ollama, Local OpenAI) and optional Gemini."""

from abc import ABC, abstractmethod
import base64
from dataclasses import dataclass, field
import json
import re
import time
from typing import Any, Generic, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.metrics import metrics
from app.schemas.document import DocumentExtractionOutput, DocumentType, ExtractedFieldSchema

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


@dataclass
class AIResponse(Generic[T]):
    """Wrapped structured output with provider metadata, latency, and token usage."""

    data: T
    model_name: str
    prompt_version: str
    token_usage: dict[str, int]
    latency_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)


class AIProvider(ABC):
    """Provider abstraction decoupling agents from any specific cloud or local model runtime."""

    is_deterministic: bool = False

    @abstractmethod
    def generate_structured(
        self,
        *,
        task_name: str,
        prompt: str,
        schema: type[T],
        system_instruction: str,
        prompt_version: str = "v1",
        attachments: list[tuple[bytes, str]] | None = None,
        timeout_seconds: float = 30.0,
    ) -> AIResponse[T]:
        """Generate a schema-validated structured response."""


class OllamaProvider(AIProvider):
    """100% local Ollama provider (http://127.0.0.1:11434) with JSON schema enforcement."""

    def __init__(
        self,
        base_url: str,
        model_name: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model_name = model_name
        self._http_client = http_client

    def generate_structured(
        self,
        *,
        task_name: str,
        prompt: str,
        schema: type[T],
        system_instruction: str,
        prompt_version: str = "v1",
        attachments: list[tuple[bytes, str]] | None = None,
        timeout_seconds: float = 60.0,
    ) -> AIResponse[T]:
        user_msg: dict[str, Any] = {"role": "user", "content": prompt}
        if attachments:
            user_msg["images"] = [
                base64.b64encode(data).decode("ascii") for data, _ in attachments
            ]

        payload = {
            "model": self._model_name,
            "stream": False,
            "format": schema.model_json_schema(),
            "messages": [
                {"role": "system", "content": system_instruction},
                user_msg,
            ],
            "options": {"temperature": 0.1},
        }

        settings = get_settings()
        max_retries = max(1, settings.ai_max_retries)
        eff_timeout = timeout_seconds or settings.ai_request_timeout_seconds
        started = time.perf_counter()
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                if self._http_client is not None:
                    resp = self._http_client.post(
                        f"{self._base_url}/api/chat",
                        json=payload,
                        timeout=eff_timeout,
                    )
                else:
                    with httpx.Client(timeout=eff_timeout) as client:
                        resp = client.post(f"{self._base_url}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
                raw_content = (body.get("message") or {}).get("content", "{}") if isinstance(body, dict) else "{}"
                parsed = schema.model_validate(_extract_json_object(raw_content))
                tokens = {
                    "prompt_tokens": int(body.get("prompt_eval_count") or 0),
                    "candidates_tokens": int(body.get("eval_count") or 0),
                    "total_tokens": int((body.get("prompt_eval_count") or 0) + (body.get("eval_count") or 0)),
                }
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                metrics.record_ai_call(
                    provider="ollama",
                    latency_ms=latency_ms,
                    token_usage=tokens,
                )
                logger.info(
                    "Ollama local generation succeeded",
                    extra={"extra_fields": {"task": task_name, "model": self._model_name, "tokens": tokens}},
                )
                return AIResponse(
                    data=parsed,
                    model_name=f"ollama/{self._model_name}",
                    prompt_version=prompt_version,
                    token_usage=tokens,
                    latency_ms=latency_ms,
                )
            except Exception as exc:
                last_error = exc
                is_non_retryable = isinstance(exc, (json.JSONDecodeError, ValueError, KeyError, TypeError)) or (
                    isinstance(exc, httpx.HTTPStatusError) and 400 <= exc.response.status_code < 500
                )
                logger.warning(
                    "Ollama call failed",
                    extra={
                        "extra_fields": {
                            "task": task_name,
                            "attempt": attempt + 1,
                            "error_type": type(exc).__name__,
                        }
                    },
                )
                if is_non_retryable:
                    break
                if attempt < max_retries - 1:
                    time.sleep(0.4 * (2**attempt))

        metrics.record_ai_call(
            provider="ollama",
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=True,
        )
        raise RuntimeError(
            f"Local Ollama generation failed ({self._base_url}, model={self._model_name}): {last_error}"
        ) from last_error


class LocalOpenAIProvider(AIProvider):
    """100% local OpenAI-compatible provider (llama.cpp server, LM Studio, LocalAI, vLLM)."""

    def __init__(
        self,
        base_url: str,
        model_name: str,
        api_key: str = "local",
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model_name = model_name
        self._api_key = api_key
        self._http_client = http_client

    def generate_structured(
        self,
        *,
        task_name: str,
        prompt: str,
        schema: type[T],
        system_instruction: str,
        prompt_version: str = "v1",
        attachments: list[tuple[bytes, str]] | None = None,
        timeout_seconds: float = 60.0,
    ) -> AIResponse[T]:
        schema_json = json.dumps(schema.model_json_schema())
        augmented_system = (
            f"{system_instruction}\n"
            f"Respond ONLY with a valid JSON object matching this JSON Schema:\n{schema_json}"
        )

        if attachments:
            content_parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
            for data, mime_type in attachments:
                b64 = base64.b64encode(data).decode("ascii")
                content_parts.append(
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}}
                )
            user_content: Any = content_parts
        else:
            user_content = prompt

        payload = {
            "model": self._model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": augmented_system},
                {"role": "user", "content": user_content},
            ],
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}

        settings = get_settings()
        max_retries = max(1, settings.ai_max_retries)
        eff_timeout = timeout_seconds or settings.ai_request_timeout_seconds
        started = time.perf_counter()
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                if self._http_client is not None:
                    resp = self._http_client.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=headers,
                        timeout=eff_timeout,
                    )
                else:
                    with httpx.Client(timeout=eff_timeout) as client:
                        resp = client.post(
                            f"{self._base_url}/chat/completions",
                            json=payload,
                            headers=headers,
                        )
                resp.raise_for_status()
                body = resp.json()
                choices = body.get("choices") if isinstance(body, dict) else None
                if not isinstance(choices, list) or not choices:
                    raise ValueError("OpenAI-compatible response missing choices")
                raw_content = ((choices[0] or {}).get("message") or {}).get("content", "")
                if not isinstance(raw_content, str) or not raw_content.strip():
                    raise ValueError("OpenAI-compatible response missing message content")
                parsed = schema.model_validate(_extract_json_object(raw_content))
                usage = body.get("usage") or {}
                tokens = {
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "candidates_tokens": int(usage.get("completion_tokens") or 0),
                    "total_tokens": int(usage.get("total_tokens") or 0),
                }
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                metrics.record_ai_call(
                    provider="local_openai",
                    latency_ms=latency_ms,
                    token_usage=tokens,
                )
                return AIResponse(
                    data=parsed,
                    model_name=f"local-openai/{self._model_name}",
                    prompt_version=prompt_version,
                    token_usage=tokens,
                    latency_ms=latency_ms,
                )
            except Exception as exc:
                last_error = exc
                is_non_retryable = isinstance(exc, (json.JSONDecodeError, ValueError, KeyError, TypeError)) or (
                    isinstance(exc, httpx.HTTPStatusError) and 400 <= exc.response.status_code < 500
                )
                logger.warning(
                    "Local OpenAI-compatible call failed",
                    extra={
                        "extra_fields": {
                            "task": task_name,
                            "attempt": attempt + 1,
                            "error_type": type(exc).__name__,
                        }
                    },
                )
                if is_non_retryable:
                    break
                if attempt < max_retries - 1:
                    time.sleep(0.4 * (2**attempt))

        metrics.record_ai_call(
            provider="local_openai",
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=True,
        )
        raise RuntimeError(
            f"Local OpenAI-compatible generation failed ({self._base_url}): {last_error}"
        ) from last_error


class GeminiProvider(AIProvider):
    """Primary Google Gemini AI provider using the google-genai SDK."""

    def __init__(
        self,
        api_key: str,
        model_name: str,
        *,
        max_retries: int | None = None,
        default_timeout_seconds: float | None = None,
        client: Any | None = None,
    ) -> None:
        settings = get_settings()
        if client is not None:
            self._client = client
        else:
            from google import genai

            self._client = genai.Client(api_key=api_key)
        self._model_name = model_name
        self._max_retries = max(1, max_retries if max_retries is not None else settings.ai_max_retries)
        self._default_timeout_seconds = (
            default_timeout_seconds
            if default_timeout_seconds is not None
            else settings.ai_request_timeout_seconds
        )

    def generate_structured(
        self,
        *,
        task_name: str,
        prompt: str,
        schema: type[T],
        system_instruction: str,
        prompt_version: str = "v1",
        attachments: list[tuple[bytes, str]] | None = None,
        timeout_seconds: float | None = None,
    ) -> AIResponse[T]:
        from google.genai import types

        effective_timeout = (
            timeout_seconds if timeout_seconds is not None else self._default_timeout_seconds
        )
        contents: list[Any] = [prompt]
        if attachments:
            for data, mime_type in attachments:
                contents.append(types.Part.from_bytes(data=data, mime_type=mime_type))

        last_error: Exception | None = None
        started = time.perf_counter()
        saw_rate_limit = False

        for attempt in range(self._max_retries):
            try:
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.1,
                    http_options=types.HttpOptions(timeout=int(effective_timeout * 1000)),
                )
                response = self._client.models.generate_content(
                    model=self._model_name,
                    contents=contents,
                    config=config,
                )
                raw_text = response.text or "{}"
                parsed = schema.model_validate(_extract_json_object(raw_text))
                usage_meta = getattr(response, "usage_metadata", None)
                tokens = {
                    "prompt_tokens": int(getattr(usage_meta, "prompt_token_count", 0) or 0),
                    "candidates_tokens": int(getattr(usage_meta, "candidates_token_count", 0) or 0),
                    "total_tokens": int(getattr(usage_meta, "total_token_count", 0) or 0),
                }
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                metrics.record_ai_call(
                    provider="gemini",
                    latency_ms=latency_ms,
                    token_usage=tokens,
                )
                logger.info(
                    "Gemini structured generation succeeded",
                    extra={
                        "extra_fields": {
                            "provider": "gemini",
                            "task": task_name,
                            "model": self._model_name,
                            "latency_ms": latency_ms,
                            "tokens": tokens,
                        }
                    },
                )
                return AIResponse(
                    data=parsed,
                    model_name=self._model_name,
                    prompt_version=prompt_version,
                    token_usage=tokens,
                    latency_ms=latency_ms,
                )
            except Exception as exc:
                last_error = exc
                err_lower = str(exc).lower()
                is_rate_limit = any(
                    marker in err_lower for marker in ("429", "resourceexhausted", "rate limit", "quota")
                )
                saw_rate_limit = saw_rate_limit or is_rate_limit
                is_schema_error = isinstance(exc, (json.JSONDecodeError, ValidationError)) or (
                    isinstance(exc, ValueError) and ("schema" in err_lower or "json" in err_lower)
                )
                logger.warning(
                    "Gemini call failed",
                    extra={
                        "extra_fields": {
                            "provider": "gemini",
                            "task": task_name,
                            "model": self._model_name,
                            "attempt": attempt + 1,
                            "rate_limited": is_rate_limit,
                            "error_type": type(exc).__name__,
                        }
                    },
                )
                if is_schema_error:
                    break
                if attempt < self._max_retries - 1:
                    backoff = (1.0 if is_rate_limit else 0.5) * (2**attempt)
                    time.sleep(min(backoff, 8.0))

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        metrics.record_ai_call(
            provider="gemini",
            latency_ms=latency_ms,
            error=True,
            rate_limited=saw_rate_limit,
        )
        raise RuntimeError(
            f"Gemini structured generation failed ({type(last_error).__name__ if last_error else 'UnknownError'}): {last_error}"
        ) from last_error


class LocalDeterministicProvider(AIProvider):
    """Zero-dependency 100% offline local engine for tests and server-free local execution."""

    is_deterministic: bool = True
    MODEL_NAME = "local-deterministic-v1"

    def generate_structured(
        self,
        *,
        task_name: str,
        prompt: str,
        schema: type[T],
        system_instruction: str,
        prompt_version: str = "v1",
        attachments: list[tuple[bytes, str]] | None = None,
        timeout_seconds: float = 30.0,
    ) -> AIResponse[T]:
        del system_instruction, attachments, timeout_seconds

        if schema is DocumentExtractionOutput:
            result = self._extract_document_fields(prompt)
            return AIResponse(
                data=schema.model_validate(result.model_dump()),
                model_name=self.MODEL_NAME,
                prompt_version=prompt_version,
                token_usage={"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0},
            )

        parsed = self._synthesize_generic_schema(task_name, prompt, schema)
        return AIResponse(
            data=parsed,
            model_name=self.MODEL_NAME,
            prompt_version=prompt_version,
            token_usage={"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0},
        )

    def _extract_document_fields(self, prompt: str) -> DocumentExtractionOutput:
        filename_match = re.search(r"Filename:\s*(.+)", prompt, re.IGNORECASE)
        filename = filename_match.group(1).strip().lower() if filename_match else ""
        lower_text = prompt.lower()

        doc_type = DocumentType.SUPPORTING_DOCUMENT
        cls_conf = 0.65
        if "commercial invoice" in lower_text or "invoice" in filename:
            doc_type = DocumentType.COMMERCIAL_INVOICE
            cls_conf = 0.94
        elif "packing list" in lower_text or "packing" in filename:
            doc_type = DocumentType.PACKING_LIST
            cls_conf = 0.94
        elif "bill of lading" in lower_text or "b/l" in lower_text or "bol" in filename or "bl_" in filename:
            doc_type = DocumentType.BILL_OF_LADING
            cls_conf = 0.94
        elif "purchase order" in lower_text or "po_" in filename:
            doc_type = DocumentType.PURCHASE_ORDER
            cls_conf = 0.90
        elif "shipping instructions" in lower_text:
            doc_type = DocumentType.SHIPPING_INSTRUCTIONS
            cls_conf = 0.90
        elif "delivery order" in lower_text:
            doc_type = DocumentType.DELIVERY_ORDER
            cls_conf = 0.90

        patterns: list[tuple[str, str, float]] = [
            ("invoice_number", r"(?:Invoice\s*(?:No\.?|Number|#)\s*[:\-]\s*)([A-Z0-9\-/]+)", 0.93),
            ("shipment_reference", r"(?:Shipment\s*(?:Ref(?:erence)?|ID)\s*[:\-]\s*)([A-Z0-9\-/]+)", 0.95),
            ("po_number", r"(?:(?:PO|Purchase\s*Order)\s*(?:No\.?|Number|#)?\s*[:\-]\s*)([A-Z0-9\-/]+)", 0.91),
            ("bill_of_lading_number", r"(?:(?:B/L|BOL|Bill\s*of\s*Lading)\s*(?:No\.?|Number|#)\s*[:\-]\s*)([A-Z0-9\-/]+)", 0.92),
            ("origin", r"(?:Origin|Port\s*of\s*Loading)\s*[:\-]\s*([^\n\r;]+)", 0.89),
            ("destination", r"(?:Destination|Port\s*of\s*Discharge)\s*[:\-]\s*([^\n\r;]+)", 0.89),
            ("product_description", r"(?:Description|Product|Goods)\s*[:\-]\s*([^\n\r;]+)", 0.88),
            ("total_quantity", r"(?:Total\s*Quantity|Quantity|Qty)\s*[:\-]\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:units|pcs|cartons|boxes|cases))?)", 0.95),
            ("gross_weight_kg", r"(?:Gross\s*Weight|Total\s*Weight|Weight)\s*[:\-]\s*([0-9][0-9,]*(?:\.[0-9]+)?\s*(?:kg|kgs)?)", 0.92),
            ("document_date", r"(?:Date|Invoice\s*Date|Issue\s*Date)\s*[:\-]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}/[0-9]{2}/[0-9]{4})", 0.88),
            ("total_amount", r"(?:Total\s*(?:Amount|Value)|Amount)\s*[:\-]\s*(\$?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?(?:\s*[A-Z]{3})?)", 0.89),
        ]

        fields: list[ExtractedFieldSchema] = []
        for field_name, regex, conf in patterns:
            match = re.search(regex, prompt, re.IGNORECASE)
            if match:
                raw_val = match.group(1).strip()
                norm_val = _normalize_field(field_name, raw_val)
                page_num = _infer_page_for_offset(prompt, match.start())
                fields.append(
                    ExtractedFieldSchema(
                        field_name=field_name,
                        extracted_value=raw_val,
                        normalized_value=norm_val,
                        confidence=conf,
                        page_number=page_num,
                        source_text=match.group(0).strip()[:240],
                    )
                )

        warnings: list[str] = []
        if not fields:
            warnings.append("No structured fields matched deterministically in document content.")

        return DocumentExtractionOutput(
            document_type=doc_type,
            classification_confidence=cls_conf,
            fields=fields,
            warnings=warnings,
        )

    def _synthesize_generic_schema(self, task_name: str, prompt: str, schema: type[T]) -> T:
        del task_name, prompt
        return schema.model_validate({})


# Backwards-compatible alias for existing tests and references
MockAIProvider = LocalDeterministicProvider


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object root.")
    return parsed


def _infer_page_for_offset(text: str, offset: int) -> int:
    prefix = text[:offset]
    markers = re.findall(r"\[Page\s+(\d+)\]", prefix)
    return int(markers[-1]) if markers else 1


def _normalize_field(field_name: str, raw_value: str) -> str:
    cleaned = raw_value.strip()
    if field_name in {"total_quantity", "gross_weight_kg", "total_amount"}:
        num_match = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)", cleaned)
        if num_match:
            return num_match.group(1).replace(",", "")
    if field_name in {"shipment_reference", "invoice_number", "po_number", "bill_of_lading_number"}:
        return cleaned.upper()
    return cleaned


def get_ai_provider() -> AIProvider:
    """Return configured AIProvider without silent production mock fallback."""
    settings = get_settings()

    if settings.app_env == "production" and settings.ai_provider in {"local", "mock"}:
        raise AppError(
            "Deterministic local/mock AI provider is forbidden in production.",
            status_code=503,
            code="ai_provider_forbidden",
        )

    if settings.ai_provider == "gemini":
        if settings.gemini_api_key.strip():
            return GeminiProvider(
                api_key=settings.gemini_api_key.strip(),
                model_name=settings.gemini_model,
            )
        if settings.ai_fallback_provider == "ollama":
            return OllamaProvider(base_url=settings.ollama_base_url, model_name=settings.ollama_model)
        if settings.ai_fallback_provider == "local_openai":
            return LocalOpenAIProvider(
                base_url=settings.local_ai_base_url,
                model_name=settings.local_ai_model,
                api_key=settings.local_ai_api_key,
            )
        raise AppError(
            "GEMINI_API_KEY is missing and no explicit fallback AI provider is configured.",
            status_code=503,
            code="ai_provider_unconfigured",
        )

    if settings.ai_provider == "ollama":
        return OllamaProvider(base_url=settings.ollama_base_url, model_name=settings.ollama_model)
    if settings.ai_provider == "local_openai":
        return LocalOpenAIProvider(
            base_url=settings.local_ai_base_url,
            model_name=settings.local_ai_model,
            api_key=settings.local_ai_api_key,
        )
    return LocalDeterministicProvider()
