import React from 'react';
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip as ChartTooltip,
} from 'chart.js';
import { Bar, Line } from 'react-chartjs-2';
import { AssetHistoryPoint, PriceRange } from '../../types/asset';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Filler,
  ChartTooltip
);

interface AssetPriceChartProps {
  points: AssetHistoryPoint[];
  currency: string;
  range: PriceRange;
  onRangeChange: (range: PriceRange) => void;
  isLoading: boolean;
  isNonMarketAsset?: boolean;
}

const RANGES: PriceRange[] = ['1M', '3M', '6M', '1Y', '3Y', '5Y', 'ALL'];

const formatMoney = (val: number, currency: string) => {
  const sym = currency === 'USD' ? '$' : '₹';
  return `${sym}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
};

export const AssetPriceChart: React.FC<AssetPriceChartProps> = ({
  points,
  currency,
  range,
  onRangeChange,
  isLoading,
  isNonMarketAsset = false,
}) => {
  const hasVolume = points.some((p) => p.volume != null && p.volume > 0);
  const firstClose = points.length > 0 ? points[0].close : null;
  const lastClose = points.length > 0 ? points[points.length - 1].close : null;
  const periodChangePct =
    firstClose && lastClose && firstClose > 0
      ? ((lastClose - firstClose) / firstClose) * 100
      : null;
  const isPositive = periodChangePct === null || periodChangePct >= 0;
  const strokeColor = isPositive ? '#10b981' : '#f43f5e';
  const fillColor = isPositive ? 'rgba(16, 185, 129, 0.16)' : 'rgba(244, 63, 94, 0.16)';

  const labels = points.map((p) => p.date);
  const priceData = {
    labels,
    datasets: [
      {
        label: 'Close',
        data: points.map((p) => p.close),
        borderColor: strokeColor,
        backgroundColor: fillColor,
        borderWidth: 2,
        pointRadius: 0,
        pointHoverRadius: 4,
        fill: true,
        tension: 0.2,
      },
    ],
  };

  const priceOptions = {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index' as const, intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          label: (ctx: { parsed: { y: number | null } }) =>
            ctx.parsed.y != null ? `Close: ${formatMoney(ctx.parsed.y, currency)}` : '',
        },
      },
    },
    scales: {
      x: { grid: { display: false }, ticks: { maxTicksLimit: 6, font: { size: 11 } } },
      y: {
        ticks: {
          font: { size: 11 },
          callback: (val: string | number) => formatMoney(Number(val), currency),
        },
      },
    },
  };

  const volumeData = {
    labels,
    datasets: [
      {
        label: 'Volume',
        data: points.map((p) => p.volume ?? 0),
        backgroundColor: 'rgba(99, 102, 241, 0.55)',
      },
    ],
  };

  const volumeOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      x: { display: false },
      y: {
        ticks: {
          maxTicksLimit: 3,
          font: { size: 10 },
          callback: (val: string | number) => `${(Number(val) / 1e6).toFixed(1)}M`,
        },
      },
    },
  };

  return (
    <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
            Price History
          </h2>
          {periodChangePct !== null && (
            <span
              className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                isPositive
                  ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                  : 'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300'
              }`}
            >
              {isPositive ? '+' : ''}
              {periodChangePct.toFixed(2)}% ({range})
            </span>
          )}
        </div>

        <div
          className="flex items-center gap-1 overflow-x-auto pb-1 sm:pb-0"
          role="group"
          aria-label="Chart timeframe"
        >
          {RANGES.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => onRangeChange(r)}
              className={`min-h-[36px] sm:min-h-[32px] px-3 py-1 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
                range === r
                  ? 'bg-blue-600 text-white'
                  : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-300 dark:hover:bg-gray-600'
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      </div>

      {isNonMarketAsset ? (
        <div className="h-60 flex items-center justify-center text-sm text-gray-500 dark:text-gray-400 bg-gray-50 dark:bg-gray-900/40 rounded-lg">
          Price history chart is not applicable for fixed-income instruments.
        </div>
      ) : isLoading ? (
        <div
          className="h-64 animate-pulse bg-gray-100 dark:bg-gray-700/50 rounded-lg"
          data-testid="chart-skeleton"
        />
      ) : points.length === 0 ? (
        <div className="h-60 flex items-center justify-center text-sm text-gray-500 dark:text-gray-400 bg-gray-50 dark:bg-gray-900/40 rounded-lg">
          No historical price data available for this timeframe.
        </div>
      ) : (
        <div className="space-y-2">
          <div className="h-60 sm:h-72 w-full">
            <Line data={priceData} options={priceOptions} />
          </div>
          {hasVolume && (
            <div className="h-20 w-full">
              <Bar data={volumeData} options={volumeOptions} />
            </div>
          )}
        </div>
      )}
    </div>
  );
};
