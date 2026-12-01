"""Pydantic schemas for enterprise multi-tenant admin, policies, and SLA analytics."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.security import UserRole


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    organization_type: str
    created_at: datetime


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    organization_type: str | None = Field(default=None, min_length=2, max_length=64)


class EnterpriseUserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.COORDINATOR


class EnterpriseUserUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


class AutomationPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    delay_threshold_days: int
    quantity_tolerance_pct: float
    weight_tolerance_pct: float
    sla_target_hours: int
    auto_investigate_on_exception: bool
    require_human_approval_for_plans: bool
    require_human_approval_for_comms: bool
    custom_workflow_steps: list[str]
    updated_at: datetime


class AutomationPolicyUpdate(BaseModel):
    delay_threshold_days: int = Field(default=14, ge=1, le=90)
    quantity_tolerance_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    weight_tolerance_pct: float = Field(default=1.0, ge=0.0, le=50.0)
    sla_target_hours: int = Field(default=48, ge=1, le=720)
    auto_investigate_on_exception: bool = True
    require_human_approval_for_plans: bool = True
    require_human_approval_for_comms: bool = True
    custom_workflow_steps: list[str] | None = None


class EnterpriseAnalyticsResponse(BaseModel):
    sla_target_hours: int
    sla_compliant_count: int
    sla_resolved_total: int
    sla_compliance_rate: float
    open_sla_breaches: int
    shipments_by_mode: dict[str, int]
    total_users: int
    active_users: int
