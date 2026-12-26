"""Persistent background job queue, retry/backoff/dead-letter handling, and handlers."""

from datetime import timedelta
from typing import Any
import uuid

import redis
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utc_now
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import get_logger, job_id_ctx, request_id_ctx
from app.core.metrics import metrics
from app.models.job import BackgroundJob
from app.models.user import User
from app.services.audit_service import record_audit_event

logger = get_logger(__name__)


def _push_redis_queue(job_id: str) -> None:
    settings = get_settings()
    if not settings.redis_url.strip():
        return
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.redis_socket_timeout_seconds,
            socket_timeout=settings.redis_socket_timeout_seconds,
            decode_responses=True,
        )
        client.rpush(settings.worker_queue_key, job_id)
    except Exception as exc:
        logger.warning(
            "Unable to push job to Redis list; DB polling fallback will pick up job",
            extra={"extra_fields": {"job_id": job_id, "error_type": type(exc).__name__}},
        )


def enqueue_job(
    db: Session,
    *,
    organization_id: uuid.UUID,
    job_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    max_retries: int | None = None,
    push_to_redis: bool = True,
) -> BackgroundJob:
    """Create a persistent BackgroundJob with idempotency / duplicate-job prevention."""
    settings = get_settings()
    if idempotency_key:
        existing = db.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.organization_id == organization_id,
                BackgroundJob.idempotency_key == idempotency_key,
                BackgroundJob.status.in_(["queued", "processing", "completed"]),
            )
            .order_by(BackgroundJob.created_at.desc())
        )
        if existing is not None:
            return existing

    job = BackgroundJob(
        organization_id=organization_id,
        job_type=job_type,
        status="queued",
        idempotency_key=idempotency_key,
        correlation_id=request_id_ctx.get() or str(uuid.uuid4()),
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload or {},
        max_retries=max_retries if max_retries is not None else settings.worker_max_retries,
        next_run_at=utc_now(),
    )
    db.add(job)
    db.flush()

    record_audit_event(
        db,
        organization_id=organization_id,
        actor_type="system",
        actor_id="job_queue",
        event_type="job.enqueued",
        entity_type="background_job",
        entity_id=str(job.id),
        event_payload={
            "job_type": job_type,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "correlation_id": job.correlation_id,
        },
    )
    db.commit()
    db.refresh(job)
    metrics.increment("jobs.enqueued")

    if push_to_redis:
        _push_redis_queue(str(job.id))
    return job


def list_jobs(
    db: Session,
    *,
    organization_id: uuid.UUID,
    status_filter: str | None = None,
    job_type: str | None = None,
    entity_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[BackgroundJob], int]:
    """List background jobs within caller's organization."""
    stmt = select(BackgroundJob).where(BackgroundJob.organization_id == organization_id)
    count_stmt = select(func.count(BackgroundJob.id)).where(
        BackgroundJob.organization_id == organization_id
    )
    if status_filter:
        stmt = stmt.where(BackgroundJob.status == status_filter)
        count_stmt = count_stmt.where(BackgroundJob.status == status_filter)
    if job_type:
        stmt = stmt.where(BackgroundJob.job_type == job_type)
        count_stmt = count_stmt.where(BackgroundJob.job_type == job_type)
    if entity_id:
        stmt = stmt.where(BackgroundJob.entity_id == entity_id)
        count_stmt = count_stmt.where(BackgroundJob.entity_id == entity_id)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(BackgroundJob.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return rows, total


def get_job_for_org(
    db: Session,
    *,
    job_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> BackgroundJob:
    """Fetch a single job scoped to caller's organization."""
    job = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.id == job_id,
            BackgroundJob.organization_id == organization_id,
        )
    )
    if job is None:
        raise NotFoundError("Background job not found")
    return job


