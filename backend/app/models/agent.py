"""Workflow and AgentRun ORM models for persistent controlled orchestration."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Workflow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persists workflow state transitions across restarts."""

    __tablename__ = "workflows"
    __table_args__ = (
        Index("ix_workflows_org_state", "organization_id", "current_state"),
        Index("ix_workflows_shipment", "shipment_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
    )
    exception_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("exceptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    workflow_type: Mapped[str] = mapped_column(String(64), nullable=False, default="discrepancy")
    current_state: Mapped[str] = mapped_column(String(48), nullable=False, default="CREATED")
    state_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    context_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class AgentRun(UUIDPrimaryKeyMixin, Base):
    """Records every individual AI agent execution, tool calls, and output references."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("ix_agent_runs_org_started", "organization_id", "started_at"),
        Index("ix_agent_runs_workflow", "workflow_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workflows.id", ondelete="SET NULL"),
        nullable=True,
    )
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
    )
    exception_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("exceptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    task: Mapped[str] = mapped_column(String(255), nullable=False)
    input_reference: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_reference: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
