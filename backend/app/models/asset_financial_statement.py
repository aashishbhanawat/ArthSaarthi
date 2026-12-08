import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base
from app.db.custom_types import GUID


class AssetFinancialStatement(Base):
    """Stores user-uploaded financial statement periods (Screener / Trendlyne Excel)."""

    __tablename__ = "asset_financial_statements"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        GUID, sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String := sa.String(32), nullable=False)
    period_type: Mapped[str] = mapped_column(String, nullable=False)  # ANNUAL | QUARTERLY
    period_end_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    statement_type: Mapped[str] = mapped_column(
        sa.String(32), nullable=False
    )  # PNL | BALANCE_SHEET | CASH_FLOW | RATIOS | SHAREHOLDING
    data_json: Mapped[Dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    unit: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="INR_CR")
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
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
