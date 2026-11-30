"""Pydantic schemas for asynchronous background jobs and worker health."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class BackgroundJobResponse(BaseModel):
    """API response schema for a persistent background job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    job_type: str
    status: str
    idempotency_key: str | None
    correlation_id: str | None
    entity_type: str
    entity_id: str
    payload: dict[str, Any]
    result: dict[str, Any] | None
    error_message: str | None
    attempts: int
    max_retries: int
    next_run_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class BackgroundJobListResponse(BaseModel):
    """Paginated list of background jobs."""

    items: list[BackgroundJobResponse]
    total: int
    page: int
    page_size: int


class WorkerHealthResponse(BaseModel):
    """Worker queue health and backlog summary."""

    mode: str
    worker_alive: bool
    heartbeat_timestamp: str | None = None
    queued_count: int
    processing_count: int
    failed_count: int
    dead_letter_count: int