def retry_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    current_user: User,
) -> BackgroundJob:
    """Reset a failed or dead-letter job back to queued status."""
    job = get_job_for_org(db, job_id=job_id, organization_id=current_user.organization_id)
    if job.status not in {"failed", "dead_letter"}:
        raise ConflictError(f"Job in status '{job.status}' cannot be retried.")

    now = utc_now()
    claim = db.execute(
        update(BackgroundJob)
        .where(
            BackgroundJob.id == job_id,
            BackgroundJob.organization_id == current_user.organization_id,
            BackgroundJob.status.in_(["failed", "dead_letter"]),
        )
        .values(
            status="queued",
            error_message=None,
            next_run_at=now,
            attempts=0 if job.attempts >= job.max_retries else job.attempts,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        raise ConflictError(f"Job in status '{job.status}' cannot be retried.")
    db.flush()
    db.refresh(job)

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="job.retried",
        entity_type="background_job",
        entity_id=str(job.id),
        event_payload={"job_type": job.job_type, "entity_id": job.entity_id},
    )
    db.commit()
    db.refresh(job)
    _push_redis_queue(str(job.id))
    return job


def _run_job_handler(db: Session, job: BackgroundJob) -> dict[str, Any]:
    """Dispatch background job to the appropriate domain service."""
    from app.agents.orchestrator import AgentOrchestrator
    from app.services import document_service, resolution_service

    org_id = job.organization_id
    payload = job.payload or {}

    if job.job_type == "document_process":
        doc = document_service.get_document_for_org(
            db,
            document_id=uuid.UUID(job.entity_id),
            organization_id=org_id,
        )
        processed = document_service.process_document(
            db,
            document=doc,
            actor_id=str(payload.get("actor_id") or f"worker:{job.id}"),
        )
        if processed.processing_status == "failed":
            raise RuntimeError(processed.processing_error or "Document processing failed")
        return {
            "document_id": str(processed.id),
            "processing_status": processed.processing_status,
            "field_count": len(processed.extracted_fields),
        }

    if job.job_type == "discrepancy_workflow":
        user_id = uuid.UUID(payload["user_id"])
        user = db.scalar(
            select(User).where(User.id == user_id, User.organization_id == org_id)
        )
        if user is None:
            raise AppError("Workflow initiator user not found", status_code=404, code="not_found")
        wf = AgentOrchestrator().start_discrepancy_workflow(
            db,
            current_user=user,
            shipment_id=uuid.UUID(job.entity_id),
            force_new=bool(payload.get("force_new", False)),
        )
        return {"workflow_id": str(wf.id), "current_state": wf.current_state}

    if job.job_type == "investigation":
        user = db.scalar(
            select(User).where(User.id == uuid.UUID(payload["user_id"]), User.organization_id == org_id)
        )
        if user is None:
            raise AppError("User not found", status_code=404, code="not_found")
        inv = resolution_service.run_exception_investigation(
            db,
            exception_id=uuid.UUID(job.entity_id),
            current_user=user,
        )
        return {"investigation_id": str(inv.id), "exception_id": job.entity_id}

    if job.job_type == "resolution_plan":
        user = db.scalar(
            select(User).where(User.id == uuid.UUID(payload["user_id"]), User.organization_id == org_id)
        )
        if user is None:
            raise AppError("User not found", status_code=404, code="not_found")
        plan = resolution_service.generate_resolution_plan(
            db,
            exception_id=uuid.UUID(job.entity_id),
            current_user=user,
        )
        return {"plan_id": str(plan.id), "exception_id": job.entity_id}

    raise ValueError(f"Unsupported background job_type: {job.job_type}")


def execute_job(db: Session, job_id: uuid.UUID) -> BackgroundJob:
    """Atomically claim and execute a queued or retry-eligible BackgroundJob."""
    settings = get_settings()
    now = utc_now()
    claim = db.execute(
        update(BackgroundJob)
        .where(
            BackgroundJob.id == job_id,
            BackgroundJob.status.in_(["queued", "failed"]),
            or_(BackgroundJob.next_run_at.is_(None), BackgroundJob.next_run_at <= now),
        )
        .values(
            status="processing",
            attempts=BackgroundJob.attempts + 1,
            started_at=now,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        db.rollback()
        existing = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id))
        if existing is None:
            raise NotFoundError("Background job not found")
        return existing
    db.commit()

    job = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id))
    assert job is not None
    token = job_id_ctx.set(str(job.id))
    req_token = request_id_ctx.set(job.correlation_id)
    try:
        result = _run_job_handler(db, job)
        job = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id)) or job
        job.status = "completed"
        job.result = result
        job.error_message = None
        job.completed_at = utc_now()
        record_audit_event(
            db,
            organization_id=job.organization_id,
            actor_type="system",
            actor_id=f"worker:{job.id}",
            event_type="job.completed",
            entity_type="background_job",
            entity_id=str(job.id),
            event_payload={"job_type": job.job_type, "attempts": job.attempts, "result": result},
        )
        db.commit()
        db.refresh(job)
        metrics.increment("jobs.completed")
        return job
    except Exception as exc:
        db.rollback()
        persisted_job = db.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id))
        if persisted_job is None:
            raise
        job = persisted_job
        job.error_message = str(exc)[:500]
        if job.attempts >= job.max_retries:
            job.status = "dead_letter"
            job.next_run_at = None
            job.completed_at = utc_now()
            event_type = "job.dead_lettered"
            metrics.increment("jobs.dead_letter")
        else:
            delay_secs = settings.worker_backoff_base_seconds * (2 ** max(0, job.attempts - 1))
            job.status = "failed"
            job.next_run_at = utc_now() + timedelta(seconds=delay_secs)
            event_type = "job.failed"
            metrics.increment("jobs.failed")

        record_audit_event(
            db,
            organization_id=job.organization_id,
            actor_type="system",
            actor_id=f"worker:{job.id}",
            event_type=event_type,
            entity_type="background_job",
            entity_id=str(job.id),
            event_payload={
                "job_type": job.job_type,
                "attempts": job.attempts,
                "max_retries": job.max_retries,
                "error": str(exc)[:300],
            },
        )
        db.commit()
        db.refresh(job)
        logger.warning(
            "Background job execution failed",
            extra={
                "extra_fields": {
                    "job_type": job.job_type,
                    "status": job.status,
                    "attempts": job.attempts,
                    "error_type": type(exc).__name__,
                }
            },
        )
        return job
    finally:
        request_id_ctx.reset(req_token)
        job_id_ctx.reset(token)


