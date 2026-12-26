"""Services for investigation, resolution planning, communication drafts, approvals, and actions."""

from datetime import timedelta
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgentOrchestrator
from app.core.database import utc_now
from app.core.exceptions import ConflictError, NotFoundError
from app.models.agent import Workflow
from app.models.resolution import (
    Approval,
    CommunicationDraft,
    CorrectiveAction,
    Investigation,
    ResolutionPlan,
)
from app.models.user import User
from app.schemas.exception import ExceptionStatus
from app.schemas.resolution import (
    CommunicationChannel,
    CommunicationDraftUpdate,
    CorrectiveActionEvidenceInput,
    CorrectiveActionStatus,
    CorrectiveActionUpdate,
    VerificationResultResponse,
)
from app.services.audit_service import record_audit_event
from app.services.email_service import send_email_message
from app.services.notification_service import create_notification
from app.services.document_service import get_document_for_org
from app.services.exception_service import get_exception_for_org
from app.workflows.workflow_engine import WorkflowState, transition_workflow


def _find_workflow_for_exception(
    db: Session,
    *,
    organization_id: uuid.UUID,
    shipment_id: uuid.UUID,
    exception_id: uuid.UUID,
) -> Workflow | None:
    """Locate the active workflow linked to an exception or shipment."""
    wf = db.scalar(
        select(Workflow)
        .where(
            Workflow.organization_id == organization_id,
            Workflow.exception_id == exception_id,
        )
        .order_by(Workflow.created_at.desc())
    )
    if wf is not None:
        return wf
    return db.scalar(
        select(Workflow)
        .where(
            Workflow.organization_id == organization_id,
            Workflow.shipment_id == shipment_id,
            Workflow.current_state.notin_(
                [WorkflowState.RESOLVED.value, WorkflowState.CANCELLED.value]
            ),
        )
        .order_by(Workflow.created_at.desc())
    )


def _safe_transition(wf: Workflow | None, to_state: WorkflowState, reason: str) -> None:
    if wf is None:
        return
    if wf.current_state == to_state.value:
        return
    try:
        transition_workflow(wf, to_state, reason)
    except ConflictError:
        # Preserve workflow consistency if an earlier manual step bypassed intermediate state
        pass


def run_exception_investigation(
    db: Session,
    *,
    exception_id: uuid.UUID,
    current_user: User,
) -> Investigation:
    """Invoke InvestigationAgent via AgentOrchestrator and persist structured findings."""
    exc = get_exception_for_org(
        db, exception_id=exception_id, organization_id=current_user.organization_id
    )
    wf = _find_workflow_for_exception(
        db,
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        exception_id=exc.id,
    )
    if wf is not None and wf.exception_id is None:
        wf.exception_id = exc.id
    _safe_transition(wf, WorkflowState.INVESTIGATION, "Investigation Agent started")
    exc.status = ExceptionStatus.INVESTIGATING.value
    exc.updated_at = utc_now()
    db.commit()

    orchestrator = AgentOrchestrator()
    run, output = orchestrator.execute_agent(
        db,
        agent_name="investigation_agent",
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        workflow=wf,
        exception_id=exc.id,
        task=f"Investigate exception: {exc.title}",
    )

    data = output.result
    inv = Investigation(
        organization_id=current_user.organization_id,
        exception_id=exc.id,
        agent_run_id=run.id,
        summary=str(data.get("summary", exc.title)),
        confirmed_facts=list(data.get("confirmed_facts", [])),
        hypotheses=list(data.get("hypotheses", [])),
        missing_information=list(data.get("missing_information", [])),
        evidence_references=output.evidence_ids,
        recommended_next_action=data.get("recommended_next_action"),
    )
    db.add(inv)
    db.flush()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="agent",
        actor_id="investigation_agent",
        event_type="investigation.created",
        entity_type="investigation",
        entity_id=str(inv.id),
        event_payload={"exception_id": str(exc.id), "agent_run_id": str(run.id)},
    )
    db.commit()
    db.refresh(inv)
    return inv


