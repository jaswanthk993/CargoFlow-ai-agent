"""Verification Agent enforcing evidence-gated exception resolution."""

from typing import Any
import uuid

from sqlalchemy import select

from app.agents.base_agent import AgentInput, AgentOutput, BaseAgent
from app.models.resolution import CorrectiveAction, ResolutionPlan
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

        # 1. Check resolution plan approval status if plans exist
        plans = ctx.db.scalars(
            select(ResolutionPlan)
            .where(ResolutionPlan.exception_id == exc.id)
            .order_by(ResolutionPlan.plan_version.desc())
        ).all()
        if plans and plans[0].approval_status != "approved":
            return {
                "verified": False,
                "reason": f"Latest resolution plan v{plans[0].plan_version} is '{plans[0].approval_status}', not approved.",
                "remaining_discrepancies": [f"Resolution plan v{plans[0].plan_version} awaits approval"],
                "incomplete_actions": 0,
                "human_review_required": True,
            }

        # 2. Check corrective actions completion & evidence
        actions = ctx.db.scalars(
            select(CorrectiveAction).where(CorrectiveAction.exception_id == exc.id)
        ).all()
        incomplete = [a for a in actions if a.status not in {"completed", "cancelled"}]
        if incomplete:
            return {
                "verified": False,
                "reason": f"{len(incomplete)} corrective action(s) remain incomplete.",
                "remaining_discrepancies": [f"Incomplete action: {a.title} ({a.status})" for a in incomplete],
                "incomplete_actions": len(incomplete),
                "human_review_required": True,
            }

        if not actions:
            return {
                "verified": False,
                "reason": "No completed corrective actions found to verify resolution.",
                "remaining_discrepancies": ["At least one approved & completed corrective action is required"],
                "incomplete_actions": 0,
                "human_review_required": True,
            }

        actions_with_evidence = [a for a in actions if a.status == "completed" and len(a.completion_evidence or []) > 0]
        if not actions_with_evidence:
            return {
                "verified": False,
                "reason": "Completed corrective actions lack attached supporting evidence.",
                "remaining_discrepancies": ["Attach supporting evidence to completed corrective actions"],
                "incomplete_actions": 0,
                "human_review_required": True,
            }

        # 3. Re-evaluate cross-document state for document/quantity/weight/ref exceptions
        doc_categories = {
            "quantity_mismatch",
            "weight_mismatch",
            "shipment_reference_mismatch",
            "missing_document",
            "document_discrepancy",
        }
        if exc.exception_type in doc_categories:
            _, discrepancies = validation_service.evaluate_shipment_documents(ctx.db, shipment=ship)
            matching_remaining = [
                d.description
                for d in discrepancies
                if d.exception_type.value == exc.exception_type
            ]
            if matching_remaining:
                return {
                    "verified": False,
                    "reason": "Re-validation of latest shipment documents still detects the discrepancy.",
                    "remaining_discrepancies": matching_remaining,
                    "incomplete_actions": 0,
                    "human_review_required": True,
                }

        if exc.exception_type == "customs_documentation_issue" and ship.status == "customs_hold":
            return {
                "verified": False,
                "reason": "Shipment remains on customs_hold status.",
                "remaining_discrepancies": ["Shipment status is still customs_hold"],
                "incomplete_actions": 0,
                "human_review_required": True,
            }

        if exc.exception_type in {"shipment_delay", "eta_change"} and ship.status == "delayed":
            from app.models.shipment import ShipmentEvent

            post_events = ctx.db.scalars(
                select(ShipmentEvent).where(
                    ShipmentEvent.shipment_id == ship.id,
                    ShipmentEvent.event_time > exc.detected_at,
                    ShipmentEvent.event_type.in_(["eta_updated", "arrived", "delivered", "in_transit"]),
                )
            ).all()
            if not post_events:
                return {
                    "verified": False,
                    "reason": "Shipment remains delayed without a post-exception ETA confirmation or arrival milestone.",
                    "remaining_discrepancies": [
                        "Record updated ETA confirmation or delivery milestone on shipment timeline"
                    ],
                    "incomplete_actions": 0,
                    "human_review_required": True,
                }

        return {
            "verified": True,
            "reason": "Updated evidence and completed corrective actions satisfy all verification criteria.",
            "remaining_discrepancies": [],
            "incomplete_actions": 0,
            "human_review_required": False,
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
        evidence_ids = [d["id"] for d in docs_ctx.get("documents", [])]
        return AgentOutput(
            status="completed",
            result=ver_res,
            evidence_ids=evidence_ids,
            model_name="deterministic-verification-v1",
            prompt_version="verification-v1",
        )
