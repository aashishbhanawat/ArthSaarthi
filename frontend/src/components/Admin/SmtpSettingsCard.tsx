import React, { useEffect, useState } from 'react';
import apiClient from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import LoadingButton from '../common/LoadingButton';

interface SmtpConfigData {
  provider: string;
  host: string;
  port: number;
  username: string | null;
  has_password: boolean;
  use_tls: boolean;
  use_ssl: boolean;
  from_email: string | null;
  from_name: string;
  frontend_url: string | null;
  source: string;
}

const PROVIDER_PRESETS: Record<
  string,
  { label: string; host: string; port: number; use_tls: boolean; use_ssl: boolean }
> = {
  gmail: { label: 'Gmail (App Password)', host: 'smtp.gmail.com', port: 587, use_tls: true, use_ssl: false },
  yahoo: { label: 'Yahoo Mail (App Password)', host: 'smtp.mail.yahoo.com', port: 587, use_tls: true, use_ssl: false },
  outlook: { label: 'Outlook / Microsoft 365', host: 'smtp.office365.com', port: 587, use_tls: true, use_ssl: false },
  icloud: { label: 'iCloud Mail (App-Specific Password)', host: 'smtp.mail.me.com', port: 587, use_tls: true, use_ssl: false },
  zoho: { label: 'Zoho Mail', host: 'smtp.zoho.in', port: 587, use_tls: true, use_ssl: false },
  custom: { label: 'Custom SMTP', host: '', port: 587, use_tls: true, use_ssl: false },
};

