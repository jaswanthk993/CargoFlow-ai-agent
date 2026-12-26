"""Service layer for managing shipment exceptions."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import ConflictError, NotFoundError
from app.models.exception import ShipmentException
from app.models.user import User
from app.schemas.exception import ExceptionCreate, ExceptionStatus, ExceptionUpdate
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification
from app.services.shipment_service import get_shipment_for_org


def list_exceptions(
    db: Session,
    *,
    organization_id: uuid.UUID,
    shipment_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    severity: str | None = None,
    exception_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ShipmentException], int]:
    """List exceptions scoped to the authenticated user's organization."""
    filters = [ShipmentException.organization_id == organization_id]
    if shipment_id is not None:
        filters.append(ShipmentException.shipment_id == shipment_id)
    if status_filter:
        filters.append(ShipmentException.status == status_filter)
    if severity:
        filters.append(ShipmentException.severity == severity)
    if exception_type:
        filters.append(ShipmentException.exception_type == exception_type)

    total = db.scalar(select(func.count(ShipmentException.id)).where(*filters)) or 0
    items = db.scalars(
        select(ShipmentException)
        .where(*filters)
        .order_by(ShipmentException.detected_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), int(total)


def get_exception_for_org(
    db: Session,
    *,
    exception_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> ShipmentException:
    """Fetch a single exception enforcing organization-level isolation."""
    exc = db.scalar(
        select(ShipmentException).where(
            ShipmentException.id == exception_id,
            ShipmentException.organization_id == organization_id,
        )
    )
    if exc is None:
        raise NotFoundError("Exception not found")
    return exc


def create_manual_exception(
    db: Session,
    *,
    current_user: User,
    payload: ExceptionCreate,
) -> ShipmentException:
    """Create a manually reported exception on an organization shipment."""
    shipment = get_shipment_for_org(
        db,
        shipment_id=payload.shipment_id,
        organization_id=current_user.organization_id,
    )
    exc = ShipmentException(
        shipment_id=shipment.id,
        organization_id=current_user.organization_id,
        exception_type=payload.exception_type.value,
        severity=payload.severity.value,
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=ExceptionStatus.OPEN.value,
        supporting_evidence=payload.supporting_evidence,
        recommended_next_action=payload.recommended_next_action,
        detected_at=utc_now(),
    )
    db.add(exc)
    db.flush()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="exception.created",
        entity_type="exception",
        entity_id=str(exc.id),
        event_payload={
            "shipment_id": str(shipment.id),
            "exception_type": exc.exception_type,
            "severity": exc.severity,
        },
    )
    create_notification(
        db,
        organization_id=current_user.organization_id,
        notification_type="exception_detected",
        severity="critical" if exc.severity == "critical" else "warning",
        title=f"Exception reported: {exc.title}",
        message=f"Severity {exc.severity.upper()} on shipment {shipment.shipment_reference}.",
        entity_type="exception",
        entity_id=str(exc.id),
    )
    db.commit()
    db.refresh(exc)
    return exc


def update_exception(
    db: Session,
    *,
    exc: ShipmentException,
    current_user: User,
    payload: ExceptionUpdate,
) -> ShipmentException:
    """Update permitted exception fields while preventing unverified direct resolution."""
    if payload.status == ExceptionStatus.RESOLVED:
        raise ConflictError(
            "Exceptions cannot be marked resolved directly. Run Resolution Verification with updated evidence."
        )
    if exc.status == ExceptionStatus.RESOLVED.value and payload.status is not None and payload.status.value != exc.status:
        raise ConflictError("Resolved exceptions cannot be reopened directly via PATCH.")
    if payload.status == ExceptionStatus.DISMISSED and current_user.role not in {"admin", "ops_manager"}:
        from app.core.exceptions import AuthorizationError

        raise AuthorizationError("Only ops_manager or admin can dismiss exceptions.")

    changes = payload.model_dump(exclude_unset=True)
    for field, val in changes.items():
        if hasattr(val, "value"):
            val = val.value
        setattr(exc, field, val)
    exc.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="exception.updated",
        entity_type="exception",
        entity_id=str(exc.id),
        event_payload={"changes": {k: getattr(v, "value", v) for k, v in changes.items()}},
    )
    db.commit()
    db.refresh(exc)
    return exc
