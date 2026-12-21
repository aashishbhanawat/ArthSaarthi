import {
  BROKER_ADAPTERS,
  detectBrokerFromUrl,
  extractTradesFromPage,
  normalizeTransactions,
} from '../adapters/registry.js';

const connSummaryEl = document.getElementById('connSummary');
const autoLinkBtn = document.getElementById('autoLinkBtn');
const serverUrlEl = document.getElementById('serverUrl');
const syncTokenEl = document.getElementById('syncToken');
const saveConfigBtn = document.getElementById('saveConfigBtn');
const brokerSelectEl = document.getElementById('brokerSelect');
const brokerHintEl = document.getElementById('brokerHint');
const watermarkInfoEl = document.getElementById('watermarkInfo');
const fromDateEl = document.getElementById('fromDate');
const toDateEl = document.getElementById('toDate');
const syncBtn = document.getElementById('syncBtn');
const brokerLoginBtn = document.getElementById('brokerLoginBtn');
const statusMsgEl = document.getElementById('statusMsg');

function setStatus(msg, isError = false) {
  statusMsgEl.textContent = msg;
  statusMsgEl.className = isError ? 'status error' : 'status';
}

async function getActiveTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs[0] || null;
}

function updateBrokerHint() {
  const adapter = BROKER_ADAPTERS[brokerSelectEl.value];
  if (brokerHintEl) {
    brokerHintEl.textContent = adapter?.hint || '';
  }
}

