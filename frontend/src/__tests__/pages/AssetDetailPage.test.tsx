import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import AssetDetailPage from '../../pages/AssetDetailPage';
import * as assetApi from '../../services/assetApi';
import * as watchlistApi from '../../services/watchlistApi';
import { usePrivacy } from '../../context/PrivacyContext';
import { AssetDetailResponse, AssetPriceHistoryResponse } from '../../types/asset';

jest.mock('react-router-dom', () => ({
  ...jest.requireActual('react-router-dom'),
  useParams: () => ({ assetId: 'asset-1' }),
}));
jest.mock('../../services/assetApi', () => ({
  getAssetDetail: jest.fn(),
  getAssetPriceHistory: jest.fn(),
  getAssetValuation: jest.fn(),
  getAssetForensics: jest.fn(),
  getAssetThesis: jest.fn(),
  saveAssetThesis: jest.fn(),
}));
jest.mock('../../services/watchlistApi', () => ({
  getWatchlists: jest.fn(),
  addWatchlistItem: jest.fn(),
}));
jest.mock('../../context/PrivacyContext', () => ({
  usePrivacy: jest.fn(() => ({ isPrivacyMode: false, togglePrivacyMode: jest.fn() })),
}));
jest.mock('react-chartjs-2', () => ({
  Line: () => null,
  Bar: () => null,
  Doughnut: () => null,
}));

const mockedAssetApi = assetApi as jest.Mocked<typeof assetApi>;
const mockedWatchlistApi = watchlistApi as jest.Mocked<typeof watchlistApi>;
const mockedUsePrivacy = usePrivacy as jest.Mock;

const mockDetail: AssetDetailResponse = {
  asset: {
    id: 'asset-1',
    name: 'Reliance Industries Ltd.',
    ticker_symbol: 'RELIANCE',
    asset_type: 'STOCK',
    isin: 'INE002A01018',
    currency: 'INR',
    exchange: 'NSE',
    sector: 'Energy',
    industry: 'Oil & Gas',
    country: 'India',
    market_cap: 18000000000000,
    fmv_2018: '920.5',
  },
  quote: {
    current_price: 1350,
    previous_close: 1320,
    day_change: 30,
    day_change_pct: 2.27,
    currency: 'INR',
  },
  fundamentals: {
    pe_ratio: 22.1,
    forward_pe: 18.5,
    price_to_book: 1.92,
    dividend_yield: 0.45,
    week_52_high: 1612,
    week_52_low: 1152,
    roe: 0.089,
    debt_to_equity: 44.3,
    beta: 0.15,
    volume: 1500000,
    description: 'Reliance Industries operates across energy, retail, and telecom.',
    analyst_target_mean: 1550,
  },
  corporate_events: [{ date: '2025-08-15', event_type: 'DIVIDEND', value: 10 }],
  delivery_trend: [
    { date: '2026-12-07', traded_qty: 1000000, delivery_qty: 560000, delivery_pct: 56.0 },
  ],
  financials: {
    source: 'yfinance',
    unit: 'RAW',
    currency: 'INR',
    annual_pnl: [
      {
        period_end: '2026-03-31',
        label: '2026-03',
        metrics: { revenue: 900000000000, net_profit: 75000000000, eps: 55.2 },
      },
    ],
    quarterly_pnl: [],
    annual_balance_sheet: [],
    annual_cash_flow: [],
  },
  user_position: {
    total_quantity: 10,
    avg_buy_price: 1200,
    total_invested: 12000,
    current_value: 13500,
    unrealized_pnl: 1500,
    unrealized_pnl_pct: 12.5,
    in_watchlist: false,
    portfolios: [
      {
        portfolio_id: 'pf-1',
        portfolio_name: 'Core Equity',
        quantity: 10,
        invested_amount: 12000,
        current_value: 13500,
      },
    ],
  },
  recent_news: [
    {
      id: 'news-1',
      title: 'Reliance Q2 Results Beat Estimates',
      summary: 'Strong retail & digital growth.',
      url: 'https://example.com/reliance-q2',
      source: 'NSE',
      category: 'RESULT',
      published_at: new Date().toISOString(),
      symbols: ['RELIANCE'],
      sentiment: 'POSITIVE',
      created_at: new Date().toISOString(),
    },
  ],
};

