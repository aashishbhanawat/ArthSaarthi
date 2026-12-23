import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowPathIcon,
  CheckCircleIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  KeyIcon,
  LockClosedIcon,
  PlusIcon,
  ShieldCheckIcon,
  TrashIcon,
} from '@heroicons/react/24/outline';
import apiClient from '../../services/api';
import { usePortfolios } from '../../hooks/usePortfolios';
import { useToast } from '../../context/ToastContext';

interface EmailProviderPreset {
  provider: string;
  label: string;
  imap_host: string;
  imap_port: number;
  use_ssl: boolean;
  supported_auth_types: string[];
  recommended_auth_type: string;
  setup_url?: string | null;
  setup_url_label?: string | null;
  warning?: string | null;
  steps: string[];
}

interface EmailConnectionItem {
  id: string;
  provider: string;
  auth_type: string;
  imap_host: string;
  imap_port: number;
  use_ssl: boolean;
  folder: string;
  email_address: string;
  portfolio_id?: string | null;
  sender_filter?: string | null;
  lookback_days: number;
  is_active: boolean;
  has_password: boolean;
  has_oauth_credentials: boolean;
  oauth_client_id?: string | null;
  pdf_password_count: number;
  last_seen_uid: number;
  last_synced_at?: string | null;
  last_error?: string | null;
}

interface InboundEmailEventItem {
  id: string;
  connection_id: string;
  sender?: string | null;
  subject?: string | null;
  received_at?: string | null;
  category: string;
  status: string;
  import_session_id?: string | null;
  parsed_summary?: Record<string, unknown> | null;
  error_message?: string | null;
  created_at: string;
}

