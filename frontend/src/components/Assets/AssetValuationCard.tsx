import React, { useCallback, useEffect, useState } from 'react';
import {
  getAssetThesis,
  getAssetValuation,
  saveAssetThesis,
} from '../../services/assetApi';
import { ExpectedReturnCard } from './ExpectedReturnCard';
import {
  AssetValuationQueryParams,
  AssetValuationResponse,
  ValuationAssumptions,
} from '../../types/asset';

interface AssetValuationCardProps {
  assetId: string;
  currency: string;
  refreshKey?: number;
}

const VERDICT_STYLE: Record<string, string> = {
  UNDERVALUED: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  FAIRLY_VALUED: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300',
  OVERVALUED: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  INSUFFICIENT_DATA: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
};

const PLAYBOOK_OPTIONS = [
  { value: '', label: 'Auto-Detect Playbook' },
  { value: 'MANUFACTURING_CYCLICAL', label: 'Manufacturing & Cyclicals' },
  { value: 'IT_TECH', label: 'IT & Asset-Light Tech' },
  { value: 'CONSUMER_PHARMA', label: 'Consumer & Pharma' },
  { value: 'BANK_NBFC', label: 'Banks & NBFCs' },
  { value: 'INSURANCE', label: 'Insurance' },
  { value: 'HOLDING_CONGLOMERATE', label: 'Holding & Conglomerates' },
];

const getModelTooltip = (modelName: string): string => {
  if (modelName.startsWith('2-Stage DCF')) {
    return 'Discounts the next 10 years of Free Cash Flow back to today using WACC.';
  }
  if (modelName.startsWith('SSGR')) {
    return '10Y DCF using only the growth rate the company can fund from internal profits without extra debt or share dilution.';
  }
  if (modelName.startsWith('Residual Income')) {
    return 'Values a bank/insurer by its Book Value + future profits earned above its cost of capital (ω=0.7 means excess ROE fades 30% per year toward average).';
  }
  if (modelName === 'Graham Number') {
    return "Benjamin Graham's conservative value ceiling: √(22.5 × EPS × Book Value).";
  }
  if (modelName === 'Graham Growth') {
    return "Benjamin Graham's growth-adjusted formula factoring in expected EPS growth and AAA bond yields.";
  }
  if (modelName.startsWith('Dhandho')) {
    return 'Owner Earnings: cash profit after maintenance CapEx, valued conservatively.';
  }
  if (modelName.startsWith('DDM')) {
    return 'Dividend Discount Model: values the stock based on future growing dividends.';
  }
  if (modelName.startsWith('Peter Lynch')) {
    return 'PEG = 1 rule: fair P/E equals expected earnings growth % + dividend yield %.';
  }
  if (modelName.startsWith('Earnings Multiple')) {
    return 'Multiplies current EPS by historical median or sector-appropriate P/E.';
  }
  if (modelName.startsWith('EV/EBITDA')) {
    return 'Enterprise Value multiple — compares capital-heavy businesses regardless of debt.';
  }
  if (modelName.startsWith('EV/Sales')) {
    return 'Growth valuation using Rule of 40 (Revenue Growth % + EBITDA Margin %) — ideal for high-growth companies reinvesting profits.';
  }
  if (modelName.startsWith('3 P/E')) {
    return '3 P/E Principles: Caps buy price using Base PE (100 ÷ G-Sec Yield), Conservative EPS (min of latest & 3Y avg), SSGR/FCF moat premiums (30% discount if gates fail), and Earnings Yield vs. G-Sec gate.';
  }
  if (modelName.startsWith('SOTP')) {
    return 'Sum-of-the-Parts: Core business value + Investments after a Holding Company discount.';
  }
  return 'Intrinsic fair value estimate.';
};

