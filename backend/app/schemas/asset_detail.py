import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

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


class WaccBreakdown(BaseModel):
    risk_free_rate_pct: float
    beta_raw: float
    beta_adjusted: float
    erp_pct: float
    cost_of_equity_pct: float
    cost_of_debt_after_tax_pct: float
    debt_weight_pct: float
    wacc_pct: float


class ReverseDcfResult(BaseModel):
    implied_eps_cagr_pct: Optional[float] = None
    historical_eps_cagr_pct: Optional[float] = None
    implied_fcff_cagr_pct: Optional[float] = None
    verdict: str = "INSUFFICIENT_DATA"


class MonteCarloResult(BaseModel):
    simulations: int
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float
    prob_undervalued_pct: Optional[float] = None


class SensitivityCell(BaseModel):
    wacc_pct: float
    terminal_growth_pct: float
    fair_value: float


class ThreePePrinciplesResult(BaseModel):
    g_sec_yield_pct: float
    base_investable_pe: float
    conservative_eps: float
    ssgr_moat_pe_premium: float
    fcf_moat_pe_premium: float
    max_investable_pe: float
    gates_passed: bool
    maximum_buy_price: float
    current_market_pe: Optional[float] = None
    earnings_yield_pct: Optional[float] = None
    ey_vs_gsec_gate: str = "FAIL"  # PASS | FAIL


class AssetValuationResponse(BaseModel):
    asset_id: uuid.UUID
    ticker_symbol: str
    currency: str
    current_price: Optional[float] = None
    is_financial_sector: bool = False
    playbook: str = "MANUFACTURING_CYCLICAL"
    investment_style: str = "BLEND"  # VALUE | GROWTH | BLEND
    style_rationale: str = ""
    assumptions: ValuationAssumptions
    wacc_breakdown: Optional[WaccBreakdown] = None
    models: List[ValuationModelResult] = []
    reverse_dcf: Optional[ReverseDcfResult] = None
    three_pe_principles: Optional[ThreePePrinciplesResult] = None
    monte_carlo: Optional[MonteCarloResult] = None
    sensitivity_matrix: List[SensitivityCell] = []
    composite_fair_value: Optional[float] = None
    composite_upside_pct: Optional[float] = None
    verdict: str = "INSUFFICIENT_DATA"  # UNDERVALUED | FAIRLY_VALUED | OVERVALUED | INSUFFICIENT_DATA


class ForensicsMetric(BaseModel):
    name: str
    value: Optional[float] = None
    display_value: str
    status: str  # PASS | WATCH | FAIL | N/A
    description: str


class CommonSizePeriod(BaseModel):
    label: str
    items_pct: Dict[str, Optional[float]]


class ShareholdingQuarter(BaseModel):
    period: str
    promoter_pct: Optional[float] = None
    public_pct: Optional[float] = None
    fii_pct: Optional[float] = None
    dii_pct: Optional[float] = None
    pledged_pct: Optional[float] = None


class ShareholdingPatternResponse(BaseModel):
    source: str  # NSE | BSE | YFINANCE | UNAVAILABLE
    symbol: str
    latest_period: Optional[str] = None
    promoter_pct: Optional[float] = None
    public_pct: Optional[float] = None
    fii_pct: Optional[float] = None
    dii_pct: Optional[float] = None
    pledged_pct: Optional[float] = None
    pledge_status: str = "N/A"  # SAFE | WATCH | HIGH_RISK | N/A
    quarters: List[ShareholdingQuarter] = []


class InsiderTradeItem(BaseModel):
    date: str
    person: str
    category: str
    transaction_type: str
    shares: Optional[float] = None
    value: Optional[float] = None
    mode: Optional[str] = None


class InsiderTradingSummary(BaseModel):
    source: str  # NSE | UNAVAILABLE
    lookback_days: int = 365
    net_sentiment: str = "NEUTRAL"  # NET_BUYING | NET_SELLING | NEUTRAL
    buy_count: int = 0
    sell_count: int = 0
    net_value: float = 0.0
    recent_trades: List[InsiderTradeItem] = []


class ValuationBand(BaseModel):
    metric: str
    min_val: float
    median_val: float
    max_val: float
    current_val: Optional[float] = None
    years: int


class RiskMetrics(BaseModel):
    trading_days: int
    annualized_return_1y_pct: Optional[float] = None
    annualized_volatility_pct: Optional[float] = None
    var_95_1d_pct: Optional[float] = None
    cvar_95_1d_pct: Optional[float] = None
    max_drawdown_1y_pct: Optional[float] = None
    sharpe_ratio_1y: Optional[float] = None
    sortino_ratio_1y: Optional[float] = None
    calmar_ratio_1y: Optional[float] = None
    benchmark_label: str = "Nifty 50"
    benchmark_return_1y_pct: Optional[float] = None
    excess_return_1y_pct: Optional[float] = None
    vix_label: str = "India VIX"
    vix_value: Optional[float] = None
    r_squared_pct: Optional[float] = None
    tracking_error_pct: Optional[float] = None
    specific_risk_pct: Optional[float] = None
    up_capture_pct: Optional[float] = None
    down_capture_pct: Optional[float] = None
    skewness: Optional[float] = None
    ff3_expected_return_pct: Optional[float] = None
    ff3_size_factor: Optional[str] = None
    ff3_value_factor: Optional[str] = None
    ff5_expected_return_pct: Optional[float] = None
    ff5_quality_factor: Optional[str] = None
    ff5_momentum_factor: Optional[str] = None
    haugen_score: Optional[int] = None
    haugen_signal: Optional[str] = None
    haugen_expected_return_pct: Optional[float] = None


class AssetForensicsResponse(BaseModel):
    asset_id: uuid.UUID
    ticker_symbol: str
    playbook: str
    piotroski_score: Optional[int] = None
    altman_z_score: Optional[float] = None
    beneish_m_score: Optional[float] = None
    sloan_sta: Optional[float] = None
    roic_pct: Optional[float] = None
    roic_wacc_spread_pct: Optional[float] = None
    ssgr_pct: Optional[float] = None
    roiic_pct: Optional[float] = None
    wealth_creation_ratio: Optional[float] = None
    metrics: List[ForensicsMetric] = []
    ratios: List[ForensicsMetric] = []
    valuation_bands: List[ValuationBand] = []
    common_size_pnl: List[CommonSizePeriod] = []
    shareholding: Optional[ShareholdingPatternResponse] = None
    insider_trading: Optional[InsiderTradingSummary] = None
    risk_metrics: Optional[RiskMetrics] = None


class AssetThesisPayload(BaseModel):
    playbook_override: Optional[str] = None
    scenarios_json: Optional[Dict[str, Any]] = None
    sotp_json: Optional[Dict[str, Any]] = None
    target_buy_price: Optional[Decimal] = None
    margin_of_safety_pct: Optional[float] = None
    thesis_notes: Optional[str] = None


class AssetThesisResponse(AssetThesisPayload):
    asset_id: uuid.UUID
    updated_at: Optional[str] = None
