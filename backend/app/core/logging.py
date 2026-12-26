"""Structured logging configuration and correlation context for CargoFlow AI."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
workflow_id_ctx: ContextVar[str | None] = ContextVar("workflow_id", default=None)
agent_run_id_ctx: ContextVar[str | None] = ContextVar("agent_run_id", default=None)
job_id_ctx: ContextVar[str | None] = ContextVar("job_id", default=None)


class StructuredFormatter(logging.Formatter):
    """Formats log records as single-line JSON without leaking sensitive fields."""

    REDACTED_KEYS = {
        "password",
        "password_hash",
        "token",
        "access_token",
        "api_key",
        "secret",
        "secret_key",
        "signing_secret",
        "smtp_password",
        "oidc_client_secret",
        "s3_secret_access_key",
        "gemini_api_key",
        "authorization",
        "cookie",
        "prompt",
        "raw_text",
        "document_content",
    }

    @classmethod
    def _redact(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: "[REDACTED]" if str(k).lower() in cls.REDACTED_KEYS else cls._redact(v)
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [cls._redact(item) for item in value]
        return value

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for ctx_name, ctx_var in (
            ("request_id", request_id_ctx),
            ("workflow_id", workflow_id_ctx),
            ("agent_run_id", agent_run_id_ctx),
            ("job_id", job_id_ctx),
        ):
            val = ctx_var.get()
            if val:
                payload[ctx_name] = val

        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            for key, value in extra_fields.items():
                if key.lower() in self.REDACTED_KEYS:
                    payload[key] = "[REDACTED]"
                else:
                    payload[key] = self._redact(value)
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredFormatter())
    root.handlers.clear()
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Get a module-scoped logger."""
    return logging.getLogger(name)
