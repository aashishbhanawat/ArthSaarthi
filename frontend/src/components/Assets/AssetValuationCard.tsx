import React, { useCallback, useEffect, useState } from 'react';
import { getAssetValuation } from '../../services/assetApi';
import { AssetValuationResponse, ValuationAssumptions } from '../../types/asset';

interface AssetValuationCardProps {
  assetId: string;
  currency: string;
  isVisible: boolean;
}

const VERDICT_BADGE: Record<AssetValuationResponse['verdict'], string> = {
  UNDERVALUED: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  FAIRLY_VALUED: 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300',
  OVERVALUED: 'bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300',
  INSUFFICIENT_DATA: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
};

export const AssetValuationCard: React.FC<AssetValuationCardProps> = ({
  assetId,
  currency,
  isVisible,
}) => {
  const [valuation, setValuation] = useState<AssetValuationResponse | null>(null);
  const [assumptions, setAssumptions] = useState<ValuationAssumptions | null>(null);
  const [loading, setLoading] = useState(false);

  const sym = currency === 'USD' ? '$' : '₹';

  const loadValuation = useCallback(
    async (overrides?: Partial<ValuationAssumptions>) => {
      setLoading(true);
      try {
        const res = await getAssetValuation(assetId, overrides);
        setValuation(res);
        setAssumptions(res.assumptions);
      } catch {
        setValuation(null);
      } finally {
        setLoading(false);
      }
    },
    [assetId]
  );

  useEffect(() => {
    if (isVisible) {
      loadValuation();
    }
  }, [isVisible, loadValuation]);

  if (!isVisible) return null;
  if (!valuation && loading) {
    return (
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 animate-pulse h-48" />
    );
  }
  if (!valuation || valuation.models.length === 0) return null;

  const upside = valuation.composite_upside_pct;

  return (
    <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
            Intrinsic Valuation Models
          </h2>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {valuation.is_financial_sector
              ? 'Financials mode (Justified P/B & Multiples)'
              : 'Corporate mode (5Y DCF, Graham Number & Multiples)'}
          </p>
        </div>

        <div className="flex items-center gap-3">
          {valuation.composite_fair_value != null && (
            <div className="text-right">
              <div className="text-xs text-gray-500 dark:text-gray-400">Composite Fair Value</div>
              <div className="text-lg font-bold text-gray-900 dark:text-gray-100">
                {sym}{valuation.composite_fair_value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                {upside != null && (
                  <span
                    className={`ml-2 text-xs font-semibold ${
                      upside >= 0
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : 'text-rose-600 dark:text-rose-400'
                    }`}
                  >
                    ({upside >= 0 ? '+' : ''}
                    {upside.toFixed(1)}%)
                  </span>
                )}
              </div>
            </div>
          )}
          <span
            className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
              VERDICT_BADGE[valuation.verdict]
            }`}
          >
            {valuation.verdict.replace('_', ' ')}
          </span>
        </div>
      </div>

      {/* Model Breakdown */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {valuation.models.map((m) => (
          <div
            key={m.model_name}
            className="p-3 rounded-lg border border-gray-100 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-900/30 flex items-center justify-between gap-2"
          >
            <div>
              <div className="text-xs font-semibold text-gray-800 dark:text-gray-200">
                {m.model_name}
              </div>
              <div className="text-[11px] text-gray-500 dark:text-gray-400">{m.summary}</div>
            </div>
            <div className="text-right shrink-0">
              <div className="text-sm font-bold text-gray-900 dark:text-gray-100">
                {sym}{m.intrinsic_value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
              </div>
              {m.upside_pct != null && (
                <div
                  className={`text-[11px] font-medium ${
                    m.upside_pct >= 0
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : 'text-rose-600 dark:text-rose-400'
                  }`}
                >
                  {m.upside_pct >= 0 ? '+' : ''}
                  {m.upside_pct.toFixed(1)}%
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Editable Assumptions */}
      {assumptions && (
        <div className="pt-3 border-t border-gray-100 dark:border-gray-700 space-y-2">
          <div className="text-xs font-medium text-gray-600 dark:text-gray-300">
            Stress-Test Assumptions
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
            {(
              [
                ['growth_rate_pct', 'Growth %'],
                ['discount_rate_pct', 'WACC / CoE %'],
                ['terminal_growth_pct', 'Terminal %'],
                ['target_pe', 'Target P/E'],
                ['target_ev_ebitda', 'EV/EBITDA'],
              ] as [keyof ValuationAssumptions, string][]
            ).map(([field, label]) => (
              <label key={field} className="text-[11px] text-gray-500 dark:text-gray-400">
                {label}
                <input
                  type="number"
                  step="0.5"
                  value={assumptions[field]}
                  onChange={(e) =>
                    setAssumptions({ ...assumptions, [field]: Number(e.target.value) })
                  }
                  className="mt-0.5 w-full rounded border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 text-xs text-gray-900 dark:text-gray-100 px-2 py-1"
                />
              </label>
            ))}
          </div>
          <button
            type="button"
            disabled={loading}
            onClick={() => loadValuation(assumptions)}
            className="px-3 py-1.5 rounded-lg text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? 'Recalculating...' : 'Recalculate Valuation'}
          </button>
        </div>
      )}
    </div>
  );
};