export const AssetValuationCard: React.FC<AssetValuationCardProps> = ({
  assetId,
  currency,
  refreshKey = 0,
}) => {
  const [data, setData] = useState<AssetValuationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Partial<ValuationAssumptions>>({});
  const [playbookOverride, setPlaybookOverride] = useState<string>('');
  const [holdingDiscount, setHoldingDiscount] = useState<number>(40);
  const [capexOverride, setCapexOverride] = useState<string>('');

  // Thesis state
  const [targetBuyPrice, setTargetBuyPrice] = useState<string>('');
  const [marginOfSafety, setMarginOfSafety] = useState<string>('20');
  const [thesisNotes, setThesisNotes] = useState<string>('');
  const [savingThesis, setSavingThesis] = useState(false);
  const [thesisStatus, setThesisStatus] = useState<string | null>(null);

  const sym = currency === 'USD' ? '$' : '₹';

  const loadValuation = useCallback(
    async (params?: AssetValuationQueryParams) => {
      setLoading(true);
      setError(null);
      try {
        const res = await getAssetValuation(assetId, params);
        setData(res);
        setDraft(res.assumptions);
      } catch {
        setError('Unable to compute valuation models.');
      } finally {
        setLoading(false);
      }
    },
    [assetId]
  );

  useEffect(() => {
    loadValuation();
    getAssetThesis(assetId)
      .then((thesis) => {
        if (thesis.playbook_override) setPlaybookOverride(thesis.playbook_override);
        if (thesis.target_buy_price != null) setTargetBuyPrice(String(thesis.target_buy_price));
        if (thesis.margin_of_safety_pct != null) setMarginOfSafety(String(thesis.margin_of_safety_pct));
        if (thesis.thesis_notes) setThesisNotes(thesis.thesis_notes);
      })
      .catch(() => {
        // Optional thesis endpoint; ignore if unavailable
      });
  }, [assetId, loadValuation, refreshKey]);

  const handleApply = (e: React.FormEvent) => {
    e.preventDefault();
    const parsedCapex = capexOverride.trim() !== '' ? Number(capexOverride) : undefined;
    loadValuation({
      ...draft,
      ...(playbookOverride ? { playbook_override: playbookOverride } : {}),
      holding_discount_pct: holdingDiscount,
      ...(parsedCapex !== undefined && !Number.isNaN(parsedCapex)
        ? { capex_override: parsedCapex }
        : {}),
    });
  };

  const handlePlaybookChange = (nextPlaybook: string) => {
    setPlaybookOverride(nextPlaybook);
    const parsedCapex = capexOverride.trim() !== '' ? Number(capexOverride) : undefined;
    loadValuation({
      ...draft,
      ...(nextPlaybook ? { playbook_override: nextPlaybook } : {}),
      holding_discount_pct: holdingDiscount,
      ...(parsedCapex !== undefined && !Number.isNaN(parsedCapex)
        ? { capex_override: parsedCapex }
        : {}),
    });
  };

  const handleSaveThesis = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingThesis(true);
    setThesisStatus(null);
    try {
      await saveAssetThesis(assetId, {
        playbook_override: playbookOverride || null,
        scenarios_json: draft as Record<string, unknown>,
        target_buy_price: targetBuyPrice ? Number(targetBuyPrice) : null,
        margin_of_safety_pct: marginOfSafety ? Number(marginOfSafety) : null,
        thesis_notes: thesisNotes || null,
      });
      setThesisStatus('Thesis & assumptions saved.');
    } catch {
      setThesisStatus('Failed to save thesis.');
    } finally {
      setSavingThesis(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 animate-pulse space-y-3">
        <div className="h-5 w-48 bg-gray-200 dark:bg-gray-700 rounded" />
        <div className="h-24 bg-gray-200 dark:bg-gray-700 rounded" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 text-sm text-red-600 dark:text-red-400">
        {error || 'No valuation data.'}
      </div>
    );
  }

  const waccGridVals = Array.from(
    new Set((data.sensitivity_matrix || []).map((c) => c.wacc_pct))
  ).sort((a, b) => a - b);
  const tgGridVals = Array.from(
    new Set((data.sensitivity_matrix || []).map((c) => c.terminal_growth_pct))
  ).sort((a, b) => a - b);

  return (
    <div className="space-y-6">
      <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
              Intrinsic Valuation & Stress Test
            </h2>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Playbook: {data.playbook.replace(/_/g, ' ')} •{' '}
              {data.is_financial_sector
                ? 'Financial sector mode (Residual Income / Multiples)'
                : 'Corporate mode (2-Stage DCF, Graham, Lynch & Multiples)'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {data.investment_style && (
              <span
                title={data.style_rationale || 'Classified from P/E, P/B, growth rate, and dividend yield.'}
                className={`px-2.5 py-1 rounded-full text-xs font-semibold cursor-help ${
                  data.investment_style === 'GROWTH'
                    ? 'bg-purple-100 text-purple-800 dark:bg-purple-900/30 dark:text-purple-300'
                    : data.investment_style === 'VALUE'
                    ? 'bg-teal-100 text-teal-800 dark:bg-teal-900/30 dark:text-teal-300'
                    : 'bg-sky-100 text-sky-800 dark:bg-sky-900/30 dark:text-sky-300'
                }`}
              >
                Style: {data.investment_style} ⓘ
              </span>
            )}
            <select
              aria-label="Sector Playbook"
              value={playbookOverride}
              onChange={(e) => handlePlaybookChange(e.target.value)}
              className="text-xs rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-100 px-2.5 py-1.5"
            >
              {PLAYBOOK_OPTIONS.map((opt) => (
                <option key={opt.value || 'auto'} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <span
              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                VERDICT_STYLE[data.verdict] || VERDICT_STYLE.INSUFFICIENT_DATA
              }`}
            >
              {data.verdict.replace('_', ' ')}
            </span>
          </div>
        </div>

        {/* Composite Fair Value Banner */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 rounded-xl bg-gray-50 dark:bg-gray-900/40 p-4 border border-gray-100 dark:border-gray-700">
          <div>
            <span className="text-xs text-gray-500 dark:text-gray-400 block">
              Composite Fair Value
            </span>
            <span className="text-xl font-bold text-gray-900 dark:text-gray-100">
              {data.composite_fair_value != null
                ? `${sym}${data.composite_fair_value.toLocaleString(undefined, {
                    maximumFractionDigits: 2,
                  })}`
                : 'N/A'}
            </span>
          </div>
          <div>
            <span className="text-xs text-gray-500 dark:text-gray-400 block">
              Current Market Price
            </span>
            <span className="text-xl font-semibold text-gray-800 dark:text-gray-200">
              {data.current_price != null
                ? `${sym}${data.current_price.toLocaleString(undefined, {
                    maximumFractionDigits: 2,
                  })}`
                : 'N/A'}
            </span>
          </div>
          <div>
            <span className="text-xs text-gray-500 dark:text-gray-400 block">
              Margin of Safety / Upside
            </span>
            <span
              className={`text-xl font-bold ${
                (data.composite_upside_pct ?? 0) >= 0
                  ? 'text-emerald-600 dark:text-emerald-400'
                  : 'text-red-600 dark:text-red-400'
              }`}
            >
              {data.composite_upside_pct != null
                ? `${data.composite_upside_pct >= 0 ? '+' : ''}${data.composite_upside_pct.toFixed(1)}%`
                : 'N/A'}
            </span>
          </div>
        </div>

        {/* DCF Capex Unavailable / Input Basis Disclosure */}
        {data.dcf_status === 'CAPEX_UNAVAILABLE' && data.dcf_status_reason && (
          <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 p-3 text-xs text-amber-900 dark:text-amber-200">
            <span className="font-semibold">Capex unavailable — Default DCF withheld: </span>
            {data.dcf_status_reason}
          </div>
        )}
        {data.dcf_inputs_note && (
          <div className="rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50/70 dark:bg-gray-900/30 px-3 py-2 text-[11px] text-gray-600 dark:text-gray-300">
            <span className="font-semibold">DCF Basis: </span>
            {data.dcf_inputs_note}
          </div>
        )}

        {/* CAPM WACC Breakdown & Reverse DCF */}
        {(data.wacc_breakdown || data.reverse_dcf) && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {data.wacc_breakdown && (
              <div
                title="Minimum annual return required by debt & equity investors. Adjusted Beta smooths raw stock volatility toward 1.0."
                className="rounded-lg border border-gray-200 dark:border-gray-700 p-3.5 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 cursor-help inline-flex items-center gap-1">
                    <span>CAPM WACC Breakdown</span>
                    <span className="text-gray-400">ⓘ</span>
                  </h3>
                  <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400">
                    WACC {data.wacc_breakdown.wacc_pct.toFixed(2)}%
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <span className="text-gray-500 block">Risk-Free</span>
                    <span className="font-medium text-gray-900 dark:text-gray-100">
                      {data.wacc_breakdown.risk_free_rate_pct.toFixed(2)}%
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500 block">Adj. Beta</span>
                    <span className="font-medium text-gray-900 dark:text-gray-100">
                      {data.wacc_breakdown.beta_adjusted.toFixed(2)} (raw {data.wacc_breakdown.beta_raw.toFixed(2)})
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500 block">Cost of Equity</span>
                    <span className="font-medium text-gray-900 dark:text-gray-100">
                      {data.wacc_breakdown.cost_of_equity_pct.toFixed(2)}%
                    </span>
                  </div>
                </div>
              </div>
            )}

            {data.reverse_dcf && (
              <div
                title="Works backwards from today's stock price to show what 5-year profit growth the market is already pricing in."
                className="rounded-lg border border-gray-200 dark:border-gray-700 p-3.5 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 cursor-help inline-flex items-center gap-1">
                    <span>Reverse DCF (Market-Implied Expectations)</span>
                    <span className="text-gray-400">ⓘ</span>
                  </h3>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200">
                    {data.reverse_dcf.verdict.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <span className="text-gray-500 block">Implied EPS CAGR</span>
                    <span className="font-semibold text-gray-900 dark:text-gray-100">
                      {data.reverse_dcf.implied_eps_cagr_pct != null
                        ? `${data.reverse_dcf.implied_eps_cagr_pct.toFixed(1)}%`
                        : '—'}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500 block">Historical EPS CAGR</span>
                    <span className="font-semibold text-gray-900 dark:text-gray-100">
                      {data.reverse_dcf.historical_eps_cagr_pct != null
                        ? `${data.reverse_dcf.historical_eps_cagr_pct.toFixed(1)}%`
                        : '—'}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500 block">Implied FCFF CAGR</span>
                    <span className="font-semibold text-gray-900 dark:text-gray-100">
                      {data.reverse_dcf.implied_fcff_cagr_pct != null
                        ? `${data.reverse_dcf.implied_fcff_cagr_pct.toFixed(1)}%`
                        : '—'}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* 3 P/E Principles & Investable Buy Price */}
        {data.three_pe_principles && (
          <div className="p-3 bg-gray-50 dark:bg-gray-900/40 rounded-lg border border-gray-200 dark:border-gray-700">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
              <div
                className="text-xs font-semibold text-gray-800 dark:text-gray-200 uppercase tracking-wide cursor-help"
                title="Caps maximum buy price using bond-yield P/E ceiling, conservative EPS, SSGR & FCF moat premiums, and Earnings Yield vs. G-Sec margin-of-safety gate."
              >
                3 P/E Principles &amp; Investable Buy Price{' '}
                <span className="text-gray-400">ⓘ</span>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <span className="font-semibold text-gray-900 dark:text-gray-100">
                  Max Buy Price (★): {sym}{data.three_pe_principles.maximum_buy_price.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </span>
                <span
                  className={`px-2 py-0.5 rounded font-semibold ${
                    data.three_pe_principles.ey_vs_gsec_gate === 'PASS'
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'
                      : 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300'
                  }`}
                >
                  EY vs G-Sec: {data.three_pe_principles.ey_vs_gsec_gate}{' '}
                  {data.three_pe_principles.ey_vs_gsec_gate === 'PASS' ? '✓' : '✗'}
                </span>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-xs">
                <thead>
                  <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                    <th className="py-1.5 pr-3 font-medium">Principle / Metric</th>
                    <th className="py-1.5 px-2 font-medium">Formula</th>
                    <th className="py-1.5 px-2 font-medium text-right">Result</th>
                    <th className="py-1.5 pl-3 font-medium">Meaning</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">Base Investable PE (1÷Yield)</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">100 ÷ G-Sec ({data.three_pe_principles.g_sec_yield_pct.toFixed(2)}%)</td>
                    <td className="py-1.5 px-2 text-right font-semibold">{data.three_pe_principles.base_investable_pe.toFixed(2)}x</td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">Baseline PE ceiling</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">Conservative EPS</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">MIN(latest annual, 3Y avg EPS)</td>
                    <td className="py-1.5 px-2 text-right font-semibold">{sym}{data.three_pe_principles.conservative_eps.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">Prudent EPS base</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">SSGR Moat PE Premium</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">SSGR Cushion ÷ 10</td>
                    <td className="py-1.5 px-2 text-right font-semibold">{data.three_pe_principles.ssgr_moat_pe_premium.toFixed(2)}x</td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">+1 PE per 10% SSGR cushion</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">FCF Moat PE Premium</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">FCF% ÷ 10</td>
                    <td className="py-1.5 px-2 text-right font-semibold">{data.three_pe_principles.fcf_moat_pe_premium.toFixed(2)}x</td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">+1 PE per 10% FCF/PAT</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">Maximum Investable PE</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">Base + Moat (30% disc. if gates fail)</td>
                    <td className="py-1.5 px-2 text-right font-semibold">{data.three_pe_principles.max_investable_pe.toFixed(2)}x</td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">
                      {data.three_pe_principles.gates_passed ? 'Gates passed — moat applied' : 'Discounted 30% (gates failed)'}
                    </td>
                  </tr>
                  <tr className="bg-blue-50/50 dark:bg-blue-900/10">
                    <td className="py-1.5 pr-3 font-bold text-gray-900 dark:text-white">MAXIMUM BUY PRICE (★)</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">Inv.PE × Cons.EPS</td>
                    <td className="py-1.5 px-2 text-right font-bold text-blue-700 dark:text-blue-300">
                      {sym}{data.three_pe_principles.maximum_buy_price.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </td>
                    <td className="py-1.5 pl-3 text-gray-600 dark:text-gray-300 font-medium">★ Do not pay above this</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">Current Market PE</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">CMP ÷ Cons.EPS</td>
                    <td className="py-1.5 px-2 text-right font-semibold">
                      {data.three_pe_principles.current_market_pe != null ? `${data.three_pe_principles.current_market_pe.toFixed(2)}x` : '—'}
                    </td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">Actual market valuation</td>
                  </tr>
                  <tr>
                    <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">Earnings Yield (EY)</td>
                    <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">1 ÷ Mkt.PE × 100</td>
                    <td className="py-1.5 px-2 text-right font-semibold">
                      {data.three_pe_principles.earnings_yield_pct != null ? `${data.three_pe_principles.earnings_yield_pct.toFixed(2)}%` : '—'}
                    </td>
                    <td className="py-1.5 pl-3 text-gray-500 dark:text-gray-400">Must exceed G-Sec yield ({data.three_pe_principles.g_sec_yield_pct.toFixed(2)}%)</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Model Breakdown Table */}
        {data.models.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="min-w-full text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                  <th className="py-2 pr-4 font-medium">Valuation Model</th>
                  <th className="py-2 px-3 font-medium text-right">Intrinsic Value</th>
                  <th className="py-2 px-3 font-medium text-right">Upside / Downside</th>
                  <th className="py-2 pl-3 font-medium">Basis</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                {data.models.map((m) => (
                  <tr key={m.model_name} title={getModelTooltip(m.model_name)}>
                    <td className="py-2.5 pr-4 font-medium text-gray-900 dark:text-gray-100 whitespace-nowrap cursor-help">
                      <span>{m.model_name}</span>{' '}
                      <span className="text-gray-400 text-xs">ⓘ</span>
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold text-gray-900 dark:text-gray-100 whitespace-nowrap">
                      {sym}{m.intrinsic_value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </td>
                    <td
                      className={`py-2.5 px-3 text-right font-medium whitespace-nowrap ${
                        (m.upside_pct ?? 0) >= 0
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-red-600 dark:text-red-400'
                      }`}
                    >
                      {m.upside_pct != null
                        ? `${m.upside_pct >= 0 ? '+' : ''}${m.upside_pct.toFixed(1)}%`
                        : '—'}
                    </td>
                    <td className="py-2.5 pl-3 text-xs text-gray-500 dark:text-gray-400">
                      {m.summary}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Insufficient fundamental/financial statement data to compute intrinsic value models.
          </p>
        )}

        {/* Monte Carlo & Sensitivity Matrix */}
        {(data.monte_carlo || (data.sensitivity_matrix && data.sensitivity_matrix.length > 0)) && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {data.monte_carlo && (
              <div
                title="Runs 2,000 random scenarios varying growth, WACC, and terminal rate. P50 is the median fair value; P10–P90 is the likely range."
                className="rounded-lg border border-gray-200 dark:border-gray-700 p-4 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 cursor-help">
                    Monte Carlo DCF ({data.monte_carlo.simulations.toLocaleString()} runs) ⓘ
                  </h3>
                  {data.monte_carlo.prob_undervalued_pct != null && (
                    <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      {data.monte_carlo.prob_undervalued_pct.toFixed(1)}% Prob. Undervalued
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-5 gap-2 text-center text-xs">
                  {[
                    ['P10', data.monte_carlo.p10],
                    ['P25', data.monte_carlo.p25],
                    ['P50', data.monte_carlo.p50],
                    ['P75', data.monte_carlo.p75],
                    ['P90', data.monte_carlo.p90],
                  ].map(([label, val]) => (
                    <div
                      key={String(label)}
                      className="rounded bg-gray-50 dark:bg-gray-900/50 p-2 border border-gray-100 dark:border-gray-700"
                    >
                      <span className="text-[11px] text-gray-500 block">{label}</span>
                      <span className="font-semibold text-gray-900 dark:text-gray-100">
                        {sym}{Number(val).toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {waccGridVals.length > 0 && tgGridVals.length > 0 && (
              <div
                title="Shows how fair value changes if WACC (discount rate) or long-term growth turns out higher or lower."
                className="rounded-lg border border-gray-200 dark:border-gray-700 p-4 space-y-2.5"
              >
                <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 cursor-help">
                  DCF Sensitivity (WACC × Terminal Growth) ⓘ
                </h3>
                <div className="overflow-x-auto">
                  <table className="min-w-full text-xs text-right">
                    <thead>
                      <tr className="text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700">
                        <th className="py-1 pr-2 text-left">WACC \ g</th>
                        {tgGridVals.map((tg) => (
                          <th key={tg} className="py-1 px-2">
                            {tg.toFixed(1)}%
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {waccGridVals.map((w) => (
                        <tr key={w} className="border-b border-gray-100 dark:border-gray-800">
                          <td className="py-1.5 pr-2 text-left font-medium text-gray-700 dark:text-gray-300">
                            {w.toFixed(1)}%
                          </td>
                          {tgGridVals.map((tg) => {
                            const cell = (data.sensitivity_matrix || []).find(
                              (c) => c.wacc_pct === w && c.terminal_growth_pct === tg
                            );
                            const isUnder =
                              cell && data.current_price != null && cell.fair_value >= data.current_price;
                            return (
                              <td
                                key={`${w}-${tg}`}
                                className={`py-1.5 px-2 font-medium ${
                                  isUnder
                                    ? 'text-emerald-600 dark:text-emerald-400'
                                    : 'text-gray-700 dark:text-gray-300'
                                }`}
                              >
                                {cell ? `${sym}${cell.fair_value.toFixed(0)}` : '—'}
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
          </div>
        )}

        {/* Interactive Stress-Test Assumptions */}
        <form onSubmit={handleApply} className="border-t border-gray-200 dark:border-gray-700 pt-4">
          <div className="text-xs font-medium text-gray-600 dark:text-gray-300 mb-3">
            Stress-Test Assumptions
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-7 gap-3 items-end">
            <label className="text-xs text-gray-500 dark:text-gray-400">
              Growth % (5Y)
              <input
                type="number"
                step="0.5"
                value={draft.growth_rate_pct ?? ''}
                onChange={(e) => setDraft({ ...draft, growth_rate_pct: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
              />
            </label>
            <label className="text-xs text-gray-500 dark:text-gray-400">
              Discount / WACC %
              <input
                type="number"
                step="0.5"
                value={draft.discount_rate_pct ?? ''}
                onChange={(e) => setDraft({ ...draft, discount_rate_pct: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
              />
            </label>
            <label className="text-xs text-gray-500 dark:text-gray-400">
              Terminal Growth %
              <input
                type="number"
                step="0.5"
                value={draft.terminal_growth_pct ?? ''}
                onChange={(e) => setDraft({ ...draft, terminal_growth_pct: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
              />
            </label>
            <label className="text-xs text-gray-500 dark:text-gray-400">
              Target P/E
              <input
                type="number"
                step="1"
                value={draft.target_pe ?? ''}
                onChange={(e) => setDraft({ ...draft, target_pe: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
              />
            </label>
            <label className="text-xs text-gray-500 dark:text-gray-400">
              HoldCo Disc %
              <input
                type="number"
                step="5"
                min="0"
                max="90"
                value={holdingDiscount}
                onChange={(e) => setHoldingDiscount(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
              />
            </label>
            <label className="text-xs text-gray-500 dark:text-gray-400">
              Capex Override
              <input
                type="number"
                step="1"
                min="0"
                placeholder="Auto"
                value={capexOverride}
                onChange={(e) => setCapexOverride(e.target.value)}
                className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
              />
            </label>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 rounded-lg text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? 'Recalculating...' : 'Recalculate'}
            </button>
          </div>
        </form>
      </div>

      {/* Expected Return Model [ANNUAL] Card */}
      <ExpectedReturnCard assetId={assetId} />

      {/* Investment Thesis & Target Buy Price Card */}
      <form
        onSubmit={handleSaveThesis}
        className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4"
      >
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm sm:text-base font-semibold text-gray-900 dark:text-gray-100">
              Personal Investment Thesis & Target Buy Price
            </h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Saved privately per user for this asset
            </p>
          </div>
          <button
            type="submit"
            disabled={savingThesis}
            className="px-4 py-1.5 rounded-lg text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {savingThesis ? 'Saving...' : 'Save Thesis'}
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="text-xs text-gray-500 dark:text-gray-400">
            Target Buy Price ({sym})
            <input
              type="number"
              step="0.01"
              value={targetBuyPrice}
              onChange={(e) => setTargetBuyPrice(e.target.value)}
              placeholder="e.g. 240.00"
              className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
            />
          </label>
          <label className="text-xs text-gray-500 dark:text-gray-400">
            Margin of Safety (%)
            <input
              type="number"
              step="1"
              value={marginOfSafety}
              onChange={(e) => setMarginOfSafety(e.target.value)}
              className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-2.5 py-1.5 text-sm text-gray-900 dark:text-gray-100"
            />
          </label>
        </div>

        <label className="block text-xs text-gray-500 dark:text-gray-400">
          Thesis Notes & Catalysts
          <textarea
            rows={3}
            value={thesisNotes}
            onChange={(e) => setThesisNotes(e.target.value)}
            placeholder="Record moat, capital allocation observations, key risks, and exit triggers..."
            className="mt-1 w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
          />
        </label>

        {thesisStatus && (
          <p className="text-xs text-emerald-600 dark:text-emerald-400">{thesisStatus}</p>
        )}
      </form>
    </div>
  );
};
