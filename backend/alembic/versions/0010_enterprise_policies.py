"""Add automation_policies table for enterprise customer-specific policies.

Revision ID: 0010_enterprise_policies
Revises: 0009_integrations_and_webhooks
Create Date: 2026-12-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_enterprise_policies"
down_revision: Union[str, Sequence[str], None] = "0009_integrations_and_webhooks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "automation_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("delay_threshold_days", sa.Integer(), nullable=False, server_default="14"),
        sa.Column("quantity_tolerance_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("weight_tolerance_pct", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("sla_target_hours", sa.Integer(), nullable=False, server_default="48"),
        sa.Column("auto_investigate_on_exception", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("require_human_approval_for_plans", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("require_human_approval_for_comms", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("custom_workflow_steps", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("automation_policies")
