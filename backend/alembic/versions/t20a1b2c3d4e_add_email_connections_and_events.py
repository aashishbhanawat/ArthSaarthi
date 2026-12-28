"""Add email_connections and inbound_email_events tables

Revision ID: t20a1b2c3d4e
Revises: s19f0a1b2c3d
Create Date: 2026-12-22 19:52:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from app.db.custom_types import GUID

revision: str = "t20a1b2c3d4e"
down_revision: Union[str, None] = "s19f0a1b2c3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_connections",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("portfolio_id", GUID(), nullable=True),
        sa.Column("provider", sa.String(length=50), server_default="gmail", nullable=False),
        sa.Column("auth_type", sa.String(length=30), server_default="app_password", nullable=False),
        sa.Column("imap_host", sa.String(length=255), nullable=False),
        sa.Column("imap_port", sa.Integer(), server_default="993", nullable=False),
        sa.Column("use_ssl", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("folder", sa.String(length=120), server_default="INBOX", nullable=False),
        sa.Column("email_address", sa.String(length=255), nullable=False),
        sa.Column("encrypted_password", sa.Text(), nullable=True),
        sa.Column("oauth_client_id", sa.String(length=255), nullable=True),
        sa.Column("encrypted_oauth_client_secret", sa.Text(), nullable=True),
        sa.Column("encrypted_oauth_refresh_token", sa.Text(), nullable=True),
        sa.Column("oauth_token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("encrypted_pdf_passwords", sa.Text(), nullable=True),
        sa.Column("sender_filter", sa.Text(), nullable=True),
        sa.Column("last_seen_uid", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_connections_user_id", "email_connections", ["user_id"])

    op.create_table(
        "inbound_email_events",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("connection_id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("message_uid", sa.BigInteger(), nullable=True),
        sa.Column("message_id_header", sa.String(length=255), nullable=False),
        sa.Column("sender", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=500), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("category", sa.String(length=50), server_default="IGNORED", nullable=False),
        sa.Column("status", sa.String(length=30), server_default="PARSED", nullable=False),
        sa.Column("import_session_id", GUID(), nullable=True),
        sa.Column("parsed_summary", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["connection_id"], ["email_connections.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["import_session_id"], ["import_sessions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "message_id_header",
            name="uq_inbound_email_conn_msg_id",
        ),
    )
    op.create_index(
        "ix_inbound_email_events_connection_id",
        "inbound_email_events",
        ["connection_id"],
    )
    op.create_index(
        "ix_inbound_email_events_user_id",
        "inbound_email_events",
        ["user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_inbound_email_events_user_id", table_name="inbound_email_events")
    op.drop_index(
        "ix_inbound_email_events_connection_id", table_name="inbound_email_events"
    )
    op.drop_table("inbound_email_events")
    op.drop_index("ix_email_connections_user_id", table_name="email_connections")
    op.drop_table("email_connections")
