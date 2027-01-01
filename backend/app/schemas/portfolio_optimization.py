import uuid
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class OptimizationModelType(str, Enum):
    MAX_SHARPE = "max_sharpe"
    MIN_VARIANCE = "min_variance"
    TARGET_RETURN = "target_return"
    BLACK_LITTERMAN = "black_litterman"
    RISK_PARITY = "risk_parity"
    HRP = "hrp"
    MIN_CVAR = "min_cvar"
    MAX_SORTINO = "max_sortino"
    MIN_DOWNSIDE_DEV = "min_downside_dev"
    MAX_OMEGA = "max_omega"


class AssetWeightItem(BaseModel):
    asset_id: Optional[uuid.UUID] = None
    ticker: str
    name: str
    asset_type: str = "STOCK"
    current_weight: float
    target_weight: float
    delta_weight: float
    current_value: float
    target_value: float
    risk_contribution_pct: Optional[float] = None


class EfficientFrontierPoint(BaseModel):
    expected_return: float
    volatility: float
    sharpe_ratio: float
    weights: Dict[str, float]


class CapitalAllocationPoint(BaseModel):
    risk_free_weight: float
    risky_weight: float
    expected_return: float
    volatility: float
    sharpe_ratio: float


class CorrelationMatrixData(BaseModel):
    labels: List[str]
    matrix: List[List[float]]


class FactorExposureSummary(BaseModel):
    beta: Optional[float] = None
    alpha: Optional[float] = None
    r_squared: Optional[float] = None
    size_smb: Optional[float] = None
    value_hml: Optional[float] = None
    momentum_wml: Optional[float] = None


class PortfolioDiagnosticsResponse(BaseModel):
    portfolio_scope: str
    lookback_days: int
    benchmark_ticker: str
    risk_free_rate: float
    total_market_value: float
    analyzed_value: float
    included_assets: List[str]
    excluded_assets: List[str]
    # Return & Efficiency
    annualized_return: float
    annualized_volatility: float
    twr_annualized: Optional[float] = None
    twr_cumulative: Optional[float] = None
    mwr_annualized: Optional[float] = None
    sharpe_ratio: float
    sortino_ratio: float
    downside_deviation: Optional[float] = None
    omega_ratio: Optional[float] = None
    tracking_error: Optional[float] = None
    information_ratio: Optional[float] = None
    active_return: Optional[float] = None
    beta: Optional[float] = None
    alpha: Optional[float] = None
    upside_capture: Optional[float] = None
    downside_capture: Optional[float] = None
    # Path & Tail Risk
    max_drawdown: float
    time_under_water_days: int
    var_95_daily: float
    var_99_daily: float
    cvar_95_daily: float
    cvar_99_daily: float
    # Structural Diagnostics
    hhi_concentration: float
    effective_num_bets: float
    pca_effective_bets: float
    normal_avg_correlation: float
    stress_avg_correlation: float
    correlation_matrix: CorrelationMatrixData
    factor_attribution: Optional[FactorExposureSummary] = None
    current_weights: List[AssetWeightItem]


class BlackLittermanView(BaseModel):
    ticker: str
    expected_annual_return: float = Field(..., ge=-0.95, le=3.0)
    confidence: float = Field(default=0.5, ge=0.05, le=0.99)


class OptimizationRequest(BaseModel):
    model: OptimizationModelType = OptimizationModelType.MAX_SHARPE
    lookback_days: int = Field(default=365, ge=60, le=1825)
    min_weight: float = Field(default=0.0, ge=0.0, le=0.5)
    max_weight: float = Field(default=0.4, ge=0.05, le=1.0)
    target_return: Optional[float] = Field(default=None, ge=-0.5, le=2.0)
    cvar_alpha: float = Field(default=0.95, ge=0.80, le=0.995)
    risk_free_rate: Optional[float] = Field(default=None, ge=0.0, le=0.25)
    mar: Optional[float] = Field(default=None, ge=-0.5, le=1.0)
    risk_free_allocation_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    use_shrinkage: bool = True
    views: List[BlackLittermanView] = Field(default_factory=list)
    portfolio_ids: Optional[List[uuid.UUID]] = None


