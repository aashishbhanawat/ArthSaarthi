const { app, BaseWindow, BrowserWindow, WebContentsView, ipcMain, Menu, Tray, nativeImage, session } = require('electron');
const path = require('path');
const { pathToFileURL } = require('url');
const { spawn } = require('child_process');
const portfinder = require('portfinder');
const http = require('http');

let backendProcess;
let mainWindow;
let splashWindow;
let storedBackendPort;
let tray = null;
let isQuitting = false;
let brokerRegistryPromise = null;
const brokerWindows = new Map();
const brokerSyncParams = new Map();

function getBrokerPartition(brokerId) {
  if (brokerId.startsWith('zerodha_')) return 'persist:broker-zerodha';
  if (brokerId.startsWith('icici_direct')) return 'persist:broker-icici';
  if (brokerId === 'groww') return 'persist:broker-groww';
  return `persist:broker-${brokerId}`;
}

async function loadBrokerRegistry() {
  if (!brokerRegistryPromise) {
    brokerRegistryPromise = (async () => {
      const isDev = (await import('electron-is-dev')).default;
      const registryPath = isDev
        ? path.join(__dirname, '../../extension/src/adapters/registry.js')
        : path.join(process.resourcesPath, 'extension', 'src', 'adapters', 'registry.js');
      return import(pathToFileURL(registryPath).href);
    })();
  }
  return brokerRegistryPromise;
}

function buildBrokerToolbarHtml(label, { isDomOnly = false, supportsExtract = true } = {}) {
  const hint = !supportsExtract
    ? 'Log in, go to Statement → SEBI CAS (Download Excel/PDF), then upload it in Data Import (MFCentral CAS).'
    : isDomOnly
    ? 'Log in, pick dates &amp; click View, then click Fetch &amp; Import Trades →'
    : 'Log in below, then click Fetch &amp; Import Trades →';
  return `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body {
    height: 48px;
    background: #1e293b;
    color: #f8fafc;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 14px;
    border-bottom: 1px solid #334155;
    user-select: none;
  }
  .left { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .badge {
    background: #4f46e5;
    color: #fff;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 4px;
    white-space: nowrap;
  }
  .label { font-size: 13px; font-weight: 600; white-space: nowrap; }
  .hint { font-size: 12px; color: #cbd5e1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .actions { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
  button {
    border: none;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    padding: 7px 14px;
    cursor: pointer;
    transition: opacity 0.15s ease;
  }
  button:disabled { opacity: 0.6; cursor: wait; }
  .btn-fetch { background: #10b981; color: #052e16; }
  .btn-fetch:hover:not(:disabled) { background: #34d399; }
  .btn-back { background: #334155; color: #f8fafc; }
  .btn-back:hover { background: #475569; }
</style>
</head>
<body>
  <div class="left">
    <span class="badge">ArthSaarthi Sync</span>
    <span class="label">${label.replace(/[<>&]/g, '')}</span>
    <span class="hint">${hint}</span>
  </div>
  <div class="actions">
    ${
      supportsExtract
        ? `<button id="fetchBtn" class="btn-fetch" onclick="window.location.href='arthsaarthi-sync://fetch'">Fetch &amp; Import Trades</button>`
        : ''
    }
    <button class="btn-back" onclick="window.location.href='arthsaarthi-sync://back'">Back to ArthSaarthi</button>
  </div>
</body>
</html>`;
}

function getCleanChromeUserAgent(targetSession) {
  return targetSession
    .getUserAgent()
    .replace(/\s*Electron\/[^\s]+/g, '')
    .replace(/\s*ArthSaarthi\/[^\s]+/g, '');
}

app.setName('ArthSaarthi');

// Single instance lock - prevent multiple instances
const gotTheLock = app.requestSingleInstanceLock();

if (!gotTheLock) {
  console.log('Another instance is already running. Quitting...');
  app.quit();
} else {
  app.on('second-instance', () => {
    // Someone tried to run a second instance, focus our window
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.show();
      mainWindow.focus();
    }
  });
}

