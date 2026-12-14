import React, { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeftIcon, StarIcon as StarOutlineIcon } from '@heroicons/react/24/outline';
import { StarIcon as StarSolidIcon } from '@heroicons/react/24/solid';
import {
  getAssetDetail,
  getAssetForensics,
  getAssetPriceHistory,
} from '../services/assetApi';
import { addWatchlistItem, getWatchlists } from '../services/watchlistApi';
import {
  AssetDetailResponse,
  AssetForensicsResponse,
  AssetHistoryPoint,
  PriceRange,
} from '../types/asset';
import { AssetPriceChart } from '../components/Assets/AssetPriceChart';
import { AssetMetricsCard } from '../components/Assets/AssetMetricsCard';
import { AssetPositionCard } from '../components/Assets/AssetPositionCard';
import { AssetFinancialsTab } from '../components/Assets/AssetFinancialsTab';
import { AssetNewsSection } from '../components/Assets/AssetNewsSection';
import { AssetValuationCard } from '../components/Assets/AssetValuationCard';
import { AssetForensicsTab } from '../components/Assets/AssetForensicsTab';

type WorkspaceTab = 'overview' | 'financials' | 'valuation' | 'forensics';

const NON_MARKET_TYPES = new Set([
  'FIXED_DEPOSIT',
  'FIXED DEPOSIT',
  'RECURRING_DEPOSIT',
  'RECURRING DEPOSIT',
  'PPF',
  'BOND',
]);

