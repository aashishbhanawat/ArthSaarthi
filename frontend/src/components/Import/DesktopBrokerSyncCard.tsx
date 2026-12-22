import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  getExtensionSyncStatus,
  syncExtensionTransactions,
} from '../../services/importApi';
import type { BrokerSyncAdapterInfo } from '../../electron';

const formatDateInput = (date: Date): string => {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
};

const getDefaultDates = () => {
  const today = new Date();
  const from = new Date(today);
  from.setDate(today.getDate() - 30);
  return {
    from: formatDateInput(from),
    to: formatDateInput(today),
  };
};

export const DesktopBrokerSyncCard: React.FC = () => {
  const navigate = useNavigate();
  const electronApi = window.electronAPI;
  const isSupported = Boolean(
    electronApi?.getBrokerSyncAdapters &&
      electronApi?.openBrokerSyncWindow &&
      electronApi?.extractBrokerSyncTrades
  );

  const defaults = getDefaultDates();
  const [adapters, setAdapters] = useState<BrokerSyncAdapterInfo[]>([]);
  const [brokerId, setBrokerId] = useState<string>('zerodha_console');
  const [fromDate, setFromDate] = useState<string>(defaults.from);
  const [toDate, setToDate] = useState<string>(defaults.to);
  const [lastSyncedDate, setLastSyncedDate] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    if (!isSupported || !electronApi?.getBrokerSyncAdapters) return;
    let active = true;
    (async () => {
      try {
        const list = await electronApi.getBrokerSyncAdapters!();
        if (!active) return;
        setAdapters(list);
        if (list.length > 0 && !list.some((a) => a.id === brokerId)) {
          setBrokerId(list[0].id);
        }
      } catch (err: unknown) {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : 'Failed to load built-in broker adapters.'
        );
      }
    })();
    return () => {
      active = false;
    };
  }, [brokerId, electronApi, isSupported]);

  const loadWatermark = useCallback(async (selectedBroker: string) => {
    if (!selectedBroker) return;
    try {
      const status = await getExtensionSyncStatus(selectedBroker);
      setLastSyncedDate(status.last_synced_date);
      if (status.recommended_from_date) {
        setFromDate(status.recommended_from_date);
      }
      if (status.recommended_to_date) {
        setToDate(status.recommended_to_date);
      }
    } catch {
      setLastSyncedDate(null);
    }
  }, []);

  useEffect(() => {
    if (!isSupported || !brokerId) return;
    loadWatermark(brokerId);
  }, [brokerId, isSupported, loadWatermark]);

  const stageAndNavigate = useCallback(
    async (
      targetBrokerId: string,
      targetFromDate: string,
      targetToDate: string,
      transactions: Parameters<typeof syncExtensionTransactions>[0]['transactions']
    ) => {
      setStatusMessage(
        `Staging ${transactions.length} transactions in ArthSaarthi...`
      );
      const syncResponse = await syncExtensionTransactions({
        broker_name: targetBrokerId,
        transactions,
        from_date: targetFromDate,
        to_date: targetToDate,
      });
      navigate(`/import/${syncResponse.session_id}/preview`);
    },
    [navigate]
  );

  useEffect(() => {
    if (!isSupported || !electronApi?.onBrokerSyncResult) return;
    return electronApi.onBrokerSyncResult(async (payload) => {
      setSyncing(true);
      setError(null);
      try {
        await stageAndNavigate(
          payload.brokerId,
          payload.fromDate || fromDate,
          payload.toDate || toDate,
          payload.transactions
        );
      } catch (err: unknown) {
        setStatusMessage(null);
        setError(
          err instanceof Error ? err.message : 'Failed to stage transactions.'
        );
      } finally {
        setSyncing(false);
      }
    });
  }, [electronApi, fromDate, isSupported, stageAndNavigate, toDate]);

  if (!isSupported) {
    return null;
  }

  const selectedAdapter = adapters.find((a) => a.id === brokerId);
  const isDomOnlyPortal = brokerId.startsWith('icici_direct');

  const handleOpenBroker = async () => {
    if (!electronApi?.openBrokerSyncWindow) return;
    setOpening(true);
    setError(null);
    setStatusMessage(null);
    try {
      await electronApi.openBrokerSyncWindow({ brokerId, fromDate, toDate });
      setStatusMessage(
        'Log in inside the broker window, then click the green "Fetch & Import Trades" button in its top bar.'
      );
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not open the built-in broker window.'
      );
    } finally {
      setOpening(false);
    }
  };

  const handleSyncTrades = async () => {
    if (
      !electronApi?.extractBrokerSyncTrades ||
      !electronApi?.openBrokerSyncWindow
    ) {
      return;
    }
    setSyncing(true);
    setError(null);

    // DOM-based portals (ICICI Direct) need the user to select dates & click View first.
    if (isDomOnlyPortal) {
      try {
        await electronApi.openBrokerSyncWindow({ brokerId, fromDate, toDate });
        setStatusMessage(
          'Select dates & click View in the broker window, then click "Fetch & Import Trades" in its top menu bar.'
        );
      } catch (err: unknown) {
        setError(
          err instanceof Error
            ? err.message
            : 'Could not open the built-in broker window.'
        );
      } finally {
        setSyncing(false);
      }
      return;
    }

    setStatusMessage('Checking saved broker session...');
    try {
      const result = await electronApi.extractBrokerSyncTrades({
        brokerId,
        fromDate,
        toDate,
      });

      if (!result.loggedIn) {
        await electronApi.openBrokerSyncWindow({ brokerId, fromDate, toDate });
        setStatusMessage(
          'Please log in inside the opened broker window, then click "Fetch & Import Trades" in its top menu bar.'
        );
        return;
      }

      if (result.error && result.transactions.length === 0) {
        setStatusMessage(null);
        setError(result.error);
        return;
      }

      if (result.transactions.length === 0) {
        setStatusMessage('No trades found in this date range.');
        return;
      }

      await stageAndNavigate(brokerId, fromDate, toDate, result.transactions);
    } catch (err: unknown) {
      setStatusMessage(null);
      setError(
        err instanceof Error ? err.message : 'Failed to sync transactions.'
      );
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-indigo-200 dark:border-indigo-800 p-6 mt-6">
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
            Built-in Desktop Broker Sync (No Extension Required)
          </h2>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            Log in once inside ArthSaarthi&apos;s built-in browser window. Sessions
            stay saved locally and reuse the same incremental sync adapters.
          </p>
        </div>
        <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-200">
          Desktop Built-in
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-3">
        <div>
          <label
            htmlFor="desktop-broker-select"
            className="block text-xs font-medium text-gray-600 dark:text-gray-300 mb-1"
          >
            Broker / MF Portal
          </label>
          <select
            id="desktop-broker-select"
            value={brokerId}
            onChange={(e) => {
              setBrokerId(e.target.value);
              setError(null);
              setStatusMessage(null);
            }}
            className="form-select w-full text-sm"
          >
            {adapters.map((adapter) => (
              <option key={adapter.id} value={adapter.id}>
                {adapter.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="desktop-broker-from"
            className="block text-xs font-medium text-gray-600 dark:text-gray-300 mb-1"
          >
            From Date
          </label>
          <input
            id="desktop-broker-from"
            type="date"
            value={fromDate}
            onChange={(e) => setFromDate(e.target.value)}
            className="form-input w-full text-sm"
          />
        </div>

        <div>
          <label
            htmlFor="desktop-broker-to"
            className="block text-xs font-medium text-gray-600 dark:text-gray-300 mb-1"
          >
            To Date
          </label>
          <input
            id="desktop-broker-to"
            type="date"
            value={toDate}
            onChange={(e) => setToDate(e.target.value)}
            className="form-input w-full text-sm"
          />
        </div>
      </div>

      <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">
        {lastSyncedDate
          ? `Last synced date: ${lastSyncedDate} (recommended window includes 2-day overlap)`
          : 'First sync — defaulting to last 30 days'}
      </p>

      {selectedAdapter?.hint && (
        <div className="p-2.5 mb-3 rounded-md bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 text-xs text-blue-900 dark:text-blue-200">
          {selectedAdapter.hint}{' '}
          <span className="opacity-80">
            Click <strong>Sync Trades</strong> — if login is needed, use{' '}
            <strong>Fetch &amp; Import Trades</strong> in the broker
            window&apos;s top menu bar.
          </span>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {selectedAdapter?.supportsExtract !== false && (
          <button
            type="button"
            onClick={handleSyncTrades}
            disabled={syncing || opening || !selectedAdapter}
            className="btn btn-primary btn-sm"
          >
            {syncing ? 'Syncing...' : 'Sync Trades'}
          </button>
        )}

        <button
          type="button"
          onClick={handleOpenBroker}
          disabled={opening || syncing || !selectedAdapter}
          className="btn btn-outline btn-sm"
        >
          {opening ? 'Opening...' : 'Open Broker Window'}
        </button>
      </div>

      {statusMessage && (
        <p className="text-xs text-emerald-700 dark:text-emerald-300 mt-3">
          {statusMessage}
        </p>
      )}
      {error && (
        <p className="text-xs text-red-600 dark:text-red-400 mt-3">{error}</p>
      )}
    </div>
  );
};

export default DesktopBrokerSyncCard;
