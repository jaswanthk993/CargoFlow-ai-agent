"""Dashboard KPI and operational activity endpoints (/api/v1/dashboard/*)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.shipment import (
    ActivityFeedItem,
    DashboardSummaryResponse,
    OperationalAnalyticsResponse,
)
from app.services import shipment_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return organization-scoped operational KPIs."""
    return shipment_service.get_dashboard_summary(db, organization_id=current_user.organization_id)


@router.get("/activity", response_model=list[ActivityFeedItem])
def dashboard_activity(
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityFeedItem]:
    """Return recent audit/operational activity for the user's organization."""
    events = shipment_service.get_dashboard_activity(
        db,
        organization_id=current_user.organization_id,
        limit=limit,
    )
    return [ActivityFeedItem.model_validate(item) for item in events]


@router.get("/analytics", response_model=OperationalAnalyticsResponse)
def dashboard_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OperationalAnalyticsResponse:
    """Return operational analytics for exceptions, agents, actions, and approvals."""
    return shipment_service.get_operational_analytics(
        db, organization_id=current_user.organization_id
    )
