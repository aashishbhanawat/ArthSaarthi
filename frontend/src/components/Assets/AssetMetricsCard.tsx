import React from 'react';
import { Asset, AssetFundamentals } from '../../types/asset';

interface AssetMetricsCardProps {
  asset: Asset;
  currentPrice?: number | string | null;
  fundamentals: AssetFundamentals | null;
}

const formatCompact = (val: number | null | undefined, currency: string | null) => {
  if (val == null) return '—';
  const sym = currency === 'USD' ? '$' : '₹';
  if (currency !== 'USD') {
    if (val >= 1e7) return `${sym}${(val / 1e7).toLocaleString(undefined, { maximumFractionDigits: 0 })} Cr`;
    if (val >= 1e5) return `${sym}${(val / 1e5).toFixed(2)} L`;
  } else {
    if (val >= 1e12) return `${sym}${(val / 1e12).toFixed(2)}T`;
    if (val >= 1e9) return `${sym}${(val / 1e9).toFixed(2)}B`;
    if (val >= 1e6) return `${sym}${(val / 1e6).toFixed(2)}M`;
  }
  return `${sym}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
};

const MetricRow: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <div className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-700/60 last:border-b-0">
    <span className="text-xs sm:text-sm text-gray-500 dark:text-gray-400">{label}</span>
    <span className="text-xs sm:text-sm font-medium text-gray-900 dark:text-gray-100">{value}</span>
  </div>
);

export const AssetMetricsCard: React.FC<AssetMetricsCardProps> = ({
  asset,
  currentPrice,
  fundamentals,
}) => {
  const cur = asset.currency || 'INR';
  const sym = cur === 'USD' ? '$' : '₹';
  const low = fundamentals?.week_52_low;
  const high = fundamentals?.week_52_high;
  const priceNum = currentPrice != null ? Number(currentPrice) : null;
  const rangePct =
    low != null && high != null && priceNum != null && high > low
      ? Math.min(100, Math.max(0, ((priceNum - low) / (high - low)) * 100))
      : null;

  const isMf = asset.asset_type.toUpperCase().replace('_', ' ') === 'MUTUAL FUND';

  return (
    <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
      <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
        Key Metrics
      </h2>

      {low != null && high != null && (
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/50 space-y-2">
          <div className="flex justify-between text-xs text-gray-500 dark:text-gray-400">
            <span>52W Low: {sym}{low.toLocaleString()}</span>
            <span>52W High: {sym}{high.toLocaleString()}</span>
          </div>
          <div className="h-2 bg-gray-200 dark:bg-gray-700 rounded-full relative overflow-hidden">
            {rangePct !== null && (
              <div
                className="h-full bg-blue-600 rounded-full"
                style={{ width: `${rangePct}%` }}
              />
            )}
          </div>
        </div>
      )}

      {!fundamentals ? (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          Detailed market fundamentals are not available for this instrument.
        </p>
      ) : isMf ? (
        <div>
          <MetricRow label="Fund House" value={fundamentals.fund_house || '—'} />
          <MetricRow label="Category" value={fundamentals.scheme_category || '—'} />
          <MetricRow label="ISIN" value={asset.isin || '—'} />
        </div>
      ) : (
        <div>
          <MetricRow
            label="Market Cap"
            value={formatCompact(fundamentals.market_cap ?? asset.market_cap, cur)}
          />
          <MetricRow
            label="P/E Ratio"
            value={fundamentals.pe_ratio != null ? fundamentals.pe_ratio.toFixed(2) : '—'}
          />
          <MetricRow
            label="Forward P/E"
            value={fundamentals.forward_pe != null ? fundamentals.forward_pe.toFixed(2) : '—'}
          />
          <MetricRow
            label="Price / Book"
            value={fundamentals.price_to_book != null ? fundamentals.price_to_book.toFixed(2) : '—'}
          />
          <MetricRow
            label="EV / EBITDA"
            value={fundamentals.ev_to_ebitda != null ? fundamentals.ev_to_ebitda.toFixed(2) : '—'}
          />
          <MetricRow
            label="Dividend Yield"
            value={
              fundamentals.dividend_yield != null
                ? `${fundamentals.dividend_yield.toFixed(2)}%`
                : '—'
            }
          />
          <MetricRow
            label="ROE"
            value={fundamentals.roe != null ? `${(fundamentals.roe * 100).toFixed(2)}%` : '—'}
          />
          <MetricRow
            label="Debt / Equity"
            value={fundamentals.debt_to_equity != null ? fundamentals.debt_to_equity.toFixed(2) : '—'}
          />
          <MetricRow
            label="Beta"
            value={fundamentals.beta != null ? fundamentals.beta.toFixed(2) : '—'}
          />
          <MetricRow
            label="Volume"
            value={fundamentals.volume != null ? fundamentals.volume.toLocaleString() : '—'}
          />
          {fundamentals.analyst_target_mean != null && (
            <MetricRow
              label="Analyst Target (Mean)"
              value={`${sym}${fundamentals.analyst_target_mean.toLocaleString()}`}
            />
          )}
        </div>
      )}
    </div>
  );
};
