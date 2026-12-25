"""add specifications column to order_confirmations

Revision ID: 0002_add_confirmation_specifications
Revises: 0001_initial_schema
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_add_confirmation_specifications"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "order_confirmations",
        sa.Column("specifications", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("order_confirmations", "specifications")
