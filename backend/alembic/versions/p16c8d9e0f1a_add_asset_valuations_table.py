"""Add asset_valuations table for saved user valuation theses and assumptions

Revision ID: p16c8d9e0f1a
Revises: o15b7c8d9e0f
Create Date: 2026-12-13 14:30:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from app.db.custom_types import GUID

revision: str = "p16c8d9e0f1a"
down_revision: Union[str, None] = "o15b7c8d9e0f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "asset_valuations",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("asset_id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("playbook_override", sa.String(length=64), nullable=True),
        sa.Column("scenarios_json", sa.JSON(), nullable=True),
        sa.Column("sotp_json", sa.JSON(), nullable=True),
        sa.Column("target_buy_price", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("margin_of_safety_pct", sa.Float(), nullable=True),
        sa.Column("thesis_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "user_id", name="uq_asset_valuation_user"),
    )
    op.create_index(
        op.f("ix_asset_valuations_asset_id"),
        "asset_valuations",
        ["asset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_asset_valuations_user_id"),
        "asset_valuations",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_asset_valuations_user_id"), table_name="asset_valuations")
    op.drop_index(op.f("ix_asset_valuations_asset_id"), table_name="asset_valuations")
    op.drop_table("asset_valuations")
