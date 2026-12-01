"""Pydantic schemas for shipments, timeline events, and dashboard summaries."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TransportMode(str, Enum):
    OCEAN = "ocean"
    AIR = "air"
    ROAD = "road"
    RAIL = "rail"


class ShipmentStatus(str, Enum):
    PLANNED = "planned"
    IN_TRANSIT = "in_transit"
    DELAYED = "delayed"
    CUSTOMS_HOLD = "customs_hold"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class ShipmentCreate(BaseModel):
    """Request schema for creating a shipment."""

    shipment_reference: str = Field(min_length=2, max_length=100)
    customer_reference: str | None = Field(default=None, max_length=100)
    origin: str = Field(min_length=2, max_length=200)
    destination: str = Field(min_length=2, max_length=200)
    carrier_name: str | None = Field(default=None, max_length=150)
    transport_mode: TransportMode = TransportMode.OCEAN
    expected_departure: datetime | None = None
    expected_arrival: datetime | None = None
    status: ShipmentStatus = ShipmentStatus.PLANNED


class ShipmentUpdate(BaseModel):
    """Partial update schema for shipment details."""

    customer_reference: str | None = Field(default=None, max_length=100)
    origin: str | None = Field(default=None, min_length=2, max_length=200)
    destination: str | None = Field(default=None, min_length=2, max_length=200)
    carrier_name: str | None = Field(default=None, max_length=150)
    transport_mode: TransportMode | None = None
    expected_departure: datetime | None = None
    expected_arrival: datetime | None = None
    actual_departure: datetime | None = None
    actual_arrival: datetime | None = None
    status: ShipmentStatus | None = None


class ShipmentResponse(BaseModel):
    """Response schema for a single shipment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    shipment_reference: str
    customer_reference: str | None
    origin: str
    destination: str
    carrier_name: str | None
    transport_mode: str
    expected_departure: datetime | None
    expected_arrival: datetime | None
    actual_departure: datetime | None
    actual_arrival: datetime | None
    status: str
    created_at: datetime
    updated_at: datetime


class ShipmentListResponse(BaseModel):
    """Paginated shipment list response."""

    items: list[ShipmentResponse]
    total: int
    page: int
    page_size: int


class ShipmentEventCreate(BaseModel):
    """Create a milestone, tracking, or simulated delay event for a shipment."""

    event_type: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    location: str | None = Field(default=None, max_length=200)
    event_time: datetime | None = None
    source: str = Field(default="user", max_length=32)
    new_expected_arrival: datetime | None = None
    new_status: ShipmentStatus | None = None
    event_metadata: dict[str, Any] = Field(default_factory=dict)


class ShipmentEventResponse(BaseModel):
    """Shipment timeline event response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shipment_id: uuid.UUID
    organization_id: uuid.UUID
    event_type: str
    title: str
    description: str | None
    location: str | None
    event_time: datetime
    source: str
    event_metadata: dict[str, Any]
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    """KPI summary returned for the operations dashboard."""

    total_shipments: int
    active_shipments: int
    delayed_shipments: int
    delivered_shipments: int
    open_exceptions: int
    critical_exceptions: int
    pending_approvals: int
    resolved_exceptions_recent: int


class ActivityFeedItem(BaseModel):
    """Operational activity feed item sourced from audit events."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_type: str
    actor_id: str
    event_type: str
    entity_type: str
    entity_id: str
    event_payload: dict[str, Any]
    created_at: datetime


class CategoryCount(BaseModel):
    category: str
    count: int


class FinancialImpactSummary(BaseModel):
    measured_invoice_exposure_usd: float | None = None
    estimated_potential_loss_usd: float | None = None
    estimated_savings_usd: float | None = None
    has_measured_values: bool = False
    basis_note: str


class OperationalAnalyticsResponse(BaseModel):
    """Phase 2 & Hackathon operational intelligence analytics breakdown."""

    exceptions_by_severity: dict[str, int]
    exceptions_by_status: dict[str, int]
    exceptions_by_category: list[CategoryCount]
    agent_runs_total: int
    agent_runs_succeeded: int
    agent_runs_failed: int
    avg_agent_latency_ms: float
    corrective_actions_total: int
    corrective_actions_completed: int
    corrective_action_completion_rate: float
    approvals_total: int
    approvals_pending: int
    approvals_approved: int
    approvals_rejected: int
    avg_resolution_hours: float | None = None
    failed_verification_attempts: int = 0
    resolution_success_rate: float = 0.0
    document_discrepancy_rate: float = 0.0
    human_intervention_rate: float = 0.0
    financial_impact: FinancialImpactSummary | None = None
