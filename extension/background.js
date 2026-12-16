/**
 * LexiQuest Cinema Chrome Extension — MV3 Service Worker
 * - Proxies all requests to local LexiQuest server (http://127.0.0.1:8795) to avoid HTTPS mixed-content blocks on Kinogo iframes!
 * - Bridges top-page movie title (e.g. kinogo.*) with nested cross-origin video player iframes (Alloha, Collaps, HDVB, Ashdi, PlayerJS...).
 */

const DEFAULT_API_BASE = 'http://127.0.0.1:8795';

// Per-tab top page metadata (title & url from kinogo top frame -> shared with player iframe!)
const tabMeta = new Map();

async function getApiBase() {
  try {
    const res = await chrome.storage.local.get(['lq_api_base']);
    return (res.lq_api_base || DEFAULT_API_BASE).replace(/\/+$/, '');
  } catch {
    return DEFAULT_API_BASE;
  }
}

async function callLexiApi(path, method = 'GET', body = null) {
  const base = await getApiBase();
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json' },
  };
  if (body !== null && method !== 'GET') {
    opts.body = JSON.stringify(body);
  }
  const resp = await fetch(`${base}${path}`, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  return data;
}

chrome.tabs.onRemoved.addListener((tabId) => {
  tabMeta.delete(tabId);
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || !msg.type) return false;

  if (msg.type === 'LQ_SET_PAGE_META') {
    const tid = sender.tab?.id;
    if (tid) {
      tabMeta.set(tid, {
        title: String(msg.title || '').trim(),
        url: String(msg.url || '').trim(),
        updatedAt: Date.now(),
      });
    }
    sendResponse({ ok: true });
    return false;
  }

  if (msg.type === 'LQ_GET_PAGE_META') {
    const tid = msg.tabId || sender.tab?.id;
    const stored = tid ? tabMeta.get(tid) : null;
    if (stored && stored.title) {
      sendResponse({ ok: true, meta: stored });
      return false;
    }
    if (tid) {
      chrome.tabs.get(tid, (tab) => {
        sendResponse({
          ok: true,
          meta: { title: tab?.title || '', url: tab?.url || '' },
        });
      });
      return true;
    }
    sendResponse({ ok: true, meta: { title: '', url: '' } });
    return false;
  }

  if (msg.type === 'LQ_API') {
    callLexiApi(msg.path, msg.method || 'GET', msg.body ?? null)
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) => {
        const isOffline = /Failed to fetch|NetworkError|ERR_CONNECTION_REFUSED/i.test(String(err.message || err));
        sendResponse({
          ok: false,
          offline: isOffline,
          error: isOffline
            ? 'LexiQuest не запущено на 127.0.0.1:8795. Запусти LexiQuest.vbs!'
            : String(err.message || err),
        });
      });
    return true;
  }

  // Forward subtitle payload from popup directly to ALL frames of the active tab (finds the Kinogo player iframe!)
  if (msg.type === 'LQ_PUSH_SUBS_TO_TAB') {
    const tid = msg.tabId;
    if (!tid) {
      sendResponse({ ok: false, error: 'Немає активної вкладки' });
      return false;
    }
    chrome.tabs.sendMessage(tid, {
      type: 'LQ_LOAD_CUES',
      cues: msg.cues || [],
      ukCues: msg.ukCues || [],
      movieTitle: msg.movieTitle || '',
      subtitleMode: msg.subtitleMode || 'peek',
    }).catch(() => {});
    // Broadcast to all frames via webNavigation-free tabs.sendMessage?
    // Note: chrome.tabs.sendMessage delivers to ALL frames in the tab when frameId is omitted!
    sendResponse({ ok: true });
    return false;
  }

  if (msg.type === 'LQ_OPEN_PANEL_IN_TAB') {
    const tid = msg.tabId;
    if (tid) {
      chrome.tabs.sendMessage(tid, { type: 'LQ_OPEN_DRAWER' }).catch(() => {});
    }
    sendResponse({ ok: true });
    return false;
  }

  return false;
});
