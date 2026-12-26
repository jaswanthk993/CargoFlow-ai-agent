"""Authorized shipment, document, and exception tools for CargoFlow AI agents."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.document import Document
from app.models.exception import ShipmentException
from app.models.shipment import ShipmentEvent
from app.services import document_service, exception_service, shipment_service, validation_service
from app.tools.base_tool import BaseTool, ToolContext, ToolRegistry


class GetShipmentContextTool(BaseTool):
    name = "get_shipment_context"
    description = "Retrieve shipment metadata and recent milestone events for an organization shipment."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        shipment_id = uuid.UUID(str(kwargs["shipment_id"]))
        ship = shipment_service.get_shipment_for_org(
            ctx.db, shipment_id=shipment_id, organization_id=ctx.organization_id
        )
        events = ctx.db.scalars(
            select(ShipmentEvent)
            .where(ShipmentEvent.shipment_id == ship.id)
            .order_by(ShipmentEvent.event_time.desc())
            .limit(10)
        ).all()
        return {
            "shipment": {
                "id": str(ship.id),
                "shipment_reference": ship.shipment_reference,
                "customer_reference": ship.customer_reference,
                "origin": ship.origin,
                "destination": ship.destination,
                "carrier_name": ship.carrier_name,
                "transport_mode": ship.transport_mode,
                "status": ship.status,
                "expected_arrival": ship.expected_arrival.isoformat() if ship.expected_arrival else None,
            },
            "events": [
                {
                    "id": str(e.id),
                    "event_type": e.event_type,
                    "title": e.title,
                    "description": e.description,
                    "location": e.location,
                    "event_time": e.event_time.isoformat(),
                    "source": e.source,
                }
                for e in events
            ],
        }


class GetShipmentDocumentsTool(BaseTool):
    name = "get_shipment_documents"
    description = "Retrieve completed shipping documents and extracted fields with provenance."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        shipment_id = uuid.UUID(str(kwargs["shipment_id"]))
        shipment_service.get_shipment_for_org(
            ctx.db, shipment_id=shipment_id, organization_id=ctx.organization_id
        )
        docs = ctx.db.scalars(
            select(Document)
            .options(joinedload(Document.extracted_fields))
            .execution_options(populate_existing=True)
            .where(
                Document.shipment_id == shipment_id,
                Document.organization_id == ctx.organization_id,
            )
            .order_by(Document.created_at.asc())
        ).unique().all()

        return {
            "documents": [
                {
                    "id": str(d.id),
                    "document_type": d.document_type,
                    "filename": d.original_filename,
                    "processing_status": d.processing_status,
                    "checksum": d.checksum,
                    "created_at": d.created_at.isoformat(),
                    "fields": [
                        {
                            "evidence_id": f"ev-{d.id.hex[:8]}-{f.field_name}",
                            "field_name": f.field_name,
                            "extracted_value": f.extracted_value,
                            "normalized_value": f.normalized_value,
                            "confidence": f.confidence,
                            "page_number": f.page_number,
                            "source_text": f.source_text,
                            "review_status": f.review_status,
                        }
                        for f in d.extracted_fields
                    ],
                }
                for d in docs
            ]
        }


class ProcessDocumentTool(BaseTool):
    name = "process_document"
    description = "Run Document Intelligence extraction on a pending/uploaded document."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        doc_id = uuid.UUID(str(kwargs["document_id"]))
        doc = document_service.get_document_for_org(
            ctx.db, document_id=doc_id, organization_id=ctx.organization_id
        )
        processed = document_service.process_document(ctx.db, document=doc, actor_id=ctx.actor_id)
        return {
            "document_id": str(processed.id),
            "document_type": processed.document_type,
            "processing_status": processed.processing_status,
            "field_count": len(processed.extracted_fields),
        }


class RunDocumentValidationTool(BaseTool):
    name = "run_document_validation"
    description = "Deterministically validate cross-document consistency and persist discrepancy exceptions."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        shipment_id = uuid.UUID(str(kwargs["shipment_id"]))
        ship = shipment_service.get_shipment_for_org(
            ctx.db, shipment_id=shipment_id, organization_id=ctx.organization_id
        )
        checked, discrepancies = validation_service.evaluate_shipment_documents(ctx.db, shipment=ship)
        created = validation_service.persist_discrepancy_exceptions(
            ctx.db,
            shipment=ship,
            discrepancies=discrepancies,
            actor_type="agent",
            actor_id=ctx.actor_id,
        )
        ctx.db.commit()
        return {
            "documents_checked": checked,
            "discrepancies_found": len(discrepancies),
            "created_exception_ids": [str(e.id) for e in created],
        }


class GetExceptionHistoryTool(BaseTool):
    name = "get_exception_history"
    description = "Retrieve target exception and historical shipment exceptions."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        shipment_id = uuid.UUID(str(kwargs["shipment_id"]))
        exc_id = kwargs.get("exception_id")
        target = None
        if exc_id:
            target_exc = exception_service.get_exception_for_org(
                ctx.db, exception_id=uuid.UUID(str(exc_id)), organization_id=ctx.organization_id
            )
            if target_exc.shipment_id != shipment_id:
                from app.core.exceptions import ConflictError

                raise ConflictError("Exception does not belong to the specified shipment.")
            target = {
                "id": str(target_exc.id),
                "exception_type": target_exc.exception_type,
                "severity": target_exc.severity,
                "title": target_exc.title,
                "description": target_exc.description,
                "status": target_exc.status,
                "supporting_evidence": target_exc.supporting_evidence,
            }

        history = ctx.db.scalars(
            select(ShipmentException)
            .where(
                ShipmentException.shipment_id == shipment_id,
                ShipmentException.organization_id == ctx.organization_id,
            )
            .order_by(ShipmentException.detected_at.desc())
        ).all()
        return {
            "target_exception": target,
            "history": [
                {
                    "id": str(e.id),
                    "exception_type": e.exception_type,
                    "severity": e.severity,
                    "title": e.title,
                    "status": e.status,
                    "detected_at": e.detected_at.isoformat(),
                }
                for e in history
            ],
        }


class RunShipmentMonitoringTool(BaseTool):
    name = "run_shipment_monitoring"
    description = "Evaluate shipment events and ETAs for delays or holds."

    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        shipment_id = uuid.UUID(str(kwargs["shipment_id"]))
        ship = shipment_service.get_shipment_for_org(
            ctx.db, shipment_id=shipment_id, organization_id=ctx.organization_id
        )
        created = validation_service.monitor_shipment_milestones(
            ctx.db, shipment=ship, actor_id=ctx.actor_id
        )
        return {"created_exception_ids": [str(e.id) for e in created]}


def build_default_tool_registry() -> ToolRegistry:
    """Create the default authorized ToolRegistry."""
    from app.agents.verification_agent import EvaluateResolutionCriteriaTool

    registry = ToolRegistry()
    registry.register(GetShipmentContextTool())
    registry.register(GetShipmentDocumentsTool())
    registry.register(ProcessDocumentTool())
    registry.register(RunDocumentValidationTool())
    registry.register(GetExceptionHistoryTool())
    registry.register(RunShipmentMonitoringTool())
    registry.register(EvaluateResolutionCriteriaTool())
    return registry
