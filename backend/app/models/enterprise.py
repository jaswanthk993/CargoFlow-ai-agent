"""Enterprise automation policy ORM model."""

import uuid

from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin

DEFAULT_WORKFLOW_STEPS = [
    "intake_validation",
    "investigation",
    "resolution_planning",
    "human_approval",
    "action_execution",
    "verification",
]


class AutomationPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Organization-scoped configurable automation & validation thresholds."""

    __tablename__ = "automation_policies"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    delay_threshold_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    quantity_tolerance_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weight_tolerance_pct: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    sla_target_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    auto_investigate_on_exception: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_human_approval_for_plans: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_human_approval_for_comms: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    custom_workflow_steps: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: list(DEFAULT_WORKFLOW_STEPS),
    )
