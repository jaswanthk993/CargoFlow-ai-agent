"""Enterprise multi-tenant admin, automation policy, and SLA analytics service."""

import uuid
from datetime import timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_password
from app.models.enterprise import DEFAULT_WORKFLOW_STEPS, AutomationPolicy
from app.models.exception import ShipmentException
from app.models.organization import Organization
from app.models.shipment import Shipment
from app.models.user import User
from app.schemas.enterprise import (
    AutomationPolicyUpdate,
    EnterpriseAnalyticsResponse,
    EnterpriseUserCreate,
    EnterpriseUserUpdate,
    OrganizationUpdate,
)
from app.services.audit_service import record_audit_event


def get_or_create_policy(db: Session, *, organization_id: uuid.UUID) -> AutomationPolicy:
    """Return the organization's AutomationPolicy, creating defaults if absent."""
    policy = db.scalar(
        select(AutomationPolicy).where(AutomationPolicy.organization_id == organization_id)
    )
    if policy is None:
        policy = AutomationPolicy(
            organization_id=organization_id,
            delay_threshold_days=14,
            quantity_tolerance_pct=0.0,
            weight_tolerance_pct=1.0,
            sla_target_hours=48,
            auto_investigate_on_exception=True,
            require_human_approval_for_plans=True,
            require_human_approval_for_comms=True,
            custom_workflow_steps=list(DEFAULT_WORKFLOW_STEPS),
        )
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return policy


def update_policy(
    db: Session,
    *,
    current_user: User,
    payload: AutomationPolicyUpdate,
) -> AutomationPolicy:
    """Update organization automation thresholds while enforcing mandatory human approval gates."""
    policy = get_or_create_policy(db, organization_id=current_user.organization_id)
    policy.delay_threshold_days = payload.delay_threshold_days
    policy.quantity_tolerance_pct = payload.quantity_tolerance_pct
    policy.weight_tolerance_pct = payload.weight_tolerance_pct
    policy.sla_target_hours = payload.sla_target_hours
    policy.auto_investigate_on_exception = payload.auto_investigate_on_exception
    # Consequential actions always preserve human approval gates
    policy.require_human_approval_for_plans = True
    policy.require_human_approval_for_comms = True
    if payload.custom_workflow_steps:
        cleaned = [s.strip() for s in payload.custom_workflow_steps if s.strip()]
        if cleaned:
            policy.custom_workflow_steps = cleaned
    policy.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="enterprise.policy_updated",
        entity_type="automation_policy",
        entity_id=str(policy.id),
        event_payload={
            "delay_threshold_days": policy.delay_threshold_days,
            "quantity_tolerance_pct": policy.quantity_tolerance_pct,
            "weight_tolerance_pct": policy.weight_tolerance_pct,
            "sla_target_hours": policy.sla_target_hours,
        },
    )
    db.commit()
    db.refresh(policy)
    return policy


def get_organization(db: Session, *, organization_id: uuid.UUID) -> Organization:
    org = db.scalar(select(Organization).where(Organization.id == organization_id))
    if org is None:
        raise NotFoundError("Organization not found")
    return org


def update_organization(
    db: Session,
    *,
    current_user: User,
    payload: OrganizationUpdate,
) -> Organization:
    org = get_organization(db, organization_id=current_user.organization_id)
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.organization_type is not None:
        org.organization_type = payload.organization_type.strip()
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="enterprise.organization_updated",
        entity_type="organization",
        entity_id=str(org.id),
        event_payload={"name": org.name, "organization_type": org.organization_type},
    )
    db.commit()
    db.refresh(org)
    return org


def list_org_users(db: Session, *, organization_id: uuid.UUID) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.organization_id == organization_id)
            .order_by(User.created_at.asc())
        ).all()
    )


def create_org_user(
    db: Session,
    *,
    current_user: User,
    payload: EnterpriseUserCreate,
) -> User:
    normalized_email = str(payload.email).strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError("A user with this email already exists.")

    user = User(
        organization_id=current_user.organization_id,
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        is_active=True,
    )
    from sqlalchemy.exc import IntegrityError

    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A user with this email already exists.") from exc
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="enterprise.user_created",
        entity_type="user",
        entity_id=str(user.id),
        event_payload={"email": user.email, "role": user.role},
    )
    db.commit()
    db.refresh(user)
    return user


def update_org_user(
    db: Session,
    *,
    user_id: uuid.UUID,
    current_user: User,
    payload: EnterpriseUserUpdate,
) -> User:
    target = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == current_user.organization_id,
        )
    )
    if target is None:
        raise NotFoundError("User not found")
    if target.id == current_user.id and payload.is_active is False:
        raise ConflictError("Cannot deactivate your own active admin account.")

    removing_admin = (
        target.role == "admin"
        and target.is_active
        and (
            (payload.role is not None and payload.role.value != "admin")
            or payload.is_active is False
        )
    )
    if removing_admin:
        other_admins = db.scalar(
            select(func.count(User.id)).where(
                User.organization_id == current_user.organization_id,
                User.role == "admin",
                User.is_active.is_(True),
                User.id != target.id,
            )
        ) or 0
        if other_admins == 0:
            raise ConflictError("Organization must retain at least one active admin account.")

    if payload.role is not None:
        target.role = payload.role.value
    if payload.is_active is not None:
        target.is_active = payload.is_active

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="enterprise.user_updated",
        entity_type="user",
        entity_id=str(target.id),
        event_payload={"role": target.role, "is_active": target.is_active},
    )
    db.commit()
    db.refresh(target)
    return target


def get_enterprise_analytics(db: Session, *, organization_id: uuid.UUID) -> EnterpriseAnalyticsResponse:
    policy = get_or_create_policy(db, organization_id=organization_id)
    sla_hours = policy.sla_target_hours
    now = utc_now()

    all_excs = db.scalars(
        select(ShipmentException).where(ShipmentException.organization_id == organization_id)
    ).all()

    resolved_total = 0
    sla_compliant = 0
    open_breaches = 0
    for ex in all_excs:
        created = ex.created_at if ex.created_at.tzinfo else ex.created_at.replace(tzinfo=timezone.utc)
        if ex.status == "resolved" and ex.resolved_at is not None:
            resolved_total += 1
            resolved = ex.resolved_at if ex.resolved_at.tzinfo else ex.resolved_at.replace(tzinfo=timezone.utc)
            if ((resolved - created).total_seconds() / 3600.0) <= sla_hours:
                sla_compliant += 1
        elif ex.status != "resolved":
            if ((now - created).total_seconds() / 3600.0) > sla_hours:
                open_breaches += 1

    compliance_rate = round((sla_compliant / resolved_total) * 100.0, 1) if resolved_total else 100.0

    mode_rows = db.execute(
        select(Shipment.transport_mode, func.count(Shipment.id))
        .where(Shipment.organization_id == organization_id)
        .group_by(Shipment.transport_mode)
    ).all()
    shipments_by_mode = {str(mode): int(cnt) for mode, cnt in mode_rows}

    users = list_org_users(db, organization_id=organization_id)
    active_users = sum(1 for u in users if u.is_active)

    return EnterpriseAnalyticsResponse(
        sla_target_hours=sla_hours,
        sla_compliant_count=sla_compliant,
        sla_resolved_total=resolved_total,
        sla_compliance_rate=compliance_rate,
        open_sla_breaches=open_breaches,
        shipments_by_mode=shipments_by_mode,
        total_users=len(users),
        active_users=active_users,
    )
