"""Pydantic schemas for workflows and agent execution telemetry."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class StartDiscrepancyWorkflowRequest(BaseModel):
    shipment_id: uuid.UUID
    force_new: bool = False


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    shipment_id: uuid.UUID
    exception_id: uuid.UUID | None
    workflow_type: str
    current_state: str
    state_history: list[dict[str, Any]]
    context_snapshot: dict[str, Any]
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class WorkflowListResponse(BaseModel):
    items: list[WorkflowResponse]
    total: int
    page: int
    page_size: int


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    agent_name: str
    workflow_id: uuid.UUID | None
    shipment_id: uuid.UUID
    exception_id: uuid.UUID | None
    task: str
    input_reference: dict[str, Any]
    output_reference: dict[str, Any]
    tool_calls: list[dict[str, Any]]
    evidence_ids: list[str]
    status: str
    model_name: str | None
    prompt_version: str | None
    started_at: datetime
    completed_at: datetime | None
    error_message: str | None


class AgentRunListResponse(BaseModel):
    items: list[AgentRunResponse]
    total: int
    page: int
    page_size: int
