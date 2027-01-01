import { Bond } from './bond';
import { MarketNewsArticle } from './marketNews';

export interface Asset {
    id: string;
    name: string;
    ticker_symbol: string;
    asset_type: string;
    isin: string | null;
    currency: string | null;
    exchange: string | null;
    sector?: string | null;
    industry?: string | null;
    country?: string | null;
    market_cap?: number | null;
    fmv_2018?: number | string | null;
    current_price?: number;
    day_change?: number;
    account_number?: string | null;
    investment_style?: string | null; // Value, Growth, Blend
    bond?: Bond | null;
}

export type PriceRange = '1M' | '3M' | '6M' | '1Y' | '3Y' | '5Y' | 'ALL';

export interface AssetQuote {
    current_price: number | string | null;
    previous_close: number | string | null;
    day_change: number | string | null;
    day_change_pct: number | null;
    currency: string;
}

export interface AssetFundamentals {
    pe_ratio?: number | null;
    forward_pe?: number | null;
    price_to_book?: number | null;
    book_value?: number | null;
    enterprise_value?: number | null;
    ev_to_ebitda?: number | null;
    dividend_yield?: number | null;
    week_52_high?: number | null;
    week_52_low?: number | null;
    beta?: number | null;
    roe?: number | null;
    debt_to_equity?: number | null;
    free_cash_flow?: number | null;
    shares_outstanding?: number | null;
    total_debt?: number | null;
    total_cash?: number | null;
    ebitda?: number | null;
    market_cap?: number | null;
    volume?: number | null;
    avg_volume?: number | null;
    description?: string | null;
    website?: string | null;
    analyst_target_mean?: number | null;
    analyst_target_high?: number | null;
    analyst_target_low?: number | null;
    fund_house?: string | null;
    scheme_category?: string | null;
    trailing_return_1y?: number | null;
    trailing_return_3y?: number | null;
    trailing_return_5y?: number | null;
}

export interface AssetCorporateEvent {
    date: string;
    event_type: string;
    value: number;
}

export interface AssetDeliveryPoint {
    date: string;
    traded_qty: number;
    delivery_qty: number;
    delivery_pct: number;
}

export interface FinancialStatementPeriod {
    period_end: string;
    label: string;
    metrics: Record<string, number | null>;
}

export interface AssetFinancialStatements {
    source: string;
    unit: string;
    currency: string;
    annual_pnl: FinancialStatementPeriod[];
    quarterly_pnl: FinancialStatementPeriod[];
    annual_balance_sheet: FinancialStatementPeriod[];
    annual_cash_flow: FinancialStatementPeriod[];
}

export interface AssetPortfolioPosition {
    portfolio_id: string;
    portfolio_name: string;
    quantity: number | string;
    invested_amount: number | string;
    current_value: number | string;
}

export interface AssetUserPosition {
    total_quantity: number | string;
    avg_buy_price: number | string;
    total_invested: number | string;
    current_value: number | string;
    unrealized_pnl: number | string;
    unrealized_pnl_pct: number;
    in_watchlist: boolean;
    portfolios: AssetPortfolioPosition[];
}

export interface AssetHistoryPoint {
    date: string;
    open?: number | null;
    high?: number | null;
    low?: number | null;
    close: number;
    volume?: number | null;
}

export interface AssetPriceHistoryResponse {
    asset_id: string;
    ticker_symbol: string;
    currency: string;
    range: PriceRange;
    points: AssetHistoryPoint[];
}

export interface AssetDetailResponse {
    asset: Asset;
    quote: AssetQuote;
    fundamentals: AssetFundamentals | null;
    corporate_events: AssetCorporateEvent[];
    delivery_trend: AssetDeliveryPoint[];
    financials: AssetFinancialStatements | null;
    user_position: AssetUserPosition | null;
    recent_news: MarketNewsArticle[];
}

export interface ValuationAssumptions {
    growth_rate_pct: number;
    discount_rate_pct: number;
    terminal_growth_pct: number;
    target_pe: number;
    target_ev_ebitda: number;
}

export interface AssetValuationQueryParams extends Partial<ValuationAssumptions> {
    playbook_override?: string;
    holding_discount_pct?: number;
    capex_override?: number;
}

export interface ValuationModelResult {
    model_name: string;
    intrinsic_value: number;
    upside_pct?: number | null;
    summary: string;
}

