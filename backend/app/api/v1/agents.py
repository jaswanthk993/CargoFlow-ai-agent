"""Workflow and AgentRun endpoints (/api/v1/workflows/*, /api/v1/agents/*)."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import (
    AgentOrchestrator,
    get_agent_run_for_org,
    get_workflow_for_org,
    list_agent_runs,
    list_workflows,
)
from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.agent import (
    AgentRunListResponse,
    AgentRunResponse,
    StartDiscrepancyWorkflowRequest,
    WorkflowListResponse,
    WorkflowResponse,
)

router = APIRouter(tags=["agents-workflows"])


@router.post("/workflows/discrepancy", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
def start_discrepancy_workflow(
    payload: StartDiscrepancyWorkflowRequest,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Start the Document Intelligence -> Validation workflow for a shipment."""
    orchestrator = AgentOrchestrator()
    wf = orchestrator.start_discrepancy_workflow(
        db,
        current_user=current_user,
        shipment_id=payload.shipment_id,
        force_new=payload.force_new,
    )
    return WorkflowResponse.model_validate(wf)


@router.post("/workflows/{workflow_id}/run", response_model=WorkflowResponse)
def resume_workflow(
    workflow_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Re-run validation step on an existing workflow and update state accordingly."""
    from app.workflows.workflow_engine import WorkflowState, transition_workflow

    wf = get_workflow_for_org(
        db, workflow_id=workflow_id, organization_id=current_user.organization_id
    )
    if wf.current_state in {WorkflowState.RESOLVED.value, WorkflowState.CANCELLED.value}:
        from app.core.exceptions import ConflictError

        raise ConflictError(f"Workflow is in terminal state '{wf.current_state}' and cannot be re-run.")

    orchestrator = AgentOrchestrator()
    _, val_out = orchestrator.execute_agent(
        db,
        agent_name="validation_agent",
        organization_id=current_user.organization_id,
        shipment_id=wf.shipment_id,
        workflow=wf,
        task="Re-run document validation",
    )
    if wf.current_state == WorkflowState.FAILED.value:
        transition_workflow(wf, WorkflowState.VALIDATION, "Resumed workflow validation")
    discrepancies_found = int(val_out.result.get("discrepancies_found", 0))
    if wf.current_state == WorkflowState.VALIDATION.value:
        if discrepancies_found == 0:
            transition_workflow(wf, WorkflowState.RESOLVED, "No discrepancies found on re-run")
        else:
            transition_workflow(wf, WorkflowState.EXCEPTION_CREATED, "Discrepancies remain on re-run")
    db.commit()
    db.refresh(wf)
    return WorkflowResponse.model_validate(wf)


@router.get("/workflows", response_model=WorkflowListResponse)
def get_workflows(
    shipment_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowListResponse:
    """List workflows in the caller's organization."""
    items, total = list_workflows(
        db,
        organization_id=current_user.organization_id,
        shipment_id=shipment_id,
        page=page,
        page_size=page_size,
    )
    return WorkflowListResponse(
        items=[WorkflowResponse.model_validate(w) for w in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/workflows/{workflow_id}", response_model=WorkflowResponse)
def get_workflow(
    workflow_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Return workflow state and transition history."""
    wf = get_workflow_for_org(
        db, workflow_id=workflow_id, organization_id=current_user.organization_id
    )
    return WorkflowResponse.model_validate(wf)


@router.get("/agents/runs", response_model=AgentRunListResponse)
def get_agent_runs(
    workflow_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunListResponse:
    """List agent execution records in the caller's organization."""
    items, total = list_agent_runs(
        db,
        organization_id=current_user.organization_id,
        workflow_id=workflow_id,
        page=page,
        page_size=page_size,
    )
    return AgentRunListResponse(
        items=[AgentRunResponse.model_validate(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/agents/runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    """Retrieve single agent execution record with tool calls and evidence IDs."""
    run = get_agent_run_for_org(
        db, run_id=run_id, organization_id=current_user.organization_id
    )
    return AgentRunResponse.model_validate(run)
