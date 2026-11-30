"""Shipment CRUD and timeline endpoints (/api/v1/shipments/*)."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.shipment import (
    ShipmentCreate,
    ShipmentEventCreate,
    ShipmentEventResponse,
    ShipmentListResponse,
    ShipmentResponse,
    ShipmentStatus,
    ShipmentUpdate,
    TransportMode,
)
from app.services import shipment_service

router = APIRouter(prefix="/shipments", tags=["shipments"])


@router.post("", response_model=ShipmentResponse, status_code=status.HTTP_201_CREATED)
def create_shipment(
    payload: ShipmentCreate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ShipmentResponse:
    """Create a new shipment in the authenticated user's organization."""
    shipment = shipment_service.create_shipment(db, current_user=current_user, payload=payload)
    return ShipmentResponse.model_validate(shipment)


@router.get("", response_model=ShipmentListResponse)
def list_shipments(
    search: str | None = Query(default=None, max_length=120),
    status_filter: ShipmentStatus | None = Query(default=None, alias="status"),
    transport_mode: TransportMode | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentListResponse:
    """List shipments in the authenticated user's organization."""
    items, total = shipment_service.list_shipments(
        db,
        organization_id=current_user.organization_id,
        search=search,
        status_filter=status_filter.value if status_filter else None,
        transport_mode=transport_mode.value if transport_mode else None,
        page=page,
        page_size=page_size,
    )
    return ShipmentListResponse(
        items=[ShipmentResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{shipment_id}", response_model=ShipmentResponse)
def get_shipment(
    shipment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentResponse:
    """Get details for a single shipment in the caller's organization."""
    shipment = shipment_service.get_shipment_for_org(
        db,
        shipment_id=shipment_id,
        organization_id=current_user.organization_id,
    )
    return ShipmentResponse.model_validate(shipment)


@router.patch("/{shipment_id}", response_model=ShipmentResponse)
def update_shipment(
    shipment_id: uuid.UUID,
    payload: ShipmentUpdate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ShipmentResponse:
    """Update shipment details."""
    shipment = shipment_service.get_shipment_for_org(
        db,
        shipment_id=shipment_id,
        organization_id=current_user.organization_id,
    )
    updated = shipment_service.update_shipment(
        db,
        shipment=shipment,
        current_user=current_user,
        payload=payload,
    )
    return ShipmentResponse.model_validate(updated)


@router.get("/{shipment_id}/timeline", response_model=list[ShipmentEventResponse])
def get_shipment_timeline(
    shipment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShipmentEventResponse]:
    """Return chronological timeline events for a shipment."""
    events = shipment_service.list_shipment_timeline(
        db,
        shipment_id=shipment_id,
        organization_id=current_user.organization_id,
    )
    return [ShipmentEventResponse.model_validate(event) for event in events]


@router.post(
    "/{shipment_id}/events",
    response_model=ShipmentEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_shipment_event(
    shipment_id: uuid.UUID,
    payload: ShipmentEventCreate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ShipmentEventResponse:
    """Record a milestone, ETA update, or simulated delay event for a shipment."""
    shipment = shipment_service.get_shipment_for_org(
        db,
        shipment_id=shipment_id,
        organization_id=current_user.organization_id,
    )
    event = shipment_service.add_shipment_event(
        db,
        shipment=shipment,
        current_user=current_user,
        payload=payload,
    )
    return ShipmentEventResponse.model_validate(event)
