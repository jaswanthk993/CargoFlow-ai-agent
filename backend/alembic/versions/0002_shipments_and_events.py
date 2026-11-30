"""Add shipments and shipment_events tables.

Revision ID: 0002_shipments_and_events
Revises: 0001_initial_auth_and_audit
Create Date: 2026-11-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_shipments_and_events"
down_revision: Union[str, Sequence[str], None] = "0001_initial_auth_and_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "shipments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("shipment_reference", sa.String(length=100), nullable=False),
        sa.Column("customer_reference", sa.String(length=100), nullable=True),
        sa.Column("origin", sa.String(length=200), nullable=False),
        sa.Column("destination", sa.String(length=200), nullable=False),
        sa.Column("carrier_name", sa.String(length=150), nullable=True),
        sa.Column("transport_mode", sa.String(length=32), nullable=False),
        sa.Column("expected_departure", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expected_arrival", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_departure", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_arrival", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "shipment_reference", name="uq_shipments_org_ref"),
    )
    op.create_index("ix_shipments_organization_id", "shipments", ["organization_id"], unique=False)
    op.create_index("ix_shipments_org_status", "shipments", ["organization_id", "status"], unique=False)
    op.create_index("ix_shipments_reference", "shipments", ["shipment_reference"], unique=False)

    op.create_table(
        "shipment_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "shipment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("event_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_shipment_events_shipment_time", "shipment_events", ["shipment_id", "event_time"], unique=False)
    op.create_index("ix_shipment_events_org_created", "shipment_events", ["organization_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_shipment_events_org_created", table_name="shipment_events")
    op.drop_index("ix_shipment_events_shipment_time", table_name="shipment_events")
    op.drop_table("shipment_events")

    op.drop_index("ix_shipments_reference", table_name="shipments")
    op.drop_index("ix_shipments_org_status", table_name="shipments")
    op.drop_index("ix_shipments_organization_id", table_name="shipments")
    op.drop_table("shipments")
