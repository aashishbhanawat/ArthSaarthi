import React, { useEffect, useState } from 'react';
import { Doughnut } from 'react-chartjs-2';
import { getAssetForensics } from '../../services/assetApi';
import { AssetForensicsResponse, ForensicsMetric } from '../../types/asset';
import { ManagementQualityChecklistCard } from './ManagementQualityChecklistCard';

interface AssetForensicsTabProps {
  assetId: string;
  forensicsData?: AssetForensicsResponse | null;
}

const STATUS_BADGE: Record<string, string> = {
  PASS: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  SAFE: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  NET_BUYING: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  WATCH: 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  NEUTRAL: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
  FAIL: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  HIGH_RISK: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  NET_SELLING: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  'N/A': 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300',
};

const formatMetricName = (key: string) =>
  key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());

export const AssetForensicsTab: React.FC<AssetForensicsTabProps> = ({
  assetId,
  forensicsData,
}) => {
  const [data, setData] = useState<AssetForensicsResponse | null>(forensicsData ?? null);
  const [loading, setLoading] = useState<boolean>(!forensicsData);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (forensicsData) {
      setData(forensicsData);
      setLoading(false);
      return;
    }
    let mounted = true;
    setLoading(true);
    setError(null);
    getAssetForensics(assetId)
      .then((res) => {
        if (mounted) setData(res);
      })
      .catch(() => {
        if (mounted) setError('Unable to compute forensics & quality metrics.');
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [assetId, forensicsData]);

  if (loading) {
    return (
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 animate-pulse space-y-3">
        <div className="h-5 w-48 bg-gray-200 dark:bg-gray-700 rounded" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-24 bg-gray-200 dark:bg-gray-700 rounded" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 text-sm text-red-600 dark:text-red-400">
        {error || 'No forensics data available.'}
      </div>
    );
  }

  const csKeys =
    data.common_size_pnl.length > 0
      ? Array.from(
          new Set(data.common_size_pnl.flatMap((p) => Object.keys(p.items_pct || {})))
        )
      : [];

  return (
    <div className="space-y-6">
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
              Quant Forensics & Capital Allocation
            </h2>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Accounting quality screens, solvency, and long-term compounding efficiency
            </p>
          </div>
          <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-indigo-50 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-300 self-start sm:self-auto">
            Playbook: {data.playbook.replace(/_/g, ' ')}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {data.metrics.map((m: ForensicsMetric) => (
            <div
              key={m.name}
              title={m.description}
              className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-gray-500 dark:text-gray-400 cursor-help inline-flex items-center gap-1">
                  <span>{m.name}</span>
                  <span className="text-gray-400">ⓘ</span>
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    STATUS_BADGE[m.status] || STATUS_BADGE['N/A']
                  }`}
                >
                  {m.status}
                </span>
              </div>
              <div className="text-lg font-bold text-gray-900 dark:text-gray-100">
                {m.display_value}
              </div>
              <p className="text-[11px] text-gray-500 dark:text-gray-400 leading-snug">
                {m.description}
              </p>
            </div>
          ))}
        </div>
      </div>

      {data.ratios && data.ratios.length > 0 && (
        <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
          <div>
            <h3 className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100">
              Efficiency, Financial Ratios & Sector KPIs
            </h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Working capital cycle, cash conversion, leverage, and sector-specific indicators
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {data.ratios.map((r: ForensicsMetric) => (
              <div
                key={r.name}
                title={r.description}
                className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-gray-500 dark:text-gray-400 cursor-help inline-flex items-center gap-1">
                    <span>{r.name}</span>
                    <span className="text-gray-400">ⓘ</span>
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                      STATUS_BADGE[r.status] || STATUS_BADGE['N/A']
                    }`}
                  >
                    {r.status}
                  </span>
                </div>
                <div className="text-lg font-bold text-gray-900 dark:text-gray-100">
                  {r.display_value}
                </div>
                <p className="text-[11px] text-gray-500 dark:text-gray-400 leading-snug">
                  {r.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {data.risk_metrics && (
        <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h3 className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100">
                Risk, Volatility & Risk-Return Analysis
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                1Y trailing daily return distribution ({data.risk_metrics.trading_days} trading days) — hover ⓘ for plain-English guides
              </p>
            </div>
            {data.risk_metrics.vix_value != null && (
              <span
                title={`${data.risk_metrics.vix_label} measures overall market fear/expected volatility over the next 30 days (<15 Calm, 15–22 Normal, >22 High Fear).`}
                className="px-2.5 py-1 rounded-full text-xs font-semibold bg-indigo-50 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-300 self-start sm:self-auto cursor-help"
              >
                {data.risk_metrics.vix_label}: {data.risk_metrics.vix_value.toFixed(2)} (
                {data.risk_metrics.vix_value < 15
                  ? 'Calm Market'
                  : data.risk_metrics.vix_value <= 22
                  ? 'Normal'
                  : 'High Fear'}
                ) ⓘ
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div
              title="Total price return over the last 12 months (excluding dividends)."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>1Y Return</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span
                className={`text-base font-bold block mt-0.5 ${
                  (data.risk_metrics.annualized_return_1y_pct ?? 0) >= 0
                    ? 'text-emerald-600 dark:text-emerald-400'
                    : 'text-red-600 dark:text-red-400'
                }`}
              >
                {data.risk_metrics.annualized_return_1y_pct != null
                  ? `${data.risk_metrics.annualized_return_1y_pct >= 0 ? '+' : ''}${data.risk_metrics.annualized_return_1y_pct.toFixed(2)}%`
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                12-month price gain or loss
              </span>
            </div>

            <div
              title="How much this stock beat (+) or trailed (-) the broad market index over the past year."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>vs {data.risk_metrics.benchmark_label || 'Benchmark'} (1Y)</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span
                className={`text-base font-bold block mt-0.5 ${
                  (data.risk_metrics.excess_return_1y_pct ?? 0) >= 0
                    ? 'text-emerald-600 dark:text-emerald-400'
                    : 'text-red-600 dark:text-red-400'
                }`}
              >
                {data.risk_metrics.excess_return_1y_pct != null
                  ? `${data.risk_metrics.excess_return_1y_pct >= 0 ? '+' : ''}${data.risk_metrics.excess_return_1y_pct.toFixed(2)}%`
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                {(data.risk_metrics.excess_return_1y_pct ?? 0) >= 0
                  ? 'Outperformed market index'
                  : 'Underperformed market index'}
              </span>
            </div>

            <div
              title="How wildly the price swings in a year. Under 20% is steady; 20–35% is moderate; above 35% is high-swing."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>Annual Volatility</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                {data.risk_metrics.annualized_volatility_pct != null
                  ? `${data.risk_metrics.annualized_volatility_pct.toFixed(2)}%`
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                {(data.risk_metrics.annualized_volatility_pct ?? 0) < 20
                  ? 'Low price swings'
                  : (data.risk_metrics.annualized_volatility_pct ?? 0) <= 35
                  ? 'Moderate price swings'
                  : 'High price swings'}
              </span>
            </div>

            <div
              title="Value at Risk (95%): On 19 out of 20 normal trading days, your single-day loss should not exceed this %."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>1D VaR (95%)</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-amber-600 dark:text-amber-400 block mt-0.5">
                {data.risk_metrics.var_95_1d_pct != null
                  ? `-${data.risk_metrics.var_95_1d_pct.toFixed(2)}%`
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                Normal bad-day loss limit (95% days)
              </span>
            </div>

            <div
              title="Expected Shortfall (CVaR): On the worst 5% of crash days, this is the average single-day drop."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>1D CVaR (95%)</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-red-600 dark:text-red-400 block mt-0.5">
                {data.risk_metrics.cvar_95_1d_pct != null
                  ? `-${data.risk_metrics.cvar_95_1d_pct.toFixed(2)}%`
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                Avg drop on worst 5% crash days
              </span>
            </div>

            <div
              title="Largest peak-to-bottom fall over the past 1 year — shows how much pain a holder had to sit through."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>1Y Max Drawdown</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-red-600 dark:text-red-400 block mt-0.5">
                {data.risk_metrics.max_drawdown_1y_pct != null
                  ? `${data.risk_metrics.max_drawdown_1y_pct.toFixed(2)}%`
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                Worst peak-to-bottom drop
              </span>
            </div>

            <div
              title="Return earned per unit of total risk above a safe FD/G-Sec rate. Above 1.0 is good; below 0 means a safe FD beat the stock."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>Sharpe Ratio</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                {data.risk_metrics.sharpe_ratio_1y != null
                  ? data.risk_metrics.sharpe_ratio_1y.toFixed(2)
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                {(data.risk_metrics.sharpe_ratio_1y ?? -1) >= 1
                  ? 'Strong risk-adjusted return (≥ 1)'
                  : (data.risk_metrics.sharpe_ratio_1y ?? -1) >= 0
                  ? 'Modest reward for risk (0–1)'
                  : 'Safe FD beat this risk (< 0)'}
              </span>
            </div>

            <div
              title="Like Sharpe, but only penalizes downside drops (ignores upside volatility). Above 1.5 is strong."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>Sortino Ratio</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                {data.risk_metrics.sortino_ratio_1y != null
                  ? data.risk_metrics.sortino_ratio_1y.toFixed(2)
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                {(data.risk_metrics.sortino_ratio_1y ?? -1) >= 1.5
                  ? 'Strong downside-adjusted return'
                  : (data.risk_metrics.sortino_ratio_1y ?? -1) >= 0
                  ? 'Modest vs. downside drops'
                  : 'Negative return vs. downside (< 0)'}
              </span>
            </div>

            <div
              title="1Y Return divided by worst drawdown. Above 1.0 means annual gains exceeded the worst fall."
              className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
            >
              <span className="text-xs text-gray-500 flex items-center justify-between">
                <span>Calmar Ratio</span>
                <span className="cursor-help text-gray-400">ⓘ</span>
              </span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                {data.risk_metrics.calmar_ratio_1y != null
                  ? data.risk_metrics.calmar_ratio_1y.toFixed(2)
                  : '—'}
              </span>
              <span className="text-[11px] text-gray-500 dark:text-gray-400">
                {(data.risk_metrics.calmar_ratio_1y ?? -1) >= 1
                  ? 'Gains exceeded max fall (≥ 1)'
                  : (data.risk_metrics.calmar_ratio_1y ?? -1) >= 0
                  ? 'Drawdown larger than 1Y gain'
                  : 'Negative return over drawdown'}
              </span>
            </div>
          </div>

          {(data.risk_metrics.r_squared_pct != null ||
            data.risk_metrics.tracking_error_pct != null) && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-gray-200 dark:border-gray-700">
              <div
                title="R-Squared: % of this stock's price movement explained by the broad market index (Nifty 50 / S&P 500). High R² = moves with market; low R² = stock-specific drivers."
                className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
              >
                <span className="text-xs text-gray-500 flex items-center justify-between">
                  <span>Market Risk (R²)</span>
                  <span className="cursor-help text-gray-400">ⓘ</span>
                </span>
                <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                  {data.risk_metrics.r_squared_pct != null
                    ? `${data.risk_metrics.r_squared_pct.toFixed(1)}%`
                    : '—'}
                </span>
                <span className="text-[11px] text-gray-500 dark:text-gray-400">
                  {data.risk_metrics.specific_risk_pct != null
                    ? `Specific Vol: ${data.risk_metrics.specific_risk_pct.toFixed(1)}%`
                    : 'Systematic share'}
                </span>
              </div>

              <div
                title="Tracking Error: How closely the stock follows the market index. Higher tracking error means larger active swings away from the index."
                className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
              >
                <span className="text-xs text-gray-500 flex items-center justify-between">
                  <span>Tracking Error</span>
                  <span className="cursor-help text-gray-400">ⓘ</span>
                </span>
                <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                  {data.risk_metrics.tracking_error_pct != null
                    ? `${data.risk_metrics.tracking_error_pct.toFixed(2)}%`
                    : '—'}
                </span>
                <span className="text-[11px] text-gray-500 dark:text-gray-400">
                  Active divergence vs. index
                </span>
              </div>

              <div
                title="Up / Down Capture: On days the market rises (Up) or falls (Down), how much % of that move the stock captures. Best is Up > 100% and Down < 100%."
                className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
              >
                <span className="text-xs text-gray-500 flex items-center justify-between">
                  <span>Up / Down Capture</span>
                  <span className="cursor-help text-gray-400">ⓘ</span>
                </span>
                <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                  {data.risk_metrics.up_capture_pct != null &&
                  data.risk_metrics.down_capture_pct != null
                    ? `${data.risk_metrics.up_capture_pct.toFixed(0)}% / ${data.risk_metrics.down_capture_pct.toFixed(0)}%`
                    : '—'}
                </span>
                <span className="text-[11px] text-gray-500 dark:text-gray-400">
                  Rally vs. selloff sensitivity
                </span>
              </div>

              <div
                title="Skewness: Negative (< -0.5) means occasional sharp crash days; Positive (> +0.5) means occasional sharp upside spikes."
                className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700"
              >
                <span className="text-xs text-gray-500 flex items-center justify-between">
                  <span>Tail Skewness</span>
                  <span className="cursor-help text-gray-400">ⓘ</span>
                </span>
                <span className="text-base font-bold text-gray-900 dark:text-gray-100 block mt-0.5">
                  {data.risk_metrics.skewness != null
                    ? data.risk_metrics.skewness.toFixed(2)
                    : '—'}
                </span>
                <span className="text-[11px] text-gray-500 dark:text-gray-400">
                  {(data.risk_metrics.skewness ?? 0) < -0.5
                    ? 'Left-tail crash bias'
                    : (data.risk_metrics.skewness ?? 0) > 0.5
                    ? 'Right-tail upside bias'
                    : 'Balanced return tails'}
                </span>
              </div>
            </div>
          )}

          {(data.risk_metrics.ff3_expected_return_pct != null ||
            data.risk_metrics.ff5_expected_return_pct != null ||
            data.risk_metrics.haugen_score != null) && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 border-t border-gray-200 dark:border-gray-700">
              {data.risk_metrics.ff3_expected_return_pct != null && (
                <div
                  title="Fama-French 3-Factor (Risk Model): Estimates required return from Market Beta + Size (Small vs Large Cap) + Value (Book-to-Market)."
                  className="rounded-lg border border-gray-200 dark:border-gray-700 p-3.5 space-y-1"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-gray-800 dark:text-gray-200 cursor-help inline-flex items-center gap-1">
                      <span>Fama-French 3-Factor Expected Return</span>
                      <span className="text-gray-400">ⓘ</span>
                    </span>
                    <span className="font-bold text-indigo-600 dark:text-indigo-400">
                      {data.risk_metrics.ff3_expected_return_pct.toFixed(2)}% / yr
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-500 dark:text-gray-400">
                    Size (SMB): {data.risk_metrics.ff3_size_factor || 'Neutral'} • Value (HML):{' '}
                    {data.risk_metrics.ff3_value_factor || 'Neutral'}
                  </p>
                </div>
              )}

              {data.risk_metrics.ff5_expected_return_pct != null && (
                <div
                  title="Fama-French 5-Factor + Carhart Momentum: Extends FF3 with Profitability (ROE), Asset Growth (CMA), and 12M Price Momentum (WML)."
                  className="rounded-lg border border-gray-200 dark:border-gray-700 p-3.5 space-y-1"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-gray-800 dark:text-gray-200 cursor-help inline-flex items-center gap-1">
                      <span>FF5 + Momentum Return</span>
                      <span className="text-gray-400">ⓘ</span>
                    </span>
                    <span className="font-bold text-indigo-600 dark:text-indigo-400">
                      {data.risk_metrics.ff5_expected_return_pct.toFixed(2)}% / yr
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-500 dark:text-gray-400">
                    Quality (RMW): {data.risk_metrics.ff5_quality_factor || 'Neutral'} • Mom (WML):{' '}
                    {data.risk_metrics.ff5_momentum_factor || 'Neutral'}
                  </p>
                </div>
              )}

              {data.risk_metrics.haugen_score != null && (
                <div
                  title="Robert A. Haugen Model (Behavioral Expected Return): Unlike risk models, Haugen showed low-volatility, profitable, value stocks historically beat high-volatility glamour stocks."
                  className="rounded-lg border border-gray-200 dark:border-gray-700 p-3.5 space-y-1"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-gray-800 dark:text-gray-200 cursor-help inline-flex items-center gap-1">
                      <span>Haugen Low-Vol Factor Model</span>
                      <span className="text-gray-400">ⓘ</span>
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        data.risk_metrics.haugen_signal === 'LOW-VOL QUALITY'
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300'
                          : data.risk_metrics.haugen_signal === 'HIGH-VOL GLAMOUR'
                          ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300'
                          : 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300'
                      }`}
                    >
                      {data.risk_metrics.haugen_signal} ({data.risk_metrics.haugen_score}/100)
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-500 dark:text-gray-400">
                    Behavioral Expected Return:{' '}
                    {data.risk_metrics.haugen_expected_return_pct != null
                      ? `${data.risk_metrics.haugen_expected_return_pct.toFixed(2)}% / yr`
                      : '—'}{' '}
                    (Low-Vol + ROE + Value)
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {data.valuation_bands && data.valuation_bands.length > 0 && (
        <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
          <div>
            <h3
              title="Shows how expensive or cheap the stock is today compared to its own multi-year Min, Median, and Max P/E & P/B multiples."
              className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100 cursor-help inline-flex items-center gap-1.5"
            >
              <span>Historical Valuation Bands</span>
              <span className="text-xs text-gray-400">ⓘ</span>
            </h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Multi-year Min / Median / Max valuation range vs. current multiple
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {data.valuation_bands.map((b) => {
              const span = Math.max(0.01, b.max_val - b.min_val);
              const medPct = Math.min(100, Math.max(0, ((b.median_val - b.min_val) / span) * 100));
              const curPct =
                b.current_val != null
                  ? Math.min(100, Math.max(0, ((b.current_val - b.min_val) / span) * 100))
                  : null;
              return (
                <div
                  key={b.metric}
                  className="rounded-lg border border-gray-200 dark:border-gray-700 p-3.5 space-y-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-gray-900 dark:text-gray-100">
                      {b.metric} ({b.years}Y)
                    </span>
                    <span className="text-indigo-600 dark:text-indigo-400 font-semibold">
                      Current: {b.current_val != null ? `${b.current_val}x` : '—'}
                    </span>
                  </div>
                  <div className="relative h-2.5 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
                    <div
                      className="absolute top-0 bottom-0 w-1 bg-gray-500 dark:bg-gray-300"
                      style={{ left: `${medPct}%` }}
                      title={`Median: ${b.median_val}x`}
                    />
                    {curPct != null && (
                      <div
                        className="absolute top-0 bottom-0 w-2 bg-indigo-600 rounded-full"
                        style={{ left: `calc(${curPct}% - 4px)` }}
                        title={`Current: ${b.current_val}x`}
                      />
                    )}
                  </div>
                  <div className="flex justify-between text-[11px] text-gray-500 dark:text-gray-400">
                    <span>Min: {b.min_val}x</span>
                    <span>Median: {b.median_val}x</span>
                    <span>Max: {b.max_val}x</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {data.shareholding && data.shareholding.source !== 'UNAVAILABLE' && (
        <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h3
                title="Shows who owns the company (Promoters, Foreign & Domestic Institutions, Retail). High promoter pledge (>20%) adds forced-selling risk."
                className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100 cursor-help inline-flex items-center gap-1.5"
              >
                <span>Shareholding Pattern & Promoter Pledge</span>
                <span className="text-xs text-gray-400">ⓘ</span>
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Source: {data.shareholding.source}
                {data.shareholding.latest_period ? ` • ${data.shareholding.latest_period}` : ''}
              </p>
            </div>
            <span
              className={`px-2.5 py-1 rounded-full text-xs font-semibold self-start sm:self-auto ${
                STATUS_BADGE[data.shareholding.pledge_status] || STATUS_BADGE['N/A']
              }`}
            >
              Pledge: {data.shareholding.pledge_status.replace('_', ' ')}
              {data.shareholding.pledged_pct != null
                ? ` (${data.shareholding.pledged_pct.toFixed(2)}%)`
                : ''}
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-4 gap-4 items-center">
            <div className="h-40 flex items-center justify-center">
              <Doughnut
                data={{
                  labels: ['Promoters', 'FII / FPI', 'DII', 'Public / Retail'],
                  datasets: [
                    {
                      data: [
                        data.shareholding.promoter_pct ?? 0,
                        data.shareholding.fii_pct ?? 0,
                        data.shareholding.dii_pct ?? 0,
                        data.shareholding.public_pct ?? 0,
                      ],
                      backgroundColor: [
                        'rgba(79, 70, 229, 0.8)',
                        'rgba(16, 185, 129, 0.8)',
                        'rgba(245, 158, 11, 0.8)',
                        'rgba(107, 114, 128, 0.7)',
                      ],
                    },
                  ],
                }}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } },
                }}
              />
            </div>
            <div className="lg:col-span-3 grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700">
              <span className="text-xs text-gray-500 block">
                {data.shareholding.source === 'YFINANCE' ? 'Insiders' : 'Promoters'}
              </span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100">
                {data.shareholding.promoter_pct != null
                  ? `${data.shareholding.promoter_pct.toFixed(2)}%`
                  : '—'}
              </span>
            </div>
            <div className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700">
              <span className="text-xs text-gray-500 block">
                {data.shareholding.source === 'YFINANCE' ? 'Institutions' : 'FII / FPI'}
              </span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100">
                {data.shareholding.fii_pct != null
                  ? `${data.shareholding.fii_pct.toFixed(2)}%`
                  : '—'}
              </span>
            </div>
            <div className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700">
              <span className="text-xs text-gray-500 block">DII</span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100">
                {data.shareholding.dii_pct != null
                  ? `${data.shareholding.dii_pct.toFixed(2)}%`
                  : '—'}
              </span>
            </div>
            <div className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700">
              <span className="text-xs text-gray-500 block">Public / Retail</span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100">
                {data.shareholding.public_pct != null
                  ? `${data.shareholding.public_pct.toFixed(2)}%`
                  : '—'}
              </span>
            </div>
            <div className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-3 border border-gray-100 dark:border-gray-700">
              <span className="text-xs text-gray-500 block">Promoter Pledged</span>
              <span className="text-base font-bold text-gray-900 dark:text-gray-100">
                {data.shareholding.pledged_pct != null
                  ? `${data.shareholding.pledged_pct.toFixed(2)}%`
                  : 'N/A'}
              </span>
            </div>
            </div>
          </div>

          {data.shareholding.quarters.length > 1 && (
            <div className="overflow-x-auto">
              <table className="min-w-full text-xs sm:text-sm">
                <thead>
                  <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                    <th className="py-2 pr-4 font-medium">Quarter</th>
                    <th className="py-2 px-3 font-medium text-right">Promoter %</th>
                    <th className="py-2 px-3 font-medium text-right">FII %</th>
                    <th className="py-2 px-3 font-medium text-right">DII %</th>
                    <th className="py-2 px-3 font-medium text-right">Public %</th>
                    <th className="py-2 pl-3 font-medium text-right">Pledged %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                  {data.shareholding.quarters.map((q) => (
                    <tr key={q.period}>
                      <td className="py-2 pr-4 font-medium text-gray-800 dark:text-gray-200 whitespace-nowrap">
                        {q.period}
                      </td>
                      <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300">
                        {q.promoter_pct != null ? `${q.promoter_pct.toFixed(2)}%` : '—'}
                      </td>
                      <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300">
                        {q.fii_pct != null ? `${q.fii_pct.toFixed(2)}%` : '—'}
                      </td>
                      <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300">
                        {q.dii_pct != null ? `${q.dii_pct.toFixed(2)}%` : '—'}
                      </td>
                      <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300">
                        {q.public_pct != null ? `${q.public_pct.toFixed(2)}%` : '—'}
                      </td>
                      <td className="py-2 pl-3 text-right text-gray-700 dark:text-gray-300">
                        {q.pledged_pct != null ? `${q.pledged_pct.toFixed(2)}%` : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {data.insider_trading &&
        data.insider_trading.source !== 'UNAVAILABLE' &&
        data.insider_trading.recent_trades.length > 0 && (
          <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div>
                <h3
                  title="Tracks whether promoters, directors, or key executives are buying or selling their own company's shares over the last 12 months."
                  className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100 cursor-help inline-flex items-center gap-1.5"
                >
                  <span>Insider Trading (SEBI PIT Disclosures)</span>
                  <span className="text-xs text-gray-400">ⓘ</span>
                </h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Last {Math.round((data.insider_trading.lookback_days ?? 365) / 30)}M • Buys: {data.insider_trading.buy_count} • Sells: {data.insider_trading.sell_count} • Net Value:{' '}
                  ₹{(data.insider_trading.net_value / 1e7).toFixed(2)} Cr
                </p>
              </div>
              <span
                className={`px-2.5 py-1 rounded-full text-xs font-semibold self-start sm:self-auto ${
                  STATUS_BADGE[data.insider_trading.net_sentiment] || STATUS_BADGE.NEUTRAL
                }`}
              >
                {data.insider_trading.net_sentiment.replace('_', ' ')}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="min-w-full text-xs sm:text-sm">
                <thead>
                  <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                    <th className="py-2 pr-3 font-medium">Date</th>
                    <th className="py-2 px-3 font-medium">Acquirer / Seller</th>
                    <th className="py-2 px-3 font-medium">Category</th>
                    <th className="py-2 px-3 font-medium">Type</th>
                    <th className="py-2 px-3 font-medium text-right">Shares</th>
                    <th className="py-2 pl-3 font-medium text-right">Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                  {data.insider_trading.recent_trades.map((t, idx) => (
                    <tr key={`${t.date}-${t.person}-${idx}`}>
                      <td className="py-2 pr-3 text-gray-600 dark:text-gray-400 whitespace-nowrap">
                        {t.date}
                      </td>
                      <td className="py-2 px-3 font-medium text-gray-800 dark:text-gray-200">
                        {t.person}
                      </td>
                      <td className="py-2 px-3 text-gray-600 dark:text-gray-400 whitespace-nowrap">
                        {t.category}
                      </td>
                      <td
                        className={`py-2 px-3 font-semibold whitespace-nowrap ${
                          t.transaction_type.toLowerCase().includes('buy')
                            ? 'text-emerald-600 dark:text-emerald-400'
                            : t.transaction_type.toLowerCase().includes('sell')
                            ? 'text-red-600 dark:text-red-400'
                            : 'text-gray-600 dark:text-gray-300'
                        }`}
                      >
                        {t.transaction_type}
                      </td>
                      <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300 whitespace-nowrap">
                        {t.shares != null ? t.shares.toLocaleString() : '—'}
                      </td>
                      <td className="py-2 pl-3 text-right text-gray-700 dark:text-gray-300 whitespace-nowrap">
                        {t.value != null ? `₹${(t.value / 1e5).toFixed(2)} L` : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

      {data.common_size_pnl.length > 0 && csKeys.length > 0 && (
        <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-3">
          <div>
            <h3 className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100">
              Common-Size P&L (% of Revenue)
            </h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Cost structure & margin progression normalized to annual sales
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                  <th className="py-2 pr-4 font-medium sticky left-0 bg-white dark:bg-gray-800">Line Item (% Sales)</th>
                  {[...data.common_size_pnl].reverse().map((p) => (
                    <th key={p.label} className="py-2 px-3 font-medium text-right whitespace-nowrap">
                      {p.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                {csKeys.map((key) => (
                  <tr key={key}>
                    <td className="py-2 pr-4 font-medium text-gray-800 dark:text-gray-200 whitespace-nowrap sticky left-0 bg-white dark:bg-gray-800">
                      {formatMetricName(key)}
                    </td>
                    {[...data.common_size_pnl].reverse().map((p) => {
                      const val = p.items_pct?.[key];
                      return (
                        <td
                          key={`${key}-${p.label}`}
                          className="py-2 px-3 text-right text-gray-700 dark:text-gray-300 whitespace-nowrap"
                        >
                          {val != null ? `${val.toFixed(2)}%` : '—'}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ManagementQualityChecklistCard assetId={assetId} />
    </div>
  );
};