async function loadSyncStatus() {
  updateBrokerHint();
  const serverUrl = serverUrlEl.value.trim().replace(/\/+$/, '');
  const token = syncTokenEl.value.trim();
  const broker = brokerSelectEl.value;
  if (!serverUrl || !token) {
    connSummaryEl.textContent = 'Not connected — click 1-Click Connect below.';
    watermarkInfoEl.textContent = 'Connect ArthSaarthi above to load last sync date.';
    return;
  }
  connSummaryEl.textContent = `Connected: ${serverUrl}`;
  autoLinkBtn.textContent = 'Re-link ArthSaarthi';
  try {
    const resp = await fetch(
      `${serverUrl}/api/v1/import-sessions/extension/status?broker_name=${encodeURIComponent(broker)}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
    if (!resp.ok) {
      watermarkInfoEl.textContent = 'Auth needed — check Sync Token or sign in.';
      return;
    }
    const data = await resp.json();
    fromDateEl.value = data.recommended_from_date;
    toDateEl.value = data.recommended_to_date;
    const coinNote =
      broker === 'zerodha_coin'
        ? ' (Coin returns last 30 days only; use MFCentral CAS for older history)'
        : '';
    watermarkInfoEl.textContent =
      (data.last_synced_date
        ? `Last synced: ${data.last_synced_date} (includes 2-day safety overlap)`
        : 'First sync — defaulting to last 30 days') + coinNote;
  } catch {
    watermarkInfoEl.textContent = 'Cannot reach ArthSaarthi server.';
  }
}

async function tryConsumePendingAutoLink(tab) {
  if (!tab?.id || !tab.url || !/^https?:/i.test(tab.url)) return false;
  try {
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        const raw = document.documentElement.dataset.arthsaarthiExtensionLink;
        if (!raw) return null;
        delete document.documentElement.dataset.arthsaarthiExtensionLink;
        return raw;
      },
    });
    if (!result) return false;
    const parsed = JSON.parse(result);
    if (parsed?.serverUrl && parsed?.rawToken) {
      await chrome.storage.local.set({
        serverUrl: parsed.serverUrl.replace(/\/+$/, ''),
        syncToken: parsed.rawToken,
      });
      serverUrlEl.value = parsed.serverUrl.replace(/\/+$/, '');
      syncTokenEl.value = parsed.rawToken;
      setStatus('1-Click Auto-Link succeeded!');
      return true;
    }
  } catch {
    // Ignore on non-ArthSaarthi tabs
  }
  return false;
}

async function ensureOriginPermission(urlStr) {
  try {
    const u = new URL(urlStr);
    const isLocal = u.hostname === 'localhost' || u.hostname === '127.0.0.1';
    if (u.protocol === 'https:' || (u.protocol === 'http:' && !isLocal)) {
      const originPattern = `${u.origin}/*`;
      const has = await chrome.permissions.contains({ origins: [originPattern] });
      if (!has) {
        // Requesting permission closes the popup; background.js onAdded opens the tab.
        await chrome.permissions.request({ origins: [originPattern] });
        return false;
      }
    }
  } catch {
    // Ignore invalid URL
  }
  return true;
}

async function init() {
  const stored = await chrome.storage.local.get(['serverUrl', 'syncToken']);
  const tab = await getActiveTab();
  const isNonBrokerWebTab =
    tab?.url && /^https?:/i.test(tab.url) && !detectBrokerFromUrl(tab.url);
  const tabOrigin = isNonBrokerWebTab ? new URL(tab.url).origin : null;

  serverUrlEl.value = stored.serverUrl || tabOrigin || 'http://localhost:30100';
  syncTokenEl.value = stored.syncToken || '';

  await tryConsumePendingAutoLink(tab);
  const detected = detectBrokerFromUrl(tab?.url);
  if (detected) {
    brokerSelectEl.value = detected.id;
  }
  await loadSyncStatus();
}

saveConfigBtn.addEventListener('click', async () => {
  const cleanUrl = serverUrlEl.value.trim().replace(/\/+$/, '');
  await ensureOriginPermission(cleanUrl);
  await chrome.storage.local.set({
    serverUrl: cleanUrl,
    syncToken: syncTokenEl.value.trim(),
  });
  setStatus('Connection saved.');
  await loadSyncStatus();
});

autoLinkBtn.addEventListener('click', async () => {
  const tab = await getActiveTab();
  const isNonBrokerWebTab =
    tab?.url && /^https?:/i.test(tab.url) && !detectBrokerFromUrl(tab.url);
  const fallback = isNonBrokerWebTab ? new URL(tab.url).origin : 'http://localhost:30100';
  const base = (
    (isNonBrokerWebTab ? fallback : serverUrlEl.value.trim()) || fallback
  ).replace(/\/+$/, '');
  await chrome.storage.local.set({ pendingAutoLink: true, pendingOrigin: base });
  const alreadyGranted = await ensureOriginPermission(base);
  if (alreadyGranted) {
    chrome.tabs.create({ url: `${base}/#/import?connect_extension=1` });
  }
});

brokerSelectEl.addEventListener('change', loadSyncStatus);

brokerLoginBtn.addEventListener('click', () => {
  const adapter = BROKER_ADAPTERS[brokerSelectEl.value];
  if (adapter) {
    chrome.tabs.create({ url: adapter.loginUrl });
  }
});

syncBtn.addEventListener('click', async () => {
  const serverUrl = serverUrlEl.value.trim().replace(/\/+$/, '');
  const token = syncTokenEl.value.trim();
  const brokerId = brokerSelectEl.value;
  if (!serverUrl || !token) {
    setStatus('Please configure Server URL and Sync Token first.', true);
    return;
  }

  const activeTab = await getActiveTab();
  const adapter = BROKER_ADAPTERS[brokerId];
  let tab =
    activeTab && adapter && adapter.hostPattern.test(activeTab.url || '')
      ? activeTab
      : null;
  if (adapter && brokerId === 'icici_direct' && (!tab || /secure\.icicidirect\.com/i.test(tab.url || ''))) {
    const ireportsTabs = await chrome.tabs.query({
      url: ['https://ireports.icicidirect.com/*'],
    });
    if (ireportsTabs.length > 0) {
      tab =
        ireportsTabs.find((t) => /\/orders/i.test(t.url || '')) ||
        ireportsTabs[0];
    }
  }
  if (!tab && adapter) {
    const matchedTabs = await chrome.tabs.query({ url: adapter.urlPatterns });
    tab = matchedTabs[0] || null;
  }
  if (!tab || !adapter) {
    brokerLoginBtn.style.display = 'block';
    setStatus(`Open ${adapter?.label || brokerId} and log in first.`, true);
    return;
  }

  syncBtn.disabled = true;
  brokerLoginBtn.style.display = 'none';
  setStatus('Extracting trades from logged-in tab...');

  try {
    if (tab.url) {
      const hasPerm = await ensureOriginPermission(tab.url);
      if (!hasPerm) {
        await chrome.tabs.update(tab.id, { active: true });
        setStatus(
          `Permission needed for ${new URL(tab.url).origin}. Allow access and retry.`,
          true
        );
        return;
      }
    }
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: extractTradesFromPage,
      args: [brokerId, fromDateEl.value, toDateEl.value],
    });

    if (!result?.loggedIn) {
      brokerLoginBtn.style.display = 'block';
      setStatus('Broker session not logged in. Please log in and retry.', true);
      return;
    }

    if (result.error && (!result.rows || result.rows.length === 0)) {
      setStatus(result.error, true);
      return;
    }

    const normalized = normalizeTransactions(result.rows, brokerId);
    if (normalized.length === 0) {
      if (Array.isArray(result.rows) && result.rows.length > 0) {
        const sampleKeys = Object.keys(result.rows[0] || {}).slice(0, 12).join(', ');
        setStatus(
          `Found ${result.rows.length} rows but none matched fields (keys: ${sampleKeys}).`,
          true
        );
      } else {
        setStatus('No trades found in this date range.');
      }
      return;
    }

    setStatus(`Staging ${normalized.length} trades in ArthSaarthi...`);
    const resp = await fetch(`${serverUrl}/api/v1/import-sessions/extension/sync`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        broker_name: brokerId,
        from_date: fromDateEl.value || null,
        to_date: toDateEl.value || null,
        transactions: normalized,
      }),
    });

    if (!resp.ok) {
      const errBody = await resp.json().catch(() => ({}));
      setStatus(errBody.detail || `Sync failed (${resp.status})`, true);
      return;
    }

    const syncRes = await resp.json();
    setStatus(`Staged ${syncRes.staged_count} trades! Opening preview...`);
    chrome.tabs.create({ url: `${serverUrl}${syncRes.preview_url}` });
  } catch (err) {
    const msg = err.message || String(err);
    if (/Cannot access contents/i.test(msg)) {
      const origin = tab?.url ? new URL(tab.url).origin : adapter.label;
      if (tab?.id) {
        chrome.tabs.update(tab.id, { active: true }).catch(() => {});
      }
      setStatus(
        `Chrome blocked access to ${origin}. Click the extension icon while on that tab, or enable Site access in chrome://extensions -> Details.`,
        true
      );
    } else {
      setStatus(`Sync error: ${msg}`, true);
    }
  } finally {
    syncBtn.disabled = false;
  }
});

init();