const mockHistory: AssetPriceHistoryResponse = {
  asset_id: 'asset-1',
  ticker_symbol: 'RELIANCE',
  currency: 'INR',
  range: '1Y',
  points: [
    { date: '2026-01-01', close: 1200, volume: 1000000 },
    { date: '2026-12-07', close: 1350, volume: 1500000 },
  ],
};

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={['/assets/asset-1']}>
      <Routes>
        <Route path="/assets/:assetId" element={<AssetDetailPage />} />
      </Routes>
    </MemoryRouter>
  );

describe('AssetDetailPage', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockedUsePrivacy.mockReturnValue({ isPrivacyMode: false, togglePrivacyMode: jest.fn() });
    mockedAssetApi.getAssetDetail.mockResolvedValue(mockDetail);
    mockedAssetApi.getAssetPriceHistory.mockResolvedValue(mockHistory);
    mockedAssetApi.getAssetValuation.mockResolvedValue({
      asset_id: 'asset-1',
      ticker_symbol: 'RELIANCE',
      currency: 'INR',
      current_price: 1350,
      is_financial_sector: false,
      playbook: 'MANUFACTURING_CYCLICAL',
      investment_style: 'BLEND',
      style_rationale: 'Balanced GARP profile',
      assumptions: {
        growth_rate_pct: 10,
        discount_rate_pct: 12,
        terminal_growth_pct: 4.5,
        target_pe: 18,
        target_ev_ebitda: 12,
      },
      wacc_breakdown: {
        risk_free_rate_pct: 6.75,
        beta_raw: 0.9,
        beta_adjusted: 0.93,
        erp_pct: 6.0,
        cost_of_equity_pct: 12.33,
        cost_of_debt_after_tax_pct: 6.75,
        debt_weight_pct: 15.0,
        wacc_pct: 11.49,
      },
      reverse_dcf: {
        implied_eps_cagr_pct: 11.2,
        historical_eps_cagr_pct: 14.5,
        implied_fcff_cagr_pct: 10.8,
        verdict: 'REALISTIC',
      },
      monte_carlo: {
        simulations: 2000,
        p10: 1100,
        p25: 1350,
        p50: 1620,
        p75: 1900,
        p90: 2200,
        prob_undervalued_pct: 75.0,
      },
      sensitivity_matrix: [
        { wacc_pct: 10.5, terminal_growth_pct: 4.0, fair_value: 1750 },
        { wacc_pct: 11.5, terminal_growth_pct: 4.5, fair_value: 1620 },
      ],
      models: [
        {
          model_name: '2-Stage DCF (10Y FCFF)',
          intrinsic_value: 1620,
          upside_pct: 20,
          summary: '10Y FCF @ 10.0% growth, 11.5% WACC, 4.5% terminal',
        },
      ],
      composite_fair_value: 1620,
      composite_upside_pct: 20,
      verdict: 'UNDERVALUED',
    });
    mockedAssetApi.getAssetForensics.mockResolvedValue({
      asset_id: 'asset-1',
      ticker_symbol: 'RELIANCE',
      playbook: 'MANUFACTURING_CYCLICAL',
      piotroski_score: 7,
      altman_z_score: 4.2,
      beneish_m_score: -2.4,
      sloan_sta: 0.02,
      roic_pct: 14.5,
      roic_wacc_spread_pct: 3.0,
      ssgr_pct: 12.0,
      roiic_pct: 16.0,
      wealth_creation_ratio: 1.8,
      metrics: [
        {
          name: 'Piotroski F-Score',
          value: 7,
          display_value: '7/9',
          status: 'PASS',
          description: '9-signal profitability, leverage, and operating efficiency score',
        },
      ],
      ratios: [
        {
          name: 'Receivable Days',
          value: 42.5,
          display_value: '42.5 d',
          status: 'PASS',
          description: 'Average collection period',
        },
      ],
      valuation_bands: [
        {
          metric: 'P/E Ratio',
          min_val: 14.0,
          median_val: 20.0,
          max_val: 28.0,
          current_val: 22.1,
          years: 5,
        },
      ],
      risk_metrics: {
        trading_days: 250,
        annualized_return_1y_pct: 18.4,
        annualized_volatility_pct: 22.4,
        var_95_1d_pct: 2.1,
        cvar_95_1d_pct: 2.8,
        max_drawdown_1y_pct: -12.5,
        sharpe_ratio_1y: 1.15,
        sortino_ratio_1y: 1.62,
        calmar_ratio_1y: 1.47,
        benchmark_label: 'Nifty 50',
        benchmark_return_1y_pct: 11.2,
        excess_return_1y_pct: 7.2,
        vix_label: 'India VIX',
        vix_value: 13.8,
        r_squared_pct: 48.5,
        tracking_error_pct: 16.2,
        specific_risk_pct: 16.0,
        up_capture_pct: 112.0,
        down_capture_pct: 88.0,
        skewness: 0.15,
        ff3_expected_return_pct: 12.9,
        ff3_size_factor: 'Large Cap (-)',
        ff3_value_factor: 'Value (+)',
        ff5_expected_return_pct: 14.1,
        ff5_quality_factor: 'Robust (+)',
        ff5_momentum_factor: 'Positive (+)',
        haugen_score: 75,
        haugen_signal: 'LOW-VOL QUALITY',
        haugen_expected_return_pct: 14.5,
      },
      common_size_pnl: [
        {
          label: '2026-03',
          items_pct: { net_profit: 8.33 },
        },
      ],
      shareholding: {
        source: 'NSE',
        symbol: 'RELIANCE',
        latest_period: 'Sep 2026',
        promoter_pct: 50.3,
        public_pct: 49.7,
        pledged_pct: 0.0,
        pledge_status: 'SAFE',
        quarters: [
          {
            period: 'Sep 2026',
            promoter_pct: 50.3,
            public_pct: 49.7,
            pledged_pct: 0.0,
          },
        ],
      },
      insider_trading: {
        source: 'NSE',
        net_sentiment: 'NET_BUYING',
        buy_count: 1,
        sell_count: 0,
        net_value: 15000000,
        recent_trades: [
          {
            date: '10-Dec-2026',
            person: 'Promoter Co',
            category: 'Promoter Group',
            transaction_type: 'Buy',
            shares: 10000,
            value: 15000000,
          },
        ],
      },
    });
    mockedAssetApi.getAssetThesis.mockResolvedValue({
      asset_id: 'asset-1',
      target_buy_price: 1250,
      margin_of_safety_pct: 20,
      thesis_notes: 'Retail & digital compounding.',
    });
    mockedAssetApi.saveAssetThesis.mockResolvedValue({
      asset_id: 'asset-1',
      target_buy_price: 1250,
      margin_of_safety_pct: 20,
      thesis_notes: 'Updated thesis.',
    });
  });

  it('renders asset header, metrics, position, financials, and news', async () => {
    renderPage();

    expect(screen.getByTestId('asset-detail-loading')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('Reliance Industries Ltd.')).toBeInTheDocument();
    });

    expect(screen.getByText('RELIANCE')).toBeInTheDocument();
    expect(screen.getByText('22.10')).toBeInTheDocument();
    expect(screen.getByText('Your Position')).toBeInTheDocument();
    expect(screen.getByText('Core Equity')).toBeInTheDocument();
    expect(screen.getByText('Reliance Q2 Results Beat Estimates')).toBeInTheDocument();
    expect(screen.getByText('Bullish')).toBeInTheDocument();
    expect(screen.getByText('1 Bullish')).toBeInTheDocument();

    // Switch to Valuation tab
    fireEvent.click(screen.getByRole('tab', { name: 'Valuation' }));
    expect(await screen.findByText('Intrinsic Valuation & Stress Test')).toBeInTheDocument();
    expect(screen.getByText('2-Stage DCF (10Y FCFF)')).toBeInTheDocument();
    expect(screen.getByText('CAPM WACC Breakdown')).toBeInTheDocument();
    expect(screen.getByText(/Monte Carlo DCF/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Save Thesis' }));
    await waitFor(() => {
      expect(mockedAssetApi.saveAssetThesis).toHaveBeenCalled();
    });

    // Switch to Forensics & Quality tab
    fireEvent.click(screen.getByRole('tab', { name: 'Forensics & Quality' }));
    expect(await screen.findByText('Quant Forensics & Capital Allocation')).toBeInTheDocument();
    expect(screen.getByText('Piotroski F-Score')).toBeInTheDocument();
    expect(screen.getByText('7/9')).toBeInTheDocument();
    expect(screen.getByText('Efficiency, Financial Ratios & Sector KPIs')).toBeInTheDocument();
    expect(screen.getByText('Risk, Volatility & Risk-Return Analysis')).toBeInTheDocument();
    expect(screen.getByText('Market Risk (R²)')).toBeInTheDocument();
    expect(screen.getByText('Fama-French 3-Factor Expected Return')).toBeInTheDocument();
    expect(screen.getByText('FF5 + Momentum Return')).toBeInTheDocument();
    expect(screen.getByText('Haugen Low-Vol Factor Model')).toBeInTheDocument();
    expect(screen.getByText('Historical Valuation Bands')).toBeInTheDocument();
    expect(screen.getByText('Shareholding Pattern & Promoter Pledge')).toBeInTheDocument();
    expect(screen.getByText('50.30%')).toBeInTheDocument();
    expect(screen.getByText('Insider Trading (SEBI PIT Disclosures)')).toBeInTheDocument();
    expect(screen.getByText('Promoter Co')).toBeInTheDocument();

    // Switch to Financials tab and check Common-Size % & Ratios & Efficiency sub-tabs
    fireEvent.click(screen.getByRole('tab', { name: 'Financials' }));
    expect(await screen.findByText('Financials & Market Activity')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Common-Size %' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ratios & Efficiency' })).toBeInTheDocument();
  });

  it('fetches new history when timeframe button is clicked', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Reliance Industries Ltd.')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '1M' }));

    await waitFor(() => {
      expect(mockedAssetApi.getAssetPriceHistory).toHaveBeenCalledWith('asset-1', '1M');
    });
  });

  it('masks user position values when Privacy Mode is enabled', async () => {
    mockedUsePrivacy.mockReturnValue({ isPrivacyMode: true, togglePrivacyMode: jest.fn() });
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Your Position')).toBeInTheDocument();
    });

    expect(screen.getAllByText('••••••').length).toBeGreaterThanOrEqual(4);
  });

  it('adds asset to first watchlist on button click', async () => {
    mockedWatchlistApi.getWatchlists.mockResolvedValue([
      { id: 'wl-1', name: 'Main', user_id: 'u-1', items: [] },
    ]);
    mockedWatchlistApi.addWatchlistItem.mockResolvedValue({
      id: 'item-1',
      asset_id: 'asset-1',
      watchlist_id: 'wl-1',
      asset: mockDetail.asset,
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Add to Watchlist/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Add to Watchlist/i }));

    await waitFor(() => {
      expect(mockedWatchlistApi.addWatchlistItem).toHaveBeenCalledWith('wl-1', {
        asset_id: 'asset-1',
      });
    });
    expect(await screen.findByText('In Watchlist')).toBeInTheDocument();
  });
});
