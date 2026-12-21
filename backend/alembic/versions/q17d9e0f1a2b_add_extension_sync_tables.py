"""Add user_sync_tokens and extension_sync_watermarks tables for FR7.1.11

Revision ID: q17d9e0f1a2b
Revises: p16c8d9e0f1a
Create Date: 2026-12-14 19:25:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from app.db.custom_types import GUID

revision: str = "q17d9e0f1a2b"
down_revision: Union[str, None] = "p16c8d9e0f1a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_sync_tokens",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_prefix", sa.String(length=20), nullable=False),
        sa.Column("scope", sa.String(length=50), nullable=False, server_default="import:write"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_user_sync_tokens_user_id"), "user_sync_tokens", ["user_id"], unique=False)
    op.create_index(op.f("ix_user_sync_tokens_token_hash"), "user_sync_tokens", ["token_hash"], unique=True)

    op.create_table(
        "extension_sync_watermarks",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("broker_name", sa.String(length=50), nullable=False),
        sa.Column("last_synced_date", sa.Date(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "broker_name", name="uq_extension_sync_user_broker"),
    )
    op.create_index(
        op.f("ix_extension_sync_watermarks_user_id"),
        "extension_sync_watermarks",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_extension_sync_watermarks_user_id"), table_name="extension_sync_watermarks")
    op.drop_table("extension_sync_watermarks")
    op.drop_index(op.f("ix_user_sync_tokens_token_hash"), table_name="user_sync_tokens")
    op.drop_index(op.f("ix_user_sync_tokens_user_id"), table_name="user_sync_tokens")
    op.drop_table("user_sync_tokens")
