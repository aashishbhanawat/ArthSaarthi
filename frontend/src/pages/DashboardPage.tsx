import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { AxiosError } from 'axios';
import { useDashboardSummary } from '../hooks/useDashboard';
import { useRiskProfile } from '../hooks/useRisk';
import SummaryCard from '../components/Dashboard/SummaryCard';
import TopMoversTable from '../components/Dashboard/TopMoversTable';
import PortfolioHistoryChart from '../components/Dashboard/PortfolioHistoryChart';
import AssetAllocationChart from '../components/Dashboard/AssetAllocationChart';
import HelpLink from '../components/HelpLink';
import { usePrivacy } from '../context/PrivacyContext';
import { EyeIcon, EyeSlashIcon } from '@heroicons/react/24/outline';
import { useAuth } from '../context/AuthContext';


const DashboardPage = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { data: summary, isLoading, isError } = useDashboardSummary();
  const { isPrivacyMode, togglePrivacyMode } = usePrivacy();

  const skipRiskRedirect = Boolean(
    user?.is_admin ||
    sessionStorage.getItem('skip_risk_redirect') === 'true' || 
    localStorage.getItem('skip_risk_redirect') === 'true'
  );

  const { data: riskProfile, isFetched: isRiskFetched, error: riskError } = useRiskProfile(!skipRiskRedirect);

  useEffect(() => {
    if (skipRiskRedirect) {
      return;
    }
    const axiosError = riskError as AxiosError | null;
    const status = axiosError?.response?.status;
    if (
      (isRiskFetched && !riskError && riskProfile === null) ||
      (riskError && (status === 404 || String(riskError).includes('404')))
    ) {
      navigate('/profile?tab=risk', { replace: true });
    }
  }, [riskProfile, isRiskFetched, riskError, navigate, skipRiskRedirect]);

  if (isLoading) {
    return <div className="text-center p-8">Loading dashboard data...</div>;
  }

  if (isError) {
    return <div className="text-center p-8 text-red-500">Error loading dashboard data.</div>;
  }

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-center">
        <div className="flex items-center">
          <h1 className="text-3xl font-bold">Dashboard</h1>
          <HelpLink sectionId="dashboard" />
        </div>
        <button
          onClick={togglePrivacyMode}
          className="p-2 rounded-full hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
          aria-label={isPrivacyMode ? 'Show sensitive data' : 'Hide sensitive data'}
        >
          {isPrivacyMode ? (
            <EyeSlashIcon className="h-6 w-6 text-gray-600 dark:text-gray-400" />
          ) : (
            <EyeIcon className="h-6 w-6 text-gray-600 dark:text-gray-400" />
          )}
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <SummaryCard title="Total Value" value={Number(summary?.total_value || 0)} />
        <SummaryCard title="Unrealized P/L" value={Number(summary?.total_unrealized_pnl || 0)} isPnl={true} />
        <SummaryCard title="Realized P/L" value={Number(summary?.total_realized_pnl || 0)} isPnl={true} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div className="card p-6">
          <div className="flex items-center mb-4">
            <h2 className="text-xl font-semibold">Portfolio History</h2>
            <HelpLink sectionId="dashboard-portfolio-history" />
          </div>
          <PortfolioHistoryChart hideTitle />
        </div>
        <div className="card p-6">
          <div className="flex items-center mb-4">
            <h2 className="text-xl font-semibold">Asset Allocation</h2>
            <HelpLink sectionId="dashboard-asset-allocation" />
          </div>
          <AssetAllocationChart hideTitle />
        </div>
      </div>

      <div className="card p-6">
        <div className="flex items-center mb-4">
          <h2 className="text-xl font-semibold">Top Movers</h2>
          <HelpLink sectionId="dashboard-top-movers" />
        </div>
        <TopMoversTable assets={summary?.top_movers || []} />
      </div>
    </div>
  );
};

export default DashboardPage;