"""Validated stateful workflow transition engine (DRD Section 6.3)."""

from enum import Enum

from app.core.database import utc_now
from app.core.exceptions import ConflictError
from app.models.agent import Workflow


class WorkflowState(str, Enum):
    CREATED = "CREATED"
    DOCUMENT_PROCESSING = "DOCUMENT_PROCESSING"
    EXTRACTION_REVIEW = "EXTRACTION_REVIEW"
    VALIDATION = "VALIDATION"
    EXCEPTION_CREATED = "EXCEPTION_CREATED"
    INVESTIGATION = "INVESTIGATION"
    PLAN_PENDING_APPROVAL = "PLAN_PENDING_APPROVAL"
    PLAN_APPROVED = "PLAN_APPROVED"
    ACTION_IN_PROGRESS = "ACTION_IN_PROGRESS"
    VERIFICATION_PENDING = "VERIFICATION_PENDING"
    RESOLVED = "RESOLVED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    WorkflowState.CREATED.value: {
        WorkflowState.DOCUMENT_PROCESSING.value,
        WorkflowState.VALIDATION.value,
        WorkflowState.EXCEPTION_CREATED.value,
        WorkflowState.INVESTIGATION.value,
        WorkflowState.FAILED.value,
        WorkflowState.CANCELLED.value,
    },
    WorkflowState.DOCUMENT_PROCESSING.value: {
        WorkflowState.EXTRACTION_REVIEW.value,
        WorkflowState.VALIDATION.value,
        WorkflowState.FAILED.value,
        WorkflowState.CANCELLED.value,
    },
    WorkflowState.EXTRACTION_REVIEW.value: {
        WorkflowState.VALIDATION.value,
        WorkflowState.FAILED.value,
        WorkflowState.CANCELLED.value,
    },
    WorkflowState.VALIDATION.value: {
        WorkflowState.EXCEPTION_CREATED.value,
        WorkflowState.RESOLVED.value,
        WorkflowState.FAILED.value,
    },
    WorkflowState.EXCEPTION_CREATED.value: {
        WorkflowState.INVESTIGATION.value,
        WorkflowState.FAILED.value,
        WorkflowState.CANCELLED.value,
    },
    WorkflowState.INVESTIGATION.value: {
        WorkflowState.PLAN_PENDING_APPROVAL.value,
        WorkflowState.FAILED.value,
    },
    WorkflowState.PLAN_PENDING_APPROVAL.value: {
        WorkflowState.PLAN_APPROVED.value,
        WorkflowState.INVESTIGATION.value,
        WorkflowState.CANCELLED.value,
    },
    WorkflowState.PLAN_APPROVED.value: {
        WorkflowState.ACTION_IN_PROGRESS.value,
        WorkflowState.VERIFICATION_PENDING.value,
    },
    WorkflowState.ACTION_IN_PROGRESS.value: {
        WorkflowState.VERIFICATION_PENDING.value,
        WorkflowState.FAILED.value,
    },
    WorkflowState.VERIFICATION_PENDING.value: {
        WorkflowState.RESOLVED.value,
        WorkflowState.INVESTIGATION.value,
        WorkflowState.ACTION_IN_PROGRESS.value,
        WorkflowState.FAILED.value,
    },
    WorkflowState.FAILED.value: {
        WorkflowState.DOCUMENT_PROCESSING.value,
        WorkflowState.VALIDATION.value,
        WorkflowState.INVESTIGATION.value,
        WorkflowState.CANCELLED.value,
    },
    WorkflowState.RESOLVED.value: set(),
    WorkflowState.CANCELLED.value: set(),
}


def transition_workflow(workflow: Workflow, to_state: WorkflowState, reason: str) -> Workflow:
    """Validate and apply a workflow state transition."""
    current = workflow.current_state
    target = to_state.value
    if current == target:
        return workflow

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise ConflictError(f"Invalid workflow state transition from '{current}' to '{target}'.")

    history = list(workflow.state_history or [])
    history.append(
        {
            "from_state": current,
            "to_state": target,
            "reason": reason,
            "timestamp": utc_now().isoformat(),
        }
    )
    workflow.state_history = history
    workflow.current_state = target
    workflow.updated_at = utc_now()
    return workflow
