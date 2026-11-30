"""Background job status, retry, and worker health endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.agent import StartDiscrepancyWorkflowRequest
from app.schemas.job import (
    BackgroundJobListResponse,
    BackgroundJobResponse,
    WorkerHealthResponse,
)
from app.services import exception_service, job_service, shipment_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/worker-health", response_model=WorkerHealthResponse)
def worker_health_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkerHealthResponse:
    """Return background worker heartbeat and queued/failed/dead-letter counts for the organization."""
    summary = job_service.get_worker_health(db, organization_id=current_user.organization_id)
    return WorkerHealthResponse(**summary)


@router.get("", response_model=BackgroundJobListResponse)
def list_jobs_endpoint(
    status_filter: str | None = Query(default=None, alias="status"),
    job_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobListResponse:
    """List background jobs in caller's organization (including dead-letter jobs)."""
    items, total = job_service.list_jobs(
        db,
        organization_id=current_user.organization_id,
        status_filter=status_filter,
        job_type=job_type,
        entity_id=entity_id,
        page=page,
        page_size=page_size,
    )
    return BackgroundJobListResponse(
        items=[BackgroundJobResponse.model_validate(j) for j in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{job_id}", response_model=BackgroundJobResponse)
def get_job_endpoint(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Inspect a single background job in caller's organization."""
    job = job_service.get_job_for_org(db, job_id=job_id, organization_id=current_user.organization_id)
    return BackgroundJobResponse.model_validate(job)


@router.post("/{job_id}/retry", response_model=BackgroundJobResponse)
def retry_job_endpoint(
    job_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Safely re-queue a failed or dead-letter job for execution."""
    job = job_service.retry_job(db, job_id=job_id, current_user=current_user)
    return BackgroundJobResponse.model_validate(job)


@router.post(
    "/workflows/discrepancy",
    response_model=BackgroundJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_discrepancy_workflow_endpoint(
    payload: StartDiscrepancyWorkflowRequest,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Enqueue an idempotent background discrepancy workflow job."""
    shipment_service.get_shipment_for_org(
        db,
        shipment_id=payload.shipment_id,
        organization_id=current_user.organization_id,
    )
    idem = None if payload.force_new else f"discrepancy_workflow:{payload.shipment_id}"
    job = job_service.enqueue_job(
        db,
        organization_id=current_user.organization_id,
        job_type="discrepancy_workflow",
        entity_type="shipment",
        entity_id=str(payload.shipment_id),
        payload={"user_id": str(current_user.id), "force_new": payload.force_new},
        idempotency_key=idem,
    )
    return BackgroundJobResponse.model_validate(job)


@router.post(
    "/exceptions/{exception_id}/investigate",
    response_model=BackgroundJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_investigation_endpoint(
    exception_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Enqueue an asynchronous Investigation Agent job for an exception."""
    exception_service.get_exception_for_org(
        db,
        exception_id=exception_id,
        organization_id=current_user.organization_id,
    )
    job = job_service.enqueue_job(
        db,
        organization_id=current_user.organization_id,
        job_type="investigation",
        entity_type="exception",
        entity_id=str(exception_id),
        payload={"user_id": str(current_user.id)},
        idempotency_key=f"investigation:{exception_id}",
    )
    return BackgroundJobResponse.model_validate(job)


@router.post(
    "/exceptions/{exception_id}/resolution-plan",
    response_model=BackgroundJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_resolution_plan_endpoint(
    exception_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    """Enqueue an asynchronous Resolution Planning Agent job for an exception."""
    exception_service.get_exception_for_org(
        db,
        exception_id=exception_id,
        organization_id=current_user.organization_id,
    )
    job = job_service.enqueue_job(
        db,
        organization_id=current_user.organization_id,
        job_type="resolution_plan",
        entity_type="exception",
        entity_id=str(exception_id),
        payload={"user_id": str(current_user.id)},
        idempotency_key=f"resolution_plan:{exception_id}",
    )
    return BackgroundJobResponse.model_validate(job)
