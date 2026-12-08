import React from 'react';
import { Link } from 'react-router-dom';
import { usePrivacy } from '../../context/PrivacyContext';
import { AssetUserPosition } from '../../types/asset';

interface AssetPositionCardProps {
  position: AssetUserPosition | null;
}

const formatINR = (val: number | string) =>
  `₹${Number(val).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;

export const AssetPositionCard: React.FC<AssetPositionCardProps> = ({ position }) => {
  const { isPrivacyMode } = usePrivacy();

  if (!position || Number(position.total_quantity) <= 0) {
    return null;
  }

  const pnl = Number(position.unrealized_pnl);
  const isGain = pnl >= 0;
  const mask = (text: string) => (isPrivacyMode ? '••••••' : text);

  return (
    <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
          Your Position
        </h2>
        <span
          className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
            isGain
              ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
              : 'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300'
          }`}
        >
          {isGain ? '+' : ''}
          {position.unrealized_pnl_pct.toFixed(2)}%
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/50">
          <div className="text-xs text-gray-500 dark:text-gray-400">Quantity</div>
          <div className="text-sm font-semibold text-gray-900 dark:text-gray-100 mt-0.5">
            {mask(Number(position.total_quantity).toLocaleString())}
          </div>
        </div>
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/50">
          <div className="text-xs text-gray-500 dark:text-gray-400">Avg. Buy Price</div>
          <div className="text-sm font-semibold text-gray-900 dark:text-gray-100 mt-0.5">
            {mask(formatINR(position.avg_buy_price))}
          </div>
        </div>
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/50">
          <div className="text-xs text-gray-500 dark:text-gray-400">Invested</div>
          <div className="text-sm font-semibold text-gray-900 dark:text-gray-100 mt-0.5">
            {mask(formatINR(position.total_invested))}
          </div>
        </div>
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/50">
          <div className="text-xs text-gray-500 dark:text-gray-400">Current Value</div>
          <div className="text-sm font-semibold text-gray-900 dark:text-gray-100 mt-0.5">
            {mask(formatINR(position.current_value))}
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-gray-100 dark:border-gray-700">
        <span className="text-sm text-gray-600 dark:text-gray-300">Unrealized P&L</span>
        <span
          className={`text-sm font-bold ${
            isGain ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
          }`}
        >
          {mask(`${isGain ? '+' : ''}${formatINR(pnl)}`)}
        </span>
      </div>

      {position.portfolios.length > 0 && (
        <div className="space-y-1.5 pt-2 border-t border-gray-100 dark:border-gray-700">
          <div className="text-xs font-medium text-gray-500 dark:text-gray-400">
            Held in Portfolios
          </div>
          {position.portfolios.map((pf) => (
            <Link
              key={pf.portfolio_id}
              to={`/portfolios/${pf.portfolio_id}`}
              className="flex items-center justify-between text-xs py-1 text-blue-600 dark:text-blue-400 hover:underline"
            >
              <span>{pf.portfolio_name}</span>
              <span>
                {mask(`${Number(pf.quantity).toLocaleString()} units • ${formatINR(pf.current_value)}`)}
              </span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
};
