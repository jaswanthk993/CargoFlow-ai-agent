"""One-click Hackathon Demonstration endpoints (/api/v1/demo/*)."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.demo_hackathon import (
    DUBAI_DEMO_REFERENCE,
    reset_dubai_demo_scenario,
    submit_dubai_corrected_evidence,
)
from app.core.exceptions import AuthorizationError
from app.core.security import UserRole, get_current_user, require_roles
from app.models.exception import ShipmentException
from app.models.shipment import Shipment
from app.models.user import User

router = APIRouter(prefix="/demo", tags=["demo"])


def _ensure_demo_mutation_allowed() -> None:
    """Prevent destructive demo seeding or resets in production."""
    settings = get_settings()
    if settings.app_env == "production":
        raise AuthorizationError("Demo endpoints are disabled in production environments.")


@router.get("/status")
def demo_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return current status of the isolated Dubai demo shipment and active AI provider."""
    settings = get_settings()
    shipment = db.scalar(
        select(Shipment).where(
            Shipment.organization_id == current_user.organization_id,
            Shipment.shipment_reference == DUBAI_DEMO_REFERENCE,
        )
    )
    exc_id: str | None = None
    if shipment is not None:
        exc = db.scalar(
            select(ShipmentException)
            .where(
                ShipmentException.shipment_id == shipment.id,
                ShipmentException.organization_id == current_user.organization_id,
            )
            .order_by(ShipmentException.created_at.desc())
        )
        if exc is not None:
            exc_id = str(exc.id)

    return {
        "shipment_reference": DUBAI_DEMO_REFERENCE,
        "exists": shipment is not None,
        "shipment_id": str(shipment.id) if shipment else None,
        "latest_exception_id": exc_id,
        "ai_provider": settings.ai_provider,
        "is_deterministic_mode": settings.ai_provider in {"local", "mock"},
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "demo_mutations_enabled": settings.app_env != "production",
    }


@router.post("/reset")
def reset_demo(
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reset and seed the isolated CF-DXB-2026-001 Dubai logistics demo without affecting real data."""
    _ensure_demo_mutation_allowed()
    return reset_dubai_demo_scenario(db, current_user=current_user)


@router.post("/submit-corrected-evidence")
def submit_corrected_evidence(
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Upload the corrected 450-unit Commercial Invoice + supplier confirmation for CF-DXB-2026-001."""
    _ensure_demo_mutation_allowed()
    return submit_dubai_corrected_evidence(db, current_user=current_user)
