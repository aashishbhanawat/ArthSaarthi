import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  createSyncToken,
  getSyncTokens,
  revokeSyncToken,
} from '../../services/importApi';
import { SyncToken } from '../../types/import';

const ExtensionSyncTokenCard: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [tokens, setTokens] = useState<SyncToken[]>([]);
  const [tokenName, setTokenName] = useState('Chrome Extension');
  const [newRawToken, setNewRawToken] = useState<string | null>(null);
  const [autoLinked, setAutoLinked] = useState(false);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const autoLinkTriggered = useRef(false);

  const loadTokens = useCallback(async () => {
    try {
      const list = await getSyncTokens();
      setTokens(list);
    } catch {
      // Non-blocking if user isn't using extension sync
    }
  }, []);

  useEffect(() => {
    loadTokens();
  }, [loadTokens]);

  useEffect(() => {
    const shouldAutoLink = searchParams.get('connect_extension') === '1';
    if (!shouldAutoLink || autoLinkTriggered.current) return;
    autoLinkTriggered.current = true;
    (async () => {
      try {
        const created = await createSyncToken('ArthSaarthi Sync Extension');
        document.documentElement.dataset.arthsaarthiExtensionLink = JSON.stringify({
          serverUrl: window.location.origin,
          rawToken: created.raw_token,
        });
        setAutoLinked(true);
        await loadTokens();
        searchParams.delete('connect_extension');
        setSearchParams(searchParams, { replace: true });
      } catch {
        setError('Auto-link failed. You can generate a token manually below.');
      }
    })();
  }, [loadTokens, searchParams, setSearchParams]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokenName.trim()) return;
    setLoading(true);
    setError(null);
    setNewRawToken(null);
    setCopied(false);
    try {
      const created = await createSyncToken(tokenName.trim());
      setNewRawToken(created.raw_token);
      await loadTokens();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : 'Failed to create sync token';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = async () => {
    if (!newRawToken) return;
    try {
      await navigator.clipboard.writeText(newRawToken);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Fallback: user can select from input
    }
  };

  const handleRevoke = async (id: string) => {
    try {
      await revokeSyncToken(id);
      await loadTokens();
    } catch {
      setError('Failed to revoke sync token');
    }
  };

  const activeTokens = tokens.filter((t) => !t.revoked_at);

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6 mt-6">
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
            Browser Extension Sync (1-Click Incremental Import)
          </h2>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            Sync Zerodha Kite/Coin, Groww, and MFCentral trades directly from
            your logged-in browser tab without broker API keys or Google Cloud
            setup. Works in Server &amp; Desktop modes.
          </p>
        </div>
        <a
          href="/arthsaarthi-sync-extension.zip"
          download="arthsaarthi-sync-extension.zip"
          className="btn btn-xs btn-outline shrink-0"
        >
          Download Extension (.zip)
        </a>
      </div>

      <form
        onSubmit={handleGenerate}
        className="flex flex-wrap items-end gap-3 mb-4"
      >
        <div className="flex-1 min-w-[200px]">
          <label
            htmlFor="sync-token-name"
            className="block text-xs font-medium text-gray-600 dark:text-gray-300 mb-1"
          >
            Device / Browser Label
          </label>
          <input
            id="sync-token-name"
            type="text"
            value={tokenName}
            onChange={(e) => setTokenName(e.target.value)}
            className="form-input w-full text-sm"
            placeholder="e.g. Chrome - Personal Laptop"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="btn btn-primary btn-sm"
        >
          {loading ? 'Generating...' : 'Generate Sync Token'}
        </button>
      </form>

      {error && (
        <p className="text-xs text-red-600 dark:text-red-400 mb-3">{error}</p>
      )}

      {autoLinked && (
        <div className="p-3 mb-4 rounded-md bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-800 dark:text-emerald-200">
          <strong>Ready to link!</strong> Click the <strong>ArthSaarthi Sync</strong>{' '}
          extension icon in your browser toolbar right now to finish 1-click pairing (no
          copy-paste needed).
        </div>
      )}

      <div className="p-3 mb-4 rounded-md bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 text-xs text-blue-900 dark:text-blue-200 space-y-1">
        <div className="font-semibold">How to import using the Browser Extension:</div>
        <ol className="list-decimal list-inside space-y-0.5 text-blue-800 dark:text-blue-300">
          <li>
            Click <strong>Download Extension (.zip)</strong> above, unzip it, open{' '}
            <code>chrome://extensions</code>, enable <strong>Developer mode</strong>, click{' '}
            <strong>Load unpacked</strong>, and select the unzipped folder.
          </li>
          <li>
            Click the <strong>ArthSaarthi Sync</strong> extension icon and click{' '}
            <strong>1-Click Connect ArthSaarthi</strong> (automatically links without copy-paste).
          </li>
          <li>
            Log in to <strong>Zerodha Console / Coin / Groww / MFCentral</strong>, click the
            extension icon, and click <strong>Fetch &amp; Preview Trades</strong> — it will open
            the Import Preview page to map portfolios and commit.
          </li>
        </ol>
      </div>

      {newRawToken && (
        <div className="p-3 mb-4 rounded-md bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800">
          <div className="text-xs font-semibold text-emerald-800 dark:text-emerald-300 mb-1">
            Copy your scoped Sync Token now (shown once):
          </div>
          <div className="flex items-center gap-2">
            <input
              type="text"
              readOnly
              value={newRawToken}
              className="form-input flex-1 text-xs font-mono"
            />
            <button
              type="button"
              onClick={handleCopy}
              className="btn btn-xs btn-outline"
            >
              {copied ? 'Copied!' : 'Copy'}
            </button>
          </div>
        </div>
      )}

      {activeTokens.length > 0 && (
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500 dark:text-gray-400">
                <th className="py-1.5 pr-3 font-medium">Device</th>
                <th className="py-1.5 px-2 font-medium">Prefix</th>
                <th className="py-1.5 px-2 font-medium">Last Used</th>
                <th className="py-1.5 pl-2 font-medium text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700/50">
              {activeTokens.map((tok) => (
                <tr key={tok.id}>
                  <td className="py-1.5 pr-3 font-medium text-gray-800 dark:text-gray-200">
                    {tok.name}
                  </td>
                  <td className="py-1.5 px-2 font-mono text-gray-500 dark:text-gray-400">
                    {tok.token_prefix}…
                  </td>
                  <td className="py-1.5 px-2 text-gray-500 dark:text-gray-400">
                    {tok.last_used_at
                      ? new Date(tok.last_used_at).toLocaleDateString()
                      : 'Never'}
                  </td>
                  <td className="py-1.5 pl-2 text-right">
                    <button
                      type="button"
                      onClick={() => handleRevoke(tok.id)}
                      className="text-red-600 hover:underline dark:text-red-400"
                    >
                      Revoke
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default ExtensionSyncTokenCard;
