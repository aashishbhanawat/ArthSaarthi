"""Add asset_financial_statements table for user-uploaded Screener/Trendlyne Excel data

Revision ID: o15b7c8d9e0f
Revises: n14a6b7c8d9e
Create Date: 2026-12-08 11:20:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from app.db.custom_types import GUID

# revision identifiers, used by Alembic.
revision: str = "o15b7c8d9e0f"
down_revision: Union[str, None] = "n14a6b7c8d9e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "asset_financial_statements",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("asset_id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("period_type", sa.String(length=32), nullable=False),
        sa.Column("period_end_date", sa.Date(), nullable=False),
        sa.Column("statement_type", sa.String(length=32), nullable=False),
        sa.Column("data_json", sa.JSON(), nullable=False),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "asset_id",
            "user_id",
            "source",
            "period_type",
            "period_end_date",
            "statement_type",
            name="uq_asset_fin_stmt_user_period",
        ),
    )
    op.create_index(
        op.f("ix_asset_financial_statements_asset_id"),
        "asset_financial_statements",
        ["asset_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_asset_financial_statements_user_id"),
        "asset_financial_statements",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_asset_financial_statements_user_id"),
        table_name="asset_financial_statements",
    )
    op.drop_index(
        op.f("ix_asset_financial_statements_asset_id"),
        table_name="asset_financial_statements",
    )
    op.drop_table("asset_financial_statements")
