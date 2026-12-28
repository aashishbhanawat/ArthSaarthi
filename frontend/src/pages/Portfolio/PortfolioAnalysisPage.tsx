import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend as ChartLegend,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip as ChartTooltip,
} from 'chart.js';
import { Bar, Line, Scatter } from 'react-chartjs-2';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Filler,
  Title,
  ChartTooltip,
  ChartLegend
);
import {
  AdjustmentsHorizontalIcon,
  ArrowPathIcon,
  ChartBarIcon,
  ScaleIcon,
  ShieldExclamationIcon,
} from '@heroicons/react/24/outline';
import apiClient from '../../services/api';
import { usePortfolios } from '../../hooks/usePortfolios';
import { useToast } from '../../context/ToastContext';

interface AssetWeightItem {
  ticker: string;
  name: string;
  asset_type: string;
  current_weight: number;
  target_weight: number;
  delta_weight: number;
  current_value: number;
  target_value: number;
  risk_contribution_pct?: number | null;
}

interface DiagnosticsData {
  portfolio_scope: string;
  lookback_days: number;
  benchmark_ticker: string;
  total_market_value: number;
  analyzed_value: number;
  included_assets: string[];
  excluded_assets: string[];
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  information_ratio?: number | null;
  active_return?: number | null;
  beta?: number | null;
  alpha?: number | null;
  upside_capture?: number | null;
  downside_capture?: number | null;
  max_drawdown: number;
  time_under_water_days: number;
  var_95_daily: number;
  cvar_95_daily: number;
  cvar_99_daily: number;
  hhi_concentration: number;
  effective_num_bets: number;
  pca_effective_bets: number;
  normal_avg_correlation: number;
  stress_avg_correlation: number;
  correlation_matrix: { labels: string[]; matrix: number[][] };
  current_weights: AssetWeightItem[];
}

interface FrontierPoint {
  expected_return: number;
  volatility: number;
  sharpe_ratio: number;
}

interface OptimizationData {
  model: string;
  expected_return: number;
  expected_volatility: number;
  sharpe_ratio: number;
  cvar_95_daily: number;
  effective_num_bets: number;
  weights: AssetWeightItem[];
  efficient_frontier: FrontierPoint[];
  excluded_assets: string[];
  notes: string[];
}

interface SimulationData {
  initial_value: number;
  horizon_years: number;
  num_simulations: number;
  terminal_p10: number;
  terminal_p50: number;
  terminal_p90: number;
  prob_loss_pct: number;
  fan_chart: { month: number; p10: number; p50: number; p90: number }[];
  scenario_shocks: {
    scenario_name: string;
    description: string;
    estimated_impact_pct: number;
    estimated_impact_value: number;
    post_shock_value: number;
  }[];
}

interface RebalanceData {
  model: string;
  total_analyzed_value: number;
  total_buy_value: number;
  total_sell_value: number;
  total_estimated_fees: number;
  total_estimated_tax_drag: number;
  turnover_pct: number;
  trades: {
    ticker: string;
    name: string;
    action: string;
    current_weight_pct: number;
    target_weight_pct: number;
    drift_pct: number;
    trade_value: number;
    estimated_shares: number;
    estimated_fee: number;
    estimated_tax_drag: number;
    tax_note?: string | null;
  }[];
}

type TabKey = 'diagnostics' | 'optimize' | 'simulate' | 'rebalance';

const MODEL_OPTIONS = [
  { value: 'max_sharpe', label: 'Markowitz Max Sharpe (Tangency)' },
  { value: 'min_variance', label: 'Markowitz Minimum Variance' },
  { value: 'black_litterman', label: 'Black-Litterman (Equilibrium + Views)' },
  { value: 'risk_parity', label: 'Risk Parity (Equal Risk Contribution)' },
  { value: 'hrp', label: 'Hierarchical Risk Parity (HRP)' },
  { value: 'min_cvar', label: 'Tail-Risk Min CVaR (95%)' },
];

const pct = (v?: number | null) =>
  v == null ? '-' : `${(v * 100).toFixed(2)}%`;

