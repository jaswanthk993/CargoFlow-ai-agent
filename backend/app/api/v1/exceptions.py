"""Exception management, cross-document validation, and monitoring endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.exception import (
    ExceptionCategory,
    ExceptionCreate,
    ExceptionListResponse,
    ExceptionResponse,
    ExceptionSeverity,
    ExceptionStatus,
    ExceptionUpdate,
    ValidationReportResponse,
)
from app.services import exception_service, validation_service
from app.services.shipment_service import get_shipment_for_org

router = APIRouter(tags=["exceptions"])


@router.get("/exceptions", response_model=ExceptionListResponse)
def list_exceptions(
    shipment_id: uuid.UUID | None = Query(default=None),
    status_filter: ExceptionStatus | None = Query(default=None, alias="status"),
    severity: ExceptionSeverity | None = Query(default=None),
    exception_type: ExceptionCategory | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExceptionListResponse:
    """List exceptions in the caller's organization."""
    items, total = exception_service.list_exceptions(
        db,
        organization_id=current_user.organization_id,
        shipment_id=shipment_id,
        status_filter=status_filter.value if status_filter else None,
        severity=severity.value if severity else None,
        exception_type=exception_type.value if exception_type else None,
        page=page,
        page_size=page_size,
    )
    return ExceptionListResponse(
        items=[ExceptionResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/exceptions/{exception_id}", response_model=ExceptionResponse)
def get_exception(
    exception_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExceptionResponse:
    """Retrieve a single exception within the caller's organization."""
    exc = exception_service.get_exception_for_org(
        db,
        exception_id=exception_id,
        organization_id=current_user.organization_id,
    )
    return ExceptionResponse.model_validate(exc)


@router.post("/exceptions", response_model=ExceptionResponse, status_code=status.HTTP_201_CREATED)
def create_exception(
    payload: ExceptionCreate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ExceptionResponse:
    """Manually report a logistics exception."""
    exc = exception_service.create_manual_exception(db, current_user=current_user, payload=payload)
    return ExceptionResponse.model_validate(exc)


@router.patch("/exceptions/{exception_id}", response_model=ExceptionResponse)
def update_exception(
    exception_id: uuid.UUID,
    payload: ExceptionUpdate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ExceptionResponse:
    """Update permitted exception fields."""
    exc = exception_service.get_exception_for_org(
        db,
        exception_id=exception_id,
        organization_id=current_user.organization_id,
    )
    updated = exception_service.update_exception(
        db,
        exc=exc,
        current_user=current_user,
        payload=payload,
    )
    return ExceptionResponse.model_validate(updated)


@router.post("/shipments/{shipment_id}/validate", response_model=ValidationReportResponse)
def validate_shipment_documents(
    shipment_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ValidationReportResponse:
    """Run deterministic cross-document validation and create discrepancy exceptions."""
    shipment = get_shipment_for_org(
        db,
        shipment_id=shipment_id,
        organization_id=current_user.organization_id,
    )
    docs_checked, discrepancies = validation_service.evaluate_shipment_documents(db, shipment=shipment)
    created = validation_service.persist_discrepancy_exceptions(
        db,
        shipment=shipment,
        discrepancies=discrepancies,
    )
    db.commit()
    return ValidationReportResponse(
        shipment_id=shipment.id,
        documents_checked=docs_checked,
        discrepancies_found=len(discrepancies),
        discrepancies=discrepancies,
        created_exceptions=[ExceptionResponse.model_validate(c) for c in created],
    )


@router.post("/shipments/{shipment_id}/monitor", response_model=list[ExceptionResponse])
def monitor_shipment(
    shipment_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> list[ExceptionResponse]:
    """Run Monitoring Agent checks against shipment status, events, and ETA milestones."""
    shipment = get_shipment_for_org(
        db,
        shipment_id=shipment_id,
        organization_id=current_user.organization_id,
    )
    created = validation_service.monitor_shipment_milestones(db, shipment=shipment)
    return [ExceptionResponse.model_validate(c) for c in created]