/**
 * Create splash screen window
 */
async function createSplashWindow() {
  splashWindow = new BrowserWindow({
    width: 400,
    height: 320,
    frame: false,
    resizable: false,
    transparent: false,
    alwaysOnTop: true,
    center: true,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      nodeIntegration: false,
      contextIsolation: true,
    },
  });

  splashWindow.loadFile(path.join(__dirname, 'splash.html'));

  splashWindow.once('ready-to-show', () => {
    splashWindow.show();
  });

  return splashWindow;
}

/**
 * Make HTTP GET request to backend API
 */
async function makeGetRequest(port, endpoint) {
  return new Promise((resolve) => {
    const options = {
      hostname: '127.0.0.1',
      port: port,
      path: endpoint,
      method: 'GET',
      timeout: 5000,
    };

    const req = http.request(options, (res) => {
      let data = '';
      res.on('data', (chunk) => { data += chunk; });
      res.on('end', () => {
        try {
          resolve(JSON.parse(data));
        } catch {
          resolve({ error: 'Invalid response' });
        }
      });
    });

    req.on('error', () => {
      resolve({ error: 'Cannot connect to backend' });
    });

    req.on('timeout', () => {
      req.destroy();
      resolve({ error: 'Request timeout' });
    });

    req.end();
  });
}

/**
 * Make HTTP POST request to backend API
 */
async function makePostRequest(port, endpoint, data = {}) {
  return new Promise((resolve) => {
    const postData = JSON.stringify(data);
    const options = {
      hostname: '127.0.0.1',
      port: port,
      path: endpoint,
      method: 'POST',
      timeout: 10000,
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(postData),
      },
    };

    const req = http.request(options, (res) => {
      let data = '';
      res.on('data', (chunk) => { data += chunk; });
      res.on('end', () => {
        try {
          resolve(JSON.parse(data));
        } catch {
          resolve({ success: true });
        }
      });
    });

    req.on('error', () => {
      resolve({ error: 'Cannot connect to backend' });
    });

    req.on('timeout', () => {
      req.destroy();
      resolve({ error: 'Request timeout' });
    });

    req.write(postData);
    req.end();
  });
}

/**
 * Check seeding status
 */
async function checkSeedingStatus(port) {
  return await makeGetRequest(port, '/api/v1/system/seeding-status');
}

/**
 * Trigger seeding if needed
 */
async function triggerSeedingIfNeeded(port) {
  const status = await checkSeedingStatus(port);

  if (status.status === 'needs_seeding') {
    // Trigger seeding
    await makePostRequest(port, '/api/v1/system/trigger-seeding');
    return true;
  }

  return status.status !== 'complete';
}

/**
 * Wait for seeding to complete with progress updates
 */