def generate_resolution_plan(
    db: Session,
    *,
    exception_id: uuid.UUID,
    current_user: User,
) -> ResolutionPlan:
    """Invoke ResolutionPlanningAgent and create a human approval request."""
    exc = get_exception_for_org(
        db, exception_id=exception_id, organization_id=current_user.organization_id
    )
    wf = _find_workflow_for_exception(
        db,
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        exception_id=exc.id,
    )
    if wf is not None and wf.current_state == WorkflowState.EXCEPTION_CREATED.value:
        _safe_transition(wf, WorkflowState.INVESTIGATION, "Preparing resolution plan")

    latest_inv = db.scalar(
        select(Investigation)
        .where(
            Investigation.exception_id == exc.id,
            Investigation.organization_id == current_user.organization_id,
        )
        .order_by(Investigation.created_at.desc())
    )
    latest_version = (
        db.scalar(
            select(func.max(ResolutionPlan.plan_version)).where(ResolutionPlan.exception_id == exc.id)
        )
        or 0
    )

    orchestrator = AgentOrchestrator()
    _, output = orchestrator.execute_agent(
        db,
        agent_name="resolution_planning_agent",
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        workflow=wf,
        exception_id=exc.id,
        task=f"Generate resolution plan for: {exc.title}",
        context={
            "investigation": (
                {
                    "summary": latest_inv.summary,
                    "recommended_next_action": latest_inv.recommended_next_action,
                    "missing_information": latest_inv.missing_information,
                }
                if latest_inv
                else {}
            )
        },
    )
    data = output.result
    plan = ResolutionPlan(
        organization_id=current_user.organization_id,
        exception_id=exc.id,
        investigation_id=latest_inv.id if latest_inv else None,
        plan_version=int(latest_version) + 1,
        summary=str(data.get("summary", exc.title)),
        recommended_actions=list(data.get("recommended_actions", [])),
        verification_criteria=list(data.get("verification_criteria", [])),
        approval_status="pending",
    )
    db.add(plan)
    db.flush()

    approval = Approval(
        organization_id=current_user.organization_id,
        workflow_id=wf.id if wf else None,
        exception_id=exc.id,
        resolution_plan_id=plan.id,
        action_type="resolution_plan",
        title=f"Approve Resolution Plan v{plan.plan_version}: {exc.title}",
        summary=plan.summary,
        requested_by=f"resolution_planning_agent (triggered by {current_user.email})",
        status="pending",
    )
    db.add(approval)
    exc.status = ExceptionStatus.PLAN_PENDING.value
    exc.updated_at = utc_now()
    _safe_transition(wf, WorkflowState.PLAN_PENDING_APPROVAL, f"Plan v{plan.plan_version} awaiting approval")

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="agent",
        actor_id="resolution_planning_agent",
        event_type="resolution_plan.created",
        entity_type="resolution_plan",
        entity_id=str(plan.id),
        event_payload={"exception_id": str(exc.id), "plan_version": plan.plan_version},
    )
    create_notification(
        db,
        organization_id=current_user.organization_id,
        target_role="ops_manager",
        notification_type="approval_requested",
        severity="warning",
        title=f"Approval needed: Resolution Plan v{plan.plan_version}",
        message=f"{exc.title} requires Operations Manager approval.",
        entity_type="approval",
        entity_id=str(approval.id),
    )
    db.commit()
    db.refresh(plan)
    return plan


