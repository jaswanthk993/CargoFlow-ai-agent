"""Verification Agent enforcing evidence-gated exception resolution."""

from typing import Any
import uuid

from sqlalchemy import select

from app.agents.base_agent import AgentInput, AgentOutput, BaseAgent
from app.core.database import utc_now
from app.models.document import Document
from app.models.resolution import CorrectiveAction, ResolutionPlan
from app.models.shipment import ShipmentEvent
from app.services import exception_service, shipment_service, validation_service
from app.tools.base_tool import BaseTool, ToolContext, ToolRegistry


class EvaluateResolutionCriteriaTool(BaseTool):
    name = "evaluate_resolution_criteria"
    description = "Re-evaluate updated shipment documents, corrective actions, and approvals against exception criteria."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        shipment_id = uuid.UUID(str(kwargs["shipment_id"]))
        exception_id = uuid.UUID(str(kwargs["exception_id"]))

        ship = shipment_service.get_shipment_for_org(
            ctx.db, shipment_id=shipment_id, organization_id=ctx.organization_id
        )
        exc = exception_service.get_exception_for_org(
            ctx.db, exception_id=exception_id, organization_id=ctx.organization_id
        )
        if exc.shipment_id != ship.id:
            from app.core.exceptions import ConflictError

            raise ConflictError("Exception does not belong to the specified shipment.")

        criteria_evaluated: list[str] = []
        criteria_passed: list[str] = []
        criteria_failed: list[str] = []
        remaining_discrepancies: list[str] = []
        evidence_references: list[str] = []
        incomplete_count = 0

        # Criterion 1: Resolution plan exists and is approved
        criteria_evaluated.append("resolution_plan_approved")
        plans = ctx.db.scalars(
            select(ResolutionPlan)
            .where(
                ResolutionPlan.exception_id == exc.id,
                ResolutionPlan.organization_id == ctx.organization_id,
            )
            .order_by(ResolutionPlan.plan_version.desc())
        ).all()
        if not plans:
            criteria_failed.append("resolution_plan_approved")
            remaining_discrepancies.append("An approved resolution plan is required before closure")
        elif plans[0].approval_status != "approved":
            criteria_failed.append("resolution_plan_approved")
            remaining_discrepancies.append(f"Resolution plan v{plans[0].plan_version} awaits approval")
        else:
            criteria_passed.append("resolution_plan_approved")

        # Criterion 2: Corrective actions exist, at least one completed, none incomplete
        criteria_evaluated.append("corrective_actions_completed")
        actions = ctx.db.scalars(
            select(CorrectiveAction).where(
                CorrectiveAction.exception_id == exc.id,
                CorrectiveAction.organization_id == ctx.organization_id,
            )
        ).all()
        incomplete = [a for a in actions if a.status not in {"completed", "cancelled"}]
        completed_actions = [a for a in actions if a.status == "completed"]
        incomplete_count = len(incomplete)
        if not actions:
            criteria_failed.append("corrective_actions_completed")
            remaining_discrepancies.append("At least one approved & completed corrective action is required")
        elif incomplete:
            criteria_failed.append("corrective_actions_completed")
            remaining_discrepancies.extend(
                [f"Incomplete action: {a.title} ({a.status})" for a in incomplete]
            )
        elif not completed_actions:
            criteria_failed.append("corrective_actions_completed")
            remaining_discrepancies.append(
                "At least one corrective action must be completed (cancelling all actions does not resolve an exception)"
            )
        else:
            criteria_passed.append("corrective_actions_completed")

        # Criterion 3: Supporting evidence exists and belongs to the same shipment/org
        criteria_evaluated.append("completion_evidence_verified")
        actions_with_evidence = [
            a for a in completed_actions if len(a.completion_evidence or []) > 0
        ]
        invalid_doc_refs: list[str] = []
        for act in actions_with_evidence:
            for item in act.completion_evidence or []:
                doc_id_raw = item.get("document_id")
                if doc_id_raw:
                    try:
                        doc_uuid = uuid.UUID(str(doc_id_raw))
                        doc = ctx.db.scalar(
                            select(Document).where(
                                Document.id == doc_uuid,
                                Document.organization_id == ctx.organization_id,
                                Document.shipment_id == ship.id,
                            )
                        )
                        if doc is None:
                            invalid_doc_refs.append(str(doc_id_raw))
                        else:
                            evidence_references.append(f"doc:{doc.id}")
                    except ValueError:
                        invalid_doc_refs.append(str(doc_id_raw))
                elif item.get("note"):
                    evidence_references.append(f"action:{act.id}")

        if not actions_with_evidence:
            criteria_failed.append("completion_evidence_verified")
            remaining_discrepancies.append("Attach supporting evidence to completed corrective actions")
        elif invalid_doc_refs:
            criteria_failed.append("completion_evidence_verified")
            remaining_discrepancies.append(
                f"Attached evidence document(s) not found on shipment {ship.shipment_reference}: {', '.join(invalid_doc_refs)}"
            )
        else:
            criteria_passed.append("completion_evidence_verified")

        # Criterion 4: Re-run deterministic cross-document validation on latest docs
        doc_categories = {
            "quantity_mismatch",
            "weight_mismatch",
            "shipment_reference_mismatch",
            "missing_document",
            "document_discrepancy",
        }
        if exc.exception_type in doc_categories:
            criteria_evaluated.append("cross_document_revalidation_clean")
            _, discrepancies = validation_service.evaluate_shipment_documents(ctx.db, shipment=ship)
            mismatch_types = {
                "quantity_mismatch",
                "weight_mismatch",
                "shipment_reference_mismatch",
            }
            blocking_remaining = [
                d.description
                for d in discrepancies
                if d.exception_type.value == exc.exception_type
                or d.exception_type.value in mismatch_types
            ]
            if blocking_remaining:
                criteria_failed.append("cross_document_revalidation_clean")
                remaining_discrepancies.extend(blocking_remaining)
            else:
                criteria_passed.append("cross_document_revalidation_clean")

        # Criterion 5: Customs hold / delay shipment event verification
        if exc.exception_type == "customs_documentation_issue":
            criteria_evaluated.append("customs_hold_cleared")
            if ship.status == "customs_hold":
                criteria_failed.append("customs_hold_cleared")
                remaining_discrepancies.append("Shipment status is still customs_hold")
            else:
                criteria_passed.append("customs_hold_cleared")

        if exc.exception_type in {"shipment_delay", "eta_change"} and ship.status == "delayed":
            criteria_evaluated.append("post_exception_eta_or_arrival_event")
            post_events = ctx.db.scalars(
                select(ShipmentEvent).where(
                    ShipmentEvent.shipment_id == ship.id,
                    ShipmentEvent.event_time > exc.detected_at,
                    ShipmentEvent.event_type.in_(["eta_updated", "arrived", "delivered", "in_transit"]),
                )
            ).all()
            if not post_events:
                criteria_failed.append("post_exception_eta_or_arrival_event")
                remaining_discrepancies.append(
                    "Record updated ETA confirmation or delivery milestone on shipment timeline"
                )
            else:
                criteria_passed.append("post_exception_eta_or_arrival_event")

        verified = len(criteria_failed) == 0
        if verified:
            reason = "Updated evidence and completed corrective actions satisfy all verification criteria."
        else:
            reason = remaining_discrepancies[0] if remaining_discrepancies else "Verification criteria failed."

        return {
            "verified": verified,
            "verified_at": utc_now().isoformat(),
            "reason": reason,
            "remaining_discrepancies": remaining_discrepancies,
            "incomplete_actions": incomplete_count,
            "human_review_required": not verified,
            "evidence_references": list(dict.fromkeys(evidence_references)),
            "criteria_evaluated": criteria_evaluated,
            "criteria_passed": criteria_passed,
            "criteria_failed": criteria_failed,
        }


class VerificationAgent(BaseAgent):
    name = "verification_agent"
    allowed_tools = {
        "get_shipment_context",
        "get_shipment_documents",
        "get_exception_history",
        "evaluate_resolution_criteria",
    }

    def execute(
        self,
        input_data: AgentInput,
        *,
        tool_registry: ToolRegistry,
        tool_ctx: ToolContext,
        tool_calls_log: list[dict[str, Any]],
    ) -> AgentOutput:
        docs_ctx = tool_registry.execute(
            "get_shipment_documents", tool_ctx, tool_calls_log, shipment_id=input_data.shipment_id
        )
        ver_res = tool_registry.execute(
            "evaluate_resolution_criteria",
            tool_ctx,
            tool_calls_log,
            shipment_id=input_data.shipment_id,
            exception_id=input_data.exception_id,
        )
        evidence_ids = list(
            dict.fromkeys(
                [d["id"] for d in docs_ctx.get("documents", [])]
                + list(ver_res.get("evidence_references", []))
            )
        )
        return AgentOutput(
            status="completed",
            result=ver_res,
            evidence_ids=evidence_ids,
            model_name="deterministic-verification-v1",
            prompt_version="verification-v1",
        )
