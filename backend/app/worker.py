"""Dedicated Redis + PostgreSQL background worker process for CargoFlow AI."""

import signal
import sys
import time
import uuid

import redis

from app.core.config import get_settings
from app.core.database import SessionLocal, utc_now
from app.core.logging import configure_logging, get_logger
from app.services import job_service

logger = get_logger(__name__)

_SHUTDOWN_REQUESTED = False


def _handle_signal(signum: int, _frame) -> None:
    global _SHUTDOWN_REQUESTED
    _SHUTDOWN_REQUESTED = True
    logger.info("Worker received shutdown signal", extra={"extra_fields": {"signal": signum}})


def _record_heartbeat(redis_client: redis.Redis | None, key: str) -> None:
    if redis_client is None:
        return
    try:
        redis_client.set(key, utc_now().isoformat(), ex=30)
    except Exception as exc:
        logger.warning(
            "Worker Redis heartbeat failed",
            extra={"extra_fields": {"error_type": type(exc).__name__}},
        )


def run_worker_once() -> bool:
    """Process a single due job if available; returns True if work was executed."""
    with SessionLocal() as db:
        job_id = job_service.claim_next_due_job_id(db)
        if job_id is None:
            return False
        job_service.execute_job(db, job_id)
        return True


def main() -> None:
    """Run worker loop with graceful shutdown and Redis BLPOP + retry polling."""
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "CargoFlow AI background worker starting",
        extra={"extra_fields": {"env": settings.app_env, "queue": settings.worker_queue_key}},
    )

    redis_client: redis.Redis | None = None
    if settings.redis_url.strip():
        redis_client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.redis_socket_timeout_seconds,
            socket_timeout=max(settings.worker_poll_timeout_seconds + 2.0, 5.0),
            decode_responses=True,
        )

    cycle_count = 0
    while not _SHUTDOWN_REQUESTED:
        cycle_count += 1
        _record_heartbeat(redis_client, settings.worker_heartbeat_key)
        dispatched_id: uuid.UUID | None = None

        if redis_client is not None:
            try:
                popped = redis_client.blpop(
                    [settings.worker_queue_key],
                    timeout=settings.worker_poll_timeout_seconds,
                )
                if popped and len(popped) == 2:
                    dispatched_id = uuid.UUID(popped[1])
            except Exception as exc:
                logger.warning(
                    "Worker Redis pop failed; falling back to DB poll",
                    extra={"extra_fields": {"error_type": type(exc).__name__}},
                )
                time.sleep(settings.worker_poll_timeout_seconds)

        with SessionLocal() as db:
            try:
                target_id = dispatched_id
                if target_id is None or cycle_count % 5 == 0:
                    due_id = job_service.claim_next_due_job_id(db)
                    if target_id is not None and due_id is not None and due_id != target_id:
                        job_service.execute_job(db, due_id)
                    elif target_id is None:
                        target_id = due_id
                if target_id is not None:
                    job_service.execute_job(db, target_id)
                elif redis_client is None:
                    time.sleep(settings.worker_poll_timeout_seconds)
            except Exception as exc:
                db.rollback()
                logger.exception(
                    "Worker job execution error",
                    extra={"extra_fields": {"error_type": type(exc).__name__, "job_id": str(target_id) if target_id else None}},
                )
                time.sleep(1.0)

    logger.info("CargoFlow AI background worker stopped cleanly")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
