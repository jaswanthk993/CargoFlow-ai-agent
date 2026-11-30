"""Shipment and ShipmentEvent ORM models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Shipment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a freight shipment tracked within an organization."""

    __tablename__ = "shipments"
    __table_args__ = (
        UniqueConstraint("organization_id", "shipment_reference", name="uq_shipments_org_ref"),
        Index("ix_shipments_org_status", "organization_id", "status"),
        Index("ix_shipments_reference", "shipment_reference"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shipment_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    customer_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    origin: Mapped[str] = mapped_column(String(200), nullable=False)
    destination: Mapped[str] = mapped_column(String(200), nullable=False)
    carrier_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    transport_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="ocean")
    expected_departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expected_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="planned")

    events = relationship(
        "ShipmentEvent",
        back_populates="shipment",
        cascade="all, delete-orphan",
        order_by="ShipmentEvent.event_time.desc()",
    )


class ShipmentEvent(UUIDPrimaryKeyMixin, Base):
    """Milestone, tracking, or simulated delay event attached to a shipment timeline."""

    __tablename__ = "shipment_events"
    __table_args__ = (
        Index("ix_shipment_events_shipment_time", "shipment_id", "event_time"),
        Index("ix_shipment_events_org_created", "organization_id", "created_at"),
    )

    shipment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="user")
    event_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    shipment = relationship("Shipment", back_populates="events")
