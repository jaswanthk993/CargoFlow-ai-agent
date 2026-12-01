"""Endpoints for investigations, resolution plans, communication drafts, approvals, and actions."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.audit_event import AuditEvent
from app.models.resolution import (
    Approval,
    CommunicationDraft,
    CorrectiveAction,
    Investigation,
    ResolutionPlan,
)
from app.models.user import User
from app.schemas.resolution import (
    ApprovalDecisionRequest,
    ApprovalResponse,
    AuditEventResponse,
    CommunicationDraftRequest,
    CommunicationDraftResponse,
    CommunicationDraftUpdate,
    CorrectiveActionEvidenceInput,
    CorrectiveActionResponse,
    CorrectiveActionUpdate,
    InvestigationResponse,
    ResolutionPlanResponse,
    VerificationResultResponse,
)
from app.services import resolution_service
from app.services.exception_service import get_exception_for_org

router = APIRouter(tags=["resolution"])


@router.post("/exceptions/{exception_id}/investigate", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def investigate_exception(
    exception_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    """Run Investigation Agent on an exception."""
    inv = resolution_service.run_exception_investigation(
        db, exception_id=exception_id, current_user=current_user
    )
    return InvestigationResponse.model_validate(inv)


@router.get("/exceptions/{exception_id}/investigations", response_model=list[InvestigationResponse])
def list_investigations(
    exception_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvestigationResponse]:
    get_exception_for_org(db, exception_id=exception_id, organization_id=current_user.organization_id)
    items = db.scalars(
        select(Investigation)
        .where(
            Investigation.exception_id == exception_id,
            Investigation.organization_id == current_user.organization_id,
        )
        .order_by(Investigation.created_at.desc())
    ).all()
    return [InvestigationResponse.model_validate(i) for i in items]


@router.post("/exceptions/{exception_id}/resolution-plan", response_model=ResolutionPlanResponse, status_code=status.HTTP_201_CREATED)
def create_resolution_plan(
    exception_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ResolutionPlanResponse:
    """Generate a structured resolution plan and approval request."""
    plan = resolution_service.generate_resolution_plan(
        db, exception_id=exception_id, current_user=current_user
    )
    return ResolutionPlanResponse.model_validate(plan)


@router.post("/exceptions/{exception_id}/coordinate", response_model=ResolutionPlanResponse, status_code=status.HTTP_201_CREATED)
def coordinate_exception(
    exception_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ResolutionPlanResponse:
    """Coordinate InvestigationAgent -> ResolutionPlanningAgent handoff, stopping at human approval."""
    plan = resolution_service.coordinate_exception_resolution(
        db, exception_id=exception_id, current_user=current_user
    )
    return ResolutionPlanResponse.model_validate(plan)


@router.get("/exceptions/{exception_id}/plans", response_model=list[ResolutionPlanResponse])
def list_plans(
    exception_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResolutionPlanResponse]:
    get_exception_for_org(db, exception_id=exception_id, organization_id=current_user.organization_id)
    items = db.scalars(
        select(ResolutionPlan)
        .where(
            ResolutionPlan.exception_id == exception_id,
            ResolutionPlan.organization_id == current_user.organization_id,
        )
        .order_by(ResolutionPlan.plan_version.desc())
    ).all()
    return [ResolutionPlanResponse.model_validate(p) for p in items]


@router.post("/exceptions/{exception_id}/communications/draft", response_model=CommunicationDraftResponse, status_code=status.HTTP_201_CREATED)
def create_communication_draft(
    exception_id: uuid.UUID,
    payload: CommunicationDraftRequest,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> CommunicationDraftResponse:
    """Draft a stakeholder communication requiring approval before simulated dispatch."""
    draft = resolution_service.draft_communication(
        db,
        exception_id=exception_id,
        channel=payload.channel,
        recipient=payload.recipient,
        current_user=current_user,
    )
    return CommunicationDraftResponse.model_validate(draft)


@router.get("/exceptions/{exception_id}/communications", response_model=list[CommunicationDraftResponse])
def list_communications(
    exception_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CommunicationDraftResponse]:
    get_exception_for_org(db, exception_id=exception_id, organization_id=current_user.organization_id)
    items = db.scalars(
        select(CommunicationDraft)
        .where(
            CommunicationDraft.exception_id == exception_id,
            CommunicationDraft.organization_id == current_user.organization_id,
        )
        .order_by(CommunicationDraft.created_at.desc())
    ).all()
    return [CommunicationDraftResponse.model_validate(d) for d in items]


@router.patch("/communications/{draft_id}", response_model=CommunicationDraftResponse)
def edit_communication_draft(
    draft_id: uuid.UUID,
    payload: CommunicationDraftUpdate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> CommunicationDraftResponse:
    draft = resolution_service.update_communication_draft(
        db, draft_id=draft_id, current_user=current_user, payload=payload
    )
    return CommunicationDraftResponse.model_validate(draft)


@router.post("/communications/{draft_id}/send", response_model=CommunicationDraftResponse)
def send_approved_communication(
    draft_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> CommunicationDraftResponse:
    """Dispatch an already approved communication draft via configured email provider."""
    draft = resolution_service.dispatch_approved_communication(
        db, draft_id=draft_id, current_user=current_user
    )
    return CommunicationDraftResponse.model_validate(draft)


@router.get("/approvals", response_model=list[ApprovalResponse])
def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalResponse]:
    filters = [Approval.organization_id == current_user.organization_id]
    if status_filter:
        filters.append(Approval.status == status_filter)
    items = db.scalars(
        select(Approval).where(*filters).order_by(Approval.created_at.desc())
    ).all()
    return [ApprovalResponse.model_validate(a) for a in items]


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalResponse)
def approve_request(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> ApprovalResponse:
    """Approve a pending plan or communication request."""
    approved = resolution_service.decide_approval(
        db,
        approval_id=approval_id,
        current_user=current_user,
        approve=True,
        comments=payload.comments,
    )
    return ApprovalResponse.model_validate(approved)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalResponse)
def reject_request(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest = ApprovalDecisionRequest(),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> ApprovalResponse:
    """Reject a pending plan or communication request."""
    rejected = resolution_service.decide_approval(
        db,
        approval_id=approval_id,
        current_user=current_user,
        approve=False,
        comments=payload.comments,
    )
    return ApprovalResponse.model_validate(rejected)


@router.get("/actions", response_model=list[CorrectiveActionResponse])
def list_corrective_actions(
    exception_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CorrectiveActionResponse]:
    filters = [CorrectiveAction.organization_id == current_user.organization_id]
    if exception_id is not None:
        filters.append(CorrectiveAction.exception_id == exception_id)
    if status_filter:
        filters.append(CorrectiveAction.status == status_filter)
    items = db.scalars(
        select(CorrectiveAction).where(*filters).order_by(CorrectiveAction.created_at.desc())
    ).all()
    return [CorrectiveActionResponse.model_validate(a) for a in items]


@router.patch("/actions/{action_id}", response_model=CorrectiveActionResponse)
def update_action(
    action_id: uuid.UUID,
    payload: CorrectiveActionUpdate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> CorrectiveActionResponse:
    updated = resolution_service.update_corrective_action(
        db, action_id=action_id, current_user=current_user, payload=payload
    )
    return CorrectiveActionResponse.model_validate(updated)


@router.post("/actions/{action_id}/evidence", response_model=CorrectiveActionResponse)
def attach_evidence(
    action_id: uuid.UUID,
    payload: CorrectiveActionEvidenceInput,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> CorrectiveActionResponse:
    updated = resolution_service.attach_action_evidence(
        db, action_id=action_id, current_user=current_user, payload=payload
    )
    return CorrectiveActionResponse.model_validate(updated)


@router.post("/actions/{action_id}/execute", response_model=CorrectiveActionResponse)
def execute_action(
    action_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> CorrectiveActionResponse:
    """Execute an approved corrective action via its assigned AI agent (simulated integration)."""
    executed = resolution_service.execute_corrective_action(
        db, action_id=action_id, current_user=current_user
    )
    return CorrectiveActionResponse.model_validate(executed)


@router.post("/exceptions/{exception_id}/verify", response_model=VerificationResultResponse)
def verify_exception(
    exception_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> VerificationResultResponse:
    """Run VerificationAgent against updated evidence and resolve only if criteria pass."""
    return resolution_service.verify_exception_resolution(
        db, exception_id=exception_id, current_user=current_user
    )


@router.get("/audit-events", response_model=list[AuditEventResponse])
def list_audit_events(
    event_type: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditEventResponse]:
    """List organization-scoped immutable audit trail events."""
    filters = [AuditEvent.organization_id == current_user.organization_id]
    if event_type:
        filters.append(AuditEvent.event_type == event_type)
    if entity_type:
        filters.append(AuditEvent.entity_type == entity_type)
    if actor_type:
        filters.append(AuditEvent.actor_type == actor_type)
    items = db.scalars(
        select(AuditEvent).where(*filters).order_by(AuditEvent.created_at.desc()).limit(limit)
    ).all()
    return [AuditEventResponse.model_validate(i) for i in items]
