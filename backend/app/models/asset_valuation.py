import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base
from app.db.custom_types import GUID


class AssetValuation(Base):
    """Stores user-saved valuation assumptions, SOTP segments, and thesis notes."""

    __tablename__ = "asset_valuations"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        GUID, sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    playbook_override: Mapped[Optional[str]] = mapped_column(
        sa.String(64), nullable=True
    )
    scenarios_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        sa.JSON, nullable=True
    )
    sotp_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(sa.JSON, nullable=True)
    management_quality_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        sa.JSON, nullable=True
    )
    expected_return_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        sa.JSON, nullable=True
    )
    target_buy_price: Mapped[Optional[Decimal]] = mapped_column(
        sa.Numeric(20, 4), nullable=True
    )
    margin_of_safety_pct: Mapped[Optional[float]] = mapped_column(
        sa.Float, nullable=True
    )
    thesis_notes: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        sa.UniqueConstraint("asset_id", "user_id", name="uq_asset_valuation_user"),
    )