async function waitForSeedingComplete(port) {
  const POLL_INTERVAL = 2000; // 2 seconds
  const MAX_WAIT = 600000; // 10 minutes max for seeding
  const startTime = Date.now();

  // Initial message
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.send('seeding-progress', {
      progress: 5,
      message: 'Checking asset database...',
    });
  }

  // Check if seeding is needed and trigger it
  const needsSeeding = await triggerSeedingIfNeeded(port);

  if (!needsSeeding) {
    // Already complete
    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.webContents.send('seeding-progress', {
        progress: 100,
        message: 'Ready!',
      });
    }
    return { success: true };
  }

  // Seeding in progress - poll until complete
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.send('seeding-progress', {
      progress: 10,
      message: 'Initializing asset database...',
    });
  }

  while (Date.now() - startTime < MAX_WAIT) {
    const status = await checkSeedingStatus(port);

    if (status.status === 'complete') {
      if (splashWindow && !splashWindow.isDestroyed()) {
        splashWindow.webContents.send('seeding-progress', {
          progress: 100,
          message: `Ready! (${status.asset_count || 0} assets)`,
        });
      }
      return { success: true };
    }

    if (status.status === 'in_progress') {
      const progress = Math.min(95, 10 + (status.progress || 0) * 0.85);
      if (splashWindow && !splashWindow.isDestroyed()) {
        splashWindow.webContents.send('seeding-progress', {
          progress: Math.round(progress),
          message: status.message || `Loading assets... (${status.asset_count || 0} loaded)`,
        });
      }
    }

    if (status.status === 'needs_seeding') {
      // Still waiting for seeding to start
      if (splashWindow && !splashWindow.isDestroyed()) {
        splashWindow.webContents.send('seeding-progress', {
          progress: 10,
          message: `Loading asset database... (${status.asset_count || 0} assets loaded)`,
        });
      }
    }

    if (status.status === 'failed') {
      if (splashWindow && !splashWindow.isDestroyed()) {
        splashWindow.webContents.send('seeding-error', status.error || 'Seeding failed');
      }
      return { success: false, error: status.error };
    }

    await new Promise(resolve => setTimeout(resolve, POLL_INTERVAL));
  }

  // Timeout - but allow proceeding if some assets loaded
  const finalStatus = await checkSeedingStatus(port);
  if (finalStatus.asset_count >= 100) {
    return { success: true };
  }

  return { success: false, error: 'Seeding timeout' };
}

/**
 * Check for app updates from GitHub Releases
 */
async function checkForUpdates() {
  const https = require('https');

  return new Promise((resolve) => {
    const options = {
      hostname: 'api.github.com',
      path: '/repos/aashishbhanawat/ArthSaarthi/releases/latest',
      method: 'GET',
      headers: {
        'User-Agent': 'ArthSaarthi-Desktop',
        'Accept': 'application/vnd.github.v3+json',
      },
      timeout: 10000,
    };

    const req = https.request(options, (res) => {
      let data = '';
      res.on('data', (chunk) => { data += chunk; });
      res.on('end', () => {
        try {
          const release = JSON.parse(data);
          const latestVersion = (release.tag_name || '').replace(/^v/, '');
          const currentVersion = app.getVersion();

          // Simple version comparison (works for semver-like versions)
          if (latestVersion && isNewerVersion(latestVersion, currentVersion)) {
            resolve({
              available: true,
              version: latestVersion,
              url: release.html_url,
              name: release.name || `Version ${latestVersion}`,
            });
          } else {
            resolve({ available: false });
          }
        } catch {
          resolve({ available: false, error: 'Failed to parse response' });
        }
      });
    });

    req.on('error', (err) => {
      console.log('Update check failed:', err.message);
      resolve({ available: false, error: err.message });
    });

    req.on('timeout', () => {
      req.destroy();
      resolve({ available: false, error: 'Request timeout' });
    });

    req.end();
  });
}

/**
 * Compare version strings (returns true if v1 > v2)
 */
function isNewerVersion(v1, v2) {
  const parts1 = v1.split('.').map(Number);
  const parts2 = v2.split('.').map(Number);

  for (let i = 0; i < Math.max(parts1.length, parts2.length); i++) {
    const p1 = parts1[i] || 0;
    const p2 = parts2[i] || 0;
    if (p1 > p2) return true;
    if (p1 < p2) return false;
  }
  return false;
}

/**
 * Create system tray icon with context menu
 */
