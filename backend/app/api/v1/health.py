"""Service health, readiness, and operational metrics endpoints."""

import time

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.metrics import metrics
from app.core.security import UserRole, require_roles
from app.models.user import User
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


def _check_database(db: Session) -> str:
    try:
        db.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "error"


def _check_redis() -> str:
    settings = get_settings()
    if settings.effective_rate_limit_backend != "redis" and not settings.redis_url.strip():
        return "disabled"
    if not settings.redis_url.strip():
        return "unconfigured"
    try:
        import redis

        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.redis_socket_timeout_seconds,
            socket_timeout=settings.redis_socket_timeout_seconds,
        )
        client.ping()
        return "ok"
    except Exception:
        return "error"


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Check application liveness and core dependency status."""
    settings = get_settings()
    db_status = _check_database(db)
    redis_status = _check_redis()
    scanner_status = "enabled" if settings.malware_scan_enabled else "disabled"

    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        app_name=settings.app_name,
        environment=settings.app_env,
        database_status=db_status,
        redis_status=redis_status,
        storage_backend=settings.storage_backend,
        malware_scanner_status=scanner_status,
        ai_provider=settings.ai_provider,
    )


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check(response: Response, db: Session = Depends(get_db)) -> ReadinessResponse:
    """Check whether required infrastructure dependencies are ready for traffic."""
    settings = get_settings()
    db_status = _check_database(db)
    redis_status = _check_redis()

    checks = {
        "database": db_status,
        "redis": redis_status,
        "storage": settings.storage_backend,
        "ai_provider": settings.ai_provider,
    }
    redis_required = settings.effective_rate_limit_backend == "redis" or (
        settings.app_env == "production" and settings.require_redis_in_production
    )
    is_ready = db_status == "ok" and (not redis_required or redis_status == "ok")
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        ready=is_ready,
        environment=settings.app_env,
        checks=checks,
    )


@router.get("/metrics")
def operational_metrics(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> dict:
    """Return runtime observability metrics (provider latency, tokens, rate limits, jobs, DB)."""
    del current_user
    t0 = time.perf_counter()
    db_status = _check_database(db)
    db_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    snap = metrics.snapshot()
    snap["database"] = {"status": db_status, "ping_latency_ms": db_latency_ms}
    return snap