def draft_communication(
    db: Session,
    *,
    exception_id: uuid.UUID,
    channel: CommunicationChannel,
    recipient: str | None,
    current_user: User,
) -> CommunicationDraft:
    """Invoke CommunicationAgent to draft a message gated by human approval."""
    exc = get_exception_for_org(
        db, exception_id=exception_id, organization_id=current_user.organization_id
    )
    wf = _find_workflow_for_exception(
        db,
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        exception_id=exc.id,
    )
    orchestrator = AgentOrchestrator()
    _, output = orchestrator.execute_agent(
        db,
        agent_name="communication_agent",
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        workflow=wf,
        exception_id=exc.id,
        task=f"Draft {channel.value} for exception {exc.title}",
        context={"channel": channel.value, "recipient": recipient},
    )
    data = output.result
    draft = CommunicationDraft(
        organization_id=current_user.organization_id,
        exception_id=exc.id,
        shipment_id=exc.shipment_id,
        channel=str(data.get("channel", channel.value)),
        recipient=str(data.get("recipient", recipient or "stakeholder@client.demo")),
        subject=str(data.get("subject", f"Shipment Exception: {exc.title}")),
        body=str(data.get("body", exc.description)),
        evidence_ids=output.evidence_ids,
        status="pending_approval",
    )
    db.add(draft)
    db.flush()

    comm_approval = Approval(
        organization_id=current_user.organization_id,
        workflow_id=wf.id if wf else None,
        exception_id=exc.id,
        communication_draft_id=draft.id,
        action_type="external_communication",
        title=f"Approve {draft.channel.replace('_', ' ')} to {draft.recipient}",
        summary=draft.subject,
        requested_by=f"communication_agent (triggered by {current_user.email})",
        status="pending",
    )
    db.add(comm_approval)
    db.flush()
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="agent",
        actor_id="communication_agent",
        event_type="communication.drafted",
        entity_type="communication_draft",
        entity_id=str(draft.id),
        event_payload={"exception_id": str(exc.id), "channel": draft.channel, "recipient": draft.recipient},
    )
    create_notification(
        db,
        organization_id=current_user.organization_id,
        target_role="ops_manager",
        notification_type="approval_requested",
        severity="info",
        title=f"Approval needed: {draft.channel.replace('_', ' ')} draft",
        message=f"Outbound message to {draft.recipient}: {draft.subject}",
        entity_type="approval",
        entity_id=str(comm_approval.id),
    )
    db.commit()
    db.refresh(draft)
    return draft


def update_communication_draft(
    db: Session,
    *,
    draft_id: uuid.UUID,
    current_user: User,
    payload: CommunicationDraftUpdate,
) -> CommunicationDraft:
    draft = db.scalar(
        select(CommunicationDraft).where(
            CommunicationDraft.id == draft_id,
            CommunicationDraft.organization_id == current_user.organization_id,
        )
    )
    if draft is None:
        raise NotFoundError("Communication draft not found")
    if draft.status in {"approved", "rejected", "sent", "sent_simulated"}:
        raise ConflictError("Already approved/rejected/dispatched communications cannot be edited.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(draft, field, str(val).strip())
    draft.edited_by = current_user.id
    draft.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="communication.edited",
        entity_type="communication_draft",
        entity_id=str(draft.id),
        event_payload={"subject": draft.subject, "recipient": draft.recipient},
    )
    db.commit()
    db.refresh(draft)
    return draft