async function createTray() {
  const isDev = (await import('electron-is-dev')).default;

  // In dev, use the public folder; in production, use extraResources
  let iconPath;
  if (isDev) {
    iconPath = path.join(__dirname, '../public/ArthSaarthi.png');
  } else {
    // In production, the icon is extracted to Resources folder via extraResources
    iconPath = path.join(process.resourcesPath, 'tray-icon.png');
  }

  let icon = nativeImage.createFromPath(iconPath);

  if (icon.isEmpty()) {
    console.error('Failed to load tray icon from:', iconPath);
    return;
  }

  // Platform-specific icon sizing
  const isMac = process.platform === 'darwin';
  const isLinux = process.platform === 'linux';

  let trayIcon;
  if (isLinux) {
    // Linux needs larger icon for visibility in some desktop environments
    trayIcon = icon.resize({ width: 22, height: 22 });
  } else if (isMac) {
    // macOS uses template images for proper dark/light mode support
    trayIcon = icon.resize({ width: 16, height: 16 });
    trayIcon.setTemplateImage(true);
  } else {
    // Windows
    trayIcon = icon.resize({ width: 16, height: 16 });
  }

  try {
    tray = new Tray(trayIcon);
  } catch (err) {
    console.error('Error creating Tray:', err);
    return;
  }

  tray.setToolTip('ArthSaarthi');

  const contextMenu = Menu.buildFromTemplate([
    {
      label: 'Show ArthSaarthi',
      click: () => {
        showMainWindow();
      }
    },
    { type: 'separator' },
    {
      label: 'Quit',
      click: () => {
        isQuitting = true;
        app.quit();
      }
    }
  ]);

  tray.setContextMenu(contextMenu);

  // Single click on tray icon shows window
  tray.on('click', () => {
    showMainWindow();
  });

  // Double-click also shows window
  tray.on('double-click', () => {
    showMainWindow();
  });
}

/**
 * Helper to show and focus the main window
 */
function showMainWindow() {
  if (mainWindow && !mainWindow.isDestroyed()) {
    if (mainWindow.isMinimized()) {
      mainWindow.restore();
    }
    mainWindow.show();
    mainWindow.focus();

    // On macOS, bring app to foreground
    if (process.platform === 'darwin') {
      app.dock.show();
    }
  }
}

