"""Add investigations, resolution_plans, corrective_actions, communication_drafts, and approvals.

Revision ID: 0006_investigation_resolutions
Revises: 0005_workflows_and_agent_runs
Create Date: 2026-11-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_investigation_resolutions"
down_revision: Union[str, Sequence[str], None] = "0005_workflows_and_agent_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exception_id", sa.Uuid(as_uuid=True), sa.ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("confirmed_facts", sa.JSON(), nullable=False),
        sa.Column("hypotheses", sa.JSON(), nullable=False),
        sa.Column("missing_information", sa.JSON(), nullable=False),
        sa.Column("evidence_references", sa.JSON(), nullable=False),
        sa.Column("recommended_next_action", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_investigations_exception", "investigations", ["exception_id", "created_at"], unique=False)

    op.create_table(
        "resolution_plans",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exception_id", sa.Uuid(as_uuid=True), sa.ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("recommended_actions", sa.JSON(), nullable=False),
        sa.Column("verification_criteria", sa.JSON(), nullable=False),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_resolution_plans_exception", "resolution_plans", ["exception_id", "plan_version"], unique=False)

    op.create_table(
        "corrective_actions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exception_id", sa.Uuid(as_uuid=True), sa.ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resolution_plan_id", sa.Uuid(as_uuid=True), sa.ForeignKey("resolution_plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("assigned_to", sa.String(length=150), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("completion_evidence", sa.JSON(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_corrective_actions_org_status", "corrective_actions", ["organization_id", "status"], unique=False)
    op.create_index("ix_corrective_actions_exception", "corrective_actions", ["exception_id"], unique=False)

    op.create_table(
        "communication_drafts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exception_id", sa.Uuid(as_uuid=True), sa.ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("shipment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=False),
        sa.Column("recipient", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("edited_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_comm_drafts_exception", "communication_drafts", ["exception_id"], unique=False)

    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_id", sa.Uuid(as_uuid=True), sa.ForeignKey("workflows.id", ondelete="SET NULL"), nullable=True),
        sa.Column("exception_id", sa.Uuid(as_uuid=True), sa.ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resolution_plan_id", sa.Uuid(as_uuid=True), sa.ForeignKey("resolution_plans.id", ondelete="CASCADE"), nullable=True),
        sa.Column("communication_draft_id", sa.Uuid(as_uuid=True), sa.ForeignKey("communication_drafts.id", ondelete="CASCADE"), nullable=True),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.String(length=128), nullable=False),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_approvals_org_status", "approvals", ["organization_id", "status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_approvals_org_status", table_name="approvals")
    op.drop_table("approvals")

    op.drop_index("ix_comm_drafts_exception", table_name="communication_drafts")
    op.drop_table("communication_drafts")

    op.drop_index("ix_corrective_actions_exception", table_name="corrective_actions")
    op.drop_index("ix_corrective_actions_org_status", table_name="corrective_actions")
    op.drop_table("corrective_actions")

    op.drop_index("ix_resolution_plans_exception", table_name="resolution_plans")
    op.drop_table("resolution_plans")

    op.drop_index("ix_investigations_exception", table_name="investigations")
    op.drop_table("investigations")
