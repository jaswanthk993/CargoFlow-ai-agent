"""Operational agents for document intelligence, validation, and monitoring."""

from typing import Any

from app.agents.base_agent import AgentInput, AgentOutput, BaseAgent
from app.tools.base_tool import ToolContext, ToolRegistry


class DocumentIntelligenceAgent(BaseAgent):
    name = "document_intelligence_agent"
    allowed_tools = {"get_shipment_documents", "process_document"}

    def execute(
        self,
        input_data: AgentInput,
        *,
        tool_registry: ToolRegistry,
        tool_ctx: ToolContext,
        tool_calls_log: list[dict[str, Any]],
    ) -> AgentOutput:
        docs_res = tool_registry.execute(
            "get_shipment_documents",
            tool_ctx,
            tool_calls_log,
            shipment_id=input_data.shipment_id,
        )
        processed_ids: list[str] = []
        warnings: list[str] = []
        for doc in docs_res["documents"]:
            if doc["processing_status"] in {"pending", "failed"}:
                proc = tool_registry.execute(
                    "process_document", tool_ctx, tool_calls_log, document_id=doc["id"]
                )
                processed_ids.append(proc["document_id"])
                if proc["processing_status"] == "failed":
                    warnings.append(f"Document {doc['filename']} failed extraction.")
            else:
                processed_ids.append(doc["id"])

        return AgentOutput(
            status="completed",
            result={"documents_count": len(docs_res["documents"]), "processed_ids": processed_ids},
            evidence_ids=processed_ids,
            warnings=warnings,
            model_name="deterministic+ai_provider",
            prompt_version="doc-extract-v1",
        )


class ValidationAgent(BaseAgent):
    name = "validation_agent"
    allowed_tools = {"get_shipment_documents", "run_document_validation"}

    def execute(
        self,
        input_data: AgentInput,
        *,
        tool_registry: ToolRegistry,
        tool_ctx: ToolContext,
        tool_calls_log: list[dict[str, Any]],
    ) -> AgentOutput:
        docs_res = tool_registry.execute(
            "get_shipment_documents", tool_ctx, tool_calls_log, shipment_id=input_data.shipment_id
        )
        val_res = tool_registry.execute(
            "run_document_validation", tool_ctx, tool_calls_log, shipment_id=input_data.shipment_id
        )
        evidence_ids = [
            f["evidence_id"]
            for doc in docs_res["documents"]
            for f in doc.get("fields", [])
        ]
        return AgentOutput(
            status="completed",
            result=val_res,
            evidence_ids=evidence_ids,
            model_name="deterministic-python-v1",
            prompt_version="validation-rules-v1",
        )


class MonitoringAgent(BaseAgent):
    name = "monitoring_agent"
    allowed_tools = {"get_shipment_context", "run_shipment_monitoring"}

    def execute(
        self,
        input_data: AgentInput,
        *,
        tool_registry: ToolRegistry,
        tool_ctx: ToolContext,
        tool_calls_log: list[dict[str, Any]],
    ) -> AgentOutput:
        ctx_res = tool_registry.execute(
            "get_shipment_context", tool_ctx, tool_calls_log, shipment_id=input_data.shipment_id
        )
        mon_res = tool_registry.execute(
            "run_shipment_monitoring", tool_ctx, tool_calls_log, shipment_id=input_data.shipment_id
        )
        ev_ids = [f"event-{e['id'][:8]}" for e in ctx_res.get("events", [])]
        return AgentOutput(
            status="completed",
            result=mon_res,
            evidence_ids=ev_ids,
            model_name="deterministic-monitoring-v1",
            prompt_version="monitoring-v1",
        )