def dispatch_approved_communication(
    db: Session,
    *,
    draft_id: uuid.UUID,
    current_user: User,
) -> CommunicationDraft:
    """Atomically dispatch an already human-approved communication draft via email_service."""
    now = utc_now()
    existing_before = db.scalar(
        select(CommunicationDraft).where(
            CommunicationDraft.id == draft_id,
            CommunicationDraft.organization_id == current_user.organization_id,
        )
    )
    if existing_before is None:
        raise NotFoundError("Communication draft not found")
    if existing_before.status == "dispatching":
        raise ConflictError("Communication is currently being dispatched.")
    if existing_before.status not in {"approved", "sent_simulated", "sent"}:
        raise ConflictError("Human approval is required before dispatching external communications.")

    prior_status = existing_before.status
    claim = db.execute(
        update(CommunicationDraft)
        .where(
            CommunicationDraft.id == draft_id,
            CommunicationDraft.organization_id == current_user.organization_id,
            CommunicationDraft.status == prior_status,
        )
        .values(status="dispatching", updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount == 0:
        raise ConflictError("Communication dispatch state changed concurrently; retry.")
    db.commit()
    db.refresh(existing_before)
    draft = existing_before

    try:
        delivery = send_email_message(
            recipient=draft.recipient,
            subject=draft.subject,
            body=draft.body,
        )
    except Exception:
        draft.status = prior_status
        draft.updated_at = utc_now()
        db.commit()
        raise

    draft.status = "sent" if delivery.mode == "smtp" else "sent_simulated"
    draft.sent_at = utc_now()
    draft.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="communication.dispatched",
        entity_type="communication_draft",
        entity_id=str(draft.id),
        event_payload={"mode": delivery.mode, "recipient": draft.recipient},
    )
    db.commit()
    db.refresh(draft)
    return draft


def decide_approval(
    db: Session,
    *,
    approval_id: uuid.UUID,
    current_user: User,
    approve: bool,
    comments: str | None = None,
) -> Approval:
    """Atomically approve or reject a pending human approval gate, preventing duplicate side effects."""
    target_status = "approved" if approve else "rejected"
    decided_at = utc_now()
    result = db.execute(
        update(Approval)
        .where(
            Approval.id == approval_id,
            Approval.organization_id == current_user.organization_id,
            Approval.status == "pending",
        )
        .values(
            status=target_status,
            approved_by=current_user.id,
            comments=comments,
            decided_at=decided_at,
        )
    )
    if result.rowcount == 0:
        existing = db.scalar(
            select(Approval).where(
                Approval.id == approval_id,
                Approval.organization_id == current_user.organization_id,
            )
        )
        if existing is None:
            raise NotFoundError("Approval request not found")
        raise ConflictError(f"Approval has already been decided ({existing.status}).")

    approval = db.scalar(
        select(Approval).where(
            Approval.id == approval_id,
            Approval.organization_id == current_user.organization_id,
        )
    )
    assert approval is not None

    exc = get_exception_for_org(
        db, exception_id=approval.exception_id, organization_id=current_user.organization_id
    )
    wf = (
        db.scalar(
            select(Workflow).where(
                Workflow.id == approval.workflow_id,
                Workflow.organization_id == current_user.organization_id,
            )
        )
        if approval.workflow_id
        else _find_workflow_for_exception(
            db,
            organization_id=current_user.organization_id,
            shipment_id=exc.shipment_id,
            exception_id=exc.id,
        )
    )

    if approval.resolution_plan_id:
        plan = db.scalar(
            select(ResolutionPlan).where(
                ResolutionPlan.id == approval.resolution_plan_id,
                ResolutionPlan.organization_id == current_user.organization_id,
            )
        )
        if plan is not None:
            plan.approval_status = target_status
            if approve:
                exc.status = ExceptionStatus.IN_PROGRESS.value
                _safe_transition(wf, WorkflowState.PLAN_APPROVED, "Resolution plan approved")
                _safe_transition(wf, WorkflowState.ACTION_IN_PROGRESS, "Corrective actions created")
                for act in plan.recommended_actions:
                    hours = int(act.get("expected_completion_hours", 24))
                    db.add(
                        CorrectiveAction(
                            organization_id=current_user.organization_id,
                            exception_id=exc.id,
                            resolution_plan_id=plan.id,
                            title=str(act.get("title", "Corrective Action")),
                            description=str(act.get("description", "")),
                            assigned_to=str(act.get("responsible_stakeholder", "Operations Team")),
                            priority=str(act.get("priority", "high")),
                            due_date=utc_now() + timedelta(hours=hours),
                            status=CorrectiveActionStatus.PENDING.value,
                            approval_reference=approval.id,
                            input_evidence=list(exc.supporting_evidence or []),
                            execution_status="not_executed",
                        )
                    )
            else:
                exc.status = ExceptionStatus.INVESTIGATING.value
                _safe_transition(wf, WorkflowState.INVESTIGATION, "Resolution plan rejected")

    draft_to_dispatch_id: uuid.UUID | None = None
    if approval.communication_draft_id:
        draft = db.scalar(
            select(CommunicationDraft).where(
                CommunicationDraft.id == approval.communication_draft_id,
                CommunicationDraft.organization_id == current_user.organization_id,
            )
        )
        if draft is not None:
            if approve:
                draft.status = "dispatching"
                draft.updated_at = utc_now()
                draft_to_dispatch_id = draft.id
            else:
                draft.status = "rejected"

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="approval.approved" if approve else "approval.rejected",
        entity_type="approval",
        entity_id=str(approval.id),
        event_payload={
            "action_type": approval.action_type,
            "exception_id": str(approval.exception_id),
            "comments": comments,
        },
    )
    create_notification(
        db,
        organization_id=current_user.organization_id,
        notification_type="approval_decided",
        severity="success" if approve else "warning",
        title=f"Approval {'approved' if approve else 'rejected'}: {approval.title}",
        message=f"Decided by {current_user.name}.",
        entity_type="exception",
        entity_id=str(approval.exception_id),
    )
    db.commit()

    if draft_to_dispatch_id is not None:
        draft = db.scalar(
            select(CommunicationDraft).where(
                CommunicationDraft.id == draft_to_dispatch_id,
                CommunicationDraft.organization_id == current_user.organization_id,
            )
        )
        if draft is not None:
            try:
                delivery = send_email_message(
                    recipient=draft.recipient,
                    subject=draft.subject,
                    body=draft.body,
                )
            except Exception:
                draft.status = "approved"
                draft.updated_at = utc_now()
                db.commit()
                raise
            draft.status = "sent" if delivery.mode == "smtp" else "sent_simulated"
            draft.sent_at = utc_now()
            draft.updated_at = utc_now()
            db.commit()

    db.refresh(approval)
    return approval


