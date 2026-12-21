import uuid
from datetime import date, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SyncTokenCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    expires_in_days: Optional[int] = Field(default=365, ge=1, le=3650)


class SyncTokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    token_prefix: str
    scope: str
    last_used_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    created_at: datetime


class SyncTokenCreatedResponse(SyncTokenResponse):
    raw_token: str


class ExtensionPortfolioOption(BaseModel):
    id: uuid.UUID
    name: str


class ExtensionSyncStatusResponse(BaseModel):
    broker_name: str
    last_synced_date: Optional[date] = None
    last_synced_at: Optional[datetime] = None
    recommended_from_date: date
    recommended_to_date: date
    portfolios: List[ExtensionPortfolioOption] = []
    holding_portfolio_hints: Dict[str, uuid.UUID] = {}


class ExtensionTransactionItem(BaseModel):
    transaction_date: str
    ticker_symbol: str
    transaction_type: str
    quantity: float
    price_per_unit: float
    fees: float = 0.0
    isin: Optional[str] = None
    name: Optional[str] = None
    external_id: Optional[str] = None
    portfolio_id: Optional[uuid.UUID] = None


class ExtensionSyncRequest(BaseModel):
    broker_name: str = Field(..., min_length=2, max_length=50)
    default_portfolio_id: Optional[uuid.UUID] = None
    from_date: Optional[date] = None
    to_date: Optional[date] = None
    transactions: List[ExtensionTransactionItem]


class ExtensionSyncResponse(BaseModel):
    session_id: uuid.UUID
    preview_url: str
    staged_count: int
    broker_name: str
