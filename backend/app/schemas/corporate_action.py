import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
from pydantic.version import VERSION

try:
    if VERSION.startswith("2."):
        from pydantic import ConfigDict
    else:
        ConfigDict = None
except ImportError:
    ConfigDict = None


class CorporateActionEventBase(BaseModel):
    event_type: str
    event_date: date
    units: Decimal
    amount: Decimal
    status: str
    details: Optional[Dict[str, Any]] = None


class CorporateActionEventOut(CorporateActionEventBase):
    id: uuid.UUID
    user_id: uuid.UUID
    portfolio_id: uuid.UUID
    asset_id: uuid.UUID
    transaction_id: Optional[uuid.UUID] = None
    created_at: datetime
    bond_name: Optional[str] = None
    isin: Optional[str] = None

    if ConfigDict:
        model_config = ConfigDict(from_attributes=True)
    else:

        class Config:
            orm_mode = True


class CorporateActionEventListResponse(BaseModel):
    items: List[CorporateActionEventOut]
    total: int
    unread_count: int


class CorporateActionTriggerResponse(BaseModel):
    message: str
    events_created: int
    status: str