def update_corrective_action(
    db: Session,
    *,
    action_id: uuid.UUID,
    current_user: User,
    payload: CorrectiveActionUpdate,
) -> CorrectiveAction:
    action = db.scalar(
        select(CorrectiveAction).where(
            CorrectiveAction.id == action_id,
            CorrectiveAction.organization_id == current_user.organization_id,
        )
    )
    if action is None:
        raise NotFoundError("Corrective action not found")

    changes = payload.model_dump(exclude_unset=True)
    for field, val in changes.items():
        if hasattr(val, "value"):
            val = val.value
        setattr(action, field, val)
    if action.status == CorrectiveActionStatus.COMPLETED.value and action.completed_at is None:
        action.completed_at = utc_now()
    action.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="corrective_action.updated",
        entity_type="corrective_action",
        entity_id=str(action.id),
        event_payload={"status": action.status, "assigned_to": action.assigned_to},
    )
    db.commit()
    db.refresh(action)
    return action


def attach_action_evidence(
    db: Session,
    *,
    action_id: uuid.UUID,
    current_user: User,
    payload: CorrectiveActionEvidenceInput,
) -> CorrectiveAction:
    action = db.scalar(
        select(CorrectiveAction).where(
            CorrectiveAction.id == action_id,
            CorrectiveAction.organization_id == current_user.organization_id,
        )
    )
    if action is None:
        raise NotFoundError("Corrective action not found")

    if payload.document_id is not None:
        doc = get_document_for_org(
            db, document_id=payload.document_id, organization_id=current_user.organization_id
        )
        exc_obj = get_exception_for_org(
            db, exception_id=action.exception_id, organization_id=current_user.organization_id
        )
        if doc.shipment_id != exc_obj.shipment_id:
            raise ConflictError("Evidence document belongs to a different shipment than this exception.")

    evidence = list(action.completion_evidence or [])
    evidence.append(
        {
            "note": payload.note.strip(),
            "document_id": str(payload.document_id) if payload.document_id else None,
            "attached_by": current_user.email,
            "attached_at": utc_now().isoformat(),
        }
    )
    action.completion_evidence = evidence
    if action.status == CorrectiveActionStatus.PENDING.value:
        action.status = CorrectiveActionStatus.IN_PROGRESS.value
    action.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="corrective_action.evidence_attached",
        entity_type="corrective_action",
        entity_id=str(action.id),
        event_payload={"document_id": str(payload.document_id) if payload.document_id else None},
    )
    db.commit()
    db.refresh(action)
    return action


