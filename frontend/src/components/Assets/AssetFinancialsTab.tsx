import React, { useState } from 'react';
import { Bar } from 'react-chartjs-2';
import { importAssetFinancialsExcel } from '../../services/assetApi';
import {
  AssetCorporateEvent,
  AssetDeliveryPoint,
  AssetFinancialStatements,
  CommonSizePeriod,
  FinancialStatementPeriod,
  ForensicsMetric,
} from '../../types/asset';

interface AssetFinancialsTabProps {
  assetId: string;
  financials: AssetFinancialStatements | null;
  deliveryTrend: AssetDeliveryPoint[];
  corporateEvents: AssetCorporateEvent[];
  commonSizePnl?: CommonSizePeriod[];
  ratios?: ForensicsMetric[];
  onFinancialsImported?: () => void;
}

type SubTab =
  | 'annual_pnl'
  | 'quarterly_pnl'
  | 'balance_sheet'
  | 'cash_flow'
  | 'common_size'
  | 'ratios'
  | 'delivery'
  | 'actions';

const formatStatementVal = (
  val: number | null | undefined,
  key: string,
  currency: string,
  unit: string
) => {
  if (val == null) return '—';
  if (key === 'eps') return val.toFixed(2);
  if (key.endsWith('_pct')) return `${val.toFixed(2)}%`;
  const sym = currency === 'USD' ? '$' : '₹';
  if (key === 'historical_price') {
    return `${sym}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  }
  if (key === 'shares_count') {
    return unit === 'INR_CR'
      ? `${val.toLocaleString(undefined, { maximumFractionDigits: 2 })} Cr`
      : val.toLocaleString(undefined, { maximumFractionDigits: 0 });
  }
  if (unit === 'INR_CR') {
    return `${sym}${val.toLocaleString(undefined, { maximumFractionDigits: 1 })} Cr`;
  }
  if (currency !== 'USD' && Math.abs(val) >= 1e7) {
    return `${sym}${(val / 1e7).toLocaleString(undefined, { maximumFractionDigits: 1 })} Cr`;
  }
  if (Math.abs(val) >= 1e9) {
    return `${sym}${(val / 1e9).toFixed(2)}B`;
  }
  if (Math.abs(val) >= 1e6) {
    return `${sym}${(val / 1e6).toFixed(2)}M`;
  }
  return `${sym}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
};

const METRIC_LABELS: Record<string, string> = {
  ebitda: 'EBITDA',
  pbt: 'PBT',
  eps: 'EPS',
  cwip: 'CWIP',
  operating_margin_pct: 'OPM %',
  tax_pct: 'Tax %',
  roce_pct: 'ROCE %',
  roe_pct: 'ROE %',
  gross_npa_pct: 'Gross NPA %',
  net_npa_pct: 'Net NPA %',
  dividend_payout_pct: 'Dividend Payout %',
};

const METRIC_ORDER: string[] = [
  // P&L
  'revenue',
  'raw_material_cost',
  'change_in_inventory',
  'power_and_fuel',
  'other_mfr_exp',
  'employee_cost',
  'selling_and_admin',
  'other_expenses',
  'expenses',
  'operating_profit',
  'ebitda',
  'operating_margin_pct',
  'other_income',
  'depreciation',
  'interest',
  'pbt',
  'ebt',
  'tax_amount',
  'tax',
  'tax_pct',
  'net_profit',
  'eps',
  'dividend_amount',
  'dividend_payout_pct',
  'historical_price',
  // Balance Sheet
  'equity_share_capital',
  'reserves',
  'equity',
  'total_debt',
  'borrowings',
  'deposits',
  'other_liabilities',
  'total_liabilities',
  'fixed_assets',
  'cwip',
  'investments',
  'receivables',
  'inventory',
  'cash_and_equivalents',
  'other_assets',
  'total_assets',
  'shares_count',
  'roce_pct',
  'roe_pct',
  'gross_npa_pct',
  'net_npa_pct',
  // Cash Flow
  'operating_cash_flow',
  'investing_cash_flow',
  'financing_cash_flow',
  'capex',
  'free_cash_flow',
  'net_cash_flow',
];

const METRIC_RANK = new Map(METRIC_ORDER.map((k, idx) => [k, idx]));

const formatMetricLabel = (key: string): string => {
  if (METRIC_LABELS[key]) return METRIC_LABELS[key];
  return key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
};

const CHART_SERIES_BY_TAB: Record<string, { key: string; label: string; color: string }[]> = {
  annual_pnl: [
    { key: 'revenue', label: 'Revenue', color: 'rgba(59, 130, 246, 0.75)' },
    { key: 'operating_profit', label: 'Operating Profit', color: 'rgba(99, 102, 241, 0.75)' },
    { key: 'net_profit', label: 'Net Profit', color: 'rgba(16, 185, 129, 0.8)' },
  ],
  quarterly_pnl: [
    { key: 'revenue', label: 'Revenue', color: 'rgba(59, 130, 246, 0.75)' },
    { key: 'operating_profit', label: 'Operating Profit', color: 'rgba(99, 102, 241, 0.75)' },
    { key: 'net_profit', label: 'Net Profit', color: 'rgba(16, 185, 129, 0.8)' },
  ],
  balance_sheet: [
    { key: 'equity', label: 'Equity', color: 'rgba(16, 185, 129, 0.8)' },
    { key: 'total_debt', label: 'Total Debt', color: 'rgba(239, 68, 68, 0.75)' },
    { key: 'cash_and_equivalents', label: 'Cash & Eq.', color: 'rgba(59, 130, 246, 0.75)' },
  ],
  cash_flow: [
    { key: 'operating_cash_flow', label: 'Operating CF', color: 'rgba(59, 130, 246, 0.75)' },
    { key: 'free_cash_flow', label: 'Free CF', color: 'rgba(16, 185, 129, 0.8)' },
    { key: 'capex', label: 'CapEx', color: 'rgba(245, 158, 11, 0.75)' },
  ],
};

const renderStatementChart = (
  periods: FinancialStatementPeriod[],
  tab: SubTab,
  currency: string,
  unit: string
) => {
  const series = CHART_SERIES_BY_TAB[tab];
  if (!series || periods.length < 2) return null;
  const chrono = [...periods]
    .filter((p) => p.label !== 'TTM')
    .sort((a, b) => a.period_end.localeCompare(b.period_end));
  if (chrono.length < 2) return null;

  const scale = unit === 'RAW' && currency !== 'USD' ? 1e7 : 1;
  const unitSuffix = unit === 'INR_CR' || (unit === 'RAW' && currency !== 'USD') ? ' Cr' : '';
  const sym = currency === 'USD' ? '$' : '₹';

  const datasets = series
    .filter((s) => chrono.some((p) => p.metrics?.[s.key] != null))
    .map((s) => ({
      label: s.label,
      data: chrono.map((p) =>
        p.metrics?.[s.key] != null ? Number((p.metrics[s.key]! / scale).toFixed(1)) : 0
      ),
      backgroundColor: s.color,
      borderRadius: 3,
    }));

  if (datasets.length === 0) return null;

  return (
    <div className="h-48 sm:h-56 mb-4">
      <Bar
        data={{
          labels: chrono.map((p) => p.label),
          datasets,
        }}
        options={{
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: 'top' } },
          scales: {
            y: {
              ticks: {
                callback: (v) => `${sym}${v}${unitSuffix}`,
              },
            },
          },
        }}
      />
    </div>
  );
};

