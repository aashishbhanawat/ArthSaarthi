"""Add Phase 3 management_quality_json and expected_return_json to asset_valuations

Revision ID: v22c3d4e5f6a
Revises: u21b2c3d4e5f
Create Date: 2026-12-29 21:22:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "v22c3d4e5f6a"
down_revision: Union[str, None] = "u21b2c3d4e5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "asset_valuations",
        sa.Column("management_quality_json", sa.JSON(), nullable=True),
    )
    op.add_column(
        "asset_valuations",
        sa.Column("expected_return_json", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("asset_valuations", "expected_return_json")
    op.drop_column("asset_valuations", "management_quality_json")
