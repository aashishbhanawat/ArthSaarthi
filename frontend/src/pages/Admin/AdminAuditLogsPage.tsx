import React, { useCallback, useEffect, useState } from 'react';
import apiClient from '../../services/api';
import { ShieldCheckIcon } from '@heroicons/react/24/outline';

interface AuditLogEntry {
  id: string;
  user_id: string | null;
  user_email: string | null;
  event_type: string;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  timestamp: string;
}

interface AuditLogPage {
  items: AuditLogEntry[];
  total: number;
  skip: number;
  limit: number;
  event_types: string[];
}

const PAGE_SIZE = 25;

const getEventBadgeClass = (eventType: string): string => {
  const upper = eventType.toUpperCase();
  if (/FAIL|ERROR|DELETE|REVOKE/.test(upper)) {
    return 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200';
  }
  if (/SUCCESS|CREATED|COMPLETED/.test(upper)) {
    return 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-200';
  }
  if (/REQUEST|RESET|CHANGE|UPDATE/.test(upper)) {
    return 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200';
  }
  return 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-200';
};

const AdminAuditLogsPage: React.FC = () => {
  const [data, setData] = useState<AuditLogPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [eventType, setEventType] = useState('');
  const [search, setSearch] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [page, setPage] = useState(0);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, string | number> = {
        skip: page * PAGE_SIZE,
        limit: PAGE_SIZE,
      };
      if (eventType) params.event_type = eventType;
      if (search.trim()) params.search = search.trim();
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;

      const res = await apiClient.get<AuditLogPage>('/api/v1/admin/audit-logs/', {
        params,
      });
      setData(res.data);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(axiosErr.response?.data?.detail || 'Failed to load audit logs.');
    } finally {
      setLoading(false);
    }
  }, [endDate, eventType, page, search, startDate]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  const handleReset = () => {
    setEventType('');
    setSearch('');
    setStartDate('');
    setEndDate('');
    setPage(0);
  };

  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="container mx-auto px-4 py-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <ShieldCheckIcon className="h-7 w-7 text-indigo-600 dark:text-indigo-400" />
          <div>
            <h1 className="text-3xl font-bold text-gray-800 dark:text-gray-100">
              Audit Logs
            </h1>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Security &amp; administrative event trail (read-only, sensitive fields masked)
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={fetchLogs}
          className="btn btn-outline btn-sm"
          disabled={loading}
        >
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {/* Filters */}
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-4">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3 items-end">
          <div>
            <label htmlFor="audit-event-type" className="form-label text-xs">
              Event Type
            </label>
            <select
              id="audit-event-type"
              value={eventType}
              onChange={(e) => {
                setEventType(e.target.value);
                setPage(0);
              }}
              className="form-select w-full text-sm"
            >
              <option value="">All Events</option>
              {(data?.event_types || []).map((et) => (
                <option key={et} value={et}>
                  {et}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="audit-search" className="form-label text-xs">
              Search (Email / IP / Event)
            </label>
            <input
              id="audit-search"
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
              placeholder="admin@example.com or 127.0.0.1"
              className="form-input w-full text-sm"
            />
          </div>

          <div>
            <label htmlFor="audit-start-date" className="form-label text-xs">
              From Date
            </label>
            <input
              id="audit-start-date"
              type="date"
              value={startDate}
              onChange={(e) => {
                setStartDate(e.target.value);
                setPage(0);
              }}
              className="form-input w-full text-sm"
            />
          </div>

          <div>
            <label htmlFor="audit-end-date" className="form-label text-xs">
              To Date
            </label>
            <input
              id="audit-end-date"
              type="date"
              value={endDate}
              onChange={(e) => {
                setEndDate(e.target.value);
                setPage(0);
              }}
              className="form-input w-full text-sm"
            />
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              onClick={handleReset}
              className="btn btn-secondary btn-sm w-full"
            >
              Reset Filters
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {/* Results */}
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 overflow-hidden">
        {loading && !data ? (
          <div className="p-8 text-center text-sm text-gray-500">
            Loading audit logs...
          </div>
        ) : !data || data.items.length === 0 ? (
          <div className="p-8 text-center text-sm text-gray-500">
            No audit log entries match the selected filters.
          </div>
        ) : (
          <>
            <div className="hidden lg:block overflow-x-auto">
              <table className="table-auto w-full text-sm">
                <thead className="bg-gray-50 dark:bg-gray-700 text-xs uppercase text-gray-500 dark:text-gray-300">
                  <tr>
                    <th className="p-3 text-left">Timestamp</th>
                    <th className="p-3 text-left">Event</th>
                    <th className="p-3 text-left">User</th>
                    <th className="p-3 text-left">IP Address</th>
                    <th className="p-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200 dark:divide-gray-700 text-gray-900 dark:text-gray-200">
                  {data.items.map((item) => {
                    const isExpanded = expandedId === item.id;
                    return (
                      <React.Fragment key={item.id}>
                        <tr className="hover:bg-gray-50 dark:hover:bg-gray-700/50">
                          <td className="p-3 whitespace-nowrap text-xs text-gray-600 dark:text-gray-300">
                            {new Date(item.timestamp).toLocaleString()}
                          </td>
                          <td className="p-3 whitespace-nowrap">
                            <span
                              className={`inline-flex px-2 py-0.5 rounded text-xs font-semibold ${getEventBadgeClass(
                                item.event_type
                              )}`}
                            >
                              {item.event_type}
                            </span>
                          </td>
                          <td className="p-3 whitespace-nowrap text-xs">
                            {item.user_email || item.user_id || 'System / Anonymous'}
                          </td>
                          <td className="p-3 whitespace-nowrap text-xs font-mono text-gray-600 dark:text-gray-400">
                            {item.ip_address || '—'}
                          </td>
                          <td className="p-3 whitespace-nowrap text-right">
                            {item.details ? (
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedId(isExpanded ? null : item.id)
                                }
                                className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline"
                              >
                                {isExpanded ? 'Hide' : 'Inspect'}
                              </button>
                            ) : (
                              <span className="text-xs text-gray-400">—</span>
                            )}
                          </td>
                        </tr>
                        {isExpanded && item.details && (
                          <tr className="bg-gray-50 dark:bg-gray-900/50">
                            <td colSpan={5} className="p-3">
                              <pre className="text-xs font-mono overflow-x-auto text-gray-700 dark:text-gray-300">
                                {JSON.stringify(item.details, null, 2)}
                              </pre>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile Card View */}
            <div className="lg:hidden divide-y divide-gray-200 dark:divide-gray-700">
              {data.items.map((item) => (
                <div key={item.id} className="p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`inline-flex px-2 py-0.5 rounded text-xs font-semibold ${getEventBadgeClass(
                        item.event_type
                      )}`}
                    >
                      {item.event_type}
                    </span>
                    <span className="text-[11px] text-gray-500">
                      {new Date(item.timestamp).toLocaleString()}
                    </span>
                  </div>
                  <div className="text-xs text-gray-700 dark:text-gray-300">
                    User: {item.user_email || item.user_id || 'System / Anonymous'}
                  </div>
                  <div className="text-xs text-gray-500 font-mono">
                    IP: {item.ip_address || '—'}
                  </div>
                  {item.details && (
                    <pre className="text-[11px] font-mono bg-gray-50 dark:bg-gray-900 p-2 rounded overflow-x-auto">
                      {JSON.stringify(item.details, null, 2)}
                    </pre>
                  )}
                </div>
              ))}
            </div>

            {/* Pagination */}
            <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 dark:border-gray-700 text-xs text-gray-600 dark:text-gray-400">
              <span>
                Showing {page * PAGE_SIZE + 1}–
                {Math.min((page + 1) * PAGE_SIZE, total)} of {total}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  disabled={page === 0}
                  className="btn btn-xs btn-outline"
                >
                  Previous
                </button>
                <span>
                  Page {page + 1} of {totalPages}
                </span>
                <button
                  type="button"
                  onClick={() => setPage((p) => p + 1)}
                  disabled={page + 1 >= totalPages}
                  className="btn btn-xs btn-outline"
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default AdminAuditLogsPage;
