import React from 'react';
import AssetSyncCard from '../../components/Admin/AssetSyncCard';
import { CacheDiagnostics } from '../../components/Admin/CacheDiagnostics';
import { SchedulerDashboard } from '../../components/Admin/SchedulerDashboard';
import { AIModelManagementCard } from '../../components/Admin/AIModelManagementCard';
import { SmtpSettingsCard } from '../../components/Admin/SmtpSettingsCard';

/**
 * SystemMaintenancePage - Admin page for system maintenance operations.
 * FR2.3: Manual Asset Seeding & NFR13: Cache Diagnostics & FR17: Background Job Scheduler & FR10.7: Edge ML Models
 */
const SystemMaintenancePage: React.FC = () => {
    return (
        <div className="container mx-auto px-4 py-6">
            <h1 className="text-3xl font-bold text-gray-800 dark:text-gray-100 mb-6">System Maintenance</h1>

            <div className="grid gap-6 md:grid-cols-1">
                <AssetSyncCard />
                <SmtpSettingsCard />
                <AIModelManagementCard />
                <CacheDiagnostics />
                <SchedulerDashboard />
            </div>
        </div>
    );
};

export default SystemMaintenancePage;
