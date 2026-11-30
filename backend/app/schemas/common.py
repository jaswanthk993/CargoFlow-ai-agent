"""Common API response schemas."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response schema for service health checks."""

    status: str
    app_name: str
    environment: str
    database_status: str
    redis_status: str = "disabled"
    storage_backend: str = "local"
    malware_scanner_status: str = "disabled"
    ai_provider: str = "local"


class ReadinessResponse(BaseModel):
    """Response schema for container orchestration readiness probes."""

    ready: bool
    environment: str
    checks: dict[str, str]


class MessageResponse(BaseModel):
    """Generic status message response."""

    message: str