export interface WaccBreakdown {
    risk_free_rate_pct: number;
    beta_raw: number;
    beta_adjusted: number;
    erp_pct: number;
    cost_of_equity_pct: number;
    cost_of_debt_after_tax_pct: number;
    debt_weight_pct: number;
    wacc_pct: number;
}

export interface ReverseDcfResult {
    implied_eps_cagr_pct?: number | null;
    historical_eps_cagr_pct?: number | null;
    implied_fcff_cagr_pct?: number | null;
    verdict: string;
}

export interface MonteCarloResult {
    simulations: number;
    p10: number;
    p25: number;
    p50: number;
    p75: number;
    p90: number;
    prob_undervalued_pct?: number | null;
}

export interface SensitivityCell {
    wacc_pct: number;
    terminal_growth_pct: number;
    fair_value: number;
}

export interface ThreePePrinciplesResult {
    g_sec_yield_pct: number;
    base_investable_pe: number;
    conservative_eps: number;
    ssgr_moat_pe_premium: number;
    fcf_moat_pe_premium: number;
    max_investable_pe: number;
    gates_passed: boolean;
    maximum_buy_price: number;
    current_market_pe?: number | null;
    earnings_yield_pct?: number | null;
    ey_vs_gsec_gate: 'PASS' | 'FAIL' | string;
}

export interface AssetValuationResponse {
    asset_id: string;
    ticker_symbol: string;
    currency: string;
    current_price?: number | null;
    is_financial_sector: boolean;
    playbook: string;
    investment_style?: 'VALUE' | 'GROWTH' | 'BLEND' | string;
    style_rationale?: string;
    assumptions: ValuationAssumptions;
    wacc_breakdown?: WaccBreakdown | null;
    models: ValuationModelResult[];
    reverse_dcf?: ReverseDcfResult | null;
    three_pe_principles?: ThreePePrinciplesResult | null;
    monte_carlo?: MonteCarloResult | null;
    sensitivity_matrix?: SensitivityCell[];
    composite_fair_value?: number | null;
    composite_upside_pct?: number | null;
    verdict: 'UNDERVALUED' | 'FAIRLY_VALUED' | 'OVERVALUED' | 'INSUFFICIENT_DATA';
    dcf_status?: 'OK' | 'CAPEX_UNAVAILABLE' | 'NOT_APPLICABLE' | string;
    dcf_status_reason?: string | null;
    dcf_inputs_note?: string | null;
}

export interface ForensicsMetric {
    name: string;
    value?: number | null;
    display_value: string;
    status: 'PASS' | 'WATCH' | 'FAIL' | 'N/A' | string;
    description: string;
}

export interface CommonSizePeriod {
    label: string;
    items_pct: Record<string, number | null>;
}

export interface ShareholdingQuarter {
    period: string;
    promoter_pct?: number | null;
    public_pct?: number | null;
    fii_pct?: number | null;
    dii_pct?: number | null;
    pledged_pct?: number | null;
}

export interface ShareholdingPatternResponse {
    source: string;
    symbol: string;
    latest_period?: string | null;
    promoter_pct?: number | null;
    public_pct?: number | null;
    fii_pct?: number | null;
    dii_pct?: number | null;
    pledged_pct?: number | null;
    pledge_status: 'SAFE' | 'WATCH' | 'HIGH_RISK' | 'N/A' | string;
    quarters: ShareholdingQuarter[];
}

export interface InsiderTradeItem {
    date: string;
    person: string;
    category: string;
    transaction_type: string;
    shares?: number | null;
    value?: number | null;
    mode?: string | null;
}

export interface InsiderTradingSummary {
    source: string;
    lookback_days?: number;
    net_sentiment: 'NET_BUYING' | 'NET_SELLING' | 'NEUTRAL' | string;
    buy_count: number;
    sell_count: number;
    net_value: number;
    recent_trades: InsiderTradeItem[];
}

export interface ValuationBand {
    metric: string;
    min_val: number;
    median_val: number;
    max_val: number;
    current_val?: number | null;
    years: number;
}