const inr = (v?: number | null) =>
  v == null ? '-' : `₹${Math.round(v).toLocaleString('en-IN')}`;

const PortfolioAnalysisPage: React.FC = () => {
  const { id = 'all' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { data: portfolios } = usePortfolios();
  const { addToast } = useToast();

  const [activeTab, setActiveTab] = useState<TabKey>('diagnostics');
  const [lookbackDays, setLookbackDays] = useState(365);
  const [loading, setLoading] = useState(false);

  const [diagnostics, setDiagnostics] = useState<DiagnosticsData | null>(null);
  const [optimization, setOptimization] = useState<OptimizationData | null>(null);
  const [simulation, setSimulation] = useState<SimulationData | null>(null);
  const [rebalance, setRebalance] = useState<RebalanceData | null>(null);

  // Optimizer controls
  const [model, setModel] = useState('max_sharpe');
  const [minWeight, setMinWeight] = useState(0.0);
  const [maxWeight, setMaxWeight] = useState(0.4);
  const [viewTicker, setViewTicker] = useState('');
  const [viewReturnPct, setViewReturnPct] = useState(15);
  const [viewConfidence, setViewConfidence] = useState(0.6);

  // Simulation controls
  const [horizonYears, setHorizonYears] = useState(3);

  // Rebalance controls
  const [driftThreshold, setDriftThreshold] = useState(2.0);
  const [feeBps, setFeeBps] = useState(15);

  const loadDiagnostics = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<DiagnosticsData>(
        `/api/v1/portfolios/${id}/analytics/diagnostics?lookback_days=${lookbackDays}`
      );
      setDiagnostics(res.data);
      if (res.data.included_assets.length > 0 && !viewTicker) {
        setViewTicker(res.data.included_assets[0]);
      }
    } catch {
      addToast('Could not load portfolio risk diagnostics.', 'error');
    } finally {
      setLoading(false);
    }
  }, [id, lookbackDays, addToast, viewTicker]);

  useEffect(() => {
    void loadDiagnostics();
  }, [loadDiagnostics]);

  const runOptimize = async () => {
    setLoading(true);
    try {
      const views =
        model === 'black_litterman' && viewTicker
          ? [
              {
                ticker: viewTicker,
                expected_annual_return: viewReturnPct / 100,
                confidence: viewConfidence,
              },
            ]
          : [];
      const res = await apiClient.post<OptimizationData>(
        `/api/v1/portfolios/${id}/analytics/optimize`,
        {
          model,
          lookback_days: lookbackDays,
          min_weight: minWeight,
          max_weight: maxWeight,
          views,
        }
      );
      setOptimization(res.data);
    } catch {
      addToast('Optimization failed. Check weight bounds or history.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const runSimulate = async () => {
    setLoading(true);
    try {
      const res = await apiClient.post<SimulationData>(
        `/api/v1/portfolios/${id}/analytics/simulate`,
        {
          horizon_years: horizonYears,
          num_simulations: 1000,
          lookback_days: lookbackDays,
        }
      );
      setSimulation(res.data);
    } catch {
      addToast('Monte Carlo simulation failed.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const runRebalance = async () => {
    setLoading(true);
    try {
      const res = await apiClient.post<RebalanceData>(
        `/api/v1/portfolios/${id}/analytics/rebalance`,
        {
          model,
          lookback_days: lookbackDays,
          min_weight: minWeight,
          max_weight: maxWeight,
          drift_threshold_pct: driftThreshold,
          transaction_fee_bps: feeBps,
        }
      );
      setRebalance(res.data);
    } catch {
      addToast('Could not generate rebalancing plan.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleTabChange = (tab: TabKey) => {
    setActiveTab(tab);
    if (tab === 'optimize' && !optimization) void runOptimize();
    if (tab === 'simulate' && !simulation) void runSimulate();
    if (tab === 'rebalance' && !rebalance) void runRebalance();
  };

  const corrColor = (val: number) => {
    if (val >= 0.75) return 'bg-red-500/80 text-white';
    if (val >= 0.4) return 'bg-amber-400/70 text-gray-900';
    if (val >= 0.0) return 'bg-emerald-100 dark:bg-emerald-900/40 text-gray-900 dark:text-gray-100';
    return 'bg-sky-200 dark:bg-sky-900/50 text-gray-900 dark:text-gray-100';
  };

  const shortAssetLabel = (ticker: string, name?: string) => {
    const isNumeric = /^\d+$/.test(ticker);
    const raw = isNumeric && name && name !== ticker ? name : ticker;
    return raw.length > 26 ? `${raw.slice(0, 24)}…` : raw;
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Header + Portfolio Scope Selector */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <Link
            to={id === 'all' ? '/portfolios' : `/portfolios/${id}`}
            className="text-sm text-indigo-600 dark:text-indigo-400 hover:underline"
          >
            &larr; Back to {id === 'all' ? 'Portfolios' : 'Portfolio'}
          </Link>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100 mt-1">
            Portfolio Analysis &amp; Convex Optimizer
          </h1>
          <p className="text-xs sm:text-sm text-gray-600 dark:text-gray-400">
            Scope: <strong>{diagnostics?.portfolio_scope || (id === 'all' ? 'All Portfolios' : id)}</strong>
            {diagnostics && ` • Analyzed ${inr(diagnostics.analyzed_value)} across ${diagnostics.included_assets.length} asset(s)`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={id}
            onChange={(e) => {
              setOptimization(null);
              setSimulation(null);
              setRebalance(null);
              navigate(`/portfolios/${e.target.value}/analysis`);
            }}
            className="input text-sm"
          >
            <option value="all">All Portfolios (Consolidated)</option>
            {portfolios?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <select
            value={lookbackDays}
            onChange={(e) => setLookbackDays(Number(e.target.value))}
            className="input text-sm"
          >
            <option value={180}>6M Lookback</option>
            <option value={365}>1Y Lookback</option>
            <option value={730}>2Y Lookback</option>
            <option value={1095}>3Y Lookback</option>
          </select>

          <button
            type="button"
            onClick={() => void loadDiagnostics()}
            disabled={loading}
            className="btn btn-secondary text-sm inline-flex items-center gap-1"
          >
            <ArrowPathIcon className="h-4 w-4" />
            Refresh
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex overflow-x-auto border-b border-gray-200 dark:border-gray-700 gap-2">
        {[
          { key: 'diagnostics', label: 'Risk & Diagnostics', icon: ChartBarIcon },
          { key: 'optimize', label: 'Optimizer & Frontier', icon: AdjustmentsHorizontalIcon },
          { key: 'simulate', label: 'Stress & Monte Carlo', icon: ShieldExclamationIcon },
          { key: 'rebalance', label: 'Rebalance Plan', icon: ScaleIcon },
        ].map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => handleTabChange(key as TabKey)}
            className={`px-4 py-2.5 text-sm font-medium whitespace-nowrap inline-flex items-center gap-2 border-b-2 transition-colors ${
              activeTab === key
                ? 'border-indigo-600 text-indigo-600 dark:text-indigo-400'
                : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200'
            }`}
          >
            <Icon className="h-4 w-4" />
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: Risk & Diagnostics */}
      {activeTab === 'diagnostics' && diagnostics && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: 'Annualized Return', val: pct(diagnostics.annualized_return) },
              { label: 'Annualized Volatility', val: pct(diagnostics.annualized_volatility) },
              { label: 'Sharpe / Sortino', val: `${diagnostics.sharpe_ratio} / ${diagnostics.sortino_ratio}` },
              { label: 'Max Drawdown (TUW)', val: `${pct(diagnostics.max_drawdown)} (${diagnostics.time_under_water_days}d)` },
              { label: 'Daily VaR / CVaR (95%)', val: `${pct(diagnostics.var_95_daily)} / ${pct(diagnostics.cvar_95_daily)}` },
              { label: 'Beta / Info Ratio', val: `${diagnostics.beta ?? '-'} / ${diagnostics.information_ratio ?? '-'}` },
              { label: 'Effective Bets (HHI)', val: `${diagnostics.effective_num_bets} (HHI ${diagnostics.hhi_concentration})` },
              { label: 'Corr (Normal / Stress)', val: `${diagnostics.normal_avg_correlation} / ${diagnostics.stress_avg_correlation}` },
            ].map((kpi) => (
              <div
                key={kpi.label}
                className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700"
              >
                <p className="text-xs text-gray-500 dark:text-gray-400">{kpi.label}</p>
                <p className="text-lg font-semibold text-gray-900 dark:text-gray-100 mt-1">
                  {kpi.val}
                </p>
              </div>
            ))}
          </div>

          {/* Correlation Heatmap */}
          {diagnostics.correlation_matrix.labels.length > 1 && (
            <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 overflow-x-auto">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-3">
                <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
                  Asset Return Correlation Matrix (Ledoit-Wolf)
                </h2>
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-gray-600 dark:text-gray-300">
                  <span className="inline-flex items-center gap-1">
                    <span className="w-3 h-3 rounded bg-red-500/80 inline-block" />
                    ≥ 0.75 High (+ve)
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="w-3 h-3 rounded bg-amber-400/70 inline-block" />
                    0.40–0.74 Moderate
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="w-3 h-3 rounded bg-emerald-100 dark:bg-emerald-900/40 border border-emerald-300 dark:border-emerald-700 inline-block" />
                    0.00–0.39 Low (Diversified)
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="w-3 h-3 rounded bg-sky-200 dark:bg-sky-900/50 border border-sky-300 dark:border-sky-700 inline-block" />
                    &lt; 0.00 Negative (Hedge)
                  </span>
                </div>
              </div>
              <table className="text-xs border-collapse">
                <thead>
                  <tr>
                    <th className="p-2 text-left">Asset</th>
                    {diagnostics.correlation_matrix.labels.map((lbl) => (
                      <th
                        key={lbl}
                        title={lbl}
                        className="p-2 text-center font-medium max-w-[140px] truncate"
                      >
                        {lbl}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {diagnostics.correlation_matrix.labels.map((rowLbl, ri) => (
                    <tr key={rowLbl}>
                      <td
                        title={rowLbl}
                        className="p-2 font-medium max-w-[220px] truncate whitespace-nowrap"
                      >
                        {rowLbl}
                      </td>
                      {diagnostics.correlation_matrix.matrix[ri].map((val, ci) => (
                        <td
                          key={`${ri}-${ci}`}
                          className={`p-2 text-center rounded ${corrColor(val)}`}
                        >
                          {val.toFixed(2)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: Optimizer & Frontier */}
      {activeTab === 'optimize' && (
        <div className="space-y-6">
          <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Optimization Model
                </label>
                <select
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  className="input w-full text-sm"
                >
                  {MODEL_OPTIONS.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Min Weight (0–0.5)
                </label>
                <input
                  type="number"
                  step="0.02"
                  min={0}
                  max={0.5}
                  value={minWeight}
                  onChange={(e) => setMinWeight(Number(e.target.value))}
                  className="input w-full text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Max Weight (0.05–1.0)
                </label>
                <input
                  type="number"
                  step="0.05"
                  min={0.05}
                  max={1}
                  value={maxWeight}
                  onChange={(e) => setMaxWeight(Number(e.target.value))}
                  className="input w-full text-sm"
                />
              </div>
            </div>

            {model === 'black_litterman' && diagnostics && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 p-3 rounded-lg bg-gray-50 dark:bg-gray-900/50">
                <div>
                  <label className="block text-xs mb-1">View Asset</label>
                  <select
                    value={viewTicker}
                    onChange={(e) => setViewTicker(e.target.value)}
                    className="input w-full text-sm"
                  >
                    {diagnostics.included_assets.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs mb-1">Expected Annual Return (%)</label>
                  <input
                    type="number"
                    value={viewReturnPct}
                    onChange={(e) => setViewReturnPct(Number(e.target.value))}
                    className="input w-full text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs mb-1">Confidence (0.05–0.99)</label>
                  <input
                    type="number"
                    step="0.05"
                    min={0.05}
                    max={0.99}
                    value={viewConfidence}
                    onChange={(e) => setViewConfidence(Number(e.target.value))}
                    className="input w-full text-sm"
                  />
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => void runOptimize()}
              disabled={loading}
              className="btn btn-primary text-sm"
            >
              {loading ? 'Optimizing...' : 'Run Optimization'}
            </button>
          </div>

          {optimization && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                <h3 className="text-base font-semibold mb-2">
                  Efficient Frontier (Sharpe {optimization.sharpe_ratio} &bull; Ret {pct(optimization.expected_return)} &bull; Vol {pct(optimization.expected_volatility)})
                </h3>
                <div className="h-72">
                  <Scatter
                    data={{
                      datasets: [
                        {
                          label: 'Efficient Frontier',
                          data: optimization.efficient_frontier.map((pt) => ({
                            x: Number((pt.volatility * 100).toFixed(2)),
                            y: Number((pt.expected_return * 100).toFixed(2)),
                          })),
                          backgroundColor: '#4f46e5',
                          borderColor: '#4f46e5',
                          showLine: true,
                          tension: 0.25,
                        },
                      ],
                    }}
                    options={{
                      responsive: true,
                      maintainAspectRatio: false,
                      scales: {
                        x: { title: { display: true, text: 'Volatility (%)' } },
                        y: { title: { display: true, text: 'Expected Return (%)' } },
                      },
                    }}
                  />
                </div>
              </div>

              <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                <h3 className="text-base font-semibold mb-2">
                  Current vs. Optimal Weights (%)
                </h3>
                <div className="h-72">
                  <Bar
                    data={{
                      labels: optimization.weights.map((w) => shortAssetLabel(w.ticker, w.name)),
                      datasets: [
                        {
                          label: 'Current (%)',
                          data: optimization.weights.map((w) =>
                            Number((w.current_weight * 100).toFixed(1))
                          ),
                          backgroundColor: '#94a3b8',
                        },
                        {
                          label: 'Optimal (%)',
                          data: optimization.weights.map((w) =>
                            Number((w.target_weight * 100).toFixed(1))
                          ),
                          backgroundColor: '#4f46e5',
                        },
                      ],
                    }}
                    options={{
                      responsive: true,
                      maintainAspectRatio: false,
                      scales: { y: { beginAtZero: true } },
                    }}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Stress & Monte Carlo */}
      {activeTab === 'simulate' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-3 p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
            <label className="text-sm font-medium">Horizon (Years):</label>
            <input
              type="number"
              min={1}
              max={15}
              value={horizonYears}
              onChange={(e) => setHorizonYears(Number(e.target.value))}
              className="input w-24 text-sm"
            />
            <button
              type="button"
              onClick={() => void runSimulate()}
              disabled={loading}
              className="btn btn-primary text-sm"
            >
              {loading ? 'Simulating...' : 'Run 1,000 Paths'}
            </button>
          </div>

          {simulation && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Bear (P10)</p>
                  <p className="text-lg font-semibold">{inr(simulation.terminal_p10)}</p>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Median (P50)</p>
                  <p className="text-lg font-semibold">{inr(simulation.terminal_p50)}</p>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Bull (P90)</p>
                  <p className="text-lg font-semibold">{inr(simulation.terminal_p90)}</p>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Prob. of Loss</p>
                  <p className="text-lg font-semibold">{simulation.prob_loss_pct}%</p>
                </div>
              </div>

              <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 h-80">
                <Line
                  data={{
                    labels: simulation.fan_chart.map((pt) => `M${pt.month}`),
                    datasets: [
                      {
                        label: 'P90 (Bull)',
                        data: simulation.fan_chart.map((pt) => pt.p90),
                        borderColor: '#10b981',
                        backgroundColor: 'rgba(16, 185, 129, 0.12)',
                        fill: true,
                        tension: 0.25,
                      },
                      {
                        label: 'P50 (Median)',
                        data: simulation.fan_chart.map((pt) => pt.p50),
                        borderColor: '#4f46e5',
                        backgroundColor: 'rgba(79, 70, 229, 0.12)',
                        fill: true,
                        tension: 0.25,
                      },
                      {
                        label: 'P10 (Bear)',
                        data: simulation.fan_chart.map((pt) => pt.p10),
                        borderColor: '#ef4444',
                        backgroundColor: 'rgba(239, 68, 68, 0.12)',
                        fill: true,
                        tension: 0.25,
                      },
                    ],
                  }}
                  options={{
                    responsive: true,
                    maintainAspectRatio: false,
                  }}
                />
              </div>

              <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 overflow-x-auto">
                <h3 className="text-base font-semibold mb-3">Macro Scenario Stress Shocks</h3>
                <table className="min-w-full text-sm">
                  <thead className="text-left text-xs uppercase text-gray-500 border-b border-gray-200 dark:border-gray-700">
                    <tr>
                      <th className="py-2 pr-4">Scenario</th>
                      <th className="py-2 pr-4">Impact</th>
                      <th className="py-2">Post-Shock Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                    {simulation.scenario_shocks.map((s) => (
                      <tr key={s.scenario_name}>
                        <td className="py-2.5 pr-4 font-medium">{s.scenario_name}</td>
                        <td className="py-2.5 pr-4">{s.estimated_impact_pct}% ({inr(s.estimated_impact_value)})</td>
                        <td className="py-2.5">{inr(s.post_shock_value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 4: Rebalance Plan */}
      {activeTab === 'rebalance' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-4 p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
            <div>
              <label className="block text-xs mb-1">Drift Band (%)</label>
              <input
                type="number"
                step="0.5"
                min={0}
                max={25}
                value={driftThreshold}
                onChange={(e) => setDriftThreshold(Number(e.target.value))}
                className="input w-24 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">Fee (bps)</label>
              <input
                type="number"
                min={0}
                max={200}
                value={feeBps}
                onChange={(e) => setFeeBps(Number(e.target.value))}
                className="input w-24 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={() => void runRebalance()}
              disabled={loading}
              className="btn btn-primary text-sm self-end"
            >
              {loading ? 'Calculating...' : 'Generate Rebalance Plan'}
            </button>
          </div>

          {rebalance && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Total Buy / Sell</p>
                  <p className="text-sm font-semibold">{inr(rebalance.total_buy_value)} / {inr(rebalance.total_sell_value)}</p>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Turnover</p>
                  <p className="text-lg font-semibold">{rebalance.turnover_pct}%</p>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Est. Fees</p>
                  <p className="text-lg font-semibold">{inr(rebalance.total_estimated_fees)}</p>
                </div>
                <div className="p-4 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700">
                  <p className="text-xs text-gray-500">Est. Tax Drag</p>
                  <p className="text-lg font-semibold">{inr(rebalance.total_estimated_tax_drag)}</p>
                </div>
              </div>

              <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 overflow-x-auto">
                <table className="min-w-full text-sm">
                  <thead className="text-left text-xs uppercase text-gray-500 border-b border-gray-200 dark:border-gray-700">
                    <tr>
                      <th className="py-2 pr-4">Asset</th>
                      <th className="py-2 pr-4">Action</th>
                      <th className="py-2 pr-4">Current &rarr; Target</th>
                      <th className="py-2 pr-4">Est. Shares / Value</th>
                      <th className="py-2">Tax / Fee Note</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                    {rebalance.trades.map((tr) => (
                      <tr key={tr.ticker}>
                        <td className="py-2.5 pr-4 font-medium">{tr.ticker}</td>
                        <td className="py-2.5 pr-4">
                          <span
                            className={`px-2 py-0.5 rounded text-xs font-medium ${
                              tr.action === 'BUY'
                                ? 'bg-emerald-100 text-emerald-800'
                                : tr.action === 'SELL'
                                ? 'bg-red-100 text-red-800'
                                : 'bg-gray-100 text-gray-700'
                            }`}
                          >
                            {tr.action}
                          </span>
                        </td>
                        <td className="py-2.5 pr-4">
                          {tr.current_weight_pct}% &rarr; {tr.target_weight_pct}%
                        </td>
                        <td className="py-2.5 pr-4">
                          {tr.estimated_shares} ({inr(tr.trade_value)})
                        </td>
                        <td className="py-2.5 text-xs text-gray-500">
                          {tr.tax_note || '-'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};

export default PortfolioAnalysisPage;
