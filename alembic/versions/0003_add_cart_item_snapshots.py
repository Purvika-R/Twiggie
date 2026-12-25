"""add dish snapshot columns to cart_items

Revision ID: 0003_add_cart_item_snapshots
Revises: 0002_add_confirmation_specifications
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_add_cart_item_snapshots"
down_revision = "0002_add_confirmation_specifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cart_items",
        sa.Column("dish_name", sa.String(length=160), nullable=False, server_default=""),
    )
    op.add_column(
        "cart_items",
        sa.Column("unit_price", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "cart_items",
        sa.Column("prep_minutes", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("cart_items", "prep_minutes")
    op.drop_column("cart_items", "unit_price")
    op.drop_column("cart_items", "dish_name")
