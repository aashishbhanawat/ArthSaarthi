import React, { useCallback, useEffect, useState } from 'react';
import { getExpectedReturn, saveExpectedReturn } from '../../services/assetApi';
import { ExpectedReturnResponse } from '../../types/asset';

interface Props {
  assetId: string;
}

const SIGNAL_BADGE: Record<string, string> = {
  ATTRACTIVE: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  REASONABLE: 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300',
  UNATTRACTIVE: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  'N/A': 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300',
};

export const ExpectedReturnCard: React.FC<Props> = ({ assetId }) => {
  const [data, setData] = useState<ExpectedReturnResponse | null>(null);
  const [horizon, setHorizon] = useState(5);
  const [epsCagr, setEpsCagr] = useState(12);
  const [divYield, setDivYield] = useState(0);
  const [exitPe, setExitPe] = useState(20);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await getExpectedReturn(assetId);
      if (!res || typeof res.horizon_years !== 'number') return;
      setData(res);
      setHorizon(res.horizon_years);
      setEpsCagr(res.eps_cagr_pct);
      setDivYield(res.dividend_yield_pct);
      if (res.target_exit_pe) setExitPe(res.target_exit_pe);
    } catch {
      // Non-fatal
    }
  }, [assetId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRecalculate = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const res = await getExpectedReturn(assetId, {
        horizon_years: horizon,
        eps_cagr_pct: epsCagr,
        dividend_yield_pct: divYield,
        target_exit_pe: exitPe,
      });
      setData(res);
    } catch {
      setFeedback({ type: 'error', text: 'Failed to recalculate expected return.' });
    } finally {
      setSaving(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const res = await saveExpectedReturn(assetId, {
        horizon_years: horizon,
        eps_cagr_pct: epsCagr,
        dividend_yield_pct: divYield,
        target_exit_pe: exitPe,
      });
      setData(res);
      setFeedback({ type: 'success', text: 'Expected return assumptions saved.' });
    } catch {
      setFeedback({ type: 'error', text: 'Could not save expected return assumptions.' });
    } finally {
      setSaving(false);
    }
  };

  if (!data) return null;

  return (
    <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-gray-900 dark:text-gray-100">
            Expected Return Model [ANNUAL]
          </h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {data.rationale}
          </p>
        </div>
        <span
          className={`px-2.5 py-1 rounded-full text-xs font-semibold self-start sm:self-auto ${
            SIGNAL_BADGE[data.signal] || SIGNAL_BADGE['N/A']
          }`}
        >
          {data.signal}
          {data.total_expected_return_pct !== null && data.total_expected_return_pct !== undefined
            ? ` (${data.total_expected_return_pct}% p.a.)`
            : ''}
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/40">
          <p className="text-[11px] text-gray-500">TTM EPS / Cur P/E</p>
          <p className="text-sm font-semibold">
            {data.ttm_eps ?? '-'} / {data.current_pe ? `${data.current_pe}x` : '-'}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/40">
          <p className="text-[11px] text-gray-500">{data.horizon_years}Y Terminal EPS</p>
          <p className="text-sm font-semibold">{data.projected_eps_terminal ?? '-'}</p>
        </div>
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/40">
          <p className="text-[11px] text-gray-500">Projected Exit Price</p>
          <p className="text-sm font-semibold">
            {data.projected_exit_price ? `${data.currency} ${data.projected_exit_price}` : '-'}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-900/40">
          <p className="text-[11px] text-gray-500">Return Attribution</p>
          <p className="text-xs font-medium">
            EPS {data.eps_growth_contribution_pct ?? 0}% &bull; P/E{' '}
            {data.multiple_rerating_contribution_pct ?? 0}% &bull; Div{' '}
            {data.dividend_contribution_pct ?? 0}%
          </p>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
        <div>
          <label className="block text-xs mb-1">Horizon (Years)</label>
          <input
            type="number"
            min={1}
            max={15}
            value={horizon}
            onChange={(e) => setHorizon(Number(e.target.value))}
            className="input w-full text-sm"
          />
        </div>
        <div>
          <label className="block text-xs mb-1">EPS CAGR (%)</label>
          <input
            type="number"
            step="0.5"
            min={-50}
            max={100}
            value={epsCagr}
            onChange={(e) => setEpsCagr(Number(e.target.value))}
            className="input w-full text-sm"
          />
        </div>
        <div>
          <label className="block text-xs mb-1">Dividend Yield (%)</label>
          <input
            type="number"
            step="0.1"
            min={0}
            max={30}
            value={divYield}
            onChange={(e) => setDivYield(Number(e.target.value))}
            className="input w-full text-sm"
          />
        </div>
        <div>
          <label className="block text-xs mb-1">Target Exit P/E (x)</label>
          <input
            type="number"
            step="0.5"
            min={1}
            max={150}
            value={exitPe}
            onChange={(e) => setExitPe(Number(e.target.value))}
            className="input w-full text-sm"
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void handleRecalculate()}
          disabled={saving}
          className="btn btn-secondary text-xs"
        >
          Recalculate
        </button>
        <button
          type="button"
          onClick={() => void handleSave()}
          disabled={saving}
          className="btn btn-primary text-xs"
        >
          {saving ? 'Saving...' : 'Save Expected Return'}
        </button>
      </div>
      {feedback && (
        <p
          className={`text-xs ${
            feedback.type === 'success'
              ? 'text-emerald-600 dark:text-emerald-400'
              : 'text-red-600 dark:text-red-400'
          }`}
        >
          {feedback.text}
        </p>
      )}
    </div>
  );
};
