/**
 * LexiQuest Everywhere — YouTube Authenticated Subtitle Bridge (v2.0.2)
 * Runs on https://*.youtube.com/* when the user clicks "Відкрити в LexiQuest із субтитрами".
 *
 * Strategy (100% resilient to YouTube's timedtext empty-body / LOGIN_REQUIRED gates):
 *   1. Read already-rendered transcript segments from YouTube's own "Show transcript" panel.
 *   2. If the transcript panel isn't open yet, expand the description and click YouTube's own
 *      "Show transcript" ("Показати текст відео") button, then read the rendered segments.
 *   3. Fallback: reuse the live /api/timedtext URL that YouTube's own player already requested
 *      (when CC captions are toggled on — includes the player's own session params).
 */
(() => {
  'use strict';

  const TS_RE = /^(?:\d{1,2}:)?\d{1,2}:\d{2}$/;

  function extractVideoIdFromUrl(urlStr) {
    try {
      const u = new URL(urlStr || location.href);
      const v = u.searchParams.get('v');
      if (v && /^[A-Za-z0-9_-]{11}$/.test(v)) return v;
      const m = u.pathname.match(/^\/(?:shorts|live|embed)\/([A-Za-z0-9_-]{11})/);
      if (m) return m[1];
    } catch {}
    return '';
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function getVideoMeta(vid) {
    const titleEl =
      document.querySelector('h1.ytd-watch-metadata yt-formatted-string') ||
      document.querySelector('ytd-watch-metadata h1') ||
      document.querySelector('#title h1');
    const channelEl =
      document.querySelector('ytd-channel-name #text a') ||
      document.querySelector('#owner #channel-name a') ||
      document.querySelector('ytd-video-owner-renderer a');
    const videoEl = document.querySelector('video.html5-main-video') || document.querySelector('video');
    const title = (titleEl?.textContent || document.title.replace(/\s*-\s*YouTube\s*$/i, '') || '').trim();
    const channel = (channelEl?.textContent || '').trim();
    const duration_sec = Number.isFinite(videoEl?.duration) ? Math.round(videoEl.duration) : 0;
    return { video_id: vid, title, channel, duration_sec };
  }

  function readTranscriptFromDom() {
    const lines = [];

    // Format A: Classic YouTube Polymer transcript renderers
    const classicSegs = document.querySelectorAll('ytd-transcript-segment-renderer');
    if (classicSegs.length > 0) {
      classicSegs.forEach((seg) => {
        const ts = (seg.querySelector('.segment-timestamp')?.textContent || '').trim();
        const txt = (seg.querySelector('.segment-text')?.textContent || '').replace(/\s+/g, ' ').trim();
        if (TS_RE.test(ts) && txt) {
          lines.push(`${ts}\n${txt}`);
        }
      });
      if (lines.length > 0) return lines.join('\n');
    }

    // Format B: Modern YouTube ViewModel transcript renderers (2025/2026 UI)
    const modernSegs = document.querySelectorAll(
      'transcript-segment-view-model, [class*="TranscriptSegmentViewModel"]'
    );
    if (modernSegs.length > 0) {
      modernSegs.forEach((seg) => {
        const rawParts = Array.from(seg.querySelectorAll('span, div'))
          .filter((el) => el.children.length === 0)
          .map((el) => (el.textContent || '').replace(/\s+/g, ' ').trim())
          .filter(Boolean);
        let ts = '';
        const textParts = [];
        for (const p of rawParts) {
          if (!ts && TS_RE.test(p)) {
            ts = p;
          } else if (ts && p !== ts) {
            textParts.push(p);
          }
        }
        const txt = textParts.join(' ').trim();
        if (ts && txt) lines.push(`${ts}\n${txt}`);
      });
      if (lines.length > 0) return lines.join('\n');
    }

    // Format C: Generic scan inside YouTube's transcript engagement panel
    const panel =
      document.querySelector('ytd-engagement-panel-section-list-renderer[target-id="engagement-panel-searchable-transcript"]') ||
      document.querySelector('ytd-transcript-renderer');
    if (panel) {
      const panelLines = (panel.innerText || '')
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      for (let i = 0; i < panelLines.length - 1; i++) {
        if (TS_RE.test(panelLines[i]) && !TS_RE.test(panelLines[i + 1])) {
          lines.push(`${panelLines[i]}\n${panelLines[i + 1]}`);
          i++;
        }
      }
      if (lines.length >= 2) return lines.join('\n');
    }

    return '';
  }

  function findShowTranscriptButton() {
    // 1. Official YouTube transcript section button inside description
    const direct = document.querySelector(
      'ytd-video-description-transcript-section-renderer button, ' +
      'ytd-video-description-transcript-section-renderer #primary-button button'
    );
    if (direct) return direct;

    // 2. Match by localized button text / aria-label (EN / UK / RU)
    const rx = /^(show transcript|показати текст відео|показать расшифровку видео|расшифровка видео|transcript)$/i;
    const candidates = document.querySelectorAll('button, [role="button"]');
    for (const btn of candidates) {
      const lbl = (btn.getAttribute('aria-label') || '').trim();
      const txt = (btn.textContent || '').replace(/\s+/g, ' ').trim();
      if (rx.test(lbl) || rx.test(txt)) return btn;
    }
    return null;
  }

  async function tryOpenTranscriptPanelAndRead() {
    // 1. Maybe already open!
    let text = readTranscriptFromDom();
    if (text) return text;

    // 2. Check if transcript button is already visible, else expand description ("...more")
    let trBtn = findShowTranscriptButton();
    if (!trBtn) {
      const expandBtn =
        document.querySelector('ytd-text-inline-expander #expand') ||
        document.querySelector('tp-yt-paper-button#expand') ||
        document.querySelector('#description-inline-expander #expand');
      if (expandBtn) {
        try { expandBtn.click(); } catch {}
        for (let i = 0; i < 12; i++) {
          await sleep(150);
          trBtn = findShowTranscriptButton();
          if (trBtn) break;
        }
      }
    }

    if (trBtn) {
      try { trBtn.click(); } catch {}
      // Wait up to 6 seconds for YouTube to fetch & render the transcript segments
      for (let i = 0; i < 30; i++) {
        await sleep(200);
        text = readTranscriptFromDom();
        if (text) return text;
      }
    }

    return '';
  }

  async function tryFetchFromPlayerTimedtextPerformance(vid) {
    // If YouTube's own player fetched /api/timedtext (e.g. CC enabled), reuse that live URL!
    try {
      const entries = performance.getEntriesByType('resource') || [];
      const timed = entries
        .map((e) => e.name)
        .filter((u) => u && u.includes('/api/timedtext') && (!vid || u.includes(`v=${vid}`)))
        .reverse();

      // Prefer English track if multiple timedtext requests exist
      const enFirst = [
        ...timed.filter((u) => /[?&]lang=en/i.test(u)),
        ...timed.filter((u) => !/[?&]lang=en/i.test(u)),
      ];

      for (const u of enFirst) {
        try {
          const resp = await fetch(u, { credentials: 'include' });
          if (!resp.ok) continue;
          const body = (await resp.text()).trim();
          if (body.length > 30) return body;
        } catch {}
      }
    } catch {}
    return '';
  }

  async function tryToggleCaptionsAndCapture(vid) {
    // If CC button exists and captions aren't on yet, briefly toggle CC so YouTube's player fetches timedtext
    let body = await tryFetchFromPlayerTimedtextPerformance(vid);
    if (body) return body;

    const ccBtn = document.querySelector('button.ytp-subtitles-button');
    if (ccBtn && ccBtn.getAttribute('aria-pressed') === 'false') {
      try { ccBtn.click(); } catch {}
      for (let i = 0; i < 15; i++) {
        await sleep(200);
        body = await tryFetchFromPlayerTimedtextPerformance(vid);
        if (body) return body;
      }
    }
    return '';
  }

  async function extractCurrentYouTubeSubtitles() {
    const vid = extractVideoIdFromUrl(location.href);
    if (!vid) {
      throw new Error('Відкрий конкретне відео на YouTube (youtube.com/watch?v=...).');
    }

    const meta = getVideoMeta(vid);

    // Strategy 1 & 2: Read YouTube's own Transcript panel (auto-opening it if needed)
    let rawText = await tryOpenTranscriptPanelAndRead();
    let source = 'youtube_transcript_ext';

    // Strategy 3: Fallback to YouTube player's live CC timedtext request
    if (!rawText) {
      rawText = await tryToggleCaptionsAndCapture(vid);
      if (rawText) source = 'youtube_cc_ext';
    }

    if (!rawText) {
      throw new Error(
        'Не вдалося автоматично відкрити скрипт. Натисни на YouTube під відео «…ще» → «Показати текст відео» (або увімкни CC) і клікни цю кнопку ще раз!'
      );
    }

    return {
      ...meta,
      raw_text: rawText,
      raw_uk: '',
      caption_source: source,
    };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || msg.type !== 'LQ_EXTRACT_YT_SUBS') return false;
    extractCurrentYouTubeSubtitles()
      .then((payload) => sendResponse({ ok: true, payload }))
      .catch((err) => sendResponse({ ok: false, error: String(err?.message || err) }));
    return true;
  });
})();