const formatPrice = (val: number | string | null | undefined, currency: string) => {
  if (val == null) return '—';
  const sym = currency === 'USD' ? '$' : '₹';
  return `${sym}${Number(val).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
};

const AssetDetailPage: React.FC = () => {
  const { assetId } = useParams<{ assetId: string }>();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const rawTab = searchParams.get('tab') as WorkspaceTab | null;
  const activeTab: WorkspaceTab =
    rawTab && ['overview', 'financials', 'valuation', 'forensics'].includes(rawTab)
      ? rawTab
      : 'overview';

  const setActiveTab = (tab: WorkspaceTab) => {
    setSearchParams({ tab }, { replace: true });
  };

  const [detail, setDetail] = useState<AssetDetailResponse | null>(null);
  const [forensicsData, setForensicsData] = useState<AssetForensicsResponse | null>(null);
  const [valuationRefreshKey, setValuationRefreshKey] = useState(0);
  const [historyPoints, setHistoryPoints] = useState<AssetHistoryPoint[]>([]);
  const [range, setRange] = useState<PriceRange>('1Y');
  const [loadingDetail, setLoadingDetail] = useState(true);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [inWatchlist, setInWatchlist] = useState(false);
  const [addingWatchlist, setAddingWatchlist] = useState(false);
  const [descExpanded, setDescExpanded] = useState(false);

  useEffect(() => {
    if (!assetId) return;
    let active = true;
    setLoadingDetail(true);
    setError(null);

    getAssetDetail(assetId)
      .then((res) => {
        if (!active) return;
        setDetail(res);
        setInWatchlist(Boolean(res.user_position?.in_watchlist));
        const typeNorm = (res.asset.asset_type || '').toUpperCase();
        if (!NON_MARKET_TYPES.has(typeNorm) && !typeNorm.includes('MUTUAL')) {
          getAssetForensics(assetId)
            .then((fRes) => {
              if (active) setForensicsData(fRes);
            })
            .catch(() => {});
        }
      })
      .catch(() => {
        if (!active) return;
        setError('Unable to load asset details.');
      })
      .finally(() => {
        if (active) setLoadingDetail(false);
      });

    return () => {
      active = false;
    };
  }, [assetId]);

  useEffect(() => {
    if (!assetId) return;
    let active = true;
    setLoadingHistory(true);

    getAssetPriceHistory(assetId, range)
      .then((res) => {
        if (!active) return;
        setHistoryPoints(res.points || []);
      })
      .catch(() => {
        if (!active) return;
        setHistoryPoints([]);
      })
      .finally(() => {
        if (active) setLoadingHistory(false);
      });

    return () => {
      active = false;
    };
  }, [assetId, range]);

  const handleAddToWatchlist = async () => {
    if (!detail || inWatchlist || addingWatchlist) return;
    setAddingWatchlist(true);
    try {
      const watchlists = await getWatchlists();
      if (watchlists.length === 0) {
        navigate('/watchlists');
        return;
      }
      await addWatchlistItem(watchlists[0].id, { asset_id: detail.asset.id });
      setInWatchlist(true);
    } catch {
      // Ignore duplicate / transient errors gracefully
    } finally {
      setAddingWatchlist(false);
    }
  };

  if (loadingDetail) {
    return (
      <div className="max-w-7xl mx-auto space-y-6 animate-pulse" data-testid="asset-detail-loading">
        <div className="h-20 bg-gray-200 dark:bg-gray-800 rounded-xl" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 h-80 bg-gray-200 dark:bg-gray-800 rounded-xl" />
          <div className="h-80 bg-gray-200 dark:bg-gray-800 rounded-xl" />
        </div>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="max-w-3xl mx-auto py-12 text-center space-y-4">
        <p className="text-red-600 dark:text-red-400 font-medium">
          {error || 'Asset not found.'}
        </p>
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium"
        >
          Go Back
        </button>
      </div>
    );
  }

  const { asset, quote, fundamentals, corporate_events, delivery_trend, financials, user_position, recent_news } = detail;
  const currency = quote.currency || asset.currency || 'INR';
  const dayChangeNum = quote.day_change != null ? Number(quote.day_change) : null;
  const isUp = dayChangeNum === null || dayChangeNum >= 0;
  const isNonMarket = NON_MARKET_TYPES.has(asset.asset_type.toUpperCase());
  const isMf = asset.asset_type.toUpperCase().replace('_', ' ') === 'MUTUAL FUND';

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="space-y-1.5">
            <button
              type="button"
              onClick={() => navigate(-1)}
              className="inline-flex items-center gap-1 text-xs font-medium text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200 mb-1"
            >
              <ArrowLeftIcon className="w-3.5 h-3.5" />
              Back
            </button>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-gray-100">
                {asset.name}
              </h1>
              <span className="px-2 py-0.5 text-xs font-semibold rounded bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200">
                {asset.ticker_symbol}
              </span>
              {asset.exchange && asset.exchange !== 'N/A' && (
                <span className="px-2 py-0.5 text-xs rounded bg-blue-50 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300">
                  {asset.exchange}
                </span>
              )}
              <span className="px-2 py-0.5 text-xs rounded bg-indigo-50 dark:bg-indigo-900/40 text-indigo-700 dark:text-indigo-300">
                {asset.asset_type}
              </span>
            </div>
            {asset.isin && (
              <p className="text-xs text-gray-500 dark:text-gray-400">ISIN: {asset.isin}</p>
            )}
          </div>

          <div className="flex flex-row sm:flex-col items-center sm:items-end justify-between gap-2">
            <div className="text-left sm:text-right">
              <div className="text-2xl font-bold text-gray-900 dark:text-gray-100">
                {formatPrice(quote.current_price, currency)}
              </div>
              {dayChangeNum !== null && quote.day_change_pct != null && (
                <div
                  className={`text-xs sm:text-sm font-medium ${
                    isUp
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : 'text-rose-600 dark:text-rose-400'
                  }`}
                >
                  {isUp ? '+' : ''}
                  {formatPrice(dayChangeNum, currency)} ({isUp ? '+' : ''}
                  {quote.day_change_pct.toFixed(2)}%)
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={handleAddToWatchlist}
              disabled={inWatchlist || addingWatchlist}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                inWatchlist
                  ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300 cursor-default'
                  : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-200'
              }`}
            >
              {inWatchlist ? (
                <StarSolidIcon className="w-3.5 h-3.5" />
              ) : (
                <StarOutlineIcon className="w-3.5 h-3.5" />
              )}
              {inWatchlist ? 'In Watchlist' : addingWatchlist ? 'Adding...' : 'Add to Watchlist'}
            </button>
          </div>
        </div>
      </div>

      {/* 4-Tab Workspace Navigation */}
      <div
        role="tablist"
        aria-label="Asset analysis workspace"
        className="flex items-center gap-2 overflow-x-auto border-b border-gray-200 dark:border-gray-700 pb-2"
      >
        {(
          [
            { id: 'overview', label: 'Overview', show: true },
            { id: 'financials', label: 'Financials', show: true },
            { id: 'valuation', label: 'Valuation', show: !isNonMarket && !isMf },
            { id: 'forensics', label: 'Forensics & Quality', show: !isNonMarket && !isMf },
          ] as { id: WorkspaceTab; label: string; show: boolean }[]
        )
          .filter((t) => t.show)
          .map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={activeTab === t.id}
              onClick={() => setActiveTab(t.id)}
              className={`px-4 py-2 rounded-lg text-xs sm:text-sm font-medium whitespace-nowrap transition-colors ${
                activeTab === t.id
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800'
              }`}
            >
              {t.label}
            </button>
          ))}
      </div>

      {/* Tab Content */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <AssetPriceChart
              points={historyPoints}
              currency={currency}
              range={range}
              onRangeChange={setRange}
              isLoading={loadingHistory}
              isNonMarketAsset={isNonMarket}
            />

            {(fundamentals?.description || asset.sector || asset.industry || asset.fmv_2018) && (
              <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-3">
                <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
                  About {asset.name}
                </h2>
                {fundamentals?.description && (
                  <div>
                    <p
                      className={`text-xs sm:text-sm text-gray-600 dark:text-gray-300 leading-relaxed ${
                        descExpanded ? '' : 'line-clamp-4'
                      }`}
                    >
                      {fundamentals.description}
                    </p>
                    <button
                      type="button"
                      onClick={() => setDescExpanded((v) => !v)}
                      className="text-xs font-medium text-blue-600 dark:text-blue-400 mt-1 hover:underline"
                    >
                      {descExpanded ? 'Show less' : 'Read more'}
                    </button>
                  </div>
                )}
                <div className="flex flex-wrap gap-2 pt-1 text-xs text-gray-600 dark:text-gray-300">
                  {asset.sector && (
                    <span className="px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-700">
                      Sector: {asset.sector}
                    </span>
                  )}
                  {asset.industry && (
                    <span className="px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-700">
                      Industry: {asset.industry}
                    </span>
                  )}
                  {asset.country && (
                    <span className="px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-700">
                      Country: {asset.country}
                    </span>
                  )}
                  {asset.investment_style && (
                    <span className="px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-700">
                      Style: {asset.investment_style}
                    </span>
                  )}
                  {asset.fmv_2018 && (
                    <span className="px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-700">
                      2018 FMV: ₹{Number(asset.fmv_2018).toLocaleString()}
                    </span>
                  )}
                </div>
              </div>
            )}

            <AssetNewsSection articles={recent_news} />
          </div>

          <div className="space-y-6">
            <AssetPositionCard position={user_position} />
            <AssetMetricsCard
              asset={asset}
              currentPrice={quote.current_price}
              fundamentals={fundamentals}
            />
          </div>
        </div>
      )}

      {activeTab === 'financials' && (
        <AssetFinancialsTab
          assetId={asset.id}
          financials={financials}
          deliveryTrend={delivery_trend}
          corporateEvents={corporate_events}
          commonSizePnl={forensicsData?.common_size_pnl}
          ratios={forensicsData?.ratios}
          onFinancialsImported={() => {
            getAssetDetail(asset.id).then(setDetail).catch(() => {});
            getAssetForensics(asset.id).then(setForensicsData).catch(() => {});
            setValuationRefreshKey((k) => k + 1);
          }}
        />
      )}

      {activeTab === 'valuation' && !isNonMarket && !isMf && (
        <AssetValuationCard
          assetId={asset.id}
          currency={currency}
          refreshKey={valuationRefreshKey}
        />
      )}

      {activeTab === 'forensics' && !isNonMarket && !isMf && (
        <AssetForensicsTab assetId={asset.id} forensicsData={forensicsData} />
      )}
    </div>
  );
};

export default AssetDetailPage;
