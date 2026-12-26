"""Controlled AgentOrchestrator mediating workflows, agent runs, and audit logs."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.base_agent import AgentInput, AgentOutput
from app.agents.registry import AgentRegistry, build_default_agent_registry
from app.core.database import utc_now
from app.core.exceptions import NotFoundError
from app.core.logging import agent_run_id_ctx, get_logger, workflow_id_ctx
from app.models.agent import AgentRun, Workflow
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.shipment_service import get_shipment_for_org
from app.tools.base_tool import ToolContext, ToolRegistry
from app.tools.logistics_tools import build_default_tool_registry
from app.workflows.workflow_engine import WorkflowState, transition_workflow


class AgentOrchestrator:
    """Executes stateful workflows through registered agents and authorized tools."""

    def __init__(
        self,
        agent_registry: AgentRegistry | None = None,
        tool_registry: ToolRegistry | None = None,
    ) -> None:
        self.agent_registry = agent_registry or build_default_agent_registry()
        self.tool_registry = tool_registry or build_default_tool_registry()

    def create_workflow(
        self,
        db: Session,
        *,
        organization_id: uuid.UUID,
        shipment_id: uuid.UUID,
        workflow_type: str = "discrepancy",
        exception_id: uuid.UUID | None = None,
        initial_context: dict[str, Any] | None = None,
    ) -> Workflow:
        workflow = Workflow(
            organization_id=organization_id,
            shipment_id=shipment_id,
            exception_id=exception_id,
            workflow_type=workflow_type,
            current_state=WorkflowState.CREATED.value,
            state_history=[
                {
                    "from_state": None,
                    "to_state": WorkflowState.CREATED.value,
                    "reason": "Workflow initialized",
                    "timestamp": utc_now().isoformat(),
                }
            ],
            context_snapshot=initial_context or {},
        )
        db.add(workflow)
        db.flush()
        record_audit_event(
            db,
            organization_id=organization_id,
            actor_type="system",
            actor_id="agent_orchestrator",
            event_type="workflow.created",
            entity_type="workflow",
            entity_id=str(workflow.id),
            event_payload={"workflow_type": workflow_type, "shipment_id": str(shipment_id)},
        )
        db.commit()
        db.refresh(workflow)
        return workflow

    def execute_agent(
        self,
        db: Session,
        *,
        agent_name: str,
        organization_id: uuid.UUID,
        shipment_id: uuid.UUID,
        task: str,
        workflow: Workflow | None = None,
        exception_id: uuid.UUID | None = None,
        context: dict[str, Any] | None = None,
    ) -> tuple[AgentRun, AgentOutput]:
        """Run a registered agent with bounded tools and full AgentRun + AuditEvent persistence."""
        agent = self.agent_registry.get(agent_name)
        run = AgentRun(
            organization_id=organization_id,
            agent_name=agent.name,
            workflow_id=workflow.id if workflow else None,
            shipment_id=shipment_id,
            exception_id=exception_id,
            task=task,
            input_reference={"task": task, "context_keys": sorted((context or {}).keys())},
            status="running",
            started_at=utc_now(),
        )
        db.add(run)
        db.flush()

        tool_calls_log: list[dict[str, Any]] = []
        tool_ctx = ToolContext(
            db=db,
            organization_id=organization_id,
            actor_id=f"{agent.name}:{run.id}",
            allowed_tools=set(agent.allowed_tools),
        )
        agent_input = AgentInput(
            run_id=str(run.id),
            workflow_id=str(workflow.id) if workflow else "",
            shipment_id=str(shipment_id),
            exception_id=str(exception_id) if exception_id else None,
            task=task,
            context=context or {},
        )

        wf_token = workflow_id_ctx.set(str(workflow.id) if workflow else None)
        run_token = agent_run_id_ctx.set(str(run.id))
        try:
            output = agent.execute(
                agent_input,
                tool_registry=self.tool_registry,
                tool_ctx=tool_ctx,
                tool_calls_log=tool_calls_log,
            )
            run.status = "completed"
            run.output_reference = output.result
            run.tool_calls = tool_calls_log
            run.evidence_ids = output.evidence_ids
            run.model_name = output.model_name
            run.prompt_version = output.prompt_version
            run.completed_at = utc_now()

            record_audit_event(
                db,
                organization_id=organization_id,
                actor_type="agent",
                actor_id=agent.name,
                event_type="agent.run_completed",
                entity_type="agent_run",
                entity_id=str(run.id),
                event_payload={
                    "workflow_id": str(workflow.id) if workflow else None,
                    "shipment_id": str(shipment_id),
                    "exception_id": str(exception_id) if exception_id else None,
                    "tool_count": len(tool_calls_log),
                    "evidence_count": len(output.evidence_ids),
                    "model_name": output.model_name,
                },
            )
            db.commit()
            db.refresh(run)
            return run, output
        except Exception as exc:
            db.rollback()
            run_record = db.scalar(select(AgentRun).where(AgentRun.id == run.id))
            if run_record is None:
                db.add(run)
                run_record = run
            run_record.status = "failed"
            run_record.tool_calls = tool_calls_log
            run_record.error_message = str(exc)[:500]
            run_record.completed_at = utc_now()
            if workflow is not None:
                wf = db.scalar(select(Workflow).where(Workflow.id == workflow.id))
                if wf is not None:
                    wf.error_message = str(exc)[:500]
                    try:
                        transition_workflow(wf, WorkflowState.FAILED, f"Agent {agent_name} failed: {exc}")
                    except Exception:
                        # Preserve the original agent error and failed AgentRun audit record
                        # when the workflow is already in a state that cannot transition to FAILED.
                        pass

            record_audit_event(
                db,
                organization_id=organization_id,
                actor_type="agent",
                actor_id=agent.name,
                event_type="agent.run_failed",
                entity_type="agent_run",
                entity_id=str(run_record.id),
                event_payload={"error": str(exc)[:300]},
            )
            db.commit()
            raise
        finally:
            workflow_id_ctx.reset(wf_token)
            agent_run_id_ctx.reset(run_token)

    def start_discrepancy_workflow(
        self,
        db: Session,
        *,
        current_user: User,
        shipment_id: uuid.UUID,
        force_new: bool = False,
    ) -> Workflow:
        """Execute Document Intelligence -> Validation workflow idempotently for a shipment."""
        shipment = get_shipment_for_org(
            db, shipment_id=shipment_id, organization_id=current_user.organization_id
        )
        if not force_new:
            active_states = {
                WorkflowState.EXCEPTION_CREATED.value,
                WorkflowState.INVESTIGATION.value,
                WorkflowState.PLAN_PENDING_APPROVAL.value,
                WorkflowState.PLAN_APPROVED.value,
                WorkflowState.ACTION_IN_PROGRESS.value,
                WorkflowState.VERIFICATION_PENDING.value,
            }
            existing = db.scalar(
                select(Workflow)
                .where(
                    Workflow.organization_id == current_user.organization_id,
                    Workflow.shipment_id == shipment.id,
                    Workflow.workflow_type == "discrepancy",
                    Workflow.current_state.in_(active_states),
                )
                .order_by(Workflow.created_at.desc())
            )
            if existing is not None:
                return existing

        wf = self.create_workflow(
            db,
            organization_id=current_user.organization_id,
            shipment_id=shipment.id,
            workflow_type="discrepancy",
        )

        transition_workflow(wf, WorkflowState.DOCUMENT_PROCESSING, "Processing shipment documents")
        db.commit()
        _, doc_out = self.execute_agent(
            db,
            agent_name="document_intelligence_agent",
            organization_id=current_user.organization_id,
            shipment_id=shipment.id,
            workflow=wf,
            task="Process pending shipping documents for shipment",
        )

        transition_workflow(wf, WorkflowState.VALIDATION, "Running deterministic cross-document validation")
        db.commit()
        _, val_out = self.execute_agent(
            db,
            agent_name="validation_agent",
            organization_id=current_user.organization_id,
            shipment_id=shipment.id,
            workflow=wf,
            task="Validate cross-document consistency",
        )

        created_exc_ids = val_out.result.get("created_exception_ids", [])
        discrepancies_found = int(val_out.result.get("discrepancies_found", 0))
        wf.context_snapshot = {
            "documents_count": doc_out.result.get("documents_count", 0),
            "discrepancies_found": discrepancies_found,
            "created_exception_ids": created_exc_ids,
        }
        if created_exc_ids:
            wf.exception_id = uuid.UUID(created_exc_ids[0])
            transition_workflow(wf, WorkflowState.EXCEPTION_CREATED, "Discrepancy exception(s) created")
        elif discrepancies_found == 0:
            transition_workflow(wf, WorkflowState.RESOLVED, "No discrepancies detected")
        else:
            transition_workflow(wf, WorkflowState.EXCEPTION_CREATED, "Existing open discrepancy confirmed")

        db.commit()
        db.refresh(wf)
        return wf


def get_workflow_for_org(
    db: Session, *, workflow_id: uuid.UUID, organization_id: uuid.UUID
) -> Workflow:
    wf = db.scalar(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.organization_id == organization_id)
    )
    if wf is None:
        raise NotFoundError("Workflow not found")
    return wf


def list_workflows(
    db: Session, *, organization_id: uuid.UUID, shipment_id: uuid.UUID | None = None, page: int = 1, page_size: int = 20
) -> tuple[list[Workflow], int]:
    filters = [Workflow.organization_id == organization_id]
    if shipment_id is not None:
        filters.append(Workflow.shipment_id == shipment_id)
    total = db.scalar(select(func.count(Workflow.id)).where(*filters)) or 0
    items = db.scalars(
        select(Workflow).where(*filters).order_by(Workflow.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), int(total)


def list_agent_runs(
    db: Session, *, organization_id: uuid.UUID, workflow_id: uuid.UUID | None = None, page: int = 1, page_size: int = 25
) -> tuple[list[AgentRun], int]:
    filters = [AgentRun.organization_id == organization_id]
    if workflow_id is not None:
        filters.append(AgentRun.workflow_id == workflow_id)
    total = db.scalar(select(func.count(AgentRun.id)).where(*filters)) or 0
    items = db.scalars(
        select(AgentRun).where(*filters).order_by(AgentRun.started_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), int(total)


def get_agent_run_for_org(
    db: Session, *, run_id: uuid.UUID, organization_id: uuid.UUID
) -> AgentRun:
    run = db.scalar(
        select(AgentRun).where(AgentRun.id == run_id, AgentRun.organization_id == organization_id)
    )
    if run is None:
        raise NotFoundError("Agent run not found")
    return run
