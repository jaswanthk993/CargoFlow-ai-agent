"""Pydantic schemas for validation discrepancies and shipment exceptions."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExceptionCategory(str, Enum):
    SHIPMENT_DELAY = "shipment_delay"
    ETA_CHANGE = "eta_change"
    MISSING_DOCUMENT = "missing_document"
    DOCUMENT_DISCREPANCY = "document_discrepancy"
    QUANTITY_MISMATCH = "quantity_mismatch"
    WEIGHT_MISMATCH = "weight_mismatch"
    SHIPMENT_REFERENCE_MISMATCH = "shipment_reference_mismatch"
    CUSTOMS_DOCUMENTATION_ISSUE = "customs_documentation_issue"
    INCOMPLETE_SHIPMENT_INFORMATION = "incomplete_shipment_information"


class ExceptionSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExceptionStatus(str, Enum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    PLAN_PENDING = "plan_pending"
    IN_PROGRESS = "in_progress"
    VERIFICATION_PENDING = "verification_pending"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ExceptionCreate(BaseModel):
    """Manual exception creation schema."""

    shipment_id: uuid.UUID
    exception_type: ExceptionCategory
    severity: ExceptionSeverity = ExceptionSeverity.MEDIUM
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3)
    recommended_next_action: str | None = None
    supporting_evidence: list[dict[str, Any]] = Field(default_factory=list)


class ExceptionUpdate(BaseModel):
    """Permitted update fields for an exception (resolution requires Verification Agent)."""

    severity: ExceptionSeverity | None = None
    description: str | None = None
    recommended_next_action: str | None = None
    status: ExceptionStatus | None = None


class ExceptionResponse(BaseModel):
    """Response schema for a shipment exception."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shipment_id: uuid.UUID
    organization_id: uuid.UUID
    exception_type: str
    severity: str
    title: str
    description: str
    status: str
    supporting_evidence: list[dict[str, Any]]
    recommended_next_action: str | None
    detected_at: datetime
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ExceptionListResponse(BaseModel):
    """Paginated exception list response."""

    items: list[ExceptionResponse]
    total: int
    page: int
    page_size: int


class DiscrepancyItem(BaseModel):
    """Deterministic validation discrepancy output."""

    exception_type: ExceptionCategory
    severity: ExceptionSeverity
    title: str
    description: str
    recommended_next_action: str
    supporting_evidence: list[dict[str, Any]] = Field(default_factory=list)


class ValidationReportResponse(BaseModel):
    """Summary returned when validating documents for a shipment."""

    shipment_id: uuid.UUID
    documents_checked: int
    discrepancies_found: int
    discrepancies: list[DiscrepancyItem]
    created_exceptions: list[ExceptionResponse]