async function createMainWindow(backendPort) {
  const isDev = (await import('electron-is-dev')).default;

  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      nodeIntegration: false,
      contextIsolation: true,
    },
  });

  ipcMain.removeHandler('get-api-config');
  ipcMain.handle('get-api-config', () => ({
    host: '127.0.0.1',
    port: backendPort,
  }));

  ipcMain.removeHandler('open-user-guide');
  ipcMain.handle('open-user-guide', async (event, sectionId) => {
    const { shell } = require('electron');
    let guidePath;
    if (isDev) {
      guidePath = path.join(__dirname, '../../docs/user_guide/index.html');
    } else {
      guidePath = path.join(process.resourcesPath, 'user_guide', 'index.html');
    }
    const url = `file://${guidePath}${sectionId ? '#' + sectionId : ''}`;
    shell.openExternal(url);
  });

  // Update notification handlers
  ipcMain.removeHandler('check-for-updates');
  ipcMain.handle('check-for-updates', async () => {
    return await checkForUpdates();
  });

  ipcMain.removeHandler('open-release-page');
  ipcMain.handle('open-release-page', async (event, url) => {
    const { shell } = require('electron');
    shell.openExternal(url);
  });

  ipcMain.removeHandler('get-app-version');
  ipcMain.handle('get-app-version', () => {
    return app.getVersion();
  });

  // Built-in Desktop Broker Sync handlers (reuses extension/src/adapters/registry.js)
  ipcMain.removeHandler('broker-sync-get-brokers');
  ipcMain.handle('broker-sync-get-brokers', async () => {
    const registry = await loadBrokerRegistry();
    return Object.values(registry.BROKER_ADAPTERS).map((adapter) => ({
      id: adapter.id,
      label: adapter.label,
      loginUrl: adapter.loginUrl,
      hint: adapter.hint,
      supportsExtract: adapter.id !== 'mfcentral',
    }));
  });

  const runBrokerExtraction = async (brokerId, fromDate, toDate, explicitView = null) => {
    const registry = await loadBrokerRegistry();
    const adapter = registry.BROKER_ADAPTERS[brokerId];
    if (!adapter) {
      return { loggedIn: false, error: `Unsupported broker: ${brokerId}`, transactions: [], rawCount: 0 };
    }

    const existingEntry = brokerWindows.get(brokerId);
    let brokerWebContents =
      explicitView && !explicitView.webContents.isDestroyed()
        ? explicitView.webContents
        : existingEntry && !existingEntry.win.isDestroyed() && !existingEntry.brokerView.webContents.isDestroyed()
        ? existingEntry.brokerView.webContents
        : null;
    let tempHiddenWin = null;
    if (!brokerWebContents) {
      // Fall back to a hidden window sharing the saved persistent session so users
      // can sync silently or close the login window after authenticating.
      const partition = getBrokerPartition(brokerId);
      const brokerSession = session.fromPartition(partition);
      brokerSession.setUserAgent(getCleanChromeUserAgent(brokerSession));
      tempHiddenWin = new BrowserWindow({
        width: 1180,
        height: 820,
        show: false,
        webPreferences: {
          partition,
          nodeIntegration: false,
          contextIsolation: true,
          sandbox: true,
        },
      });
      brokerWebContents = tempHiddenWin.webContents;
      try {
        await tempHiddenWin.loadURL(adapter.loginUrl);
      } catch (err) {
        if (!tempHiddenWin.isDestroyed()) tempHiddenWin.destroy();
        return {
          loggedIn: false,
          error: err?.message || `Could not load ${adapter.label}.`,
          transactions: [],
          rawCount: 0,
        };
      }
    }

    const script = `(${registry.extractTradesFromPage.toString()})(${JSON.stringify(
      brokerId
    )}, ${JSON.stringify(fromDate)}, ${JSON.stringify(toDate)})`;

    let result;
    try {
      result = await brokerWebContents.executeJavaScript(script, true);
    } catch (err) {
      return {
        loggedIn: false,
        error: err?.message || 'Failed to read broker page.',
        transactions: [],
        rawCount: 0,
      };
    } finally {
      if (tempHiddenWin && !tempHiddenWin.isDestroyed()) {
        tempHiddenWin.destroy();
      }
    }

    if (!result?.loggedIn) {
      return {
        loggedIn: false,
        error: result?.error || 'Broker session not logged in. Please log in and retry.',
        transactions: [],
        rawCount: 0,
      };
    }

    const rawRows = Array.isArray(result.rows) ? result.rows : [];
    if (result.error && rawRows.length === 0) {
      return {
        loggedIn: true,
        error: result.error,
        transactions: [],
        rawCount: 0,
      };
    }

    const transactions = registry.normalizeTransactions(rawRows, brokerId);
    let error = null;
    if (transactions.length === 0 && rawRows.length > 0) {
      const sampleKeys = Object.keys(rawRows[0] || {}).slice(0, 12).join(', ');
      error = `Found ${rawRows.length} rows but none matched fields (keys: ${sampleKeys}).`;
    }

    return {
      loggedIn: true,
      error,
      transactions,
      rawCount: rawRows.length,
    };
  };

  ipcMain.removeHandler('broker-sync-open');
  ipcMain.handle('broker-sync-open', async (event, arg) => {
    const brokerId = typeof arg === 'string' ? arg : arg?.brokerId;
    const fromDate = typeof arg === 'object' && arg?.fromDate ? arg.fromDate : '';
    const toDate = typeof arg === 'object' && arg?.toDate ? arg.toDate : '';
    brokerSyncParams.set(brokerId, { fromDate, toDate });

    const registry = await loadBrokerRegistry();
    const adapter = registry.BROKER_ADAPTERS[brokerId];
    if (!adapter) {
      throw new Error(`Unsupported broker: ${brokerId}`);
    }

    const existing = brokerWindows.get(brokerId);
    if (existing && !existing.win.isDestroyed()) {
      if (existing.win.isMinimized()) existing.win.restore();
      existing.win.show();
      existing.win.focus();
      return {
        ok: true,
        url: existing.brokerView.webContents.getURL(),
        title: existing.win.getTitle(),
      };
    }

    const partition = getBrokerPartition(brokerId);
    const brokerSession = session.fromPartition(partition);
    brokerSession.setUserAgent(getCleanChromeUserAgent(brokerSession));

    const TOOLBAR_HEIGHT = 48;
    const brokerWin = new BaseWindow({
      width: 1180,
      height: 820,
      title: `ArthSaarthi Broker Sync — ${adapter.label}`,
      autoHideMenuBar: true,
    });

    const toolbarView = new WebContentsView({
      webPreferences: {
        nodeIntegration: false,
        contextIsolation: true,
        sandbox: true,
      },
    });

    const brokerView = new WebContentsView({
      webPreferences: {
        partition,
        nodeIntegration: false,
        contextIsolation: true,
        sandbox: true,
      },
    });

    brokerWin.contentView.addChildView(toolbarView);
    brokerWin.contentView.addChildView(brokerView);

    const layoutViews = () => {
      if (brokerWin.isDestroyed()) return;
      const { width, height } = brokerWin.getContentBounds();
      toolbarView.setBounds({ x: 0, y: 0, width, height: TOOLBAR_HEIGHT });
      brokerView.setBounds({
        x: 0,
        y: TOOLBAR_HEIGHT,
        width,
        height: Math.max(0, height - TOOLBAR_HEIGHT),
      });
    };
    layoutViews();
    brokerWin.on('resize', layoutViews);

    const setToolbarBusy = (busy) => {
      if (brokerWin.isDestroyed() || toolbarView.webContents.isDestroyed()) return;
      toolbarView.webContents
        .executeJavaScript(
          `(() => {
            const b = document.getElementById('fetchBtn');
            if (!b) return;
            b.disabled = ${busy ? 'true' : 'false'};
            b.textContent = ${JSON.stringify(busy ? 'Fetching...' : 'Fetch & Import Trades')};
          })()`
        )
        .catch(() => {});
    };

    const handleInWindowFetch = async () => {
      const { dialog } = require('electron');
      const params = brokerSyncParams.get(brokerId) || { fromDate, toDate };
      setToolbarBusy(true);
      let extraction;
      try {
        extraction = await runBrokerExtraction(
          brokerId,
          params.fromDate,
          params.toDate,
          brokerView
        );
      } finally {
        setToolbarBusy(false);
      }

      if (!extraction.loggedIn || (extraction.error && extraction.transactions.length === 0)) {
        dialog.showMessageBox(brokerWin, {
          type: 'warning',
          title: 'ArthSaarthi Sync',
          message: extraction.error || 'Please log in to the broker portal and retry.',
        });
        return;
      }

      if (extraction.transactions.length === 0) {
        dialog.showMessageBox(brokerWin, {
          type: 'info',
          title: 'ArthSaarthi Sync',
          message: `No trades found in date range (${params.fromDate} to ${params.toDate}).`,
        });
        return;
      }

      if (mainWindow && !mainWindow.isDestroyed()) {
        if (mainWindow.isMinimized()) mainWindow.restore();
        mainWindow.show();
        mainWindow.focus();
        mainWindow.webContents.send('broker-sync-result', {
          brokerId,
          fromDate: params.fromDate,
          toDate: params.toDate,
          transactions: extraction.transactions,
        });
      }
      if (!brokerWin.isDestroyed()) {
        brokerWin.close();
      }
    };

    toolbarView.webContents.on('will-navigate', (navEvent, navUrl) => {
      if (navUrl.startsWith('arthsaarthi-sync://')) {
        navEvent.preventDefault();
        if (navUrl === 'arthsaarthi-sync://fetch') {
          handleInWindowFetch();
        } else if (navUrl === 'arthsaarthi-sync://back') {
          if (mainWindow && !mainWindow.isDestroyed()) {
            if (mainWindow.isMinimized()) mainWindow.restore();
            mainWindow.show();
            mainWindow.focus();
          }
        }
      }
    });

    const toolbarHtml = buildBrokerToolbarHtml(adapter.label, {
      isDomOnly: brokerId.startsWith('icici_direct'),
      supportsExtract: brokerId !== 'mfcentral',
    });
    await toolbarView.webContents.loadURL(
      `data:text/html;charset=utf-8,${encodeURIComponent(toolbarHtml)}`
    );

    // Keep broker SSO / report redirects (e.g. ICICI secure -> ireports) inside this view
    brokerView.webContents.setWindowOpenHandler(({ url }) => {
      if (adapter.hostPattern.test(url)) {
        brokerView.webContents.loadURL(url);
      } else {
        const { shell } = require('electron');
        shell.openExternal(url);
      }
      return { action: 'deny' };
    });

    brokerWin.on('closed', () => {
      const entry = brokerWindows.get(brokerId);
      if (entry && entry.win === brokerWin) {
        brokerWindows.delete(brokerId);
      }
    });

    brokerWindows.set(brokerId, { win: brokerWin, brokerView });
    await brokerView.webContents.loadURL(adapter.loginUrl);
    return { ok: true, url: brokerView.webContents.getURL(), title: brokerWin.getTitle() };
  });

  ipcMain.removeHandler('broker-sync-extract');
  ipcMain.handle('broker-sync-extract', async (event, { brokerId, fromDate, toDate }) => {
    brokerSyncParams.set(brokerId, { fromDate, toDate });
    return runBrokerExtraction(brokerId, fromDate, toDate);
  });

  if (isDev) {
    mainWindow.loadURL('http://localhost:3000');
    mainWindow.webContents.openDevTools();
  } else {
    const indexPath = path.join(__dirname, '../dist/index.html');
    mainWindow.loadFile(indexPath);
  }

  const menuTemplate = [
    {
      label: 'File',
      submenu: [{ role: 'quit' }]
    },
    {
      label: 'Edit',
      submenu: [
        { role: 'undo' },
        { role: 'redo' },
        { type: 'separator' },
        { role: 'cut' },
        { role: 'copy' },
        { role: 'paste' },
        { role: 'selectAll' }
      ]
    },
    {
      label: 'View',
      submenu: [
        { role: 'reload' },
        { role: 'forceReload' },
        { type: 'separator' },
        { role: 'resetZoom' },
        { role: 'zoomIn' },
        { role: 'zoomOut' },
        { type: 'separator' },
        { role: 'togglefullscreen' }
      ]
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'User Guide',
          click: async () => {
            const isDev = (await import('electron-is-dev')).default;
            const { shell } = require('electron');
            if (isDev) {
              const guidePath = path.join(__dirname, '../../docs/user_guide/index.html');
              shell.openPath(guidePath);
            } else {
              const guidePath = path.join(process.resourcesPath, 'user_guide', 'index.html');
              shell.openPath(guidePath);
            }
          }
        },
        { type: 'separator' },
        {
          label: 'About ArthSaarthi',
          click: () => {
            const { dialog } = require('electron');
            dialog.showMessageBox(mainWindow, {
              type: 'info',
              title: 'About ArthSaarthi',
              message: 'ArthSaarthi - Personal Portfolio Management',
              detail: `Version ${app.getVersion()}\n\nA comprehensive wealth tracking and portfolio management application.`
            });
          }
        }
      ]
    }
  ];

  const menu = Menu.buildFromTemplate(menuTemplate);
  Menu.setApplicationMenu(menu);

  // Minimize to tray on close instead of quitting
  mainWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  return mainWindow;
}

