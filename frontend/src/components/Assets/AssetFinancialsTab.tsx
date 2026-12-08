import React, { useState } from 'react';
import { importAssetFinancialsExcel } from '../../services/assetApi';
import {
  AssetCorporateEvent,
  AssetDeliveryPoint,
  AssetFinancialStatements,
  FinancialStatementPeriod,
} from '../../types/asset';

interface AssetFinancialsTabProps {
  assetId: string;
  financials: AssetFinancialStatements | null;
  deliveryTrend: AssetDeliveryPoint[];
  corporateEvents: AssetCorporateEvent[];
  onFinancialsImported?: () => void;
}

type SubTab = 'annual_pnl' | 'quarterly_pnl' | 'balance_sheet' | 'cash_flow' | 'delivery' | 'actions';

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

const formatMetricLabel = (key: string): string => {
  if (METRIC_LABELS[key]) return METRIC_LABELS[key];
  return key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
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
  const allKeys = Array.from(
    new Set(periods.flatMap((p) => Object.keys(p.metrics || {})))
  );
  const metricKeys = allKeys.filter((key) =>
    periods.some((p) => p.metrics?.[key] != null)
  );
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
            <th className="py-2 pr-4 font-medium">Metric</th>
            {periods.map((p) => (
              <th key={p.period_end} className="py-2 px-3 font-medium text-right whitespace-nowrap">
                {p.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {metricKeys.map((key) => (
            <tr key={key} className="border-b border-gray-100 dark:border-gray-700/50">
              <td className="py-2 pr-4 font-medium text-gray-800 dark:text-gray-200 whitespace-nowrap">
                {formatMetricLabel(key)}
              </td>
              {periods.map((p) => (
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

      {currentTab === 'annual_pnl' && financials &&
        renderStatementTable(financials.annual_pnl, financials.currency, financials.unit)}
      {currentTab === 'quarterly_pnl' && financials &&
        renderStatementTable(financials.quarterly_pnl, financials.currency, financials.unit)}
      {currentTab === 'balance_sheet' && financials &&
        renderStatementTable(financials.annual_balance_sheet, financials.currency, financials.unit)}
      {currentTab === 'cash_flow' && financials &&
        renderStatementTable(financials.annual_cash_flow, financials.currency, financials.unit)}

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