export interface RiskMetrics {
    trading_days: number;
    annualized_return_1y_pct?: number | null;
    annualized_volatility_pct?: number | null;
    var_95_1d_pct?: number | null;
    cvar_95_1d_pct?: number | null;
    max_drawdown_1y_pct?: number | null;
    sharpe_ratio_1y?: number | null;
    sortino_ratio_1y?: number | null;
    calmar_ratio_1y?: number | null;
    benchmark_label?: string;
    benchmark_return_1y_pct?: number | null;
    excess_return_1y_pct?: number | null;
    vix_label: string;
    vix_value?: number | null;
    r_squared_pct?: number | null;
    tracking_error_pct?: number | null;
    specific_risk_pct?: number | null;
    up_capture_pct?: number | null;
    down_capture_pct?: number | null;
    skewness?: number | null;
    ff3_expected_return_pct?: number | null;
    ff3_size_factor?: string | null;
    ff3_value_factor?: string | null;
    ff5_expected_return_pct?: number | null;
    ff5_quality_factor?: string | null;
    ff5_momentum_factor?: string | null;
    haugen_score?: number | null;
    haugen_signal?: string | null;
    haugen_expected_return_pct?: number | null;
}

export interface AssetForensicsResponse {
    asset_id: string;
    ticker_symbol: string;
    playbook: string;
    piotroski_score?: number | null;
    altman_z_score?: number | null;
    beneish_m_score?: number | null;
    sloan_sta?: number | null;
    roic_pct?: number | null;
    roic_wacc_spread_pct?: number | null;
    ssgr_pct?: number | null;
    roiic_pct?: number | null;
    wealth_creation_ratio?: number | null;
    metrics: ForensicsMetric[];
    ratios?: ForensicsMetric[];
    valuation_bands?: ValuationBand[];
    common_size_pnl: CommonSizePeriod[];
    shareholding?: ShareholdingPatternResponse | null;
    insider_trading?: InsiderTradingSummary | null;
    risk_metrics?: RiskMetrics | null;
}

export interface AssetThesisPayload {
    playbook_override?: string | null;
    scenarios_json?: Record<string, unknown> | null;
    sotp_json?: Record<string, unknown> | null;
    target_buy_price?: number | null;
    margin_of_safety_pct?: number | null;
    thesis_notes?: string | null;
}

export interface AssetThesisResponse extends AssetThesisPayload {
    asset_id: string;
    updated_at?: string | null;
}

export interface MutualFundSearchResult {
    ticker_symbol: string;
    name: string;
    asset_type: 'Mutual Fund';
}

export interface AssetSearchResult {
    id?: string;
    ticker_symbol: string;
    name: string;
    asset_type: string;
    exchange?: string;
    currency?: string;
    source?: 'local' | 'yahoo';
}

export interface ManagementQualityChecklistInput {
    md_remuneration?: number | null;
    md_remuneration_pct_pat?: number | null;
    independent_directors_pct?: number | null;
    audit_firm_tier?: string | null;
    audit_firm_name?: string | null;
    rpt_amount?: number | null;
    rpt_pct_sales?: number | null;
    contingent_liabilities?: number | null;
    contingent_liab_pct_nw?: number | null;
    subsidiaries_count?: number | null;
    agm_quality?: string | null;
    governance_notes?: string | null;
}

export interface ManagementQualityItem {
    key: string;
    label: string;
    value_display: string;
    threshold: string;
    status: 'PASS' | 'WARN' | 'FAIL' | 'MISSING';
    description: string;
}

export interface ManagementQualityChecklistResponse {
    asset_id: string;
    ticker_symbol: string;
    governance_score?: number | null;
    evaluated_count: number;
    total_checks: number;
    pat_used?: number | null;
    revenue_used?: number | null;
    net_worth_used?: number | null;
    inputs: ManagementQualityChecklistInput;
    items: ManagementQualityItem[];
    updated_at?: string | null;
}

export interface ExpectedReturnInput {
    horizon_years: number;
    eps_cagr_pct?: number | null;
    dividend_yield_pct?: number | null;
    target_exit_pe?: number | null;
}

export interface ExpectedReturnResponse {
    asset_id: string;
    ticker_symbol: string;
    currency: string;
    current_price?: number | null;
    ttm_eps?: number | null;
    current_pe?: number | null;
    horizon_years: number;
    eps_cagr_pct: number;
    dividend_yield_pct: number;
    target_exit_pe?: number | null;
    projected_eps_terminal?: number | null;
    projected_exit_price?: number | null;
    price_cagr_pct?: number | null;
    total_expected_return_pct?: number | null;
    eps_growth_contribution_pct?: number | null;
    multiple_rerating_contribution_pct?: number | null;
    dividend_contribution_pct?: number | null;
    signal: 'ATTRACTIVE' | 'REASONABLE' | 'UNATTRACTIVE' | 'N/A';
    rationale: string;
    updated_at?: string | null;
}