const renderStatementTable = (
  periods: FinancialStatementPeriod[],
  currency: string,
  unit: string
) => {
  if (periods.length === 0) {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400 py-4">
        No statement data available for this section.
      </p>
    );
  }
  const displayPeriods = [...periods]
    .sort((a, b) => {
      if (a.label === 'TTM') return -1;
      if (b.label === 'TTM') return 1;
      return b.period_end.localeCompare(a.period_end);
    })
    .map((p) => {
      const m = { ...(p.metrics || {}) };
      const rev = m.revenue;
      const op = m.operating_profit;
      if (rev != null && op != null) {
        if (m.expenses == null) m.expenses = Number((rev - op).toFixed(2));
        if (m.operating_margin_pct == null && rev > 0) {
          m.operating_margin_pct = Number(((op / rev) * 100).toFixed(2));
        }
      }
      const pbt = m.pbt ?? m.ebt;
      const taxAmt = m.tax_amount ?? m.tax;
      if (m.tax_pct == null && pbt != null && pbt > 0 && taxAmt != null && taxAmt >= 0) {
        m.tax_pct = Number(((taxAmt / pbt) * 100).toFixed(2));
      }
      if (
        m.dividend_payout_pct == null &&
        m.net_profit != null &&
        m.net_profit > 0 &&
        m.dividend_amount != null &&
        m.dividend_amount >= 0
      ) {
        m.dividend_payout_pct = Number(((m.dividend_amount / m.net_profit) * 100).toFixed(2));
      }
      return { ...p, metrics: m };
    });
  const allKeys = Array.from(
    new Set(displayPeriods.flatMap((p) => Object.keys(p.metrics || {})))
  );
  const metricKeys = allKeys
    .filter((key) => displayPeriods.some((p) => p.metrics?.[key] != null))
    .sort((a, b) => {
      const ra = METRIC_RANK.get(a) ?? 999;
      const rb = METRIC_RANK.get(b) ?? 999;
      return ra - rb;
    });
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
            <th className="py-2 pr-4 font-medium sticky left-0 bg-white dark:bg-gray-800">Metric</th>
            {displayPeriods.map((p) => (
              <th key={p.period_end} className="py-2 px-3 font-medium text-right whitespace-nowrap">
                {p.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {metricKeys.map((key) => (
            <tr key={key} className="border-b border-gray-100 dark:border-gray-700/50">
              <td className="py-2 pr-4 font-medium text-gray-800 dark:text-gray-200 whitespace-nowrap sticky left-0 bg-white dark:bg-gray-800">
                {formatMetricLabel(key)}
              </td>
              {displayPeriods.map((p) => (
                <td key={p.period_end} className="py-2 px-3 text-right text-gray-700 dark:text-gray-300 whitespace-nowrap">
                  {formatStatementVal(p.metrics[key], key, currency, unit)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export const AssetFinancialsTab: React.FC<AssetFinancialsTabProps> = ({
  assetId,
  financials,
  deliveryTrend,
  corporateEvents,
  commonSizePnl = [],
  ratios = [],
  onFinancialsImported,
}) => {
  const [activeTab, setActiveTab] = useState<SubTab>('annual_pnl');
  const [excelSource, setExcelSource] = useState<'screener' | 'trendlyne'>('screener');
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    try {
      const res = await importAssetFinancialsExcel(assetId, file, excelSource);
      setUploadMsg(`Imported ${res.periods_imported} periods from ${excelSource}.`);
      onFinancialsImported?.();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setUploadMsg(detail || 'Failed to parse Excel file. Please upload a valid .xlsx export.');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const tabs: { id: SubTab; label: string; show: boolean }[] = [
    { id: 'annual_pnl', label: 'Annual P&L', show: Boolean(financials) },
    { id: 'quarterly_pnl', label: 'Quarterly P&L', show: Boolean(financials) },
    { id: 'balance_sheet', label: 'Balance Sheet', show: Boolean(financials) },
    { id: 'cash_flow', label: 'Cash Flow', show: Boolean(financials) },
    { id: 'common_size', label: 'Common-Size %', show: commonSizePnl.length > 0 },
    { id: 'ratios', label: 'Ratios & Efficiency', show: ratios.length > 0 },
    { id: 'delivery', label: 'NSE Delivery', show: deliveryTrend.length > 0 },
    { id: 'actions', label: 'Dividends & Splits', show: corporateEvents.length > 0 },
  ];

  const visibleTabs = tabs.filter((t) => t.show);
  if (visibleTabs.length === 0) return null;

  const currentTab = visibleTabs.some((t) => t.id === activeTab)
    ? activeTab
    : visibleTabs[0].id;

  return (
    <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
            Financials & Market Activity
          </h2>
          {financials && (
            <span className="text-xs text-gray-500 dark:text-gray-400">
              Source: {financials.source} ({financials.currency} • {financials.unit})
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Excel source"
            value={excelSource}
            onChange={(e) => setExcelSource(e.target.value as 'screener' | 'trendlyne')}
            className="text-xs rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-200 px-2 py-1.5"
          >
            <option value="screener">Screener.in (.xlsx)</option>
            <option value="trendlyne">Trendlyne (.xlsx)</option>
          </select>
          <label
            className={`cursor-pointer px-3 py-1.5 rounded-lg text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700 whitespace-nowrap ${
              uploading ? 'opacity-50 pointer-events-none' : ''
            }`}
          >
            {uploading ? 'Importing...' : 'Import 10Y+ Excel'}
            <input
              type="file"
              accept=".xlsx"
              disabled={uploading}
              onChange={handleFileChange}
              className="sr-only"
              aria-label="Upload financials Excel"
            />
          </label>
        </div>
      </div>

      {uploadMsg && (
        <p className="text-xs text-blue-600 dark:text-blue-400">{uploadMsg}</p>
      )}

      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        {visibleTabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveTab(t.id)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
              currentTab === t.id
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-300'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {currentTab === 'annual_pnl' && financials && (
        <>
          {renderStatementChart(financials.annual_pnl, 'annual_pnl', financials.currency, financials.unit)}
          {renderStatementTable(financials.annual_pnl, financials.currency, financials.unit)}
        </>
      )}
      {currentTab === 'quarterly_pnl' && financials && (
        <>
          {renderStatementChart(financials.quarterly_pnl, 'quarterly_pnl', financials.currency, financials.unit)}
          {renderStatementTable(financials.quarterly_pnl, financials.currency, financials.unit)}
        </>
      )}
      {currentTab === 'balance_sheet' && financials && (
        <>
          {renderStatementChart(financials.annual_balance_sheet, 'balance_sheet', financials.currency, financials.unit)}
          {renderStatementTable(financials.annual_balance_sheet, financials.currency, financials.unit)}
        </>
      )}
      {currentTab === 'cash_flow' && financials && (
        <>
          {renderStatementChart(financials.annual_cash_flow, 'cash_flow', financials.currency, financials.unit)}
          {renderStatementTable(financials.annual_cash_flow, financials.currency, financials.unit)}
        </>
      )}

      {currentTab === 'common_size' && commonSizePnl.length > 0 && (() => {
        const displayCommonSize = [...commonSizePnl].reverse();
        return (
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                <th className="py-2 pr-4 font-medium sticky left-0 bg-white dark:bg-gray-800">Line Item (% Sales)</th>
                {displayCommonSize.map((p) => (
                  <th key={p.label} className="py-2 px-3 font-medium text-right whitespace-nowrap">
                    {p.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
              {Array.from(new Set(displayCommonSize.flatMap((p) => Object.keys(p.items_pct || {})))).map(
                (key) => (
                  <tr key={key}>
                    <td className="py-2 pr-4 font-medium text-gray-800 dark:text-gray-200 whitespace-nowrap sticky left-0 bg-white dark:bg-gray-800">
                      {formatMetricLabel(key)}
                    </td>
                    {displayCommonSize.map((p) => {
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
                )
              )}
            </tbody>
          </table>
        </div>
        );
      })()}

      {currentTab === 'ratios' && ratios.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {ratios.map((r) => (
            <div
              key={r.name}
              className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 space-y-1"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-gray-500 dark:text-gray-400">
                  {r.name}
                </span>
                <span className="text-[11px] font-semibold text-gray-600 dark:text-gray-300">
                  {r.status}
                </span>
              </div>
              <div className="text-lg font-bold text-gray-900 dark:text-gray-100">
                {r.display_value}
              </div>
              <p className="text-[11px] text-gray-500 dark:text-gray-400">{r.description}</p>
            </div>
          ))}
        </div>
      )}

      {currentTab === 'delivery' && (
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                <th className="py-2 pr-4 font-medium">Date</th>
                <th className="py-2 px-3 font-medium text-right">Traded Qty</th>
                <th className="py-2 px-3 font-medium text-right">Delivery Qty</th>
                <th className="py-2 pl-3 font-medium text-right">Delivery %</th>
              </tr>
            </thead>
            <tbody>
              {deliveryTrend.map((d) => (
                <tr key={d.date} className="border-b border-gray-100 dark:border-gray-700/50">
                  <td className="py-2 pr-4 text-gray-800 dark:text-gray-200">{d.date}</td>
                  <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300">
                    {d.traded_qty.toLocaleString()}
                  </td>
                  <td className="py-2 px-3 text-right text-gray-700 dark:text-gray-300">
                    {d.delivery_qty.toLocaleString()}
                  </td>
                  <td className="py-2 pl-3 text-right font-semibold text-blue-600 dark:text-blue-400">
                    {d.delivery_pct.toFixed(2)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {currentTab === 'actions' && (
        <div className="space-y-2">
          {corporateEvents.slice(0, 15).map((ev, idx) => (
            <div
              key={`${ev.date}-${ev.event_type}-${idx}`}
              className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-700/50 text-xs sm:text-sm"
            >
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-700 font-medium text-gray-700 dark:text-gray-300">
                  {ev.event_type}
                </span>
                <span className="text-gray-600 dark:text-gray-400">{ev.date}</span>
              </div>
              <span className="font-semibold text-gray-900 dark:text-gray-100">
                {ev.event_type === 'SPLIT' ? `${ev.value}:1` : ev.value.toFixed(2)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
