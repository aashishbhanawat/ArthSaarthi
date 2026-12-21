const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  getApiConfig: () => ipcRenderer.invoke('get-api-config'),
  openUserGuide: (sectionId) => ipcRenderer.invoke('open-user-guide', sectionId),
  // Update notification API
  checkForUpdates: () => ipcRenderer.invoke('check-for-updates'),
  openReleasePage: (url) => ipcRenderer.invoke('open-release-page', url),
  getAppVersion: () => ipcRenderer.invoke('get-app-version'),
  // Built-in Desktop Broker Sync API (reuses extension/src/adapters/registry.js)
  getBrokerSyncAdapters: () => ipcRenderer.invoke('broker-sync-get-brokers'),
  openBrokerSyncWindow: (payload) => ipcRenderer.invoke('broker-sync-open', payload),
  extractBrokerSyncTrades: (payload) => ipcRenderer.invoke('broker-sync-extract', payload),
  onBrokerSyncResult: (callback) => {
    const listener = (event, data) => callback(data);
    ipcRenderer.on('broker-sync-result', listener);
    return () => ipcRenderer.removeListener('broker-sync-result', listener);
  },
});

// Splash screen specific API
contextBridge.exposeInMainWorld('splashAPI', {
  onSeedingProgress: (callback) => ipcRenderer.on('seeding-progress', (event, data) => callback(data)),
  onSeedingError: (callback) => ipcRenderer.on('seeding-error', (event, error) => callback(error)),
  splashReady: () => ipcRenderer.send('splash-ready'),
  retrySeeding: () => ipcRenderer.send('retry-seeding'),
});
