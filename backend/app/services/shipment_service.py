"""Business logic for shipment management, timeline events, and dashboard KPIs."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import ConflictError, NotFoundError
from app.models.agent import AgentRun
from app.models.audit_event import AuditEvent
from app.models.exception import ShipmentException
from app.models.resolution import Approval, CorrectiveAction
from app.models.shipment import Shipment, ShipmentEvent
from app.models.user import User
from app.schemas.shipment import (
    CategoryCount,
    DashboardSummaryResponse,
    FinancialImpactSummary,
    OperationalAnalyticsResponse,
    ShipmentCreate,
    ShipmentEventCreate,
    ShipmentStatus,
    ShipmentUpdate,
)
from app.services.audit_service import record_audit_event

ACTIVE_SHIPMENT_STATUSES = {
    ShipmentStatus.PLANNED.value,
    ShipmentStatus.IN_TRANSIT.value,
    ShipmentStatus.DELAYED.value,
    ShipmentStatus.CUSTOMS_HOLD.value,
}


def create_shipment(db: Session, *, current_user: User, payload: ShipmentCreate) -> Shipment:
    """Create an organization-scoped shipment with an initial timeline and audit event."""
    reference = payload.shipment_reference.strip()
    existing = db.scalar(
        select(Shipment).where(
            Shipment.organization_id == current_user.organization_id,
            Shipment.shipment_reference == reference,
        )
    )
    if existing is not None:
        raise ConflictError(f"Shipment reference '{reference}' already exists in your organization.")

    shipment = Shipment(
        organization_id=current_user.organization_id,
        shipment_reference=reference,
        customer_reference=payload.customer_reference.strip() if payload.customer_reference else None,
        origin=payload.origin.strip(),
        destination=payload.destination.strip(),
        carrier_name=payload.carrier_name.strip() if payload.carrier_name else None,
        transport_mode=payload.transport_mode.value,
        expected_departure=payload.expected_departure,
        expected_arrival=payload.expected_arrival,
        status=payload.status.value,
    )
    db.add(shipment)
    db.flush()

    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            organization_id=current_user.organization_id,
            event_type="shipment.created",
            title="Shipment record created",
            description=f"{shipment.origin} -> {shipment.destination} ({shipment.transport_mode})",
            location=shipment.origin,
            event_time=utc_now(),
            source="user",
            event_metadata={"status": shipment.status},
        )
    )

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="shipment.created",
        entity_type="shipment",
        entity_id=str(shipment.id),
        event_payload={
            "shipment_reference": shipment.shipment_reference,
            "origin": shipment.origin,
            "destination": shipment.destination,
            "status": shipment.status,
        },
    )
    db.commit()
    db.refresh(shipment)
    return shipment


def list_shipments(
    db: Session,
    *,
    organization_id: uuid.UUID,
    search: str | None = None,
    status_filter: str | None = None,
    transport_mode: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Shipment], int]:
    """Return paginated shipments scoped to an organization with optional search/filters."""
    filters = [Shipment.organization_id == organization_id]

    if status_filter:
        filters.append(Shipment.status == status_filter)
    if transport_mode:
        filters.append(Shipment.transport_mode == transport_mode)
    if search and search.strip():
        escaped = (
            search.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        pattern = f"%{escaped}%"
        filters.append(
            or_(
                Shipment.shipment_reference.ilike(pattern, escape="\\"),
                Shipment.customer_reference.ilike(pattern, escape="\\"),
                Shipment.origin.ilike(pattern, escape="\\"),
                Shipment.destination.ilike(pattern, escape="\\"),
                Shipment.carrier_name.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(select(func.count(Shipment.id)).where(*filters)) or 0
    offset = (page - 1) * page_size
    items = db.scalars(
        select(Shipment)
        .where(*filters)
        .order_by(Shipment.updated_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    return list(items), int(total)


def get_shipment_for_org(
    db: Session,
    *,
    shipment_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> Shipment:
    """Fetch a single shipment enforcing organization-level data isolation."""
    shipment = db.scalar(
        select(Shipment).where(
            Shipment.id == shipment_id,
            Shipment.organization_id == organization_id,
        )
    )
    if shipment is None:
        raise NotFoundError("Shipment not found")
    return shipment


def update_shipment(
    db: Session,
    *,
    shipment: Shipment,
    current_user: User,
    payload: ShipmentUpdate,
) -> Shipment:
    """Update shipment fields and record timeline + audit events for changes."""
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return shipment

    previous_status = shipment.status
    previous_eta = shipment.expected_arrival
    applied_changes: dict[str, str | None] = {}

    for field, value in changes.items():
        if hasattr(value, "value"):
            value = value.value
        elif isinstance(value, str):
            value = value.strip()
        setattr(shipment, field, value)
        applied_changes[field] = value.isoformat() if isinstance(value, datetime) else value

    shipment.updated_at = utc_now()

    if "status" in changes and shipment.status != previous_status:
        db.add(
            ShipmentEvent(
                shipment_id=shipment.id,
                organization_id=shipment.organization_id,
                event_type="status_changed",
                title=f"Status updated to {shipment.status.replace('_', ' ')}",
                description=f"Changed from {previous_status} to {shipment.status}",
                event_time=utc_now(),
                source="user",
                event_metadata={"from": previous_status, "to": shipment.status},
            )
        )

    if "expected_arrival" in changes and shipment.expected_arrival != previous_eta:
        db.add(
            ShipmentEvent(
                shipment_id=shipment.id,
                organization_id=shipment.organization_id,
                event_type="eta_updated",
                title="Expected arrival updated",
                description=(
                    f"New ETA: {shipment.expected_arrival.isoformat()}"
                    if shipment.expected_arrival
                    else "Expected arrival cleared"
                ),
                event_time=utc_now(),
                source="user",
                event_metadata={
                    "previous_eta": previous_eta.isoformat() if previous_eta else None,
                    "new_eta": shipment.expected_arrival.isoformat() if shipment.expected_arrival else None,
                },
            )
        )

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="shipment.updated",
        entity_type="shipment",
        entity_id=str(shipment.id),
        event_payload={"shipment_reference": shipment.shipment_reference, "changes": applied_changes},
    )
    db.commit()
    db.refresh(shipment)
    return shipment


def list_shipment_timeline(
    db: Session,
    *,
    shipment_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> list[ShipmentEvent]:
    """Return chronological timeline events for an organization-owned shipment."""
    get_shipment_for_org(db, shipment_id=shipment_id, organization_id=organization_id)
    events = db.scalars(
        select(ShipmentEvent)
        .where(
            ShipmentEvent.shipment_id == shipment_id,
            ShipmentEvent.organization_id == organization_id,
        )
        .order_by(ShipmentEvent.event_time.desc(), ShipmentEvent.created_at.desc())
    ).all()
    return list(events)


def add_shipment_event(
    db: Session,
    *,
    shipment: Shipment,
    current_user: User,
    payload: ShipmentEventCreate,
) -> ShipmentEvent:
    """Append a tracking/milestone or simulated delay event to a shipment."""
    event_time = payload.event_time or utc_now()
    if event_time.tzinfo is None:
        event_time = event_time.replace(tzinfo=timezone.utc)

    metadata = dict(payload.event_metadata)
    if payload.new_expected_arrival is not None:
        metadata["previous_eta"] = shipment.expected_arrival.isoformat() if shipment.expected_arrival else None
        metadata["new_eta"] = payload.new_expected_arrival.isoformat()
        shipment.expected_arrival = payload.new_expected_arrival
    if payload.new_status is not None:
        metadata["previous_status"] = shipment.status
        metadata["new_status"] = payload.new_status.value
        shipment.status = payload.new_status.value

    shipment.updated_at = utc_now()

    event = ShipmentEvent(
        shipment_id=shipment.id,
        organization_id=shipment.organization_id,
        event_type=payload.event_type.strip(),
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        location=payload.location.strip() if payload.location else None,
        event_time=event_time,
        source=payload.source.strip(),
        event_metadata=metadata,
    )
    db.add(event)
    db.flush()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="shipment.event_recorded",
        entity_type="shipment",
        entity_id=str(shipment.id),
        event_payload={
            "shipment_reference": shipment.shipment_reference,
            "shipment_event_type": event.event_type,
            "source": event.source,
            "title": event.title,
        },
    )
    db.commit()
    db.refresh(event)
    return event


def get_dashboard_summary(db: Session, *, organization_id: uuid.UUID) -> DashboardSummaryResponse:
    """Compute organization-scoped operational dashboard KPIs."""
    rows = db.execute(
        select(Shipment.status, func.count(Shipment.id))
        .where(Shipment.organization_id == organization_id)
        .group_by(Shipment.status)
    ).all()
    counts = {status_val: int(cnt) for status_val, cnt in rows}
    total = sum(counts.values())
    active = sum(counts.get(s, 0) for s in ACTIVE_SHIPMENT_STATUSES)
    delayed = counts.get(ShipmentStatus.DELAYED.value, 0) + counts.get(ShipmentStatus.CUSTOMS_HOLD.value, 0)
    delivered = counts.get(ShipmentStatus.DELIVERED.value, 0)

    open_statuses = ["open", "investigating", "plan_pending", "in_progress", "verification_pending"]
    open_exceptions = (
        db.scalar(
            select(func.count(ShipmentException.id)).where(
                ShipmentException.organization_id == organization_id,
                ShipmentException.status.in_(open_statuses),
            )
        )
        or 0
    )
    critical_exceptions = (
        db.scalar(
            select(func.count(ShipmentException.id)).where(
                ShipmentException.organization_id == organization_id,
                ShipmentException.status.in_(open_statuses),
                ShipmentException.severity == "critical",
            )
        )
        or 0
    )
    resolved_recent = (
        db.scalar(
            select(func.count(ShipmentException.id)).where(
                ShipmentException.organization_id == organization_id,
                ShipmentException.status == "resolved",
            )
        )
        or 0
    )

    pending_approvals = (
        db.scalar(
            select(func.count(Approval.id)).where(
                Approval.organization_id == organization_id,
                Approval.status == "pending",
            )
        )
        or 0
    )

    return DashboardSummaryResponse(
        total_shipments=total,
        active_shipments=active,
        delayed_shipments=delayed,
        delivered_shipments=delivered,
        open_exceptions=int(open_exceptions),
        critical_exceptions=int(critical_exceptions),
        pending_approvals=int(pending_approvals),
        resolved_exceptions_recent=int(resolved_recent),
    )


def get_dashboard_activity(
    db: Session,
    *,
    organization_id: uuid.UUID,
    limit: int = 20,
) -> list[AuditEvent]:
    """Return recent organization-scoped operational activity events."""
    items = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.organization_id == organization_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
    ).all()
    return list(items)


def get_operational_analytics(
    db: Session,
    *,
    organization_id: uuid.UUID,
) -> OperationalAnalyticsResponse:
    """Compute organization-scoped operational analytics across exceptions, agents, actions, and approvals."""
    sev_rows = db.execute(
        select(ShipmentException.severity, func.count(ShipmentException.id))
        .where(ShipmentException.organization_id == organization_id)
        .group_by(ShipmentException.severity)
    ).all()
    exceptions_by_severity = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for sev, cnt in sev_rows:
        exceptions_by_severity[str(sev)] = int(cnt)

    status_rows = db.execute(
        select(ShipmentException.status, func.count(ShipmentException.id))
        .where(ShipmentException.organization_id == organization_id)
        .group_by(ShipmentException.status)
    ).all()
    exceptions_by_status = {str(st): int(cnt) for st, cnt in status_rows}

    cat_rows = db.execute(
        select(ShipmentException.exception_type, func.count(ShipmentException.id))
        .where(ShipmentException.organization_id == organization_id)
        .group_by(ShipmentException.exception_type)
        .order_by(func.count(ShipmentException.id).desc())
    ).all()
    exceptions_by_category = [
        CategoryCount(category=str(cat), count=int(cnt)) for cat, cnt in cat_rows
    ]

    agent_runs = db.scalars(
        select(AgentRun).where(AgentRun.organization_id == organization_id)
    ).all()
    runs_total = len(agent_runs)
    runs_succeeded = sum(1 for r in agent_runs if r.status in {"completed", "succeeded"})
    runs_failed = sum(1 for r in agent_runs if r.status == "failed")
    latencies: list[float] = []
    for r in agent_runs:
        if r.started_at and r.completed_at:
            st = r.started_at if r.started_at.tzinfo else r.started_at.replace(tzinfo=timezone.utc)
            en = r.completed_at if r.completed_at.tzinfo else r.completed_at.replace(tzinfo=timezone.utc)
            ms = (en - st).total_seconds() * 1000.0
            if ms >= 0:
                latencies.append(ms)
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    action_rows = db.execute(
        select(CorrectiveAction.status, func.count(CorrectiveAction.id))
        .where(CorrectiveAction.organization_id == organization_id)
        .group_by(CorrectiveAction.status)
    ).all()
    action_counts = {str(st): int(cnt) for st, cnt in action_rows}
    actions_total = sum(action_counts.values())
    actions_completed = action_counts.get("completed", 0)
    action_rate = round((actions_completed / actions_total) * 100.0, 1) if actions_total else 0.0

    approval_rows = db.execute(
        select(Approval.status, func.count(Approval.id))
        .where(Approval.organization_id == organization_id)
        .group_by(Approval.status)
    ).all()
    approval_counts = {str(st): int(cnt) for st, cnt in approval_rows}
    approvals_total = sum(approval_counts.values())

    resolved_excs = db.scalars(
        select(ShipmentException).where(
            ShipmentException.organization_id == organization_id,
            ShipmentException.status == "resolved",
            ShipmentException.resolved_at.is_not(None),
        )
    ).all()
    resolution_hours: list[float] = []
    for ex in resolved_excs:
        if ex.resolved_at and ex.created_at:
            start = ex.created_at if ex.created_at.tzinfo else ex.created_at.replace(tzinfo=timezone.utc)
            end = ex.resolved_at if ex.resolved_at.tzinfo else ex.resolved_at.replace(tzinfo=timezone.utc)
            delta = (end - start).total_seconds() / 3600.0
            if delta >= 0:
                resolution_hours.append(delta)
    avg_resolution_hours = (
        round(sum(resolution_hours) / len(resolution_hours), 2) if resolution_hours else None
    )

    failed_verifications = (
        db.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.organization_id == organization_id,
                AuditEvent.event_type == "verification.failed",
            )
        )
        or 0
    )
    total_exceptions = sum(exceptions_by_status.values())
    resolved_count = exceptions_by_status.get("resolved", 0)
    resolution_success_rate = (
        round((resolved_count / total_exceptions) * 100.0, 1) if total_exceptions else 0.0
    )

    total_shipments = (
        db.scalar(
            select(func.count(Shipment.id)).where(Shipment.organization_id == organization_id)
        )
        or 0
    )
    doc_disc_shipments = (
        db.scalar(
            select(func.count(func.distinct(ShipmentException.shipment_id))).where(
                ShipmentException.organization_id == organization_id,
                ShipmentException.exception_type.in_(
                    [
                        "quantity_mismatch",
                        "weight_mismatch",
                        "shipment_reference_mismatch",
                        "document_discrepancy",
                        "missing_document",
                    ]
                ),
            )
        )
        or 0
    )
    document_discrepancy_rate = (
        round((int(doc_disc_shipments) / int(total_shipments)) * 100.0, 1)
        if total_shipments
        else 0.0
    )
    decided_approvals = approval_counts.get("approved", 0) + approval_counts.get("rejected", 0)
    human_intervention_rate = (
        round((decided_approvals / total_exceptions) * 100.0, 1) if total_exceptions else 0.0
    )

    financial_impact = FinancialImpactSummary(
        measured_invoice_exposure_usd=None,
        estimated_potential_loss_usd=None,
        estimated_savings_usd=None,
        has_measured_values=False,
        basis_note=(
            "No verified invoice currency totals extracted yet; CargoFlow does not fabricate financial exposure or savings."
        ),
    )

    return OperationalAnalyticsResponse(
        exceptions_by_severity=exceptions_by_severity,
        exceptions_by_status=exceptions_by_status,
        exceptions_by_category=exceptions_by_category,
        agent_runs_total=runs_total,
        agent_runs_succeeded=runs_succeeded,
        agent_runs_failed=runs_failed,
        avg_agent_latency_ms=avg_latency,
        corrective_actions_total=actions_total,
        corrective_actions_completed=actions_completed,
        corrective_action_completion_rate=action_rate,
        approvals_total=approvals_total,
        approvals_pending=approval_counts.get("pending", 0),
        approvals_approved=approval_counts.get("approved", 0),
        approvals_rejected=approval_counts.get("rejected", 0),
        avg_resolution_hours=avg_resolution_hours,
        failed_verification_attempts=int(failed_verifications),
        resolution_success_rate=resolution_success_rate,
        document_discrepancy_rate=document_discrepancy_rate,
        human_intervention_rate=human_intervention_rate,
        financial_impact=financial_impact,
    )
