/**
 * LexiQuest Cinema Chrome Extension — Content Script (works in all_frames including Kinogo player iframes + Fullscreen!)
 * Features:
 * - Auto-captures movie title from Kinogo top page and shares it with nested player iframes (Alloha/Collaps/HDVB/Ashdi/PlayerJS)
 * - Built-in OpenSubtitles search (works with Russian/Ukrainian Kinogo titles!) + local .srt/.vtt loader
 * - 1-click "Sync to this line" + ±0.25s/±2s sync offset for Kinogo rips with intros/ads
 * - 3 Subtitle Modes: "На слух" (Peek on S), "Завжди EN", "EN + UK"
 * - Click word / drag-select phrase -> auto-pause video -> instant translation via local LexiQuest -> 1-click "+ У словник"
 */

(() => {
  // Never run inside LexiQuest's own web UI
  if (/^(127\.0\.0\.1|localhost)$/.test(location.hostname) && location.port === '8795') {
    return;
  }

  // If this is a YouTube embed iframe INSIDE LexiQuest's own YouTube-Кіно (localhost/LAN:8795),
  // DO NOT attach a duplicate Kinogo overlay — instead forward LexiQuest hotkeys up to the parent window!
  const isYtHost = /(?:^|\.)youtube(?:-nocookie)?\.com$/i.test(location.hostname);
  const isLexiEmbeddedYt =
    window !== window.top &&
    isYtHost &&
    /^\/embed\//.test(location.pathname) &&
    /:8795(?:\/|$)/.test(document.referrer || '');

  if (isLexiEmbeddedYt) {
    const FORWARD_CODES = new Set([
      'Space', 'KeyS', 'KeyU', 'KeyR', 'KeyA', 'KeyD', 'BracketLeft', 'BracketRight', 'Escape',
    ]);
    window.addEventListener('keydown', (ev) => {
      if (ev.ctrlKey || ev.altKey || ev.metaKey) return;
      const isSyncArrow = ev.shiftKey && (ev.code === 'ArrowLeft' || ev.code === 'ArrowRight');
      if (!FORWARD_CODES.has(ev.code) && !isSyncArrow) return;
      ev.preventDefault();
      ev.stopPropagation();
      try {
        window.parent.postMessage(
          { type: 'LQ_IFRAME_KEY', code: ev.code, key: ev.key, shiftKey: ev.shiftKey },
          '*'
        );
      } catch {}
    }, true);
    return;
  }

  // 1. Top frame: capture movie title (especially on Kinogo!) and share with nested video iframes
  if (window === window.top) {
    function sendTopMeta() {
      const h1 = document.querySelector('h1')?.textContent?.trim() || '';
      const title = h1 && h1.length >= 2 && h1.length <= 160 ? h1 : document.title;
      chrome.runtime.sendMessage({
        type: 'LQ_SET_PAGE_META',
        title: title || '',
        url: location.href,
      }).catch?.(() => {});
    }
    sendTopMeta();
    setTimeout(sendTopMeta, 1500);
  }

  // Helper: call local LexiQuest API via background Service Worker (avoids HTTPS mixed-content blocks!)
  function lqApi(path, method = 'GET', body = null) {
    return new Promise((resolve, reject) => {
      chrome.runtime.sendMessage({ type: 'LQ_API', path, method, body }, (resp) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
          return;
        }
        if (!resp || !resp.ok) {
          reject(new Error(resp?.error || 'LexiQuest недоступний'));
          return;
        }
        resolve(resp.data);
      });
    });
  }

  function getTopPageMeta() {
    return new Promise((resolve) => {
      chrome.runtime.sendMessage({ type: 'LQ_GET_PAGE_META' }, (resp) => {
        resolve(resp?.meta || { title: document.title || '', url: location.href });
      });
    });
  }

  function esc(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    return h > 0
      ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`
      : `${m}:${String(r).padStart(2, '0')}`;
  }

  // Client-side instant word translation cache & prefetch tracker
  const wordCache = new Map();
  const prefetchedSet = new Set();
  const lineUkCache = new Map();

  function prefetchCuesSlice(cues, startIdx) {
    const text = cues.slice(startIdx, startIdx + 24).map((c) => c.text).join(' ');
    const matches = text.match(/[A-Za-z]+(?:['’-][A-Za-z]+)*/g) || [];
    const batch = [];
    const seen = new Set();
    for (const raw of matches) {
      const low = raw.toLowerCase().replace(/^['’-]+|['’-]+$/g, '');
      if (low.length < 3 || low.length > 28 || seen.has(low) || wordCache.has(low) || prefetchedSet.has(low)) continue;
      seen.add(low);
      batch.push(low);
      if (batch.length >= 40) break;
    }
    if (!batch.length) return;
    batch.forEach((w) => prefetchedSet.add(w));
    lqApi('/api/dictionary/prefetch', 'POST', { words: batch }).then((res) => {
      Object.entries(res?.translations || {}).forEach(([k, val]) => {
        if (val?.translation && !wordCache.has(k)) wordCache.set(k, val);
      });
    }).catch(() => {
      batch.forEach((w) => prefetchedSet.delete(w));
    });
  }

  // ---------------- Video Overlay Controller ----------------

  let activeOverlay = null;

  function findPrimaryVideo() {
    const videos = Array.from(document.querySelectorAll('video'));
    let best = null;
    let bestArea = 0;
    for (const v of videos) {
      const r = v.getBoundingClientRect();
      const area = r.width * r.height;
      if (r.width >= 240 && r.height >= 140 && area > bestArea) {
        best = v;
        bestArea = area;
      }
    }
    return best;
  }

  class VideoSubtitleOverlay {
    constructor(video) {
      this.video = video;
      this.cues = [];
      this.ukCues = [];
      this.movieTitle = '';
      this.subtitleMode = 'peek'; // 'peek' | 'en' | 'dual'
      this.autoPause = true;
      this.pauseOnPeek = false;
      this.syncOffset = 0.0;
      this.currentCueIdx = -1;
      this.lastSpokenIdx = -1;
      this.peekCueIdx = -1;
      this.peekUkVisible = false;
      this.wasPlayingBeforePop = false;
      this.drawerOpen = false;
      this.drawerTab = 'search'; // 'search' | 'file' | 'sync'
      this.lastPrefetchBlock = -1;
      this.toastTimer = null;
      this.activeWatchSec = 0;

      this.mountShadowHost();
      this.bindVideoEvents();
      this.bindHotkeys();
      this.startWatchTracker();
      this.render();
    }

    startWatchTracker() {
      setInterval(() => {
        if (!this.cues.length || !this.video || this.video.paused || this.video.ended) return;
        this.activeWatchSec += 5;
        if (this.activeWatchSec >= 300) {
          this.activeWatchSec -= 300;
          const lbl = this.movieTitle ? `Kinogo: ${this.movieTitle.slice(0, 38)}` : 'Перегляд фільму (Kinogo)';
          lqApi('/api/activity/track', 'POST', { activity_type: 'video', units: 1.0, note: lbl }).catch(() => {});
        }
      }, 5000);
    }

    getMountContainer() {
      const fs = document.fullscreenElement;
      if (fs && fs !== this.video && (fs.contains(this.video) || fs === document.documentElement)) {
        return fs;
      }
      const p = this.video.parentElement;
      if (p && p !== document.body && p !== document.documentElement) {
        const cs = getComputedStyle(p);
        if (cs.position === 'static') {
          p.style.position = 'relative';
        }
        return p;
      }
      return document.body || document.documentElement;
    }

    mountShadowHost() {
      this.host = document.createElement('div');
      this.host.id = 'lq-cinema-host';
      this.host.style.cssText = 'position:absolute; inset:0; pointer-events:none; z-index:2147483640; overflow:visible;';
      this.shadow = this.host.attachShadow({ mode: 'open' });

      this.shadow.innerHTML = `
        <style>
          * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; }
          .lq-root { position: absolute; inset: 0; pointer-events: none; color: #f1f5f9; }
          .lq-pill {
            position: absolute; top: 12px; right: 14px; pointer-events: auto;
            display: flex; align-items: center; gap: 6px;
            background: rgba(15, 19, 32, 0.72); backdrop-filter: blur(8px);
            border: 1px solid rgba(255,255,255,0.16); border-radius: 999px;
            padding: 5px 11px; color: #f8fafc; font-size: 12px; font-weight: 700;
            cursor: pointer; opacity: 0.42; transition: opacity 0.2s, transform 0.15s, background 0.15s;
          }
          .lq-pill:hover, .lq-pill.active { opacity: 1; background: rgba(91, 78, 230, 0.92); transform: scale(1.03); }
          .lq-mini-peek {
            position: absolute; bottom: 64px; left: 50%; transform: translateX(-50%);
            pointer-events: auto; display: flex; align-items: center; gap: 6px;
            background: rgba(15, 19, 32, 0.58); backdrop-filter: blur(6px);
            border: 1px solid rgba(255,255,255,0.15); border-radius: 999px;
            padding: 4px 12px; font-size: 12px; color: #e2e8f0; cursor: pointer;
            opacity: 0.45; transition: opacity 0.18s;
          }
          .lq-mini-peek:hover { opacity: 1; background: rgba(15, 19, 32, 0.9); }

          .lq-sub-wrap {
            position: absolute; bottom: 58px; left: 50%; transform: translateX(-50%);
            max-width: min(860px, 90%); width: max-content; pointer-events: auto;
            display: flex; flex-direction: column; align-items: center; gap: 5px;
            text-align: center;
          }
          .lq-sub-box {
            background: rgba(10, 14, 24, 0.86); backdrop-filter: blur(8px);
            border: 1px solid rgba(255,255,255,0.14); border-radius: 12px;
            padding: 10px 18px; box-shadow: 0 8px 30px rgba(0,0,0,0.5);
            user-select: text;
          }
          .lq-sub-en {
            font-size: clamp(16px, 2.2vw, 24px); font-weight: 700; line-height: 1.38;
            color: #ffffff; text-shadow: 0 1px 3px rgba(0,0,0,0.7);
          }
          .lq-tok {
            cursor: pointer; border-radius: 4px; padding: 0 2px;
            transition: background 0.12s, color 0.12s;
          }
          .lq-tok:hover { background: rgba(124, 92, 255, 0.48); color: #fff; }
          .lq-sub-uk {
            margin-top: 6px; padding-top: 6px; border-top: 1px dashed rgba(255,255,255,0.2);
            font-size: clamp(13px, 1.5vw, 16px); color: #cbd5e1; line-height: 1.35;
          }
          .lq-sub-actions {
            display: flex; gap: 6px; align-items: center; justify-content: center;
            opacity: 0.85;
          }
          .lq-chip-btn {
            background: rgba(15, 19, 32, 0.82); border: 1px solid rgba(255,255,255,0.16);
            color: #e2e8f0; border-radius: 7px; padding: 3px 8px; font-size: 11px;
            font-weight: 600; cursor: pointer;
          }
          .lq-chip-btn:hover { background: #5b4ee6; color: #fff; border-color: #7c6ff7; }

          .lq-popover {
            position: absolute; bottom: 136px; left: 50%; transform: translateX(-50%);
            width: min(360px, 92vw); pointer-events: auto; z-index: 10;
            background: #141928; border: 1px solid #303a56; border-radius: 14px;
            padding: 14px 16px; box-shadow: 0 14px 40px rgba(0,0,0,0.65);
            color: #f1f5f9; text-align: left;
          }
          .lq-pop-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
          .lq-pop-word { font-size: 17px; font-weight: 800; color: #fff; }
          .lq-pop-tr { font-size: 16px; font-weight: 700; color: #a78bfa; margin: 7px 0 4px; }
          .lq-pop-sub { font-size: 12px; color: #94a3b8; line-height: 1.4; margin-bottom: 8px; }
          .lq-pop-btns { display: flex; gap: 7px; margin-top: 8px; }

          .lq-drawer {
            position: absolute; top: 48px; right: 14px; width: min(390px, 92vw);
            max-height: calc(100% - 76px); overflow-y: auto; pointer-events: auto; z-index: 20;
            background: rgba(16, 20, 34, 0.96); backdrop-filter: blur(12px);
            border: 1px solid #2e3854; border-radius: 14px; padding: 14px;
            box-shadow: 0 16px 46px rgba(0,0,0,0.68); color: #eef2ff; font-size: 12.5px;
          }
          .lq-drawer-hdr {
            display: flex; align-items: center; justify-content: space-between;
            margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid #26304a;
          }
          .lq-tabs { display: flex; gap: 5px; margin-bottom: 10px; }
          .lq-tab {
            flex: 1; background: #1c2338; border: 1px solid #2c3652; color: #cbd5e1;
            border-radius: 8px; padding: 6px 8px; font-size: 11.5px; font-weight: 700; cursor: pointer;
          }
          .lq-tab.active { background: #5b4ee6; color: #fff; border-color: #7c6ff7; }
          .lq-inp {
            width: 100%; background: #101524; border: 1px solid #2e3854; border-radius: 8px;
            padding: 7px 10px; color: #fff; font-size: 12.5px; outline: none;
          }
          .lq-inp:focus { border-color: #7c6ff7; }
          .lq-btn {
            background: #5b4ee6; color: #fff; border: 0; border-radius: 8px;
            padding: 7px 11px; font-size: 12px; font-weight: 700; cursor: pointer;
          }
          .lq-btn:hover { background: #4c3fd8; }
          .lq-btn:disabled { opacity: 0.55; cursor: default; }
          .lq-btn-sec { background: #1e263d; color: #e2e8f0; border: 1px solid #303b59; }
          .lq-btn-sec:hover { background: #293352; }
          .lq-btn-ok { background: #059669; }
          .lq-list { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; max-height: 240px; overflow-y: auto; }
          .lq-item {
            display: flex; align-items: center; justify-content: space-between; gap: 8px;
            padding: 7px 9px; border-radius: 9px; background: #192036;
            border: 1px solid #27314e; cursor: pointer; text-align: left; color: #f1f5f9;
          }
          .lq-item:hover { border-color: #7c6ff7; background: #202845; }
          .lq-toast {
            position: absolute; top: 52px; left: 50%; transform: translateX(-50%);
            background: rgba(15, 20, 34, 0.92); border: 1px solid #5b4ee6; color: #fff;
            padding: 6px 14px; border-radius: 999px; font-size: 12.5px; font-weight: 700;
            pointer-events: none; z-index: 30;
          }
          .lq-x {
            background: transparent; border: 0; color: #94a3b8; cursor: pointer;
            font-size: 15px; padding: 2px 5px; border-radius: 6px;
          }
          .lq-x:hover { color: #fff; background: rgba(255,255,255,0.1); }
          .lq-row { display: flex; gap: 6px; align-items: center; }
        </style>
        <div class="lq-root" id="lq-root">
          <button class="lq-pill" id="lq-toggle-drawer" title="LexiQuest Субтитри">🎬 LQ</button>
          <div id="lq-sub-slot"></div>
          <div id="lq-pop-slot"></div>
          <div id="lq-drawer-slot"></div>
          <div id="lq-toast-slot"></div>
        </div>
      `;

      const container = this.getMountContainer();
      container.appendChild(this.host);

      this.shadow.getElementById('lq-toggle-drawer').addEventListener('click', (e) => {
        e.stopPropagation();
        this.drawerOpen = !this.drawerOpen;
        this.renderDrawer();
      });

      // Keep overlay visible when entering/leaving Fullscreen on Kinogo!
      document.addEventListener('fullscreenchange', () => {
        const target = this.getMountContainer();
        if (this.host.parentElement !== target) {
          target.appendChild(this.host);
        }
      });
    }

    toast(text) {
      const slot = this.shadow.getElementById('lq-toast-slot');
      if (!slot) return;
      slot.innerHTML = `<div class="lq-toast">${esc(text)}</div>`;
      clearTimeout(this.toastTimer);
      this.toastTimer = setTimeout(() => { slot.innerHTML = ''; }, 2400);
    }

    setSubtitles(cues, ukCues = [], title = '', mode = null) {
      this.cues = Array.isArray(cues) ? cues : [];
      this.ukCues = Array.isArray(ukCues) ? ukCues : [];
      if (title) this.movieTitle = title;
      if (mode) this.subtitleMode = mode;
      this.currentCueIdx = -1;
      this.lastSpokenIdx = -1;
      this.peekCueIdx = -1;
      this.peekUkVisible = false;
      this.lastPrefetchBlock = -1;
      this.shadow.getElementById('lq-toggle-drawer').classList.toggle('active', this.cues.length > 0);
      if (this.cues.length) {
        prefetchCuesSlice(this.cues, 0);
        this.toast(`✅ Субтитри підключено (${this.cues.length} реплік) · Натисни S!`);
      }
      this.updateActiveCue(true);
      if (this.drawerOpen) this.renderDrawer();
    }

    findCueAt(tSec) {
      if (!this.cues.length) return -1;
      const t = tSec + this.syncOffset;
      let lo = 0, hi = this.cues.length - 1, ans = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (this.cues[mid].start <= t) { ans = mid; lo = mid + 1; }
        else hi = mid - 1;
      }
      return (ans >= 0 && t <= this.cues[ans].end + 0.15) ? ans : -1;
    }

    findLastSpokenAt(tSec) {
      if (!this.cues.length) return -1;
      const t = tSec + this.syncOffset;
      let lo = 0, hi = this.cues.length - 1, ans = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (this.cues[mid].start <= t + 0.1) { ans = mid; lo = mid + 1; }
        else hi = mid - 1;
      }
      return ans;
    }

    bindVideoEvents() {
      this.video.addEventListener('timeupdate', () => this.updateActiveCue(false));
      this.video.addEventListener('seeked', () => this.updateActiveCue(true));
    }

    updateActiveCue(forceRender = false) {
      if (!this.cues.length) {
        if (forceRender) this.renderSubtitles();
        return;
      }
      const t = Number(this.video.currentTime || 0);
      const idx = this.findCueAt(t);
      const lastIdx = idx >= 0 ? idx : this.findLastSpokenAt(t);

      if (forceRender || idx !== this.currentCueIdx || lastIdx !== this.lastSpokenIdx) {
        const cueChanged = idx !== this.currentCueIdx && idx >= 0;
        this.currentCueIdx = idx;
        this.lastSpokenIdx = lastIdx;
        if (this.subtitleMode === 'peek' && cueChanged && this.peekCueIdx >= 0 && this.peekCueIdx !== idx) {
          this.peekCueIdx = -1;
          this.peekUkVisible = false;
        }
        if (cueChanged && this.subtitleMode !== 'dual') {
          this.peekUkVisible = false;
        }
        if (idx >= 0) {
          const blk = Math.floor(idx / 18);
          if (blk !== this.lastPrefetchBlock) {
            this.lastPrefetchBlock = blk;
            prefetchCuesSlice(this.cues, blk * 18);
          }
        }
        this.renderSubtitles();
      }
    }

    triggerPeek(forcePause = false) {
      if (!this.cues.length) {
        this.drawerOpen = true;
        this.renderDrawer();
        return;
      }
      const idx = this.currentCueIdx >= 0 ? this.currentCueIdx : this.lastSpokenIdx;
      if (idx < 0) return;
      if (this.subtitleMode === 'peek' && this.peekCueIdx === idx && !forcePause) {
        this.peekCueIdx = -1;
        this.peekUkVisible = false;
      } else {
        this.peekCueIdx = idx;
        if (forcePause || this.pauseOnPeek) {
          try { this.video.pause(); } catch {}
        }
      }
      this.renderSubtitles();
    }

    toggleUkLine() {
      if (!this.cues.length) return;
      if (this.subtitleMode === 'peek' && this.peekCueIdx < 0) {
        const idx = this.currentCueIdx >= 0 ? this.currentCueIdx : this.lastSpokenIdx;
        if (idx >= 0) this.peekCueIdx = idx;
      }
      this.peekUkVisible = !this.peekUkVisible;
      this.renderSubtitles();
    }

    seekCue(idx) {
      if (idx < 0 || idx >= this.cues.length) return;
      this.video.currentTime = Math.max(0, this.cues[idx].start - this.syncOffset + 0.02);
      if (this.subtitleMode === 'peek' && this.peekCueIdx >= 0) {
        this.peekCueIdx = idx;
      }
      if (this.subtitleMode !== 'dual') {
        this.peekUkVisible = false;
      }
      this.updateActiveCue(true);
    }

    adjustSync(delta) {
      this.syncOffset = Math.round((this.syncOffset + delta) * 100) / 100;
      this.toast(`Синхронізація субтитрів: ${this.syncOffset >= 0 ? '+' : ''}${this.syncOffset.toFixed(2)}с`);
      this.updateActiveCue(true);
      if (this.drawerOpen && this.drawerTab === 'sync') this.renderDrawer();
    }

    bindHotkeys() {
      if (this._keyHandler) {
        window.removeEventListener('keydown', this._keyHandler, true);
      }
      this._keyHandler = (ev) => {
        if (!this.cues.length) return;
        const path = ev.composedPath ? ev.composedPath() : [ev.target];
        const firstEl = path[0];
        if (firstEl && (firstEl.tagName === 'INPUT' || firstEl.tagName === 'TEXTAREA' || firstEl.tagName === 'SELECT' || firstEl.isContentEditable)) {
          return;
        }
        if (ev.ctrlKey || ev.altKey || ev.metaKey) return;

        const code = ev.code || '';
        const k = (ev.key || '').toLowerCase();
        if (ev.shiftKey && (code === 'ArrowLeft' || ev.key === 'ArrowLeft')) {
          ev.preventDefault(); ev.stopPropagation();
          this.adjustSync(-0.25);
        } else if (ev.shiftKey && (code === 'ArrowRight' || ev.key === 'ArrowRight')) {
          ev.preventDefault(); ev.stopPropagation();
          this.adjustSync(0.25);
        } else if (code === 'KeyS' || k === 's' || k === 'і' || k === 'ы') {
          ev.preventDefault(); ev.stopPropagation();
          this.triggerPeek(false);
        } else if (code === 'KeyU' || k === 'u' || k === 'г') {
          ev.preventDefault(); ev.stopPropagation();
          this.toggleUkLine();
        } else if (code === 'KeyR' || k === 'r' || k === 'к') {
          ev.preventDefault(); ev.stopPropagation();
          const cur = this.currentCueIdx >= 0 ? this.currentCueIdx : this.lastSpokenIdx;
          if (cur >= 0) this.seekCue(cur);
        } else if (code === 'KeyA' || k === 'a' || k === 'ф') {
          ev.preventDefault(); ev.stopPropagation();
          const cur = this.currentCueIdx >= 0 ? this.currentCueIdx : this.lastSpokenIdx;
          if (cur > 0) this.seekCue(cur - 1);
        } else if (code === 'KeyD' || k === 'd' || k === 'в') {
          ev.preventDefault(); ev.stopPropagation();
          const cur = this.currentCueIdx >= 0 ? this.currentCueIdx : this.lastSpokenIdx;
          if (cur >= 0 && cur < this.cues.length - 1) this.seekCue(cur + 1);
        } else if (code === 'Space' || ev.key === ' ') {
          // Ensure Space toggles play/pause reliably even when focus is on our subtitle overlay!
          const inOverlay = path.some((n) => n === this.host);
          if (inOverlay) {
            ev.preventDefault(); ev.stopPropagation();
            if (this.video.paused) this.video.play().catch(() => {});
            else this.video.pause();
          }
        } else if (code === 'BracketLeft' || ev.key === '[' || k === 'х') {
          ev.preventDefault(); ev.stopPropagation();
          const r = Math.max(0.5, Math.round((this.video.playbackRate - 0.15) * 100) / 100);
          this.video.playbackRate = r;
          this.toast(`Швидкість: ${r}x`);
        } else if (code === 'BracketRight' || ev.key === ']' || k === 'ї' || k === 'ъ') {
          ev.preventDefault(); ev.stopPropagation();
          const r = Math.min(2.0, Math.round((this.video.playbackRate + 0.15) * 100) / 100);
          this.video.playbackRate = r;
          this.toast(`Швидкість: ${r}x`);
        } else if (code === 'Escape' || ev.key === 'Escape') {
          this.closePopover();
        }
      };
      window.addEventListener('keydown', this._keyHandler, true);
    }

    destroy() {
      if (this._keyHandler) {
        window.removeEventListener('keydown', this._keyHandler, true);
        this._keyHandler = null;
      }
      if (this.host) {
        try { this.host.remove(); } catch {}
      }
    }

    tokenize(text) {
      const src = String(text || '');
      const re = /([A-Za-z]+(?:['’-][A-Za-z]+)*)/g;
      let out = '', last = 0, m;
      while ((m = re.exec(src)) !== null) {
        if (m.index > last) out += esc(src.slice(last, m.index));
        out += `<span class="lq-tok" data-word="${esc(m[0])}">${esc(m[0])}</span>`;
        last = re.lastIndex;
      }
      if (last < src.length) out += esc(src.slice(last));
      return out;
    }

    findUkForCue(cue) {
      if (!this.ukCues.length || !cue) return '';
      const mid = (cue.start + cue.end) / 2;
      const found = this.ukCues.find((u) => u.start <= mid + 0.8 && u.end >= mid - 0.8);
      return found ? found.text : '';
    }

    renderSubtitles() {
      const slot = this.shadow.getElementById('lq-sub-slot');
      if (!slot) return;
      if (!this.cues.length) {
        slot.innerHTML = '';
        return;
      }

      const isPeek = this.subtitleMode === 'peek';
      const displayIdx = this.currentCueIdx >= 0 ? this.currentCueIdx : this.lastSpokenIdx;
      const revealed = !isPeek || (this.peekCueIdx >= 0 && (this.peekCueIdx === displayIdx || this.currentCueIdx === -1));
      const shownIdx = isPeek ? this.peekCueIdx : displayIdx;
      const cue = shownIdx >= 0 ? this.cues[shownIdx] : null;

      if (isPeek && !revealed) {
        slot.innerHTML = `
          <button class="lq-mini-peek" id="lq-btn-peek" title="Натисни S, щоб показати репліку">
            👁 Показати субтитр (S)
          </button>
        `;
        slot.querySelector('#lq-btn-peek').addEventListener('click', (e) => {
          e.stopPropagation();
          this.triggerPeek(false);
        });
        return;
      }

      if (!cue) {
        slot.innerHTML = '';
        return;
      }

      const showUk = this.subtitleMode === 'dual' || this.peekUkVisible;
      const ukKey = cue.text.toLowerCase();
      const cachedUk = showUk ? (lineUkCache.get(ukKey) || this.findUkForCue(cue)) : '';

      slot.innerHTML = `
        <div class="lq-sub-wrap" id="lq-sub-wrap">
          <div class="lq-sub-box" id="lq-sub-box">
            <div class="lq-sub-en">${this.tokenize(cue.text)}</div>
            ${showUk ? `<div class="lq-sub-uk" id="lq-sub-uk">${cachedUk ? esc(cachedUk) : '...'}</div>` : ''}
          </div>
          <div class="lq-sub-actions">
            <button class="lq-chip-btn" id="lq-act-prev" title="Попередня (A)">⏮</button>
            <button class="lq-chip-btn" id="lq-act-rep" title="Повторити (R)">🔁</button>
            <button class="lq-chip-btn" id="lq-act-uk" title="Переклад репліки (U)">🇺🇦 U</button>
            ${isPeek ? `<button class="lq-chip-btn" id="lq-act-hide" title="Сховати (S)">🙈 S</button>` : ''}
          </div>
        </div>
      `;

      slot.querySelector('#lq-act-prev')?.addEventListener('click', (e) => { e.stopPropagation(); if (shownIdx > 0) this.seekCue(shownIdx - 1); });
      slot.querySelector('#lq-act-rep')?.addEventListener('click', (e) => { e.stopPropagation(); this.seekCue(shownIdx); });
      slot.querySelector('#lq-act-uk')?.addEventListener('click', (e) => { e.stopPropagation(); this.toggleUkLine(); });
      slot.querySelector('#lq-act-hide')?.addEventListener('click', (e) => { e.stopPropagation(); this.peekCueIdx = -1; this.peekUkVisible = false; this.renderSubtitles(); });

      // Handle word click AND drag-selection of phrases!
      const subBox = slot.querySelector('#lq-sub-box');
      subBox.addEventListener('mousedown', (e) => e.stopPropagation());
      subBox.addEventListener('click', (e) => e.stopPropagation());
      subBox.addEventListener('mouseup', (e) => {
        e.stopPropagation();
        const sel = (this.shadow.getSelection ? this.shadow.getSelection() : window.getSelection());
        const selStr = sel ? sel.toString().replace(/\s+/g, ' ').trim() : '';
        if (selStr && selStr.split(/\s+/).length >= 2 && selStr.length <= 100 && /[A-Za-z]/.test(selStr)) {
          this.openWordPopover(selStr, cue.text);
          return;
        }
        const tok = e.target.closest?.('.lq-tok');
        if (tok && tok.dataset.word) {
          this.openWordPopover(tok.dataset.word, cue.text);
        }
      });

      if (showUk && !cachedUk) {
        lqApi('/api/cinema/translate-line', 'POST', { text: cue.text }).then((res) => {
          if (res?.uk) {
            lineUkCache.set(ukKey, res.uk);
            const ukEl = this.shadow.getElementById('lq-sub-uk');
            if (ukEl) ukEl.textContent = res.uk;
          }
        }).catch(() => {});
      }
    }

    closePopover() {
      const slot = this.shadow.getElementById('lq-pop-slot');
      if (slot && slot.innerHTML) {
        slot.innerHTML = '';
        if (this.autoPause && this.wasPlayingBeforePop) {
          this.wasPlayingBeforePop = false;
          try { this.video.play(); } catch {}
        }
      }
    }

    async openWordPopover(text, contextSentence) {
      const clean = String(text || '').replace(/\s+/g, ' ').trim();
      if (!clean) return;

      if (this.autoPause && !this.video.paused) {
        this.wasPlayingBeforePop = true;
        try { this.video.pause(); } catch {}
      }

      const slot = this.shadow.getElementById('lq-pop-slot');
      const renderCard = (res) => {
        const alts = (res.alt_translations || []).filter((a) => a && a !== res.translation).slice(0, 3);
        const saved = Boolean(res.in_vocabulary);
        slot.innerHTML = `
          <div class="lq-popover" id="lq-pop-box">
            <div class="lq-pop-top">
              <div>
                <div class="lq-pop-word">${esc(res.text || clean)}</div>
                ${res.phonetic || (res.part_of_speech && res.part_of_speech !== 'word')
                  ? `<div style="font-size:11.5px; color:#94a3b8;">${esc(res.phonetic || '')} ${res.part_of_speech && res.part_of_speech !== 'word' ? `· ${esc(res.part_of_speech)}` : ''}</div>`
                  : ''}
              </div>
              <button class="lq-x" id="lq-pop-close">✕</button>
            </div>
            <div class="lq-pop-tr">${esc(res.translation || 'Переклад не знайдено')}</div>
            ${alts.length ? `<div class="lq-pop-sub">Також: ${esc(alts.join(', '))}</div>` : ''}
            ${res.definition_en ? `<div class="lq-pop-sub">${esc(res.definition_en)}</div>` : ''}
            <div class="lq-pop-btns">
              <button class="lq-btn lq-btn-sec" id="lq-pop-speak" title="Озвучити">🔊</button>
              <button class="lq-btn ${saved ? 'lq-btn-ok' : ''}" id="lq-pop-save" style="flex:1;" ${saved ? 'disabled' : ''}>
                ${saved ? '✓ Вже у словнику' : '+ У словник LexiQuest'}
              </button>
            </div>
          </div>
        `;
        const box = slot.querySelector('#lq-pop-box');
        box.addEventListener('click', (e) => e.stopPropagation());
        box.addEventListener('mousedown', (e) => e.stopPropagation());
        slot.querySelector('#lq-pop-close').addEventListener('click', () => this.closePopover());
        slot.querySelector('#lq-pop-speak').addEventListener('click', () => {
          try {
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance(res.text || clean);
            u.lang = 'en-US';
            window.speechSynthesis.speak(u);
          } catch {}
        });
        const saveBtn = slot.querySelector('#lq-pop-save');
        saveBtn?.addEventListener('click', async () => {
          saveBtn.disabled = true;
          saveBtn.textContent = '⏳ Зберігаємо...';
          try {
            const cat = this.movieTitle ? `Фільм: ${this.movieTitle.slice(0, 26)}` : 'Кіно (Kinogo)';
            await lqApi('/api/reader/quick-save', 'POST', {
              text: res.text || clean,
              translation: res.translation || '',
              context_sentence: contextSentence || '',
              category: cat,
            });
            saveBtn.className = 'lq-btn lq-btn-ok';
            saveBtn.textContent = '✓ Додано у словник!';
            wordCache.set(clean.toLowerCase(), { ...res, in_vocabulary: true });
            this.toast(`✨ «${res.text || clean}» додано в LexiQuest!`);
          } catch (err) {
            saveBtn.disabled = false;
            saveBtn.textContent = '+ У словник LexiQuest';
            this.toast(`⚠️ ${err.message}`);
          }
        });
      };

      const lowKey = clean.toLowerCase();
      if (wordCache.has(lowKey)) {
        renderCard(wordCache.get(lowKey));
        return;
      }

      slot.innerHTML = `
        <div class="lq-popover" id="lq-pop-box">
          <div class="lq-pop-top">
            <div class="lq-pop-word">${esc(clean)}</div>
            <button class="lq-x" id="lq-pop-close">✕</button>
          </div>
          <div style="padding:10px 0; color:#94a3b8;">⏳ Перекладаємо...</div>
        </div>
      `;
      slot.querySelector('#lq-pop-close').addEventListener('click', () => this.closePopover());

      try {
        const res = await lqApi('/api/reader/lookup', 'POST', {
          text: clean,
          context_sentence: contextSentence || '',
        });
        if (res?.translation) wordCache.set(lowKey, res);
        renderCard(res);
      } catch (err) {
        slot.innerHTML = `
          <div class="lq-popover">
            <div class="lq-pop-top">
              <div class="lq-pop-word">${esc(clean)}</div>
              <button class="lq-x" id="lq-pop-close">✕</button>
            </div>
            <div style="color:#fda4af; padding-top:8px;">⚠️ ${esc(err.message)}</div>
          </div>
        `;
        slot.querySelector('#lq-pop-close').addEventListener('click', () => this.closePopover());
      }
    }

    async renderDrawer() {
      const slot = this.shadow.getElementById('lq-drawer-slot');
      if (!slot) return;
      if (!this.drawerOpen) {
        slot.innerHTML = '';
        return;
      }

      const meta = await getTopPageMeta();
      const defaultQuery = this.movieTitle || meta.title || '';

      slot.innerHTML = `
        <div class="lq-drawer" id="lq-drawer-box">
          <div class="lq-drawer-hdr">
            <strong>🎬 LexiQuest — Субтитри</strong>
            <button class="lq-x" id="lq-dr-close">✕</button>
          </div>

          <div class="lq-tabs">
            <button class="lq-tab ${this.drawerTab === 'search' ? 'active' : ''}" data-tab="search">🔍 Пошук</button>
            <button class="lq-tab ${this.drawerTab === 'file' ? 'active' : ''}" data-tab="file">📂 Файл .SRT</button>
            <button class="lq-tab ${this.drawerTab === 'sync' ? 'active' : ''}" data-tab="sync">⚙️ Режим / Синхр.</button>
          </div>

          <div id="lq-dr-body"></div>
        </div>
      `;

      const box = slot.querySelector('#lq-drawer-box');
      box.addEventListener('click', (e) => e.stopPropagation());
      box.addEventListener('mousedown', (e) => e.stopPropagation());
      box.addEventListener('keydown', (e) => e.stopPropagation());

      slot.querySelector('#lq-dr-close').addEventListener('click', () => {
        this.drawerOpen = false;
        this.renderDrawer();
      });
      slot.querySelectorAll('[data-tab]').forEach((b) => {
        b.addEventListener('click', () => {
          this.drawerTab = b.dataset.tab;
          this.renderDrawer();
        });
      });

      const body = slot.querySelector('#lq-dr-body');

      if (this.drawerTab === 'search') {
        body.innerHTML = `
          <div style="color:#94a3b8; font-size:11.5px; margin-bottom:7px;">
            Введи назву фільму або серіалу (можна українською, російською або англійською):
          </div>
          <div class="lq-row">
            <input class="lq-inp" id="lq-q" value="${esc(defaultQuery)}" placeholder="Наприклад: Inception або Начало..." />
            <button class="lq-btn" id="lq-btn-search">Шукати</button>
          </div>
          <div id="lq-search-res" style="margin-top:8px;"></div>
        `;

        const runSearch = async () => {
          const q = body.querySelector('#lq-q').value.trim();
          const resBox = body.querySelector('#lq-search-res');
          if (!q) return;
          resBox.innerHTML = `<div style="color:#94a3b8; padding:8px 0;">⏳ Шукаємо на IMDb / OpenSubtitles...</div>`;
          try {
            const data = await lqApi(`/api/subtitles/search-titles?q=${encodeURIComponent(q)}`);
            const items = data.results || [];
            if (!items.length) {
              resBox.innerHTML = `<div style="color:#fda4af;">Нічого не знайдено. Спробуй ввести англійську назву фільму!</div>`;
              return;
            }
            resBox.innerHTML = `
              ${data.translated_query ? `<div style="font-size:11px; color:#94a3b8; margin-bottom:5px;">Пошук англійською: <strong>${esc(data.translated_query)}</strong></div>` : ''}
              <div class="lq-list">
                ${items.map((it) => `
                  <button class="lq-item" data-imdb="${esc(it.imdb_id)}" data-kind="${esc(it.kind)}" data-title="${esc(it.title)}">
                    <div>
                      <div style="font-weight:700;">${esc(it.title)} ${it.year ? `(${esc(it.year)})` : ''}</div>
                      <div style="font-size:11px; color:#94a3b8;">${it.kind === 'series' ? '📺 Серіал' : '🎬 Фільм'} ${it.stars ? `· ${esc(it.stars.slice(0, 38))}` : ''}</div>
                    </div>
                    <span>→</span>
                  </button>
                `).join('')}
              </div>
            `;
            resBox.querySelectorAll('[data-imdb]').forEach((btn) => {
              btn.addEventListener('click', () => this.openTracksPicker(resBox, btn.dataset.imdb, btn.dataset.kind, btn.dataset.title));
            });
          } catch (err) {
            resBox.innerHTML = `<div style="color:#fda4af;">⚠️ ${esc(err.message)}</div>`;
          }
        };

        body.querySelector('#lq-btn-search').addEventListener('click', runSearch);
        body.querySelector('#lq-q').addEventListener('keydown', (e) => { if (e.key === 'Enter') runSearch(); });
        if (defaultQuery) runSearch();
      } else if (this.drawerTab === 'file') {
        body.innerHTML = `
          <div style="color:#94a3b8; font-size:12px; margin-bottom:10px; line-height:1.45;">
            Завантаж будь-який файл субтитрів <strong>.srt</strong> або <strong>.vtt</strong> прямо з комп'ютера поверх цього фільму:
          </div>
          <input type="file" id="lq-srt-file" accept=".srt,.vtt,.txt" style="width:100%; color:#cbd5e1; margin-bottom:10px;" />
          <div id="lq-file-status" style="font-size:12px; color:#94a3b8;"></div>
        `;
        body.querySelector('#lq-srt-file').addEventListener('change', async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          const st = body.querySelector('#lq-file-status');
          st.textContent = '⏳ Читаємо субтитри...';
          try {
            const txt = await f.text();
            const parsed = await lqApi('/api/subtitles/fetch', 'POST', { raw_text: txt });
            if (!parsed.cues?.length) {
              st.textContent = '⚠️ Не вдалося розпізнати таймкоди у цьому файлі.';
              return;
            }
            this.setSubtitles(parsed.cues, [], f.name.replace(/\.(srt|vtt)$/i, ''), this.subtitleMode);
            this.drawerOpen = false;
            this.renderDrawer();
          } catch (err) {
            st.textContent = `⚠️ ${err.message}`;
          }
        });
      } else {
        body.innerHTML = `
          <div style="margin-bottom:10px;">
            <div style="font-weight:700; margin-bottom:5px;">Режим субтитрів:</div>
            <div class="lq-row">
              <button class="lq-tab ${this.subtitleMode === 'peek' ? 'active' : ''}" data-sm="peek">👁 На слух (S)</button>
              <button class="lq-tab ${this.subtitleMode === 'en' ? 'active' : ''}" data-sm="en">💬 EN</button>
              <button class="lq-tab ${this.subtitleMode === 'dual' ? 'active' : ''}" data-sm="dual">🇺🇦 EN+UK</button>
            </div>
          </div>

          <div style="display:flex; flex-direction:column; gap:6px; margin-bottom:12px;">
            <label style="display:flex; align-items:center; gap:7px; cursor:pointer;">
              <input type="checkbox" id="lq-opt-ap" ${this.autoPause ? 'checked' : ''} />
              <span>Автопауза при кліку на слово</span>
            </label>
            <label style="display:flex; align-items:center; gap:7px; cursor:pointer;">
              <input type="checkbox" id="lq-opt-pp" ${this.pauseOnPeek ? 'checked' : ''} />
              <span>Ставити на паузу при натисканні S</span>
            </label>
          </div>

          <div style="margin-bottom:10px; padding-top:8px; border-top:1px solid #26304a;">
            <div style="font-weight:700; margin-bottom:5px;">
              ⏱ Синхронізація для Kinogo: <span style="color:#a78bfa;">${this.syncOffset >= 0 ? '+' : ''}${this.syncOffset.toFixed(2)}с</span>
            </div>
            <div class="lq-row" style="margin-bottom:8px;">
              <button class="lq-btn lq-btn-sec" data-sd="-2">-2с</button>
              <button class="lq-btn lq-btn-sec" data-sd="-0.5">-0.5с</button>
              <button class="lq-btn lq-btn-sec" data-sd="0">0с</button>
              <button class="lq-btn lq-btn-sec" data-sd="0.5">+0.5с</button>
              <button class="lq-btn lq-btn-sec" data-sd="2">+2с</button>
            </div>
            ${this.cues.length ? `
              <div style="font-size:11.5px; color:#94a3b8; margin-bottom:5px;">
                🎯 Якщо субтитри сильно відстають/поспішають (через рекламу на Kinogo) — введи слово з фрази, яку щойно почув, і натисни «Це зараз!»:
              </div>
              <input class="lq-inp" id="lq-sync-find" placeholder="Пошук репліки (напр. hello, wait, money)..." />
              <div class="lq-list" id="lq-sync-hits" style="max-height:130px;"></div>
            ` : '<div style="font-size:11.5px; color:#94a3b8;">Спочатку завантаж субтитри у вкладці «Пошук» або «Файл .SRT».</div>'}
          </div>
        `;

        body.querySelectorAll('[data-sm]').forEach((b) => {
          b.addEventListener('click', () => {
            this.subtitleMode = b.dataset.sm;
            this.peekCueIdx = -1;
            this.renderSubtitles();
            this.renderDrawer();
          });
        });
        body.querySelector('#lq-opt-ap').addEventListener('change', (e) => { this.autoPause = e.target.checked; });
        body.querySelector('#lq-opt-pp').addEventListener('change', (e) => { this.pauseOnPeek = e.target.checked; });
        body.querySelectorAll('[data-sd]').forEach((b) => {
          b.addEventListener('click', () => {
            const v = Number(b.dataset.sd);
            if (v === 0) { this.syncOffset = 0; this.toast('Синхронізація: 0.00с'); this.updateActiveCue(true); this.renderDrawer(); }
            else this.adjustSync(v);
          });
        });

        const syncInp = body.querySelector('#lq-sync-find');
        const syncHits = body.querySelector('#lq-sync-hits');
        syncInp?.addEventListener('input', () => {
          const q = syncInp.value.trim().toLowerCase();
          if (q.length < 2) { syncHits.innerHTML = ''; return; }
          const hits = this.cues.filter((c) => c.text.toLowerCase().includes(q)).slice(0, 12);
          syncHits.innerHTML = hits.map((c) => `
            <div class="lq-item">
              <div style="font-size:11.5px;"><strong>${fmtTime(c.start)}</strong> · ${esc(c.text.slice(0, 56))}</div>
              <button class="lq-btn" data-snap="${c.start}" style="padding:4px 7px; font-size:11px; flex-shrink:0;">🎯 Це зараз!</button>
            </div>
          `).join('');
          syncHits.querySelectorAll('[data-snap]').forEach((btn) => {
            btn.addEventListener('click', () => {
              const cueStart = Number(btn.dataset.snap);
              const curVid = Number(this.video.currentTime || 0);
              this.syncOffset = Math.round((cueStart - curVid) * 100) / 100;
              this.toast(`🎯 Синхронізовано! Зсув: ${this.syncOffset >= 0 ? '+' : ''}${this.syncOffset.toFixed(2)}с`);
              this.updateActiveCue(true);
              this.renderDrawer();
            });
          });
        });
      }
    }

    async openTracksPicker(resBox, imdbId, kind, title) {
      let season = 1;
      let episode = 1;

      const loadTracks = async () => {
        resBox.innerHTML = `
          <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
            <strong>${esc(title)}</strong>
            <button class="lq-btn lq-btn-sec" id="lq-tr-back" style="padding:4px 8px; font-size:11px;">← Назад</button>
          </div>
          ${kind === 'series' ? `
            <div class="lq-row" style="margin-bottom:8px;">
              <label style="font-size:11.5px;">Сезон:</label>
              <input class="lq-inp" id="lq-s" type="number" min="1" value="${season}" style="width:62px;" />
              <label style="font-size:11.5px;">Серія:</label>
              <input class="lq-inp" id="lq-e" type="number" min="1" value="${episode}" style="width:62px;" />
              <button class="lq-btn" id="lq-se-go" style="padding:6px 10px;">OK</button>
            </div>
          ` : ''}
          <div id="lq-tracks-list" style="color:#94a3b8;">⏳ Завантажуємо доріжки субтитрів...</div>
        `;

        resBox.querySelector('#lq-tr-back').addEventListener('click', () => this.renderDrawer());
        if (kind === 'series') {
          resBox.querySelector('#lq-se-go').addEventListener('click', () => {
            season = Math.max(1, Number(resBox.querySelector('#lq-s').value || 1));
            episode = Math.max(1, Number(resBox.querySelector('#lq-e').value || 1));
            loadTracks();
          });
        }

        const listSlot = resBox.querySelector('#lq-tracks-list');
        try {
          const data = await lqApi(`/api/subtitles/tracks?imdb_id=${encodeURIComponent(imdbId)}&kind=${kind}&season=${season}&episode=${episode}`);
          const en = data.en || [];
          const uk = data.uk || [];
          if (!en.length) {
            listSlot.innerHTML = `<div style="color:#fda4af;">Англійських субтитрів для цього епізоду не знайдено на OpenSubtitles. Можеш завантажити свій .srt у вкладці «Файл .SRT».</div>`;
            return;
          }
          listSlot.innerHTML = `
            <div style="font-size:11.5px; color:#94a3b8; margin-bottom:5px;">
              Обери англійську доріжку (якщо не підійде таймінг — спробуй #2 або налаштуй зсув у «Синхр.»):
            </div>
            <div class="lq-list">
              ${en.map((t, i) => `
                <button class="lq-item" data-sub-url="${esc(t.url)}">
                  <span>🇬🇧 English субтитри #${i + 1}</span>
                  <span style="color:#a78bfa; font-weight:700;">Підключити</span>
                </button>
              `).join('')}
            </div>
            ${uk.length ? `<div style="font-size:11px; color:#6ee7b7; margin-top:6px;">🇺🇦 Знайдено також українську доріжку — підключимо автоматично для клавіші U!</div>` : ''}
          `;

          listSlot.querySelectorAll('[data-sub-url]').forEach((btn) => {
            btn.addEventListener('click', async () => {
              btn.disabled = true;
              btn.innerHTML = `<span>⏳ Завантажуємо субтитри...</span>`;
              try {
                const enRes = await lqApi('/api/subtitles/fetch', 'POST', { url: btn.dataset.subUrl });
                let ukCues = [];
                if (uk[0]?.url) {
                  try {
                    const ukRes = await lqApi('/api/subtitles/fetch', 'POST', { url: uk[0].url });
                    ukCues = ukRes.cues || [];
                  } catch {}
                }
                this.setSubtitles(enRes.cues || [], ukCues, title, this.subtitleMode);
                this.drawerOpen = false;
                this.renderDrawer();
              } catch (err) {
                btn.disabled = false;
                btn.innerHTML = `<span>⚠️ Помилка: ${esc(err.message)}</span>`;
              }
            });
          });
        } catch (err) {
          listSlot.innerHTML = `<div style="color:#fda4af;">⚠️ ${esc(err.message)}</div>`;
        }
      };

      loadTracks();
    }

    render() {
      this.renderSubtitles();
      this.renderDrawer();
    }
  }

  function ensureAttached(forceOnYouTube = false) {
    // On youtube.com watch pages, users use the 1-click "Відкрити в LexiQuest із субтитрами" button
    // rather than Kinogo's OpenSubtitles overlay, so don't clutter YouTube's player unless explicitly requested.
    if (isYtHost && !forceOnYouTube && !activeOverlay) return;
    const vid = findPrimaryVideo();
    if (!vid) return;
    if (activeOverlay && activeOverlay.video === vid && document.contains(activeOverlay.host)) {
      return;
    }
    if (activeOverlay) {
      try { activeOverlay.destroy(); } catch {}
    }
    activeOverlay = new VideoSubtitleOverlay(vid);
  }

  // Watch for dynamic HTML5 <video> players (Kinogo embeds load players asynchronously!)
  ensureAttached(false);
  const observer = new MutationObserver(() => ensureAttached(false));
  observer.observe(document.documentElement, { childList: true, subtree: true });
  setInterval(() => ensureAttached(false), 2000);

  chrome.runtime.onMessage.addListener((msg) => {
    if (!msg || !msg.type) return;
    if (msg.type === 'LQ_OPEN_DRAWER') {
      ensureAttached(true);
      if (activeOverlay) {
        activeOverlay.drawerOpen = true;
        activeOverlay.renderDrawer();
      }
    } else if (msg.type === 'LQ_LOAD_CUES') {
      ensureAttached(true);
      if (activeOverlay) {
        activeOverlay.setSubtitles(msg.cues || [], msg.ukCues || [], msg.movieTitle || '', msg.subtitleMode || 'peek');
      }
    }
  });
})();