def execute_corrective_action(
    db: Session,
    *,
    action_id: uuid.UUID,
    current_user: User,
) -> CorrectiveAction:
    """Execute an approved corrective action via an authorized agent (simulated external integration)."""
    action = db.scalar(
        select(CorrectiveAction).where(
            CorrectiveAction.id == action_id,
            CorrectiveAction.organization_id == current_user.organization_id,
        )
    )
    if action is None:
        raise NotFoundError("Corrective action not found")

    if action.execution_status in {"executed", "executing"}:
        raise ConflictError("Corrective action has already been executed (duplicate execution blocked).")

    # Enforce human approval gate before execution
    if action.resolution_plan_id is None:
        raise ConflictError("Corrective action is not linked to an approved resolution plan.")
    plan = db.scalar(
        select(ResolutionPlan).where(
            ResolutionPlan.id == action.resolution_plan_id,
            ResolutionPlan.organization_id == current_user.organization_id,
        )
    )
    if plan is None or plan.approval_status != "approved" or action.approval_reference is None:
        raise ConflictError("Human approval is required before executing this corrective action.")
    approval_row = db.scalar(
        select(Approval).where(
            Approval.id == action.approval_reference,
            Approval.organization_id == current_user.organization_id,
            Approval.status == "approved",
        )
    )
    if approval_row is None:
        raise ConflictError("Valid approved human approval record is required before execution.")

    claim = db.execute(
        update(CorrectiveAction)
        .where(
            CorrectiveAction.id == action_id,
            CorrectiveAction.organization_id == current_user.organization_id,
            CorrectiveAction.execution_status.in_(["not_executed", "failed"]),
        )
        .values(execution_status="executing", updated_at=utc_now())
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        raise ConflictError("Corrective action has already been executed or is currently executing.")
    db.commit()
    db.refresh(action)

    exc = get_exception_for_org(
        db, exception_id=action.exception_id, organization_id=current_user.organization_id
    )
    wf = _find_workflow_for_exception(
        db,
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        exception_id=exc.id,
    )

    orchestrator = AgentOrchestrator()
    title_lower = action.title.lower()
    is_comm = any(k in title_lower for k in ("supplier", "customer", "email", "request", "notify", "confirm"))
    agent_name = "communication_agent" if is_comm else "monitoring_agent"
    context = (
        {"channel": "customer_email", "recipient": "stakeholder@client.demo"}
        if is_comm
        else {"action_id": str(action.id), "action_title": action.title}
    )

    try:
        run, output = orchestrator.execute_agent(
            db,
            agent_name=agent_name,
            organization_id=current_user.organization_id,
            shipment_id=exc.shipment_id,
            workflow=wf,
            exception_id=exc.id,
            task=f"Execute approved action: {action.title}",
            context=context,
        )
    except Exception as err:
        action.execution_status = "failed"
        action.error_details = str(err)[:500]
        action.updated_at = utc_now()
        db.commit()
        db.refresh(action)
        raise

    now = utc_now()
    action.assigned_agent = agent_name
    action.execution_status = "executed"
    action.is_simulated = True
    action.executed_at = now
    action.error_details = None
    action.input_evidence = action.input_evidence or list(exc.supporting_evidence or [])
    action.output_evidence = [
        {
            "agent_run_id": str(run.id),
            "agent_name": agent_name,
            "is_simulated": True,
            "summary": output.result.get("subject") or output.result.get("summary") or f"Simulated execution of '{action.title}'",
            "evidence_ids": output.evidence_ids,
            "executed_at": now.isoformat(),
        }
    ]
    if action.status == CorrectiveActionStatus.PENDING.value:
        action.status = CorrectiveActionStatus.IN_PROGRESS.value
    action.updated_at = now

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="agent",
        actor_id=agent_name,
        event_type="corrective_action.executed",
        entity_type="corrective_action",
        entity_id=str(action.id),
        event_payload={
            "approval_reference": str(action.approval_reference),
            "agent_run_id": str(run.id),
            "is_simulated": True,
        },
    )
    db.commit()
    db.refresh(action)
    return action


