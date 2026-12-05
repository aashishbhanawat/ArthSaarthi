import React, { useMemo, useState, useEffect, useContext } from 'react';
import { useDashboardAllocation } from '../../hooks/useDashboard';
import { PrivacyContext } from '../../context/PrivacyContext';
import { formatCurrency } from '../../utils/formatting';
import { Chart as ChartJS, ArcElement, Tooltip, Legend } from 'chart.js';
import { Pie } from 'react-chartjs-2';

ChartJS.register(ArcElement, Tooltip, Legend);

// Helper to generate dynamic colors for the chart slices
const generateColors = (numColors: number) => {
  if (numColors === 0) return [];
  const colors = [];
  for (let i = 0; i < numColors; i++) {
    // Use HSL color space to generate distinct, pleasant colors
    const hue = (i * (360 / (numColors * 1.618))) % 360; // Use golden angle for distribution
    colors.push(`hsla(${hue}, 70%, 60%, 0.8)`);
  }
  return colors;
};

interface AssetAllocationChartProps {
  hideTitle?: boolean;
}

const AssetAllocationChart: React.FC<AssetAllocationChartProps> = ({ hideTitle = false }) => {
  const isPrivacyMode = useContext(PrivacyContext)?.isPrivacyMode ?? false;
  const [isDark, setIsDark] = useState(() =>
    typeof document !== 'undefined' && document.documentElement.classList.contains('dark')
  );
  const { data, isLoading, isError, error } = useDashboardAllocation();

  useEffect(() => {
    if (typeof document === 'undefined' || typeof MutationObserver === 'undefined') return;
    const el = document.documentElement;
    const observer = new MutationObserver(() => {
      setIsDark(el.classList.contains('dark'));
    });
    observer.observe(el, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, []);

  const options = useMemo(() => ({
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'bottom' as const,
        labels: {
          color: isDark ? '#e5e7eb' : '#374151',
          boxWidth: 10,
          padding: 10,
          font: { size: 11 },
        },
      },
      title: {
        display: false,
      },
      tooltip: {
        callbacks: {
          label: (ctx: { label?: string; parsed?: number }) =>
            isPrivacyMode
              ? `${ctx.label || ''}: ••••••`
              : `${ctx.label || ''}: ${ctx.parsed !== undefined ? formatCurrency(ctx.parsed) : ''}`,
        },
      },
    },
  }), [isDark, isPrivacyMode]);

  const chartSlices = useMemo(() => {
    const nonZero = (data?.allocation || [])
      .filter((item) => Number(item.value) > 0)
      .sort((a, b) => Number(b.value) - Number(a.value));
    const MAX_SLICES = 12;
    if (nonZero.length <= MAX_SLICES) return nonZero;
    const top = nonZero.slice(0, MAX_SLICES);
    const rest = nonZero.slice(MAX_SLICES);
    const otherValue = rest.reduce((sum, item) => sum + Number(item.value), 0);
    return [...top, { ticker: `Other (${rest.length})`, value: otherValue }];
  }, [data]);

  const chartData = useMemo(() => ({
    labels: chartSlices.map((item) => item.ticker),
    datasets: [
      {
        label: 'Value',
        data: chartSlices.map((item) => item.value),
        backgroundColor: generateColors(chartSlices.length),
        borderColor: isDark ? 'rgba(31, 41, 55, 0.9)' : 'rgba(255, 255, 255, 0.8)',
        borderWidth: 1,
      },
    ],
  }), [chartSlices, isDark]);

  return (
    <div className={hideTitle ? '' : 'card'}>
      {!hideTitle && <h2 className="text-xl font-semibold mb-4 dark:text-white">Asset Allocation</h2>}
      <div className="h-80 sm:h-96">
        {isLoading && <p>Loading chart data...</p>}
        {isError && <p className="text-red-500">Error: {error.message}</p>}
        {data && (
          <>
            <Pie
              options={options}
              data={chartData}
              aria-label="Asset Allocation pie chart"
            />
            <p className="sr-only">
              Top asset allocations (out of {chartSlices.length} chart groups):{' '}
              {chartSlices
                .slice(0, 5)
                .map((item) => (isPrivacyMode ? `${item.ticker} (hidden)` : `${item.ticker} (${formatCurrency(item.value)})`))
                .join(', ')}.
            </p>
          </>
        )}
      </div>
    </div>
  );
};

export default AssetAllocationChart;
