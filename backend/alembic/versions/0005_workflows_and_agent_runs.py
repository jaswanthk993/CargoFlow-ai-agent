"""Add workflows and agent_runs tables.

Revision ID: 0005_workflows_and_agent_runs
Revises: 0004_exceptions
Create Date: 2026-11-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_workflows_and_agent_runs"
down_revision: Union[str, Sequence[str], None] = "0004_exceptions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workflows",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "shipment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "exception_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("exceptions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("workflow_type", sa.String(length=64), nullable=False),
        sa.Column("current_state", sa.String(length=48), nullable=False),
        sa.Column("state_history", sa.JSON(), nullable=False),
        sa.Column("context_snapshot", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workflows_org_state", "workflows", ["organization_id", "current_state"], unique=False)
    op.create_index("ix_workflows_shipment", "workflows", ["shipment_id"], unique=False)

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_name", sa.String(length=64), nullable=False),
        sa.Column(
            "workflow_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workflows.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "shipment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "exception_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("exceptions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("task", sa.String(length=255), nullable=False),
        sa.Column("input_reference", sa.JSON(), nullable=False),
        sa.Column("output_reference", sa.JSON(), nullable=False),
        sa.Column("tool_calls", sa.JSON(), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=True),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index("ix_agent_runs_org_started", "agent_runs", ["organization_id", "started_at"], unique=False)
    op.create_index("ix_agent_runs_workflow", "agent_runs", ["workflow_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_agent_runs_workflow", table_name="agent_runs")
    op.drop_index("ix_agent_runs_org_started", table_name="agent_runs")
    op.drop_table("agent_runs")

    op.drop_index("ix_workflows_shipment", table_name="workflows")
    op.drop_index("ix_workflows_org_state", table_name="workflows")
    op.drop_table("workflows")