export const SmtpSettingsCard: React.FC = () => {
  const { deploymentMode } = useAuth();
  const [provider, setProvider] = useState('gmail');
  const [host, setHost] = useState('smtp.gmail.com');
  const [port, setPort] = useState(587);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [hasPassword, setHasPassword] = useState(false);
  const [useTls, setUseTls] = useState(true);
  const [useSsl, setUseSsl] = useState(false);
  const [fromEmail, setFromEmail] = useState('');
  const [fromName, setFromName] = useState('ArthSaarthi');
  const [frontendUrl, setFrontendUrl] = useState(window.location.origin);
  const [source, setSource] = useState<string | null>(null);

  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (deploymentMode === 'desktop') return;
    let active = true;
    (async () => {
      try {
        const { data } = await apiClient.get<SmtpConfigData | null>('/api/v1/system/smtp');
        if (!active || !data) return;
        setProvider(data.provider || 'custom');
        setHost(data.host || '');
        setPort(data.port || 587);
        setUsername(data.username || '');
        setHasPassword(data.has_password);
        setUseTls(data.use_tls);
        setUseSsl(data.use_ssl);
        setFromEmail(data.from_email || '');
        setFromName(data.from_name || 'ArthSaarthi');
        setFrontendUrl(data.frontend_url || window.location.origin);
        setSource(data.source);
      } catch {
        // Ignore initial load error
      }
    })();
    return () => {
      active = false;
    };
  }, [deploymentMode]);

  if (deploymentMode === 'desktop') {
    return null;
  }

  const handleProviderChange = (nextProvider: string) => {
    setProvider(nextProvider);
    const preset = PROVIDER_PRESETS[nextProvider];
    if (preset && nextProvider !== 'custom') {
      setHost(preset.host);
      setPort(preset.port);
      setUseTls(preset.use_tls);
      setUseSsl(preset.use_ssl);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const { data } = await apiClient.put<SmtpConfigData>('/api/v1/system/smtp', {
        provider,
        host: host.trim(),
        port: Number(port),
        username: username.trim() || null,
        password: password || null,
        use_tls: useTls,
        use_ssl: useSsl,
        from_email: fromEmail.trim() || null,
        from_name: fromName.trim() || 'ArthSaarthi',
        frontend_url: frontendUrl.trim() || null,
      });
      setHasPassword(data.has_password);
      setPassword('');
      setSource(data.source);
      setStatusMsg('SMTP settings saved (password encrypted at rest).');
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setErrorMsg(axiosErr.response?.data?.detail || 'Failed to save SMTP settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const { data } = await apiClient.post<{ msg: string }>('/api/v1/system/smtp/test', {});
      setStatusMsg(data.msg);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setErrorMsg(axiosErr.response?.data?.detail || 'SMTP test failed.');
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
            Outbound Email / SMTP Configuration
          </h2>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Required in Server Mode for Forgotten Password Reset and Login Email Verification.
            Credentials are encrypted at rest.
          </p>
        </div>
        {source && (
          <span className="text-xs px-2 py-0.5 rounded bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-200">
            Active: {source === 'database' ? 'Saved (Encrypted)' : 'Environment (.env)'}
          </span>
        )}
      </div>

      <form onSubmit={handleSave} className="space-y-4 mt-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="smtp-provider" className="form-label">Provider Preset</label>
            <select
              id="smtp-provider"
              value={provider}
              onChange={(e) => handleProviderChange(e.target.value)}
              className="form-select w-full"
            >
              {Object.entries(PROVIDER_PRESETS).map(([key, p]) => (
                <option key={key} value={key}>{p.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="smtp-host" className="form-label">SMTP Host</label>
            <input
              id="smtp-host"
              type="text"
              required
              value={host}
              onChange={(e) => setHost(e.target.value)}
              className="form-input"
              placeholder="smtp.gmail.com"
            />
          </div>

          <div>
            <label htmlFor="smtp-port" className="form-label">SMTP Port</label>
            <input
              id="smtp-port"
              type="number"
              required
              value={port}
              onChange={(e) => setPort(Number(e.target.value))}
              className="form-input"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="smtp-username" className="form-label">SMTP Username / Email</label>
            <input
              id="smtp-username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="form-input"
              placeholder="you@gmail.com"
            />
          </div>

          <div>
            <label htmlFor="smtp-password" className="form-label">
              SMTP Password / App Password {hasPassword ? '(saved — leave blank to keep)' : ''}
            </label>
            <input
              id="smtp-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="form-input"
              placeholder={hasPassword ? '••••••••••••' : 'Enter App Password'}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="smtp-from-email" className="form-label">From Email</label>
            <input
              id="smtp-from-email"
              type="email"
              value={fromEmail}
              onChange={(e) => setFromEmail(e.target.value)}
              className="form-input"
              placeholder="you@gmail.com"
            />
          </div>

          <div>
            <label htmlFor="smtp-from-name" className="form-label">From Name</label>
            <input
              id="smtp-from-name"
              type="text"
              value={fromName}
              onChange={(e) => setFromName(e.target.value)}
              className="form-input"
            />
          </div>

          <div>
            <label htmlFor="smtp-frontend-url" className="form-label">Frontend Base URL</label>
            <input
              id="smtp-frontend-url"
              type="url"
              value={frontendUrl}
              onChange={(e) => setFrontendUrl(e.target.value)}
              className="form-input"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-6 text-sm text-gray-700 dark:text-gray-300">
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={useTls}
              onChange={(e) => {
                setUseTls(e.target.checked);
                if (e.target.checked) setUseSsl(false);
              }}
              className="checkbox checkbox-sm"
            />
            Use STARTTLS (port 587)
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={useSsl}
              onChange={(e) => {
                setUseSsl(e.target.checked);
                if (e.target.checked) setUseTls(false);
              }}
              className="checkbox checkbox-sm"
            />
            Use SSL (port 465)
          </label>
        </div>

        {statusMsg && (
          <div className="bg-green-100 border border-green-400 text-green-800 px-3 py-2 rounded text-sm" role="status">
            {statusMsg}
          </div>
        )}
        {errorMsg && (
          <div className="bg-red-100 border border-red-400 text-red-700 px-3 py-2 rounded text-sm" role="alert">
            {errorMsg}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <LoadingButton
            type="submit"
            className="btn btn-primary btn-sm"
            isLoading={saving}
            loadingText="Saving..."
          >
            Save SMTP Settings
          </LoadingButton>
          <LoadingButton
            type="button"
            onClick={handleTest}
            className="btn btn-outline btn-sm"
            isLoading={testing}
            loadingText="Sending Test..."
          >
            Send Test Email
          </LoadingButton>
        </div>
      </form>
    </div>
  );
};
