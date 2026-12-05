"""Add revoked_tokens table for server-side logout invalidation

Revision ID: n14a6b7c8d9e
Revises: m13f5g6h7i8j
Create Date: 2026-11-28 15:10:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from app.db.custom_types import GUID

# revision identifiers, used by Alembic.
revision: str = "n14a6b7c8d9e"
down_revision: Union[str, None] = "m13f5g6h7i8j"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "revoked_tokens",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_revoked_tokens_jti"),
        "revoked_tokens",
        ["jti"],
        unique=True,
    )
    op.create_index(
        op.f("ix_revoked_tokens_expires_at"),
        "revoked_tokens",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_revoked_tokens_expires_at"), table_name="revoked_tokens")
    op.drop_index(op.f("ix_revoked_tokens_jti"), table_name="revoked_tokens")
    op.drop_table("revoked_tokens")