const EmailConnectionsPage: React.FC = () => {
  const { addToast } = useToast();
  const { data: portfolios } = usePortfolios();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [presets, setPresets] = useState<EmailProviderPreset[]>([]);
  const [connections, setConnections] = useState<EmailConnectionItem[]>([]);
  const [events, setEvents] = useState<InboundEmailEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<{
    type: 'success' | 'error';
    text: string;
  } | null>(null);

  // New connection form state
  const [provider, setProvider] = useState('gmail');
  const [authType, setAuthType] = useState('app_password');
  const [imapHost, setImapHost] = useState('imap.gmail.com');
  const [imapPort, setImapPort] = useState(993);
  const [useSsl, setUseSsl] = useState(true);
  const [folder, setFolder] = useState('INBOX');
  const [emailAddress, setEmailAddress] = useState('');
  const [password, setPassword] = useState('');
  const [oauthClientId, setOauthClientId] = useState('');
  const [oauthClientSecret, setOauthClientSecret] = useState('');
  const [oauthRefreshToken, setOauthRefreshToken] = useState('');
  const [portfolioId, setPortfolioId] = useState('');
  const [senderFilter, setSenderFilter] = useState('');
  const [lookbackDays, setLookbackDays] = useState(30);
  const [pdfPasswordsInput, setPdfPasswordsInput] = useState('');

  // Retry locked PDF modal state
  const [retryEventId, setRetryEventId] = useState<string | null>(null);
  const [retryPassword, setRetryPassword] = useState('');

  // Edit existing connection modal state
  const [editingConn, setEditingConn] = useState<EmailConnectionItem | null>(null);
  const [editLookbackDays, setEditLookbackDays] = useState(30);
  const [editSenderFilter, setEditSenderFilter] = useState('');
  const [editPdfPasswords, setEditPdfPasswords] = useState('');
  const [editResetWatermark, setEditResetWatermark] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [eventsTotal, setEventsTotal] = useState(0);
  const [eventsSkip, setEventsSkip] = useState(0);
  const EVENTS_PAGE_SIZE = 50;

  const activePreset = useMemo(
    () => presets.find((p) => p.provider === provider) || null,
    [presets, provider]
  );

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const eventParams = new URLSearchParams({
        limit: String(EVENTS_PAGE_SIZE),
        skip: String(eventsSkip),
      });
      if (categoryFilter) {
        eventParams.set('category', categoryFilter);
      }
      const [presetsRes, connRes, eventsRes] = await Promise.all([
        apiClient.get<EmailProviderPreset[]>('/api/v1/email-connections/presets'),
        apiClient.get<EmailConnectionItem[]>('/api/v1/email-connections/'),
        apiClient.get<{ items: InboundEmailEventItem[]; total: number }>(
          `/api/v1/email-connections/events?${eventParams.toString()}`
        ),
      ]);
      setPresets(presetsRes.data);
      setConnections(connRes.data);
      setEvents(eventsRes.data.items);
      setEventsTotal(eventsRes.data.total);
    } catch {
      addToast('Failed to load email watcher configuration.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast, categoryFilter, eventsSkip]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Handle OAuth2 redirect callback (?code=...)
  useEffect(() => {
    const code = searchParams.get('code');
    if (!code) return;

    const rawPending = sessionStorage.getItem('oauth_pending_email_conn');
    if (!rawPending) return;
    sessionStorage.removeItem('oauth_pending_email_conn');

    const finishOAuth = async () => {
      try {
        const pending = JSON.parse(rawPending) as {
          provider: string;
          imap_host: string;
          imap_port: number;
          use_ssl: boolean;
          folder: string;
          email_address: string;
          portfolio_id?: string | null;
          sender_filter?: string | null;
          oauth_client_id: string;
          oauth_client_secret?: string | null;
          pdf_passwords: string[];
        };
        const redirectUri = `${window.location.origin}/import/email`;

        const createRes = await apiClient.post<EmailConnectionItem>('/api/v1/email-connections/', {
          provider: pending.provider,
          auth_type: 'oauth2',
          imap_host: pending.imap_host,
          imap_port: pending.imap_port,
          use_ssl: pending.use_ssl,
          folder: pending.folder,
          email_address: pending.email_address,
          portfolio_id: pending.portfolio_id || null,
          sender_filter: pending.sender_filter || null,
          oauth_client_id: pending.oauth_client_id,
          oauth_client_secret: pending.oauth_client_secret || null,
          pdf_passwords: pending.pdf_passwords,
        });

        await apiClient.post(`/api/v1/email-connections/oauth/${pending.provider}/callback`, {
          code,
          redirect_uri: redirectUri,
          client_id: pending.oauth_client_id,
          client_secret: pending.oauth_client_secret || null,
          connection_id: createRes.data.id,
        });

        addToast('OAuth2 email connection authorized and saved!', 'success');
        await loadData();
      } catch {
        addToast('OAuth2 authorization failed. Please check Client ID/Secret and Redirect URI.', 'error');
      } finally {
        navigate('/import/email', { replace: true });
      }
    };

    void finishOAuth();
  }, [searchParams, addToast, loadData, navigate]);

  const handleStartOAuth2 = async () => {
    if (!emailAddress.trim() || !oauthClientId.trim()) {
      addToast('Enter your Email Address and OAuth2 Client ID first.', 'error');
      return;
    }
    try {
      const redirectUri = `${window.location.origin}/import/email`;
      const res = await apiClient.get<{ authorize_url: string }>(
        `/api/v1/email-connections/oauth/${provider}/authorize-url`,
        { params: { client_id: oauthClientId.trim(), redirect_uri: redirectUri } }
      );
      const pdfPasswords = pdfPasswordsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      sessionStorage.setItem(
        'oauth_pending_email_conn',
        JSON.stringify({
          provider,
          imap_host: imapHost,
          imap_port: imapPort,
          use_ssl: useSsl,
          folder,
          email_address: emailAddress.trim(),
          portfolio_id: portfolioId || null,
          sender_filter: senderFilter || null,
          lookback_days: lookbackDays,
          oauth_client_id: oauthClientId.trim(),
          oauth_client_secret: oauthClientSecret || null,
          pdf_passwords: pdfPasswords,
        })
      );
      window.location.href = res.data.authorize_url;
    } catch {
      addToast('Could not start OAuth2 flow for this provider.', 'error');
    }
  };

  const handleProviderChange = (nextProvider: string) => {
    setProvider(nextProvider);
    const preset = presets.find((p) => p.provider === nextProvider);
    if (preset) {
      setImapHost(preset.imap_host);
      setImapPort(preset.imap_port);
      setUseSsl(preset.use_ssl);
      setAuthType(preset.recommended_auth_type);
    }
  };

  const handleCreateConnection = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const pdfPasswords = pdfPasswordsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);

      await apiClient.post('/api/v1/email-connections/', {
        provider,
        auth_type: authType,
        imap_host: imapHost,
        imap_port: imapPort,
        use_ssl: useSsl,
        folder,
        email_address: emailAddress,
        portfolio_id: portfolioId || null,
        sender_filter: senderFilter || null,
        lookback_days: lookbackDays,
        password: authType === 'app_password' ? password || null : null,
        oauth_client_id: authType === 'oauth2' ? oauthClientId || null : null,
        oauth_client_secret: authType === 'oauth2' ? oauthClientSecret || null : null,
        oauth_refresh_token: authType === 'oauth2' ? oauthRefreshToken || null : null,
        pdf_passwords: pdfPasswords,
      });

      addToast('Email connection saved securely.', 'success');
      setEmailAddress('');
      setPassword('');
      setOauthClientSecret('');
      setOauthRefreshToken('');
      setPdfPasswordsInput('');
      await loadData();
    } catch {
      addToast('Failed to save email connection.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (id: string) => {
    setTestingId(id);
    setActionBanner(null);
    try {
      const res = await apiClient.post<{ ok: boolean; message: string; mailbox_messages?: number }>(
        `/api/v1/email-connections/${id}/test`
      );
      if (res.data.ok) {
        const msg = `${res.data.message} (${res.data.mailbox_messages ?? 0} messages)`;
        setActionBanner({ type: 'success', text: msg });
        addToast(msg, 'success');
      } else {
        const msg = res.data.message || 'Connection test failed.';
        setActionBanner({ type: 'error', text: msg });
        addToast(msg, 'error');
      }
    } catch {
      const msg = 'Connection test failed.';
      setActionBanner({ type: 'error', text: msg });
      addToast(msg, 'error');
    } finally {
      setTestingId(null);
    }
  };

  const handleSync = async (id: string) => {
    setSyncingId(id);
    setActionBanner(null);
    try {
      await apiClient.post(
        `/api/v1/email-connections/${id}/sync?background=true&max_messages=500`
      );
      const msg =
        'Sync started in background (up to 500 emails). Activity will refresh automatically.';
      setActionBanner({ type: 'success', text: msg });
      addToast(msg, 'success');
      setTimeout(() => {
        void loadData();
      }, 4000);
    } catch {
      const msg = 'Email sync failed to start. Check connection settings.';
      setActionBanner({ type: 'error', text: msg });
      addToast(msg, 'error');
    } finally {
      setSyncingId(null);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiClient.delete(`/api/v1/email-connections/${id}`);
      addToast('Email connection removed.', 'success');
      await loadData();
    } catch {
      addToast('Failed to remove email connection.', 'error');
    }
  };

  const openEditModal = (conn: EmailConnectionItem) => {
    setEditingConn(conn);
    setEditLookbackDays(conn.lookback_days || 30);
    setEditSenderFilter(conn.sender_filter || '');
    setEditPdfPasswords('');
    setEditResetWatermark(false);
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingConn) return;
    try {
      const payload: Record<string, unknown> = {
        lookback_days: editLookbackDays,
        sender_filter: editSenderFilter || null,
        reset_watermark: editResetWatermark,
      };
      const pwds = editPdfPasswords
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      if (pwds.length > 0) {
        payload.pdf_passwords = pwds;
      }
      await apiClient.put(`/api/v1/email-connections/${editingConn.id}`, payload);
      addToast('Connection settings updated.', 'success');
      setActionBanner({ type: 'success', text: 'Connection settings & PDF passwords updated.' });
      setEditingConn(null);
      await loadData();
    } catch {
      addToast('Failed to update connection settings.', 'error');
    }
  };

  const handleRetryPdf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!retryEventId || !retryPassword.trim()) return;
    try {
      await apiClient.post(`/api/v1/email-connections/events/${retryEventId}/retry-pdf`, {
        pdf_password: retryPassword.trim(),
        save_password: true,
      });
      addToast('PDF unlocked and re-processed.', 'success');
      setRetryEventId(null);
      setRetryPassword('');
      await loadData();
    } catch {
      addToast('Could not unlock PDF with that password.', 'error');
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-sm text-gray-500 dark:text-gray-400 mb-1">
            <Link to="/import" className="hover:underline">
              Data Import
            </Link>
            <span>/</span>
            <span>Inbound Email Watcher</span>
          </div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100 flex items-center gap-2">
            <EnvelopeIcon className="h-7 w-7 text-indigo-600 dark:text-indigo-400" />
            Inbound Email Watcher
          </h1>
          <p className="text-sm text-gray-600 dark:text-gray-400 mt-1">
            Automatically ingest Bank/Credit Card statements, Transaction Alerts, CAS PDFs, and
            Contract Notes via encrypted IMAP/OAuth2 or a dedicated auto-forwarding mailbox.
          </p>
        </div>
      </div>

      {/* Security Banner */}
      <div className="rounded-lg border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/30 p-4 flex items-start gap-3">
        <ShieldCheckIcon className="h-5 w-5 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
        <div className="text-xs sm:text-sm text-emerald-900 dark:text-emerald-200 space-y-1">
          <p className="font-medium">Privacy & Security Guardrails</p>
          <p>
            Passwords, OAuth2 tokens, and PDF unlock passwords are encrypted at rest. PDF
            statements are decrypted strictly in memory, and HTML email bodies are stripped to
            plain text before parsing.
          </p>
        </div>
      </div>

      {/* Add Connection Form */}
      <form
        onSubmit={handleCreateConnection}
        className="card p-6 space-y-5 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700"
      >
        <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100 flex items-center gap-2">
          <PlusIcon className="h-5 w-5 text-indigo-600" />
          Connect Email Mailbox
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Email Provider
            </label>
            <select
              value={provider}
              onChange={(e) => handleProviderChange(e.target.value)}
              className="input w-full"
            >
              {presets.map((p) => (
                <option key={p.provider} value={p.provider}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Authentication Type
            </label>
            <select
              value={authType}
              onChange={(e) => setAuthType(e.target.value)}
              className="input w-full"
            >
              {(activePreset?.supported_auth_types || ['app_password']).map((mode) => (
                <option key={mode} value={mode}>
                  {mode === 'oauth2' ? 'OAuth2 (XOAUTH2)' : 'App Password / IMAP Password'}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Target Portfolio (for Staged Imports)
            </label>
            <select
              value={portfolioId}
              onChange={(e) => setPortfolioId(e.target.value)}
              className="input w-full"
            >
              <option value="">Default (First Portfolio)</option>
              {portfolios?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Provider Setup Steps & Direct Link */}
        {activePreset && (
          <div className="rounded-lg bg-gray-50 dark:bg-gray-900/50 border border-gray-200 dark:border-gray-700 p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-medium text-gray-800 dark:text-gray-200">
                Setup Guide: {activePreset.label}
              </span>
              {activePreset.setup_url && (
                <a
                  href={activePreset.setup_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  {activePreset.setup_url_label || 'Open Provider Security Page'} &rarr;
                </a>
              )}
            </div>
            {activePreset.warning && (
              <div className="flex items-start gap-2 text-xs text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded p-2.5">
                <ExclamationTriangleIcon className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{activePreset.warning}</span>
              </div>
            )}
            <ol className="list-decimal list-inside text-xs text-gray-600 dark:text-gray-400 space-y-1">
              {activePreset.steps.map((step, idx) => (
                <li key={idx}>{step}</li>
              ))}
            </ol>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="md:col-span-2">
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Email Address
            </label>
            <input
              type="email"
              required
              value={emailAddress}
              onChange={(e) => setEmailAddress(e.target.value)}
              placeholder="you@example.com"
              className="input w-full"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              IMAP Host
            </label>
            <input
              type="text"
              required
              value={imapHost}
              onChange={(e) => setImapHost(e.target.value)}
              className="input w-full"
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Port
              </label>
              <input
                type="number"
                required
                value={imapPort}
                onChange={(e) => setImapPort(Number(e.target.value))}
                className="input w-full"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Folder
              </label>
              <input
                type="text"
                value={folder}
                onChange={(e) => setFolder(e.target.value)}
                className="input w-full"
              />
            </div>
          </div>
        </div>

        {authType === 'app_password' ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                App Password / IMAP Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="16-char App Password"
                className="input w-full"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Sender Filter (Optional, comma-separated)
              </label>
              <input
                type="text"
                value={senderFilter}
                onChange={(e) => setSenderFilter(e.target.value)}
                placeholder="hdfcbank.net, icicibank.com, camsonline.com"
                className="input w-full"
              />
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  OAuth2 Client ID
                </label>
                <input
                  type="text"
                  required
                  value={oauthClientId}
                  onChange={(e) => setOauthClientId(e.target.value)}
                  className="input w-full"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  OAuth2 Client Secret (if applicable)
                </label>
                <input
                  type="password"
                  value={oauthClientSecret}
                  onChange={(e) => setOauthClientSecret(e.target.value)}
                  className="input w-full"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Refresh Token (auto-filled by OAuth2 button)
                </label>
                <input
                  type="password"
                  required
                  value={oauthRefreshToken}
                  onChange={(e) => setOauthRefreshToken(e.target.value)}
                  placeholder="Optional if using Connect with OAuth2"
                  className="input w-full"
                />
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800 p-3">
              <span className="text-xs text-indigo-900 dark:text-indigo-200">
                Redirect URI to register in your OAuth app:{' '}
                <code className="font-mono">{`${window.location.origin}/import/email`}</code>
              </span>
              <button
                type="button"
                onClick={() => void handleStartOAuth2()}
                className="btn btn-primary text-xs"
              >
                Connect with OAuth2
              </button>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="md:col-span-2">
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Encrypted PDF Unlock Passwords (Optional, comma-separated PAN / DOB / statement passwords)
            </label>
            <input
              type="password"
              value={pdfPasswordsInput}
              onChange={(e) => setPdfPasswordsInput(e.target.value)}
              placeholder="e.g. ABCDE1234F, 15081992"
              className="input w-full"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Initial Lookback (Days)
            </label>
            <input
              type="number"
              min={1}
              max={365}
              value={lookbackDays}
              onChange={(e) => setLookbackDays(Math.max(1, Math.min(365, Number(e.target.value) || 30)))}
              className="input w-full"
            />
          </div>
        </div>

        <div className="flex items-center justify-between pt-2">
          <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
            <input
              type="checkbox"
              checked={useSsl}
              onChange={(e) => setUseSsl(e.target.checked)}
              className="rounded border-gray-300"
            />
            Use IMAP4_SSL (TLS)
          </label>
          <button type="submit" disabled={saving} className="btn btn-primary">
            {saving ? 'Saving...' : 'Save Connection'}
          </button>
        </div>
      </form>

      {/* Connected Mailboxes */}
      <div className="card p-6 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 space-y-4">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          Connected Mailboxes
        </h2>
        {actionBanner && (
          <div
            className={`rounded-lg border p-3 text-xs sm:text-sm ${
              actionBanner.type === 'success'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200'
                : 'border-red-200 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200'
            }`}
          >
            {actionBanner.text}
          </div>
        )}
        {loading ? (
          <p className="text-sm text-gray-500">Loading connections...</p>
        ) : connections.length === 0 ? (
          <p className="text-sm text-gray-500">No email connections configured yet.</p>
        ) : (
          <div className="divide-y divide-gray-200 dark:divide-gray-700">
            {connections.map((conn) => (
              <div
                key={conn.id}
                className="py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-gray-900 dark:text-gray-100">
                      {conn.email_address}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-900/40 text-indigo-700 dark:text-indigo-300 uppercase">
                      {conn.provider}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300">
                      {conn.pdf_password_count} PDF password(s)
                    </span>
                  </div>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {conn.imap_host}:{conn.imap_port} ({conn.folder}) &bull; Lookback:{' '}
                    {conn.lookback_days}d &bull; Last UID: {conn.last_seen_uid} &bull; Last Synced:{' '}
                    {conn.last_synced_at
                      ? new Date(conn.last_synced_at).toLocaleString()
                      : 'Never'}
                  </p>
                  {conn.last_error && (
                    <p className="text-xs text-red-600 dark:text-red-400">{conn.last_error}</p>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => openEditModal(conn)}
                    className="btn btn-secondary text-xs inline-flex items-center gap-1"
                    title="Update PDF passwords or lookback days"
                  >
                    <KeyIcon className="h-4 w-4" />
                    PDF / Settings
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleTest(conn.id)}
                    disabled={testingId === conn.id}
                    className="btn btn-secondary text-xs"
                  >
                    {testingId === conn.id ? 'Testing...' : 'Test'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleSync(conn.id)}
                    disabled={syncingId === conn.id}
                    className="btn btn-primary text-xs inline-flex items-center gap-1"
                  >
                    <ArrowPathIcon className="h-4 w-4" />
                    {syncingId === conn.id ? 'Syncing...' : 'Sync Now'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDelete(conn.id)}
                    className="p-2 text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30 rounded"
                    title="Delete connection"
                  >
                    <TrashIcon className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Inbound Email Activity */}
      <div className="card p-6 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Inbound Email Activity ({eventsTotal})
          </h2>
          <div className="flex items-center gap-2">
            <select
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setEventsSkip(0);
              }}
              className="input text-xs py-1.5"
            >
              <option value="">All Categories</option>
              <option value="CAS_OR_CONTRACT_NOTE">CAS / Contract Notes</option>
              <option value="FD_STATEMENT">FD Statements</option>
              <option value="BANK_STATEMENT">Bank Statements</option>
              <option value="CC_STATEMENT">Credit Card Statements</option>
              <option value="TXN_ALERT">Transaction Alerts</option>
            </select>
            <button
              type="button"
              onClick={() => void loadData()}
              className="btn btn-secondary text-xs inline-flex items-center gap-1"
            >
              <ArrowPathIcon className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>
        {events.length === 0 ? (
          <p className="text-sm text-gray-500">No financial emails processed yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="text-left text-xs uppercase text-gray-500 border-b border-gray-200 dark:border-gray-700">
                <tr>
                  <th className="py-2 pr-4">Date</th>
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4">Subject / Sender</th>
                  <th className="py-2 pr-4">Details</th>
                  <th className="py-2">Action / Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-3 pr-4 whitespace-nowrap text-xs text-gray-500">
                      {new Date(ev.received_at || ev.created_at).toLocaleDateString()}
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      <span className="text-xs font-medium px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-700">
                        {ev.category}
                      </span>
                    </td>
                    <td className="py-3 pr-4">
                      <div className="font-medium text-gray-900 dark:text-gray-100 truncate max-w-xs">
                        {ev.subject || '(No Subject)'}
                      </div>
                      <div className="text-xs text-gray-500 truncate max-w-xs">{ev.sender}</div>
                    </td>
                    <td className="py-3 pr-4 text-xs text-gray-700 dark:text-gray-300">
                      {ev.category === 'TXN_ALERT' && ev.parsed_summary ? (
                        <span>
                          {String(ev.parsed_summary.txn_type || '')}{' '}
                          <strong>
                            {String(ev.parsed_summary.currency || 'INR')}{' '}
                            {String(ev.parsed_summary.amount ?? '')}
                          </strong>
                          {ev.parsed_summary.account_last4
                            ? ` (xx${String(ev.parsed_summary.account_last4)})`
                            : ''}
                          {ev.parsed_summary.merchant
                            ? ` @ ${String(ev.parsed_summary.merchant)}`
                            : ''}
                        </span>
                      ) : ev.category === 'CC_STATEMENT' && ev.parsed_summary ? (
                        <span>
                          {String(ev.parsed_summary.bank_name || '')}
                          {ev.parsed_summary.card_last4
                            ? ` (xx${String(ev.parsed_summary.card_last4)})`
                            : ''}
                          {ev.parsed_summary.total_amount_due != null
                            ? ` • Due INR ${String(ev.parsed_summary.total_amount_due)}`
                            : ''}
                          {ev.parsed_summary.due_date
                            ? ` by ${String(ev.parsed_summary.due_date)}`
                            : ''}
                        </span>
                      ) : ev.category === 'BANK_STATEMENT' && ev.parsed_summary ? (
                        <span>
                          {String(ev.parsed_summary.bank_name || '')}
                          {ev.parsed_summary.savings_balance != null
                            ? ` • Bal INR ${String(ev.parsed_summary.savings_balance)}`
                            : ''}
                          {ev.parsed_summary.statement_date
                            ? ` (${String(ev.parsed_summary.statement_date)})`
                            : ''}
                        </span>
                      ) : ev.parsed_summary?.filename ? (
                        <span>{String(ev.parsed_summary.filename)}</span>
                      ) : (
                        <span>{ev.error_message || '-'}</span>
                      )}
                    </td>
                    <td className="py-3 whitespace-nowrap">
                      {ev.status === 'STAGED' && ev.import_session_id ? (
                        <Link
                          to={
                            ev.category === 'FD_STATEMENT'
                              ? `/import/fd/${ev.import_session_id}/preview`
                              : `/import/${ev.import_session_id}/preview`
                          }
                          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                        >
                          <CheckCircleIcon className="h-4 w-4 text-emerald-500" />
                          Review Import
                        </Link>
                      ) : ev.status === 'NEEDS_PASSWORD' ? (
                        <button
                          type="button"
                          onClick={() => setRetryEventId(ev.id)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-amber-600 dark:text-amber-400 hover:underline"
                        >
                          <KeyIcon className="h-4 w-4" />
                          Unlock PDF
                        </button>
                      ) : (
                        <span className="text-xs text-gray-500">{ev.status}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {eventsTotal > EVENTS_PAGE_SIZE && (
          <div className="flex items-center justify-between pt-2 text-xs text-gray-600 dark:text-gray-400">
            <span>
              Showing {eventsSkip + 1}–{Math.min(eventsSkip + events.length, eventsTotal)} of{' '}
              {eventsTotal}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={eventsSkip === 0}
                onClick={() => setEventsSkip((s) => Math.max(0, s - EVENTS_PAGE_SIZE))}
                className="btn btn-secondary text-xs disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={eventsSkip + EVENTS_PAGE_SIZE >= eventsTotal}
                onClick={() => setEventsSkip((s) => s + EVENTS_PAGE_SIZE)}
                className="btn btn-secondary text-xs disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Edit Connection Modal */}
      {editingConn && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <form
            onSubmit={handleSaveEdit}
            className="bg-white dark:bg-gray-800 rounded-xl p-6 max-w-md w-full space-y-4 shadow-xl"
          >
            <h3 className="text-lg font-semibold flex items-center gap-2 text-gray-900 dark:text-gray-100">
              <KeyIcon className="h-5 w-5 text-indigo-500" />
              Update Settings ({editingConn.email_address})
            </h3>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Initial Lookback (Days)
              </label>
              <input
                type="number"
                min={1}
                max={365}
                value={editLookbackDays}
                onChange={(e) =>
                  setEditLookbackDays(Math.max(1, Math.min(365, Number(e.target.value) || 30)))
                }
                className="input w-full"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Sender Filter (Optional, comma-separated)
              </label>
              <input
                type="text"
                value={editSenderFilter}
                onChange={(e) => setEditSenderFilter(e.target.value)}
                placeholder="hdfcbank.net, icicibank.com"
                className="input w-full"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Replace PDF Unlock Passwords (comma-separated, leave blank to keep existing{' '}
                {editingConn.pdf_password_count})
              </label>
              <input
                type="password"
                value={editPdfPasswords}
                onChange={(e) => setEditPdfPasswords(e.target.value)}
                placeholder="e.g. ABCDE1234F, 15081992"
                className="input w-full"
              />
            </div>
            <label className="inline-flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300">
              <input
                type="checkbox"
                checked={editResetWatermark}
                onChange={(e) => setEditResetWatermark(e.target.checked)}
                className="rounded border-gray-300"
              />
              Re-scan full {editLookbackDays}-day lookback window on next Sync Now
            </label>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingConn(null)}
                className="btn btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" className="btn btn-primary">
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Retry Locked PDF Modal */}
      {retryEventId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <form
            onSubmit={handleRetryPdf}
            className="bg-white dark:bg-gray-800 rounded-xl p-6 max-w-md w-full space-y-4 shadow-xl"
          >
            <h3 className="text-lg font-semibold flex items-center gap-2 text-gray-900 dark:text-gray-100">
              <LockClosedIcon className="h-5 w-5 text-amber-500" />
              Enter Statement PDF Password
            </h3>
            <input
              type="password"
              required
              autoFocus
              value={retryPassword}
              onChange={(e) => setRetryPassword(e.target.value)}
              placeholder="PDF Password (will be saved encrypted)"
              className="input w-full"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setRetryEventId(null);
                  setRetryPassword('');
                }}
                className="btn btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" className="btn btn-primary">
                Unlock &amp; Retry
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export default EmailConnectionsPage;
