"""Pydantic schemas for investigations, resolution plans, corrective actions, approvals, and comms."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ConfirmedFactSchema(BaseModel):
    statement: str
    evidence_id: str


class HypothesisSchema(BaseModel):
    statement: str
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence_ids: list[str] = Field(default_factory=list)


class InvestigationOutputSchema(BaseModel):
    """Schema-validated output from the Investigation Agent."""

    summary: str
    confirmed_facts: list[ConfirmedFactSchema] = Field(default_factory=list)
    hypotheses: list[HypothesisSchema] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    recommended_next_action: str


class PlannedActionSchema(BaseModel):
    title: str
    description: str
    responsible_stakeholder: str
    priority: str = "high"
    expected_completion_hours: int = 24
    rationale: str = ""
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    alternatives: list[str] = Field(default_factory=list)


class ResolutionPlanOutputSchema(BaseModel):
    """Schema-validated output from the Resolution Planning Agent."""

    summary: str
    recommended_actions: list[PlannedActionSchema] = Field(default_factory=list)
    verification_criteria: list[str] = Field(default_factory=list)
    estimated_financial_exposure: str = "Unknown (insufficient invoice unit-value data)"
    requires_approval: bool = True


class CommunicationOutputSchema(BaseModel):
    """Schema-validated output from the Communication Agent."""

    channel: str
    recipient: str
    subject: str
    body: str


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    exception_id: uuid.UUID
    agent_run_id: uuid.UUID | None
    summary: str
    confirmed_facts: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    missing_information: list[str]
    evidence_references: list[str]
    recommended_next_action: str | None
    created_at: datetime


class ResolutionPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    exception_id: uuid.UUID
    investigation_id: uuid.UUID | None
    plan_version: int
    summary: str
    recommended_actions: list[dict[str, Any]]
    verification_criteria: list[str]
    approval_status: str
    created_at: datetime


class CorrectiveActionStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class CorrectiveActionUpdate(BaseModel):
    assigned_to: str | None = None
    priority: str | None = None
    due_date: datetime | None = None
    status: CorrectiveActionStatus | None = None


class CorrectiveActionEvidenceInput(BaseModel):
    note: str = Field(min_length=2)
    document_id: uuid.UUID | None = None


class CorrectiveActionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    exception_id: uuid.UUID
    resolution_plan_id: uuid.UUID | None
    title: str
    description: str
    assigned_to: str
    priority: str
    due_date: datetime | None
    status: str
    completion_evidence: list[dict[str, Any]]
    completed_at: datetime | None
    assigned_agent: str | None = None
    execution_status: str = "not_executed"
    approval_reference: uuid.UUID | None = None
    input_evidence: list[dict[str, Any]] = Field(default_factory=list)
    output_evidence: list[dict[str, Any]] = Field(default_factory=list)
    is_simulated: bool = False
    executed_at: datetime | None = None
    error_details: str | None = None
    created_at: datetime
    updated_at: datetime


class CommunicationChannel(str, Enum):
    CUSTOMER_EMAIL = "customer_email"
    CARRIER_FOLLOWUP = "carrier_followup"
    INTERNAL_ESCALATION = "internal_escalation"


class CommunicationDraftRequest(BaseModel):
    channel: CommunicationChannel = CommunicationChannel.CUSTOMER_EMAIL
    recipient: EmailStr | None = None


class CommunicationDraftUpdate(BaseModel):
    recipient: EmailStr | None = None
    subject: str | None = Field(default=None, min_length=2, max_length=255)
    body: str | None = Field(default=None, min_length=2)


class CommunicationDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    exception_id: uuid.UUID
    shipment_id: uuid.UUID
    channel: str
    recipient: str
    subject: str
    body: str
    evidence_ids: list[str]
    status: str
    edited_by: uuid.UUID | None
    sent_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ApprovalDecisionRequest(BaseModel):
    comments: str | None = None


class VerificationResultResponse(BaseModel):
    exception_id: uuid.UUID
    verified: bool
    new_status: str
    reason: str
    remaining_discrepancies: list[str]
    incomplete_actions: int
    human_review_required: bool
    verified_at: datetime | None = None
    evidence_references: list[str] = Field(default_factory=list)
    criteria_evaluated: list[str] = Field(default_factory=list)
    criteria_passed: list[str] = Field(default_factory=list)
    criteria_failed: list[str] = Field(default_factory=list)


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    actor_type: str
    actor_id: str
    event_type: str
    entity_type: str
    entity_id: str
    event_payload: dict[str, Any]
    created_at: datetime


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    workflow_id: uuid.UUID | None
    exception_id: uuid.UUID
    resolution_plan_id: uuid.UUID | None
    communication_draft_id: uuid.UUID | None
    action_type: str
    title: str
    summary: str
    requested_by: str
    approved_by: uuid.UUID | None
    status: str
    comments: str | None
    created_at: datetime
    decided_at: datetime | None
