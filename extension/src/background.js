/**
 * Background service worker for ArthSaarthi Sync (Manifest V3).
 * Handles tab creation after origin permission grant and completes 1-Click Auto-Link automatically.
 */

chrome.permissions.onAdded.addListener(async () => {
  const { pendingAutoLink, pendingOrigin } = await chrome.storage.local.get([
    'pendingAutoLink',
    'pendingOrigin',
  ]);
  if (!pendingAutoLink || !pendingOrigin) return;
  chrome.tabs.create({ url: `${pendingOrigin}/#/import?connect_extension=1` });
});

chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== 'complete' || !tab?.url) return;
  const { pendingAutoLink, pendingOrigin } = await chrome.storage.local.get([
    'pendingAutoLink',
    'pendingOrigin',
  ]);
  if (!pendingAutoLink || !pendingOrigin || !tab.url.startsWith(pendingOrigin)) return;

  for (let attempt = 0; attempt < 15; attempt++) {
    try {
      const [{ result }] = await chrome.scripting.executeScript({
        target: { tabId },
        func: () => {
          const raw = document.documentElement.dataset.arthsaarthiExtensionLink;
          if (!raw) return null;
          delete document.documentElement.dataset.arthsaarthiExtensionLink;
          return raw;
        },
      });
      if (result) {
        const parsed = JSON.parse(result);
        if (parsed?.serverUrl && parsed?.rawToken) {
          await chrome.storage.local.set({
            serverUrl: parsed.serverUrl.replace(/\/+$/, ''),
            syncToken: parsed.rawToken,
            pendingAutoLink: false,
            pendingOrigin: '',
          });
          return;
        }
      }
    } catch {
      // Tab may still be mounting React route
    }
    await new Promise((r) => setTimeout(r, 400));
  }
});
