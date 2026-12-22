"""Add smtp_configs table for encrypted UI SMTP settings

Revision ID: s19f0a1b2c3d
Revises: r18e0f1a2b3c
Create Date: 2026-12-22 15:05:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from app.db.custom_types import GUID

revision: str = "s19f0a1b2c3d"
down_revision: Union[str, None] = "r18e0f1a2b3c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "smtp_configs",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("provider", sa.String(length=50), server_default="custom", nullable=False),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("port", sa.Integer(), server_default="587", nullable=False),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("encrypted_password", sa.Text(), nullable=True),
        sa.Column("use_tls", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("use_ssl", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("from_email", sa.String(length=255), nullable=True),
        sa.Column("from_name", sa.String(length=120), server_default="ArthSaarthi", nullable=False),
        sa.Column("frontend_url", sa.String(length=255), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("smtp_configs")
