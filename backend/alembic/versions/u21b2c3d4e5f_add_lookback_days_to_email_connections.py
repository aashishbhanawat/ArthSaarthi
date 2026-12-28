"""Add lookback_days column to email_connections

Revision ID: u21b2c3d4e5f
Revises: t20a1b2c3d4e
Create Date: 2026-12-23 11:26:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "u21b2c3d4e5f"
down_revision: Union[str, None] = "t20a1b2c3d4e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "email_connections",
        sa.Column("lookback_days", sa.Integer(), server_default="30", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("email_connections", "lookback_days")
