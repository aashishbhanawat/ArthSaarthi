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

export interface ValuationModelResult {
    model_name: string;
    intrinsic_value: number;
    upside_pct?: number | null;
    summary: string;
}

export interface AssetValuationResponse {
    asset_id: string;
    ticker_symbol: string;
    currency: string;
    current_price?: number | null;
    is_financial_sector: boolean;
    assumptions: ValuationAssumptions;
    models: ValuationModelResult[];
    composite_fair_value?: number | null;
    composite_upside_pct?: number | null;
    verdict: 'UNDERVALUED' | 'FAIRLY_VALUED' | 'OVERVALUED' | 'INSUFFICIENT_DATA';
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