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
      assumptions: {
        growth_rate_pct: 10,
        discount_rate_pct: 12,
        terminal_growth_pct: 4.5,
        target_pe: 18,
        target_ev_ebitda: 12,
      },
      models: [
        {
          model_name: 'DCF (5Y FCFF)',
          intrinsic_value: 1620,
          upside_pct: 20,
          summary: '5Y FCF @ 10.0% growth, 12.0% WACC, 4.5% terminal',
        },
      ],
      composite_fair_value: 1620,
      composite_upside_pct: 20,
      verdict: 'UNDERVALUED',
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
    expect(await screen.findByText('Intrinsic Valuation Models')).toBeInTheDocument();
    expect(screen.getByText('DCF (5Y FCFF)')).toBeInTheDocument();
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
