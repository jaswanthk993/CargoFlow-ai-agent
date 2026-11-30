"""Add exceptions table.

Revision ID: 0004_exceptions
Revises: 0003_documents_and_fields
Create Date: 2026-11-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_exceptions"
down_revision: Union[str, Sequence[str], None] = "0003_documents_and_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exceptions",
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
        sa.Column("exception_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False),
        sa.Column("recommended_next_action", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_exceptions_org_status", "exceptions", ["organization_id", "status"], unique=False)
    op.create_index("ix_exceptions_shipment_status", "exceptions", ["shipment_id", "status"], unique=False)
    op.create_index("ix_exceptions_severity", "exceptions", ["severity"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_exceptions_severity", table_name="exceptions")
    op.drop_index("ix_exceptions_shipment_status", table_name="exceptions")
    op.drop_index("ix_exceptions_org_status", table_name="exceptions")
    op.drop_table("exceptions")