async function startBackend() {
  const isDev = (await import('electron-is-dev')).default;
  return new Promise((resolve, reject) => {
    portfinder.getPortPromise()
      .then(port => {
        const backendPath = isDev
          ? path.join(__dirname, '../../backend/run_cli.py')
          : path.join(process.resourcesPath, 'arthsaarthi-backend', 'arthsaarthi-backend');

        console.log(`Attempting to start backend at: ${backendPath}`);

        const args = isDev ? ['run-dev-server', '--port', port] : ['run-dev-server', '--port', port];
        const command = isDev ? 'python' : backendPath;

        backendProcess = spawn(command, args, {
          env: {
            ...process.env,
            DEPLOYMENT_MODE: 'desktop',
            DATABASE_TYPE: 'sqlite',
            CACHE_TYPE: 'disk',
            DEBUG: 'false',
          },
        });

        let resolved = false;
        const handleData = (data) => {
          const message = data.toString();
          console.log(`Backend output: ${message}`);
          if (!resolved && message.includes('Uvicorn running on')) {
            console.log('Backend is ready. Resolving startBackend promise.');
            resolved = true;
            resolve(port);
          }
        };

        backendProcess.stdout.on('data', handleData);
        backendProcess.stderr.on('data', handleData);

        backendProcess.on('close', (code) => {
          console.log(`Backend process exited with code ${code}`);
        });

        backendProcess.on('error', (err) => {
          console.error('Failed to start backend process.', err);
          reject(err);
        });
      })
      .catch(err => {
        console.error('Failed to find a free port for the backend:', err);
        reject(err);
      });
  });
}

