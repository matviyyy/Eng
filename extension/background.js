/**
 * LexiQuest Everywhere Chrome Extension (v2.0) — MV3 Service Worker
 * - Proxies all requests to local LexiQuest server (http://127.0.0.1:8795) with X-Profile-Id header!
 * - Proxies human dictionary audio as Data URLs so HTTPS pages never hit Mixed-Content blocks.
 * - Bridges top-page movie title (e.g. kinogo.*) with nested cross-origin video player iframes.
 */

const DEFAULT_API_BASE = 'http://127.0.0.1:8795';

// Per-tab top page metadata (title & url from kinogo top frame -> shared with player iframe!)
const tabMeta = new Map();

async function getApiConfig() {
  try {
    const res = await chrome.storage.local.get(['lq_api_base', 'lq_profile_id']);
    return {
      base: (res.lq_api_base || DEFAULT_API_BASE).replace(/\/+$/, ''),
      profileId: res.lq_profile_id ? String(res.lq_profile_id) : '',
    };
  } catch {
    return { base: DEFAULT_API_BASE, profileId: '' };
  }
}

async function callLexiApi(path, method = 'GET', body = null) {
  const { base, profileId } = await getApiConfig();
  const headers = { 'Content-Type': 'application/json' };
  if (profileId) headers['X-Profile-Id'] = profileId;

  const opts = { method, headers };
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

async function fetchAudioAsDataUrl(audioUrl) {
  const { base } = await getApiConfig();
  const proxied = `${base}/api/tts/proxy?url=${encodeURIComponent(audioUrl)}`;
  const resp = await fetch(proxied);
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const buf = await resp.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  const ctype = (resp.headers.get('Content-Type') || 'audio/mpeg').split(';')[0];
  return `data:${ctype};base64,${btoa(bin)}`;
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

  if (msg.type === 'LQ_AUDIO_DATA_URL') {
    fetchAudioAsDataUrl(String(msg.url || ''))
      .then((dataUrl) => sendResponse({ ok: true, dataUrl }))
      .catch(() => sendResponse({ ok: false }));
    return true;
  }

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

  if (msg.type === 'LQ_SEND_YT_FROM_TAB') {
    const tid = msg.tabId;
    if (!tid) {
      sendResponse({ ok: false, error: 'Немає активної вкладки YouTube.' });
      return false;
    }
    (async () => {
      try {
        const extRes = await new Promise((resolve) => {
          chrome.tabs.sendMessage(tid, { type: 'LQ_EXTRACT_YT_SUBS' }, (r) => {
            if (chrome.runtime.lastError) {
              resolve({
                ok: false,
                error:
                  'Онови вкладку YouTube (F5) один раз після оновлення розширення — і натисни знову.',
              });
            } else {
              resolve(r || { ok: false, error: 'Немає відповіді від вкладки YouTube.' });
            }
          });
        });

        if (!extRes?.ok || !extRes.payload) {
          sendResponse({ ok: false, error: extRes?.error || 'Не вдалося прочитати субтитри.' });
          return;
        }

        const apiData = await callLexiApi('/api/cinema/youtube/import-subtitles', 'POST', extRes.payload);
        const { base } = await getApiConfig();
        const vid = extRes.payload.video_id;
        chrome.tabs.create({ url: `${base}/?open_yt=${encodeURIComponent(vid)}` });
        sendResponse({ ok: true, imported_count: apiData?.imported_count || 0, video_id: vid });
      } catch (err) {
        const isOffline = /Failed to fetch|NetworkError|ERR_CONNECTION_REFUSED/i.test(String(err?.message || err));
        sendResponse({
          ok: false,
          error: isOffline
            ? 'LexiQuest не запущено на 127.0.0.1:8795. Запусти LexiQuest.vbs!'
            : String(err?.message || err),
        });
      }
    })();
    return true;
  }

  return false;
});
