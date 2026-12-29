import { useEffect } from 'react';
import { Routes, Route, Navigate, Outlet, useNavigate } from 'react-router-dom';
import AuthPage from './pages/AuthPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import VerifyEmailChangePage from './pages/VerifyEmailChangePage';
import DashboardPage from './pages/DashboardPage';
import InterestRateManagementPage from './pages/Admin/InterestRateManagementPage';
import NavBar from './components/NavBar';
import ProtectedRoute from './components/ProtectedRoute';
import AdminRoute from './components/auth/AdminRoute';
import UserManagementPage from './pages/Admin/UserManagementPage';
import SystemMaintenancePage from './pages/Admin/SystemMaintenancePage';
import AdminFMVPage from './pages/Admin/AdminFMVPage';
import AdminAliasesPage from './pages/Admin/AdminAliasesPage';
import AdminAuditLogsPage from './pages/Admin/AdminAuditLogsPage';
import PortfolioPage from './pages/Portfolio/PortfolioPage';
import PortfolioDetailPage from './pages/Portfolio/PortfolioDetailPage';
import PortfolioAnalysisPage from './pages/Portfolio/PortfolioAnalysisPage';
import DataImportPage from './pages/Import/DataImportPage';
import EmailConnectionsPage from './pages/Import/EmailConnectionsPage';
import ImportPreviewPage from './pages/Import/ImportPreviewPage';
import FDImportPreviewPage from './pages/Import/FDImportPreviewPage';
import TransactionsPage from './pages/TransactionsPage';
import WatchlistsPage from './pages/WatchlistsPage';
import ResearchPage from './pages/ResearchPage';
import AssetDetailPage from './pages/AssetDetailPage';
import GoalsPage from './pages/GoalsPage';
import GoalDetailPage from './pages/GoalDetailPage';
import CapitalGainsPage from './pages/CapitalGainsPage';
import IncomePage from './pages/IncomePage';
import ProfilePage from './pages/ProfilePage';
import MorePage from './pages/MorePage';
import LogsPage from './pages/LogsPage';
import UserGuidePage from './pages/UserGuidePage';

import ErrorBoundary from './components/ErrorBoundary';
import { ToastProvider } from './context/ToastContext';
import { ThemeProvider } from './context/ThemeContext';
import UpdateBanner from './components/UpdateBanner';

import MobileHeader from './components/MobileHeader';
import MobileNav from './components/MobileNav';

const AppLayout = () => (
  <div className="flex flex-col h-screen bg-gray-50 dark:bg-gray-900 pt-safe">
    <UpdateBanner />
    <MobileHeader />
    <div className="flex flex-1 overflow-hidden lg:grid lg:grid-cols-[auto_1fr]">
      <NavBar />
      <main className="flex-1 p-4 lg:p-8 overflow-y-auto pb-24 lg:pb-8">
        <Outlet />
      </main>
    </div>
    <MobileNav />
  </div>
);

function AppRoutes() {
  const navigate = useNavigate();

  // Bridge OAuth2 ?code= redirect from window.location.search into HashRouter (#/import/email)
  useEffect(() => {
    const search = window.location.search;
    if (search && search.includes('code=') && sessionStorage.getItem('oauth_pending_email_conn')) {
      window.history.replaceState(null, '', '/');
      navigate(`/import/email${search}`, { replace: true });
    }
  }, [navigate]);

  return (
    <Routes>
      {/* Public routes for auth, which will not have the sidebar */}
      <Route path="/login" element={<AuthPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email-change" element={<VerifyEmailChangePage />} />

      {/* Protected routes are wrapped in the AppLayout to get the sidebar */}
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/settings" element={<Navigate to="/profile" replace />} />
          <Route path="/more" element={<MorePage />} />
          <Route path="/help" element={<UserGuidePage />} />
          <Route path="/portfolios" element={<PortfolioPage />} />
          <Route path="/portfolios/:id" element={<PortfolioDetailPage />} />
          <Route path="/portfolios/:id/analysis" element={<PortfolioAnalysisPage />} />
          <Route path="/import" element={<DataImportPage />} />
          <Route path="/import/email" element={<EmailConnectionsPage />} />
          <Route path="/import/:sessionId/preview" element={<ImportPreviewPage />} />
          <Route path="/import/fd/:sessionId/preview" element={<FDImportPreviewPage />} />
          <Route path="/transactions" element={<TransactionsPage />} />
          <Route path="/capital-gains" element={<CapitalGainsPage />} />
          <Route path="/income" element={<IncomePage initialTab="income" />} />
          <Route path="/deductions" element={<IncomePage initialTab="deductions" />} />
          <Route path="/tax-summary" element={<IncomePage initialTab="summary" />} />
          <Route path="/watchlists" element={<WatchlistsPage />} />
          <Route path="/research" element={<ResearchPage />} />
          <Route path="/assets/:assetId" element={<AssetDetailPage />} />
          <Route path="/goals" element={<GoalsPage />} />
          <Route path="/goals/:goalId" element={<GoalDetailPage />} />
          <Route path="/risk-profile" element={<Navigate to="/profile?tab=risk" replace />} />
          <Route element={<AdminRoute />}>
            <Route path="/admin/users" element={<UserManagementPage />} />
            <Route path="/admin/interest-rates" element={<InterestRateManagementPage />} />
            <Route path="/admin/maintenance" element={<SystemMaintenancePage />} />
            <Route path="/admin/fmv" element={<AdminFMVPage />} />
            <Route path="/admin/aliases" element={<AdminAliasesPage />} />
            <Route path="/admin/audit-logs" element={<AdminAuditLogsPage />} />
            <Route path="/admin/logs" element={<LogsPage />} />
          </Route>
        </Route>
      </Route>
    </Routes>
  );
}

function App() {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <ToastProvider>
          <AppRoutes />
        </ToastProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
}

export default App;