async function transitionToMain() {
  if (mainWindow) {
    mainWindow.show();
  }

  if (splashWindow && !splashWindow.isDestroyed()) {
    setTimeout(() => {
      if (splashWindow && !splashWindow.isDestroyed()) {
        splashWindow.close();
        splashWindow = null;
      }
    }, 500);
  }
}

app.whenReady().then(async () => {
  try {
    // Show splash screen first
    await createSplashWindow();

    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.webContents.send('seeding-progress', {
        progress: 0,
        message: 'Starting backend...',
      });
    }

    const backendPort = await startBackend();
    storedBackendPort = backendPort;
    console.log(`Backend started on port ${backendPort}`);

    // Create main window (hidden)
    await createMainWindow(backendPort);

    // Create system tray icon
    await createTray();

    // Small delay for backend to be fully ready
    await new Promise(resolve => setTimeout(resolve, 1000));

    // Wait for seeding to complete (this blocks until seeding is done)
    const result = await waitForSeedingComplete(backendPort);

    if (!result.success) {
      console.error('Seeding failed:', result.error);
      // Still transition but log the error
    }

    // Brief pause to show "Ready!" message
    await new Promise(resolve => setTimeout(resolve, 800));

    // Transition to main window
    await transitionToMain();

  } catch (error) {
    console.error('Failed to start app:', error);
    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.webContents.send('seeding-error', error.message || 'Failed to start application');
    }
  }

  app.on('activate', async () => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      // Window exists but may be hidden - show it
      showMainWindow();
    } else if (BrowserWindow.getAllWindows().length === 0 && storedBackendPort) {
      // No windows exist - create new one
      await createMainWindow(storedBackendPort);
      mainWindow.show();
    }
  });
});

ipcMain.on('retry-seeding', async () => {
  if (storedBackendPort) {
    // Reset seeding state and retry
    await makePostRequest(storedBackendPort, '/api/v1/system/seeding-reset');
    const result = await waitForSeedingComplete(storedBackendPort);
    if (result.success) {
      await transitionToMain();
    }
  }
});

ipcMain.on('splash-ready', () => {
  console.log('Splash screen is ready');
});

app.on('window-all-closed', () => {
  // Don't quit when all windows are closed - we're minimized to tray
  // Windows will quit when isQuitting is set
  if (process.platform === 'darwin') {
    // On macOS, don't quit - standard behavior
  }
});

// Set isQuitting flag before quitting so window close handler knows to really close
app.on('before-quit', () => {
  isQuitting = true;
});

app.on('will-quit', () => {
  if (backendProcess) {
    console.log('Terminating backend process...');
    backendProcess.kill();
  }
});
