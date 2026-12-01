"""Add action execution tracking fields to corrective_actions.

Revision ID: 0011_action_execution
Revises: 0010_enterprise_policies
Create Date: 2026-12-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_action_execution"
down_revision: Union[str, Sequence[str], None] = "0010_enterprise_policies"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("corrective_actions", sa.Column("assigned_agent", sa.String(length=64), nullable=True))
    op.add_column(
        "corrective_actions",
        sa.Column("execution_status", sa.String(length=32), nullable=False, server_default="not_executed"),
    )
    op.add_column("corrective_actions", sa.Column("approval_reference", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "corrective_actions",
        sa.Column("input_evidence", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "corrective_actions",
        sa.Column("output_evidence", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "corrective_actions",
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("corrective_actions", sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("corrective_actions", sa.Column("error_details", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("corrective_actions") as batch_op:
        batch_op.drop_column("error_details")
        batch_op.drop_column("executed_at")
        batch_op.drop_column("is_simulated")
        batch_op.drop_column("output_evidence")
        batch_op.drop_column("input_evidence")
        batch_op.drop_column("approval_reference")
        batch_op.drop_column("execution_status")
        batch_op.drop_column("assigned_agent")
