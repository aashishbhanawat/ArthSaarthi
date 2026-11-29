import React, { useState, useMemo, useEffect, useContext, useRef } from 'react';
import { useDashboardHistory } from '../../hooks/useDashboard';
import { PrivacyContext } from '../../context/PrivacyContext';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js';
import { Line } from 'react-chartjs-2';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend
);

const RANGES = [
  { value: '7d', label: '7D' },
  { value: '30d', label: '30D' },
  { value: '1y', label: '1Y' },
  { value: 'all', label: 'All' },
];

interface PortfolioHistoryChartProps {
  hideTitle?: boolean;
}

const PortfolioHistoryChart: React.FC<PortfolioHistoryChartProps> = ({ hideTitle = false }) => {
  const [range, setRange] = useState('30d');
  const isPrivacyMode = useContext(PrivacyContext)?.isPrivacyMode ?? false;
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [isDark, setIsDark] = useState(() =>
    typeof document !== 'undefined' && document.documentElement.classList.contains('dark')
  );
  const { data, isLoading, isError, error } = useDashboardHistory(range);

  useEffect(() => {
    if (typeof document === 'undefined' || typeof MutationObserver === 'undefined') return;
    const el = document.documentElement;
    const observer = new MutationObserver(() => {
      setIsDark(el.classList.contains('dark'));
    });
    observer.observe(el, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, []);

  const options = useMemo(() => {
    const textColor = isDark ? '#e5e7eb' : '#374151';
    const gridColor = isDark ? 'rgba(255, 255, 255, 0.12)' : 'rgba(0, 0, 0, 0.08)';
    return {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: 'top' as const,
          labels: { color: textColor },
        },
        title: {
          display: false,
        },
      },
      scales: {
        x: {
          ticks: { color: textColor, maxRotation: 45, autoSkip: true },
          grid: { color: gridColor },
        },
        y: {
          ticks: { color: textColor },
          grid: { color: gridColor },
        },
      },
    };
  }, [isDark]);

  const chartData = useMemo(() => ({
    labels: data?.history.map((point) => point.date) || [],
    datasets: [
      {
        label: 'Portfolio Value',
        data: data?.history.map((point) => point.value) || [],
        borderColor: 'rgb(54, 162, 235)',
        backgroundColor: 'rgba(54, 162, 235, 0.5)',
      },
    ],
  }), [data]);

  const latestPoint = data?.history?.[data.history.length - 1];

  const handleTabKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
    let nextIndex: number | null = null;
    if (e.key === 'ArrowRight') {
      nextIndex = (index + 1) % RANGES.length;
    } else if (e.key === 'ArrowLeft') {
      nextIndex = (index - 1 + RANGES.length) % RANGES.length;
    } else if (e.key === 'Home') {
      nextIndex = 0;
    } else if (e.key === 'End') {
      nextIndex = RANGES.length - 1;
    }
    if (nextIndex !== null) {
      e.preventDefault();
      setRange(RANGES[nextIndex].value);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  return (
    <div className={hideTitle ? '' : 'card'}>
      <div className={`flex flex-wrap ${hideTitle ? 'justify-end' : 'justify-between'} items-center gap-2 mb-4`}>
        {!hideTitle && <h2 className="text-xl font-semibold dark:text-white">Portfolio History</h2>}
        <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Portfolio history range">
          {RANGES.map((r, index) => (
            <button
              key={r.value}
              ref={(el) => {
                tabRefs.current[index] = el;
              }}
              onClick={() => setRange(r.value)}
              onKeyDown={(e) => handleTabKeyDown(e, index)}
              type="button"
              role="tab"
              aria-selected={range === r.value}
              tabIndex={range === r.value ? 0 : -1}
              className={`px-2.5 sm:px-3 py-1 text-xs sm:text-sm rounded-md transition-colors ${range === r.value
                ? 'bg-blue-600 text-white'
                : 'bg-gray-200 text-gray-700 hover:bg-gray-300 dark:bg-gray-700 dark:text-gray-300 dark:hover:bg-gray-600'
                }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>
      <div className="h-64 sm:h-72">
        {isLoading && <p>Loading chart data...</p>}
        {isError && <p className="text-red-500">Error: {error.message}</p>}
        {data && (
          <>
            {isPrivacyMode ? (
              <div
                className="h-full flex items-center justify-center rounded-md border border-dashed border-gray-300 dark:border-gray-600 text-sm text-gray-500 dark:text-gray-400"
                role="img"
                aria-label={`Portfolio History line chart (${range.toUpperCase()}) hidden in privacy mode`}
              >
                Portfolio history hidden in privacy mode (••••••)
              </div>
            ) : (
              <Line
                options={options}
                data={chartData}
                aria-label={`Portfolio History line chart (${range.toUpperCase()})`}
              />
            )}
            {latestPoint && (
              <p className="sr-only">
                {isPrivacyMode
                  ? `Portfolio history (${data.history.length} points); values hidden in privacy mode.`
                  : `Portfolio history (${data.history.length} points); latest value ${latestPoint.value} on ${latestPoint.date}.`}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default PortfolioHistoryChart;