def claim_next_due_job_id(db: Session) -> uuid.UUID | None:
    """Find next due queued or failed job ID for worker execution."""
    now = utc_now()
    row = db.scalar(
        select(BackgroundJob.id)
        .where(
            BackgroundJob.status.in_(["queued", "failed"]),
            or_(BackgroundJob.next_run_at.is_(None), BackgroundJob.next_run_at <= now),
        )
        .order_by(BackgroundJob.created_at.asc())
        .limit(1)
    )
    return row


def get_worker_health(db: Session, *, organization_id: uuid.UUID) -> dict[str, Any]:
    """Return backlog counts for organization and worker heartbeat status if Redis configured."""
    settings = get_settings()
    heartbeat: str | None = None
    worker_alive = settings.worker_execution_mode == "inline"
    if settings.redis_url.strip():
        try:
            client = redis.Redis.from_url(
                settings.redis_url,
                socket_connect_timeout=settings.redis_socket_timeout_seconds,
                socket_timeout=settings.redis_socket_timeout_seconds,
                decode_responses=True,
            )
            heartbeat = client.get(settings.worker_heartbeat_key)
            if heartbeat:
                worker_alive = True
        except Exception:
            heartbeat = None

    counts = {
        st: int(
            db.scalar(
                select(func.count(BackgroundJob.id)).where(
                    BackgroundJob.organization_id == organization_id,
                    BackgroundJob.status == st,
                )
            )
            or 0
        )
        for st in ("queued", "processing", "failed", "dead_letter")
    }
    return {
        "mode": settings.worker_execution_mode,
        "worker_alive": worker_alive,
        "heartbeat_timestamp": heartbeat,
        "queued_count": counts["queued"],
        "processing_count": counts["processing"],
        "failed_count": counts["failed"],
        "dead_letter_count": counts["dead_letter"],
    }