class OptimizationResponse(BaseModel):
    model: OptimizationModelType
    expected_return: float
    expected_volatility: float
    sharpe_ratio: float
    downside_deviation: Optional[float] = None
    sortino_ratio: Optional[float] = None
    omega_ratio: Optional[float] = None
    cvar_95_daily: float
    effective_num_bets: float
    weights: List[AssetWeightItem]
    efficient_frontier: List[EfficientFrontierPoint]
    fixed_income_value: float = 0.0
    actual_risk_free_weight: float = 0.0
    effective_risk_free_rate: float = 0.065
    blended_risk_free_weight: float = 0.0
    blended_expected_return: float = 0.0
    blended_volatility: float = 0.0
    blended_sharpe_ratio: float = 0.0
    capital_allocation_line: List[CapitalAllocationPoint] = Field(default_factory=list)
    excluded_assets: List[str]
    notes: List[str] = Field(default_factory=list)


class MonteCarloRequest(BaseModel):
    horizon_years: int = Field(default=3, ge=1, le=15)
    num_simulations: int = Field(default=1000, ge=100, le=5000)
    lookback_days: int = Field(default=365, ge=60, le=1825)
    portfolio_ids: Optional[List[uuid.UUID]] = None


class MonteCarloStepPoint(BaseModel):
    month: int
    p10: float
    p50: float
    p90: float


class ScenarioShockResult(BaseModel):
    scenario_name: str
    description: str
    estimated_impact_pct: float
    estimated_impact_value: float
    post_shock_value: float


class SimulationResponse(BaseModel):
    initial_value: float
    horizon_years: int
    num_simulations: int
    terminal_p10: float
    terminal_p50: float
    terminal_p90: float
    prob_loss_pct: float
    fan_chart: List[MonteCarloStepPoint]
    scenario_shocks: List[ScenarioShockResult]


class RebalanceRequest(BaseModel):
    model: OptimizationModelType = OptimizationModelType.MAX_SHARPE
    lookback_days: int = Field(default=365, ge=60, le=1825)
    min_weight: float = Field(default=0.0, ge=0.0, le=0.5)
    max_weight: float = Field(default=0.4, ge=0.05, le=1.0)
    drift_threshold_pct: float = Field(default=2.0, ge=0.0, le=25.0)
    transaction_fee_bps: float = Field(default=15.0, ge=0.0, le=200.0)
    stcg_tax_rate: float = Field(default=0.20, ge=0.0, le=0.50)
    ltcg_tax_rate: float = Field(default=0.125, ge=0.0, le=0.50)
    mar: Optional[float] = Field(default=None, ge=-0.5, le=1.0)
    views: List[BlackLittermanView] = Field(default_factory=list)
    portfolio_ids: Optional[List[uuid.UUID]] = None
    whole_share_equities: bool = False


class RebalanceTradeItem(BaseModel):
    ticker: str
    name: str
    action: str  # BUY | SELL | HOLD
    current_weight_pct: float
    target_weight_pct: float
    drift_pct: float
    current_value: float
    target_value: float
    trade_value: float
    estimated_shares: float
    is_fractional_estimate: bool = True
    estimated_fee: float
    estimated_tax_drag: float
    tax_note: Optional[str] = None
    source_portfolio_name: Optional[str] = None


class RebalanceResponse(BaseModel):
    model: OptimizationModelType
    whole_share_equities: bool = False
    total_analyzed_value: float
    total_buy_value: float
    total_sell_value: float
    gross_trade_cash: float = 0.0
    total_estimated_fees: float
    cash_after_fees: float = 0.0
    total_estimated_tax_drag: float
    cash_after_fees_and_tax_reserve: float = 0.0
    turnover_pct: float
    trades: List[RebalanceTradeItem]