def verify_exception_resolution(
    db: Session,
    *,
    exception_id: uuid.UUID,
    current_user: User,
) -> VerificationResultResponse:
    """Invoke VerificationAgent and resolve exception ONLY when verification criteria pass."""
    exc = get_exception_for_org(
        db, exception_id=exception_id, organization_id=current_user.organization_id
    )
    if exc.status == ExceptionStatus.RESOLVED.value:
        raise ConflictError("Exception is already resolved.")

    wf = _find_workflow_for_exception(
        db,
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        exception_id=exc.id,
    )
    _safe_transition(wf, WorkflowState.VERIFICATION_PENDING, "Verification Agent invoked")
    exc.status = ExceptionStatus.VERIFICATION_PENDING.value
    exc.updated_at = utc_now()
    db.commit()

    orchestrator = AgentOrchestrator()
    run, output = orchestrator.execute_agent(
        db,
        agent_name="verification_agent",
        organization_id=current_user.organization_id,
        shipment_id=exc.shipment_id,
        workflow=wf,
        exception_id=exc.id,
        task=f"Verify resolution evidence for exception: {exc.title}",
    )

    res = output.result
    verified = bool(res.get("verified", False))
    if verified:
        exc.status = ExceptionStatus.RESOLVED.value
        exc.resolved_at = utc_now()
        _safe_transition(wf, WorkflowState.RESOLVED, "VerificationAgent confirmed resolution criteria")
    else:
        exc.status = ExceptionStatus.IN_PROGRESS.value
        _safe_transition(wf, WorkflowState.ACTION_IN_PROGRESS, "Verification failed; remediation remains open")
    exc.updated_at = utc_now()

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="agent",
        actor_id="verification_agent",
        event_type="verification.passed" if verified else "verification.failed",
        entity_type="exception",
        entity_id=str(exc.id),
        event_payload={
            "agent_run_id": str(run.id),
            "verified": verified,
            "reason": res.get("reason"),
            "remaining_discrepancies": res.get("remaining_discrepancies", []),
        },
    )
    create_notification(
        db,
        organization_id=current_user.organization_id,
        notification_type="verification_passed" if verified else "verification_failed",
        severity="success" if verified else "warning",
        title=f"Verification {'passed' if verified else 'failed'}: {exc.title}",
        message=str(res.get("reason", ""))[:220],
        entity_type="exception",
        entity_id=str(exc.id),
    )
    db.commit()

    return VerificationResultResponse(
        exception_id=exc.id,
        verified=verified,
        new_status=exc.status,
        reason=str(res.get("reason", "")),
        remaining_discrepancies=list(res.get("remaining_discrepancies", [])),
        incomplete_actions=int(res.get("incomplete_actions", 0)),
        human_review_required=bool(res.get("human_review_required", not verified)),
        verified_at=res.get("verified_at"),
        evidence_references=list(res.get("evidence_references", [])),
        criteria_evaluated=list(res.get("criteria_evaluated", [])),
        criteria_passed=list(res.get("criteria_passed", [])),
        criteria_failed=list(res.get("criteria_failed", [])),
    )


def coordinate_exception_resolution(
    db: Session,
    *,
    exception_id: uuid.UUID,
    current_user: User,
) -> ResolutionPlan:
    """Run InvestigationAgent -> ResolutionPlanningAgent in sequence, stopping at human approval."""
    run_exception_investigation(db, exception_id=exception_id, current_user=current_user)
    return generate_resolution_plan(db, exception_id=exception_id, current_user=current_user)
