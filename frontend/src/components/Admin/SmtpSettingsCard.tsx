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
  {
    label: string;
    host: string;
    port: number;
    use_tls: boolean;
    use_ssl: boolean;
    setupUrl?: string;
    setupLinkLabel?: string;
    steps: string[];
  }
> = {
  gmail: {
    label: 'Gmail (App Password)',
    host: 'smtp.gmail.com',
    port: 587,
    use_tls: true,
    use_ssl: false,
    setupUrl: 'https://myaccount.google.com/apppasswords',
    setupLinkLabel: 'Open Google App Passwords',
    steps: [
      'Ensure 2-Step Verification is enabled on your Google Account.',
      'Click "Open Google App Passwords" above, enter an app name (e.g. ArthSaarthi), and click Create.',
      'Paste the generated 16-character password (no spaces) into SMTP Password below and use your full Gmail address as Username & From Email.',
    ],
  },
  yahoo: {
    label: 'Yahoo Mail (App Password)',
    host: 'smtp.mail.yahoo.com',
    port: 587,
    use_tls: true,
    use_ssl: false,
    setupUrl: 'https://login.yahoo.com/myaccount/security/app-password',
    setupLinkLabel: 'Open Yahoo Account Security',
    steps: [
      'Ensure 2-Step Verification is enabled in Yahoo Account Security.',
      'Click "Open Yahoo Account Security" above and look for "Generate app password" → "Other App" → name it ArthSaarthi.',
      '⚠️ Warning: Yahoo has removed/disabled App Passwords on some accounts even when 2-Step Verification is on. If unavailable, use Gmail/Zoho, or configure your own Yahoo OAuth2 app (Yahoo Developer Portal → Create App with Mail permissions, planned under #659).',
    ],
  },
  outlook: {
    label: 'Outlook / Microsoft 365',
    host: 'smtp.office365.com',
    port: 587,
    use_tls: true,
    use_ssl: false,
    setupUrl: 'https://account.live.com/proofs/manage/additional',
    setupLinkLabel: 'Open Microsoft Security Settings',
    steps: [
      '⚠️ Warning: Personal Outlook.com / Hotmail accounts have deprecated basic SMTP passwords, so App Passwords may not work for some users.',
      'For eligible Microsoft 365 accounts with 2FA, open Microsoft Security Settings above → "Create a new app password" and paste it below.',
      'For OAuth2 (XOAUTH2) with your own app credentials: register an app in Microsoft Entra ID (Azure App Registrations → Web redirect URI + Mail.Send/SMTP.Send permissions, planned under #659).',
    ],
  },
  icloud: {
    label: 'iCloud Mail (App-Specific Password)',
    host: 'smtp.mail.me.com',
    port: 587,
    use_tls: true,
    use_ssl: false,
    setupUrl: 'https://appleid.apple.com/account/manage',
    setupLinkLabel: 'Open Apple Account Management',
    steps: [
      'Open Apple Account Management above and sign in.',
      'Go to Sign-In and Security → App-Specific Passwords → Generate an app-specific password for ArthSaarthi.',
      'Use your @icloud.com (or @me.com) email as Username & From Email and paste the generated password below.',
    ],
  },
  zoho: {
    label: 'Zoho Mail',
    host: 'smtp.zoho.in',
    port: 587,
    use_tls: true,
    use_ssl: false,
    setupUrl: 'https://accounts.zoho.com/home#security/app_password',
    setupLinkLabel: 'Open Zoho App Passwords',
    steps: [
      'Enable Two-Factor Authentication in Zoho Accounts.',
      'Click "Open Zoho App Passwords" above (use accounts.zoho.in if your account is on the India DC) → Application-Specific Passwords → Generate New Password.',
      'Use smtp.zoho.in (India) or smtp.zoho.com (Global) as SMTP Host and your Zoho email as Username & From Email.',
    ],
  },
  custom: {
    label: 'Custom SMTP',
    host: '',
    port: 587,
    use_tls: true,
    use_ssl: false,
    steps: [
      'Enter your SMTP server host and port (usually 587 for STARTTLS or 465 for SSL).',
      'Provide your SMTP username, password, and From Email address, then click Save and Send Test Email.',
    ],
  },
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

        {PROVIDER_PRESETS[provider] && (
          <div className="rounded-md bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 p-3 text-xs text-blue-900 dark:text-blue-200 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">
                Setup Steps — {PROVIDER_PRESETS[provider].label}
              </span>
              {PROVIDER_PRESETS[provider].setupUrl && (
                <a
                  href={PROVIDER_PRESETS[provider].setupUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-blue-700 dark:text-blue-300 underline hover:opacity-80"
                >
                  {PROVIDER_PRESETS[provider].setupLinkLabel} ↗
                </a>
              )}
            </div>
            <ol className="list-decimal list-inside space-y-0.5 opacity-90">
              {PROVIDER_PRESETS[provider].steps.map((step, idx) => (
                <li key={idx}>{step}</li>
              ))}
            </ol>
          </div>
        )}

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
