import uuid
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

from pydantic import BaseModel

from .asset import Asset as AssetSchema
from .market_news import MarketNewsArticleOut


class AssetQuote(BaseModel):
    current_price: Optional[Decimal] = None
    previous_close: Optional[Decimal] = None
    day_change: Optional[Decimal] = None
    day_change_pct: Optional[float] = None
    currency: str = "INR"


class AssetFundamentals(BaseModel):
    pe_ratio: Optional[float] = None
    forward_pe: Optional[float] = None
    price_to_book: Optional[float] = None
    book_value: Optional[float] = None
    enterprise_value: Optional[float] = None
    ev_to_ebitda: Optional[float] = None
    dividend_yield: Optional[float] = None
    week_52_high: Optional[float] = None
    week_52_low: Optional[float] = None
    beta: Optional[float] = None
    roe: Optional[float] = None
    debt_to_equity: Optional[float] = None
    free_cash_flow: Optional[float] = None
    shares_outstanding: Optional[float] = None
    total_debt: Optional[float] = None
    total_cash: Optional[float] = None
    ebitda: Optional[float] = None
    market_cap: Optional[int] = None
    volume: Optional[int] = None
    avg_volume: Optional[int] = None
    description: Optional[str] = None
    website: Optional[str] = None
    analyst_target_mean: Optional[float] = None
    analyst_target_high: Optional[float] = None
    analyst_target_low: Optional[float] = None
    # Mutual Fund specific fields
    fund_house: Optional[str] = None
    scheme_category: Optional[str] = None
    trailing_return_1y: Optional[float] = None
    trailing_return_3y: Optional[float] = None
    trailing_return_5y: Optional[float] = None


class AssetCorporateEvent(BaseModel):
    date: date
    event_type: str  # "DIVIDEND" | "SPLIT"
    value: float


class AssetDeliveryPoint(BaseModel):
    date: date
    traded_qty: int
    delivery_qty: int
    delivery_pct: float


class FinancialStatementPeriod(BaseModel):
    period_end: str
    label: str
    metrics: Dict[str, Optional[float]]


class AssetFinancialStatements(BaseModel):
    source: str = "yfinance"
    unit: str = "RAW"
    currency: str = "INR"
    annual_pnl: List[FinancialStatementPeriod] = []
    quarterly_pnl: List[FinancialStatementPeriod] = []
    annual_balance_sheet: List[FinancialStatementPeriod] = []
    annual_cash_flow: List[FinancialStatementPeriod] = []


class AssetPortfolioPosition(BaseModel):
    portfolio_id: uuid.UUID
    portfolio_name: str
    quantity: Decimal
    invested_amount: Decimal
    current_value: Decimal


class AssetUserPosition(BaseModel):
    total_quantity: Decimal
    avg_buy_price: Decimal
    total_invested: Decimal
    current_value: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_pct: float
    in_watchlist: bool = False
    portfolios: List[AssetPortfolioPosition] = []


class AssetHistoryPoint(BaseModel):
    date: date
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    close: float
    volume: Optional[int] = None


class AssetPriceHistoryResponse(BaseModel):
    asset_id: uuid.UUID
    ticker_symbol: str
    currency: str
    range: str
    points: List[AssetHistoryPoint] = []


class AssetDetailResponse(BaseModel):
    asset: AssetSchema
    quote: AssetQuote
    fundamentals: Optional[AssetFundamentals] = None
    corporate_events: List[AssetCorporateEvent] = []
    delivery_trend: List[AssetDeliveryPoint] = []
    financials: Optional[AssetFinancialStatements] = None
    user_position: Optional[AssetUserPosition] = None
    recent_news: List[MarketNewsArticleOut] = []


class ValuationAssumptions(BaseModel):
    growth_rate_pct: float
    discount_rate_pct: float
    terminal_growth_pct: float
    target_pe: float
    target_ev_ebitda: float


class ValuationModelResult(BaseModel):
    model_name: str
    intrinsic_value: float
    upside_pct: Optional[float] = None
    summary: str


class AssetValuationResponse(BaseModel):
    asset_id: uuid.UUID
    ticker_symbol: str
    currency: str
    current_price: Optional[float] = None
    is_financial_sector: bool = False
    assumptions: ValuationAssumptions
    models: List[ValuationModelResult] = []
    composite_fair_value: Optional[float] = None
    composite_upside_pct: Optional[float] = None
    verdict: str = "INSUFFICIENT_DATA"  # UNDERVALUED | FAIRLY_VALUED | OVERVALUED | INSUFFICIENT_DATA
