/**
 * YouTube Interactive Cinema ("YouTube-Кіно"):
 * - Watch any YouTube video with interactive clickable subtitles & phrase selection
 * - 3 Subtitle Modes:
 *     1) "peek" (На слух): subtitles hidden until you press S / click 👁 to reveal the current/last cue!
 *     2) "en"   (Завжди EN): always show clickable English subtitles
 *     3) "dual" (EN + UK): English subtitles + Ukrainian line translation
 * - Auto-pause when clicking a word / selecting a phrase, auto-resume on popover close
 * - Hotkeys: A (prev cue), R (repeat cue), D (next cue), S (peek/toggle), U (UK line), Space (play/pause), [ ] (speed), Shift+←/→ (sync)
 * - Side transcript panel with search, spoiler blur option, and 1-click timestamp jump
 * - 1-click "+ У словник" saves exact movie/video quote as Example #1 (instant save + background enrichment!)
 */

import { api } from '../api.js';
import { sfx } from '../audio.js';
import { attachInteractiveText, closeInteractivePopover, prefetchTextWords, renderInteractiveText } from '../interactive_text.js';
import { openPreteachModal, renderCoverageBarHtml } from '../preteach_modal.js';
import { esc } from '../utils.js';

let ytApiPromise = null;
let activeYtPlayer = null;
let pollTimer = null;
let cinemaKeyHandler = null;
let cinemaMsgHandler = null;
let progressSaveTimer = null;

export function cleanupCinemaListeners() {
  closeInteractivePopover();
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
  if (progressSaveTimer) {
    clearInterval(progressSaveTimer);
    progressSaveTimer = null;
  }
  if (cinemaKeyHandler) {
    window.removeEventListener('keydown', cinemaKeyHandler, true);
    cinemaKeyHandler = null;
  }
  if (cinemaMsgHandler) {
    window.removeEventListener('message', cinemaMsgHandler);
    cinemaMsgHandler = null;
  }
  if (activeYtPlayer) {
    try { activeYtPlayer.destroy(); } catch {}
    activeYtPlayer = null;
  }
}

function loadYouTubeIframeAPI() {
  if (window.YT && typeof window.YT.Player === 'function') {
    return Promise.resolve(window.YT);
  }
  if (ytApiPromise) return ytApiPromise;
  ytApiPromise = new Promise((resolve) => {
    const prev = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      try { prev?.(); } catch {}
      resolve(window.YT || null);
    };
    const tag = document.createElement('script');
    tag.src = 'https://www.youtube.com/iframe_api';
    tag.async = true;
    tag.onerror = () => resolve(null);
    document.head.appendChild(tag);
    setTimeout(() => resolve(window.YT || null), 8000);
  });
  return ytApiPromise;
}

function formatTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  return `${m}:${String(r).padStart(2, '0')}`;
}

function loadCinemaPrefs() {
  try {
    return {
      subtitleMode: 'peek', // 'peek' | 'en' | 'dual'
      autoPause: true,
      pauseOnPeek: false,
      hideTranscript: true,
      speed: 1.0,
      ...JSON.parse(localStorage.getItem('lq_cinema_prefs') || '{}'),
    };
  } catch {
    return { subtitleMode: 'peek', autoPause: true, pauseOnPeek: false, hideTranscript: true, speed: 1.0 };
  }
}

function saveCinemaPrefs(p) {
  try { localStorage.setItem('lq_cinema_prefs', JSON.stringify(p)); } catch {}
}

export async function renderCinemaView(container, app, params = {}) {
  cleanupCinemaListeners();

  let videos = [];
  let curated = [];
  let knownWords = {};
  let activeVideo = null;
  let prefs = loadCinemaPrefs();

  // Player runtime state
  let currentCueIdx = -1;
  let lastSpokenCueIdx = -1;
  let peekCueIdx = -1; // When in 'peek' mode, index of currently revealed cue (-1 = hidden)
  let peekUkVisible = false;
  let syncOffset = 0.0;
  let wasPlayingBeforePopover = false;
  let ukCache = new Map();
  let lastPrefetchBlock = -1;
  let transcriptQuery = '';
  let activeWatchSec = 0;
  let seekLockUntil = 0;

  async function refreshHub() {
    const res = await api.listYoutubeVideos();
    videos = res.videos || [];
    curated = res.curated || [];
    knownWords = res.known_words || {};
  }

  async function openVideo(urlOrId, forceRefresh = false) {
    const clean = String(urlOrId || '').trim();
    if (!clean) {
      app.toast('Встав посилання на YouTube-відео!', 'err');
      return;
    }
    container.innerHTML = `
      <div class="loading-splash">
        <div class="spinner"></div>
        <p>Завантажуємо YouTube-відео та інтерактивні субтитри...</p>
      </div>
    `;
    try {
      const res = await api.loadYoutubeVideo(clean, forceRefresh);
      activeVideo = res.video;
      knownWords = res.known_words || knownWords;
      currentCueIdx = -1;
      lastSpokenCueIdx = -1;
      peekCueIdx = -1;
      peekUkVisible = false;
      syncOffset = 0.0;
      lastPrefetchBlock = -1;
      ukCache = new Map();
      transcriptQuery = '';
      renderPlayerView();
    } catch (err) {
      app.toast(err.message || 'Не вдалося завантажити відео', 'err');
      activeVideo = null;
      renderHub();
    }
  }

  function findCueIndexAt(tSec) {
    const cues = activeVideo?.cues || [];
    if (!cues.length) return -1;
    const t = tSec + syncOffset;
    // Binary search for fast 100ms polling
    let lo = 0;
    let hi = cues.length - 1;
    let ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cues[mid].start <= t) {
        ans = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    if (ans >= 0 && t <= cues[ans].end + 0.15) {
      return ans;
    }
    return -1;
  }

  function findLastSpokenIndexAt(tSec) {
    const cues = activeVideo?.cues || [];
    if (!cues.length) return -1;
    const t = tSec + syncOffset;
    let lo = 0;
    let hi = cues.length - 1;
    let ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cues[mid].start <= t + 0.1) {
        ans = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    return ans;
  }

  function findMatchingUkCue(cue) {
    const ukCues = activeVideo?.uk_cues || [];
    if (!ukCues.length || !cue) return '';
    const mid = (cue.start + cue.end) / 2;
    const found = ukCues.find((u) => u.start <= mid + 0.6 && u.end >= mid - 0.6);
    return found ? found.text : '';
  }

  async function ensureUkTranslation(cueIdx) {
    const cue = activeVideo?.cues?.[cueIdx];
    if (!cue) return '';
    if (ukCache.has(cueIdx)) return ukCache.get(cueIdx);
    const nativeUk = findMatchingUkCue(cue);
    if (nativeUk) {
      ukCache.set(cueIdx, nativeUk);
      return nativeUk;
    }
    try {
      const res = await api.translateSubtitleLine(cue.text);
      const tr = res?.uk || '';
      if (tr) ukCache.set(cueIdx, tr);
      return tr;
    } catch {
      return '';
    }
  }

  function prefetchUpcomingCues(startIdx) {
    const cues = activeVideo?.cues || [];
    if (!cues.length) return;
    const block = Math.floor(Math.max(0, startIdx) / 18);
    if (block === lastPrefetchBlock) return;
    lastPrefetchBlock = block;
    const slice = cues.slice(block * 18, block * 18 + 24).map((c) => c.text).join(' ');
    prefetchTextWords(slice, knownWords);
  }

  function getPlayerTime() {
    try {
      return activeYtPlayer && typeof activeYtPlayer.getCurrentTime === 'function'
        ? Number(activeYtPlayer.getCurrentTime() || 0)
        : 0;
    } catch {
      return 0;
    }
  }

  function isPlayerPlaying() {
    try {
      return activeYtPlayer && typeof activeYtPlayer.getPlayerState === 'function' && activeYtPlayer.getPlayerState() === 1;
    } catch {
      return false;
    }
  }

  function seekToCue(idx, autoPlay = true) {
    const cues = activeVideo?.cues || [];
    if (idx < 0 || idx >= cues.length || !activeYtPlayer) return;
    const target = Math.max(0, cues[idx].start - syncOffset + 0.02);
    seekLockUntil = Date.now() + 480;
    try {
      activeYtPlayer.seekTo(target, true);
      if (autoPlay) activeYtPlayer.playVideo();
    } catch {}
    currentCueIdx = idx;
    lastSpokenCueIdx = idx;
    if (prefs.subtitleMode === 'peek' && peekCueIdx >= 0) {
      peekCueIdx = idx;
    }
    if (prefs.subtitleMode !== 'dual') {
      peekUkVisible = false;
    }
    updateSubtitleStage();
    highlightTranscriptRow(idx, true);
    prefetchUpcomingCues(idx);
  }

  function saveProgressNow(savedDelta = 0) {
    if (!activeVideo) return;
    const t = getPlayerTime();
    api.saveYoutubeProgress({
      video_id: activeVideo.video_id,
      current_sec: t,
      subtitle_mode: prefs.subtitleMode,
      saved_delta: savedDelta,
    }).catch(() => {});
  }

  // ---------------- Interactive Subtitle Stage Renderer ----------------

  function updateSubtitleStage() {
    const stage = container.querySelector('#cin-sub-stage');
    if (!stage || !activeVideo) return;

    const cues = activeVideo.cues || [];
    if (!cues.length) {
      const isLoginGate = activeVideo.caption_source === 'youtube_login_required';
      const ytUrl = `https://www.youtube.com/watch?v=${encodeURIComponent(activeVideo.video_id)}`;
      stage.innerHTML = `
        <div style="text-align:center; padding:10px 4px; color:var(--text-secondary); font-size:13.5px; line-height:1.55;">
          ${isLoginGate ? `
            <div style="margin-bottom:8px;">
              🔒 <strong>YouTube обмежив це відео для анонімних запитів</strong> (вимагає вхід в акаунт для захисту спільноти), тому сервер не може завантажити субтитри автоматично — навіть якщо в браузері вони є.
            </div>
          ` : `
            <div style="margin-bottom:8px;">
              ⚠️ У цього відео YouTube не віддав автоматичні субтитри.
            </div>
          `}
          <div style="display:flex; gap:8px; justify-content:center; flex-wrap:wrap; margin-top:8px;">
            <button class="btn btn-primary btn-sm" id="cin-open-import-subs">📋 Вставити транскрипт з YouTube / .SRT</button>
            <a class="btn btn-secondary btn-sm" href="${ytUrl}" target="_blank" rel="noopener">🔗 Відкрити відео на YouTube</a>
          </div>
          <div style="font-size:12px; color:var(--text-muted); margin-top:8px;">
            💡 <strong>Найшвидше (1 клік):</strong> відкрий це відео на YouTube і натисни іконку розширення <strong>LexiQuest Everywhere</strong> → <strong>«🎬 Відкрити в LexiQuest із субтитрами»</strong>.<br/>
            Або вручну: на YouTube → <strong>«…ще»</strong> під описом → <strong>«Показати текст відео»</strong> → скопіюй і встав сюди.
          </div>
        </div>
      `;
      stage.querySelector('#cin-open-import-subs')?.addEventListener('click', () => openImportSubtitlesModal());
      return;
    }

    const displayIdx = currentCueIdx >= 0 ? currentCueIdx : lastSpokenCueIdx;
    const isPeekMode = prefs.subtitleMode === 'peek';
    const isRevealed = !isPeekMode || (peekCueIdx >= 0 && (peekCueIdx === displayIdx || currentCueIdx === -1));
    const shownIdx = isPeekMode ? peekCueIdx : displayIdx;
    const cue = shownIdx >= 0 ? cues[shownIdx] : null;

    if (isPeekMode && !isRevealed) {
      stage.innerHTML = `
        <div class="cinema-peek-curtain">
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap; justify-content:center;">
            <span style="font-size:13.5px; color:var(--text-secondary);">
              🎧 <strong>Режим «На слух»</strong> — субтитри сховані, щоб тренувати аудіювання
            </span>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap; justify-content:center; margin-top:10px;">
            <button class="btn btn-primary btn-sm" id="cin-peek-now">👁 Показати репліку <kbd class="kbd-mini">S</kbd></button>
            <button class="btn btn-secondary btn-sm" id="cin-peek-pause">⏸ Показати + пауза</button>
            <button class="btn btn-ghost btn-sm" id="cin-replay-blind">🔁 Повторити фразу <kbd class="kbd-mini">R</kbd></button>
          </div>
        </div>
      `;
      stage.querySelector('#cin-peek-now')?.addEventListener('click', () => triggerPeek(false));
      stage.querySelector('#cin-peek-pause')?.addEventListener('click', () => triggerPeek(true));
      stage.querySelector('#cin-replay-blind')?.addEventListener('click', () => repeatCurrentCue());
      return;
    }

    if (!cue) {
      stage.innerHTML = `
        <div style="text-align:center; padding:16px 0; color:var(--text-muted); font-size:14px;">
          ▶ Запусти відео — інтерактивні субтитри з'являться тут...
        </div>
      `;
      return;
    }

    const showUk = prefs.subtitleMode === 'dual' || peekUkVisible;
    const cachedUk = showUk ? (ukCache.get(shownIdx) || findMatchingUkCue(cue)) : '';
    const isSilentGap = currentCueIdx === -1 && lastSpokenCueIdx === shownIdx;

    stage.innerHTML = `
      <div class="cinema-sub-active" data-itxt-block="1" style="${isSilentGap ? 'opacity:0.86;' : ''}">
        <div class="cinema-sub-en" id="cin-sub-en-line">
          ${renderInteractiveText(cue.text, knownWords, true)}
        </div>
        ${showUk ? `
          <div class="cinema-sub-uk" id="cin-sub-uk-line">
            ${cachedUk ? esc(cachedUk) : '<span style="opacity:0.65;">Перекладаємо репліку...</span>'}
          </div>
        ` : ''}
      </div>
      <div class="cinema-sub-meta">
        <span>Репліка ${shownIdx + 1} / ${cues.length} · ${formatTime(cue.start)}</span>
        <div style="display:flex; gap:6px; align-items:center;">
          ${!showUk ? `<button class="btn btn-ghost btn-sm" id="cin-inline-uk" style="padding:3px 8px; font-size:12px;">🇺🇦 Переклад (U)</button>` : ''}
          ${isPeekMode ? `<button class="btn btn-ghost btn-sm" id="cin-hide-peek" style="padding:3px 8px; font-size:12px;">🙈 Сховати (S)</button>` : ''}
        </div>
      </div>
    `;

    stage.querySelector('#cin-inline-uk')?.addEventListener('click', () => toggleUkLine());
    stage.querySelector('#cin-hide-peek')?.addEventListener('click', () => {
      peekCueIdx = -1;
      peekUkVisible = false;
      updateSubtitleStage();
    });

    if (showUk && !cachedUk) {
      const targetIdx = shownIdx;
      ensureUkTranslation(targetIdx).then((tr) => {
        const ukEl = container.querySelector('#cin-sub-uk-line');
        if (ukEl && tr) {
          ukEl.textContent = tr;
        }
      });
    }
  }

  function triggerPeek(forcePause = false) {
    const t = getPlayerTime();
    const idx = currentCueIdx >= 0 ? currentCueIdx : findLastSpokenIndexAt(t);
    if (idx < 0) {
      app.toast('Поки немає репліки для показу — запусти відео!', 'info');
      return;
    }
    sfx.click();
    if (prefs.subtitleMode === 'peek' && peekCueIdx === idx && !forcePause) {
      // Toggle hide on second press of S
      peekCueIdx = -1;
      peekUkVisible = false;
    } else {
      peekCueIdx = idx;
      if (forcePause || prefs.pauseOnPeek) {
        try { activeYtPlayer?.pauseVideo(); } catch {}
      }
    }
    updateSubtitleStage();
    highlightTranscriptRow(idx, true);
  }

  function toggleUkLine() {
    sfx.click();
    if (prefs.subtitleMode === 'peek' && peekCueIdx < 0) {
      // Reveal cue first if hidden!
      const idx = currentCueIdx >= 0 ? currentCueIdx : findLastSpokenIndexAt(getPlayerTime());
      if (idx >= 0) peekCueIdx = idx;
    }
    peekUkVisible = !peekUkVisible;
    updateSubtitleStage();
  }

  function repeatCurrentCue() {
    const idx = currentCueIdx >= 0 ? currentCueIdx : findLastSpokenIndexAt(getPlayerTime());
    if (idx >= 0) {
      sfx.click();
      seekToCue(idx, true);
    }
  }

  function goPrevCue() {
    const cur = currentCueIdx >= 0 ? currentCueIdx : findLastSpokenIndexAt(getPlayerTime());
    const target = Math.max(0, cur - 1);
    sfx.click();
    seekToCue(target, true);
  }

  function goNextCue() {
    const cues = activeVideo?.cues || [];
    const cur = currentCueIdx >= 0 ? currentCueIdx : findLastSpokenIndexAt(getPlayerTime());
    const target = Math.min(cues.length - 1, cur + 1);
    sfx.click();
    seekToCue(target, true);
  }

  function highlightTranscriptRow(idx, scrollIntoView = false) {
    const listEl = container.querySelector('#cin-transcript-list');
    if (!listEl) return;
    listEl.querySelectorAll('.cin-cue-row.active').forEach((r) => r.classList.remove('active'));
    if (idx < 0) return;
    const row = listEl.querySelector(`.cin-cue-row[data-cue-idx="${idx}"]`);
    if (row) {
      row.classList.add('active');
      if (scrollIntoView) {
        row.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    }
  }

  // ---------------- Player View ----------------

  function renderPlayerView() {
    cleanupCinemaListeners();
    if (!activeVideo) {
      renderHub();
      return;
    }

    const cues = activeVideo.cues || [];
    const srcLabel = activeVideo.caption_source === 'manual_import'
      ? 'Імпортовані субтитри'
      : activeVideo.caption_source?.endsWith('_ext')
        ? 'YouTube (із розширення)'
        : activeVideo.caption_source === 'youtube_login_required'
          ? 'YouTube вимагає вхід'
          : activeVideo.caption_source?.includes('manual')
            ? 'YouTube (ручні EN)'
            : activeVideo.caption_source?.includes('asr')
              ? 'YouTube (авто EN)'
              : 'Без субтитрів';

    container.innerHTML = `
      <div class="cinema-stage">
        <!-- Top Toolbar -->
        <div class="card cinema-toolbar">
          <div style="display:flex; align-items:center; gap:10px; min-width:0; flex:1;">
            <button class="btn btn-secondary btn-sm" id="cin-back">← Усі відео</button>
            <div style="min-width:0;">
              <div style="font-weight:700; font-size:15px; color:var(--text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                ${esc(activeVideo.title)}
              </div>
              <div style="font-size:12px; color:var(--text-muted); display:flex; gap:8px; flex-wrap:wrap;">
                <span>📺 ${esc(activeVideo.channel || 'YouTube')}</span>
                <span>· ${cues.length} реплік (${srcLabel})</span>
                ${activeVideo.uk_cues?.length ? '<span>· 🇺🇦 є UK доріжка</span>' : ''}
              </div>
            </div>
          </div>

          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <div class="segmented" title="Режим субтитрів">
              <button class="seg-btn ${prefs.subtitleMode === 'peek' ? 'active' : ''}" data-smode="peek">👁 На слух (S)</button>
              <button class="seg-btn ${prefs.subtitleMode === 'en' ? 'active' : ''}" data-smode="en">💬 Завжди EN</button>
              <button class="seg-btn ${prefs.subtitleMode === 'dual' ? 'active' : ''}" data-smode="dual">🇺🇦 EN + UK</button>
            </div>
            <button class="btn btn-ghost btn-sm" id="cin-import-caps" title="Вставити транскрипт з YouTube або .SRT/.VTT">📋</button>
            <button class="btn btn-ghost btn-sm" id="cin-refresh-caps" title="Перезавантажити субтитри">↻</button>
          </div>
        </div>

        <!-- i+1 Comprehension Coverage Radar Slot -->
        <div id="cin-i1-slot"></div>

        <!-- Main 2-column Cinema Grid -->
        <div class="cinema-grid">
          <!-- Left: Video + Interactive Subtitles + Controls -->
          <div class="cinema-main-col">
            <div class="cinema-video-box">
              <div id="cin-yt-mount"></div>
            </div>

            <!-- Interactive Subtitle Box -->
            <div class="card cinema-sub-card">
              <div id="cin-sub-stage"></div>
            </div>

            <!-- Cue Navigation & Learning Controls -->
            <div class="card cinema-controls-bar">
              <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
                <button type="button" class="btn btn-secondary btn-sm" id="cin-prev" title="Попередня репліка (A)">⏮ <kbd class="kbd-mini">A</kbd></button>
                <button type="button" class="btn btn-primary btn-sm" id="cin-repeat" title="Повторити поточну фразу (R)">🔁 Повтор <kbd class="kbd-mini">R</kbd></button>
                <button type="button" class="btn btn-secondary btn-sm" id="cin-next" title="Наступна репліка (D)">⏭ <kbd class="kbd-mini">D</kbd></button>
                <button type="button" class="btn btn-secondary btn-sm" id="cin-peek-btn" title="Відкрити / сховати поточний субтитр (S)">👁 Субтитр <kbd class="kbd-mini">S</kbd></button>
                <button type="button" class="btn btn-secondary btn-sm" id="cin-uk-btn" title="Показати український переклад репліки (U)">🇺🇦 <kbd class="kbd-mini">U</kbd></button>
              </div>

              <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center; font-size:12.5px;">
                <label style="display:flex; align-items:center; gap:5px; cursor:pointer; color:var(--text-secondary);">
                  <input type="checkbox" id="cin-autopause" ${prefs.autoPause ? 'checked' : ''} style="accent-color:var(--accent);" />
                  <span>Автопауза</span>
                </label>

                <label style="display:flex; align-items:center; gap:5px; cursor:pointer; color:var(--text-secondary);" title="Ставити відео на паузу, коли відкриваєш приховану репліку по S">
                  <input type="checkbox" id="cin-pause-peek" ${prefs.pauseOnPeek ? 'checked' : ''} style="accent-color:var(--accent);" />
                  <span>Пауза по S</span>
                </label>

                <select class="select" id="cin-speed" style="width:auto; padding:4px 8px; font-size:12px;" title="Швидкість відтворення ([ / ])">
                  ${[0.6, 0.75, 0.85, 1.0, 1.15, 1.25, 1.5].map((sp) => `
                    <option value="${sp}" ${Number(prefs.speed) === sp ? 'selected' : ''}>${sp}x</option>
                  `).join('')}
                </select>

                <div style="display:flex; align-items:center; gap:3px;" title="Зсув синхронізації субтитрів (Shift + ←/→)">
                  <button class="btn btn-ghost btn-sm" id="cin-sync-dec" style="padding:3px 6px;">−0.25с</button>
                  <span id="cin-sync-val" style="min-width:46px; text-align:center; font-weight:600; color:var(--text-muted);">0.00с</span>
                  <button class="btn btn-ghost btn-sm" id="cin-sync-inc" style="padding:3px 6px;">+0.25с</button>
                </div>
              </div>
            </div>
          </div>

          <!-- Right: Interactive Transcript Sidebar -->
          <aside class="card cinema-transcript-card">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px;">
              <strong style="font-size:14px;">📜 Скрипт відео</strong>
              <button class="btn btn-ghost btn-sm" id="cin-toggle-blur" style="font-size:12px;">
                ${prefs.hideTranscript ? '👁 Показати скрипт' : '🙈 Сховати (без спойлерів)'}
              </button>
            </div>
            <input class="input" id="cin-tr-search" placeholder="Пошук слова у скрипті..." style="padding:7px 10px; font-size:12.5px; margin-bottom:10px;" />
            <div class="cinema-transcript-list ${prefs.hideTranscript ? 'blurred' : ''}" id="cin-transcript-list"></div>
          </aside>
        </div>
      </div>
    `;

    renderTranscriptList();
    updateSubtitleStage();

    // Attach our instant interactive word/phrase engine to BOTH the subtitle box AND transcript!
    const attachOpts = {
      app,
      category: `YouTube: ${activeVideo.title.slice(0, 26)}`,
      getKnownWords: () => knownWords,
      getSourceMeta: (anchorEl) => {
        const row = anchorEl?.closest?.('.cin-cue-row');
        let cIdx = row && row.dataset.cueIdx !== undefined ? Number(row.dataset.cueIdx) : -1;
        if (cIdx < 0 || Number.isNaN(cIdx)) {
          cIdx = peekCueIdx >= 0 ? peekCueIdx : (currentCueIdx >= 0 ? currentCueIdx : lastSpokenCueIdx);
        }
        const cue = cIdx >= 0 ? cues[cIdx] : null;
        const startSec = cue ? Math.max(0, Number(cue.start || 0) - 0.4) : Math.max(0, getPlayerTime() - 2);
        const endSec = cue ? Math.max(startSec + 2.5, Number(cue.end || startSec + 4) + 0.6) : startSec + 6;
        const cachedUk = (cIdx >= 0 && ukCache.get(cIdx)) || (cue ? findMatchingUkCue(cue) : '') || '';
        return {
          source_type: 'youtube',
          source_video_id: activeVideo.video_id,
          source_start_sec: Number(startSec.toFixed(2)),
          source_end_sec: Number(endSec.toFixed(2)),
          source_title: activeVideo.title,
          context_uk: cachedUk,
        };
      },
      onPopoverOpen: () => {
        if (prefs.autoPause && isPlayerPlaying()) {
          wasPlayingBeforePopover = true;
          try { activeYtPlayer?.pauseVideo(); } catch {}
        } else {
          wasPlayingBeforePopover = false;
        }
      },
      onPopoverClose: () => {
        if (prefs.autoPause && wasPlayingBeforePopover) {
          wasPlayingBeforePopover = false;
          try { activeYtPlayer?.playVideo(); } catch {}
        }
      },
      onWordSaved: (_word, updatedMap) => {
        if (updatedMap) {
          knownWords = updatedMap;
          updateSubtitleStage();
          loadVideoRadar();
        }
        saveProgressNow(1);
      },
    };
    attachInteractiveText(container.querySelector('#cin-sub-stage'), attachOpts);
    attachInteractiveText(container.querySelector('#cin-transcript-list'), attachOpts);

    // Load i+1 Comprehension Radar for this video's subtitle script
    async function loadVideoRadar() {
      const slot = container.querySelector('#cin-i1-slot');
      if (!slot || !activeVideo || !cues.length) return;
      try {
        const res = await api.analyzeCoverage({
          video_id: activeVideo.video_id,
          translate_top: false,
          top_n: 12,
        });
        if (container.querySelector('#cin-i1-slot') !== slot) return;
        slot.innerHTML = renderCoverageBarHtml(res, 'cin-i1');
        slot.querySelector('#cin-i1-preteach-btn')?.addEventListener('click', () => {
          sfx.click();
          try { activeYtPlayer?.pauseVideo(); } catch {}
          openPreteachModal({
            title: activeVideo.title,
            analysisPayload: { video_id: activeVideo.video_id },
            category: `YouTube: ${activeVideo.title.slice(0, 26)}`,
            sourceType: 'youtube',
            sourceTitle: activeVideo.title,
            app,
            onChanged: (updatedMap) => {
              if (updatedMap) {
                knownWords = updatedMap;
                updateSubtitleStage();
              }
              loadVideoRadar();
            },
          });
        });
      } catch {}
    }
    loadVideoRadar();

    // Prefetch first 24 cues immediately so clicks are 0ms!
    prefetchUpcomingCues(0);

    // Bind UI controls
    container.querySelector('#cin-back')?.addEventListener('click', async () => {
      sfx.click();
      saveProgressNow(0);
      activeVideo = null;
      cleanupCinemaListeners();
      await refreshHub();
      renderHub();
    });

    container.querySelector('#cin-import-caps')?.addEventListener('click', () => {
      sfx.click();
      openImportSubtitlesModal();
    });

    container.querySelector('#cin-refresh-caps')?.addEventListener('click', () => {
      sfx.click();
      openVideo(activeVideo.video_id, true);
    });

    container.querySelectorAll('[data-smode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        btn.blur();
        sfx.click();
        prefs.subtitleMode = btn.dataset.smode;
        saveCinemaPrefs(prefs);
        container.querySelectorAll('[data-smode]').forEach((b) => b.classList.toggle('active', b === btn));
        if (prefs.subtitleMode !== 'peek') {
          peekCueIdx = -1;
        }
        peekUkVisible = false;
        updateSubtitleStage();
        saveProgressNow(0);
      });
    });

    container.querySelector('#cin-prev')?.addEventListener('click', (e) => { e.currentTarget.blur(); goPrevCue(); });
    container.querySelector('#cin-repeat')?.addEventListener('click', (e) => { e.currentTarget.blur(); repeatCurrentCue(); });
    container.querySelector('#cin-next')?.addEventListener('click', (e) => { e.currentTarget.blur(); goNextCue(); });
    container.querySelector('#cin-peek-btn')?.addEventListener('click', (e) => { e.currentTarget.blur(); triggerPeek(false); });
    container.querySelector('#cin-uk-btn')?.addEventListener('click', (e) => { e.currentTarget.blur(); toggleUkLine(); });

    container.querySelector('#cin-autopause')?.addEventListener('change', (e) => {
      prefs.autoPause = Boolean(e.target.checked);
      saveCinemaPrefs(prefs);
      e.target.blur();
    });
    container.querySelector('#cin-pause-peek')?.addEventListener('change', (e) => {
      prefs.pauseOnPeek = Boolean(e.target.checked);
      saveCinemaPrefs(prefs);
      e.target.blur();
    });
    container.querySelector('#cin-speed')?.addEventListener('change', (e) => {
      prefs.speed = Number(e.target.value) || 1.0;
      saveCinemaPrefs(prefs);
      try { activeYtPlayer?.setPlaybackRate(prefs.speed); } catch {}
      e.target.blur();
    });

    function adjustSync(delta) {
      syncOffset = Math.round((syncOffset + delta) * 100) / 100;
      const el = container.querySelector('#cin-sync-val');
      if (el) el.textContent = `${syncOffset >= 0 ? '+' : ''}${syncOffset.toFixed(2)}с`;
      app.toast(`Синхронізація: ${syncOffset >= 0 ? '+' : ''}${syncOffset.toFixed(2)}с`, 'info');
      const t = getPlayerTime();
      currentCueIdx = findCueIndexAt(t);
      lastSpokenCueIdx = currentCueIdx >= 0 ? currentCueIdx : findLastSpokenIndexAt(t);
      updateSubtitleStage();
    }
    container.querySelector('#cin-sync-dec')?.addEventListener('click', (e) => { e.currentTarget.blur(); adjustSync(-0.25); });
    container.querySelector('#cin-sync-inc')?.addEventListener('click', (e) => { e.currentTarget.blur(); adjustSync(0.25); });

    container.querySelector('#cin-toggle-blur')?.addEventListener('click', (e) => {
      prefs.hideTranscript = !prefs.hideTranscript;
      saveCinemaPrefs(prefs);
      e.target.textContent = prefs.hideTranscript ? '👁 Показати скрипт' : '🙈 Сховати (без спойлерів)';
      container.querySelector('#cin-transcript-list')?.classList.toggle('blurred', prefs.hideTranscript);
      e.target.blur();
    });

    container.querySelector('#cin-tr-search')?.addEventListener('input', (e) => {
      transcriptQuery = e.target.value.trim().toLowerCase();
      renderTranscriptList();
    });

    function handleCinemaShortcut(code, key, shiftKey) {
      const k = String(key || '').toLowerCase();
      if (shiftKey && (code === 'ArrowLeft' || key === 'ArrowLeft')) {
        adjustSync(-0.25);
        return true;
      }
      if (shiftKey && (code === 'ArrowRight' || key === 'ArrowRight')) {
        adjustSync(0.25);
        return true;
      }
      if (code === 'KeyS' || k === 's' || k === 'і' || k === 'ы') {
        triggerPeek(false);
        return true;
      }
      if (code === 'KeyU' || k === 'u' || k === 'г') {
        toggleUkLine();
        return true;
      }
      if (code === 'KeyR' || k === 'r' || k === 'к') {
        repeatCurrentCue();
        return true;
      }
      if (code === 'KeyA' || k === 'a' || k === 'ф') {
        goPrevCue();
        return true;
      }
      if (code === 'KeyD' || k === 'd' || k === 'в') {
        goNextCue();
        return true;
      }
      if (code === 'Space' || key === ' ') {
        if (isPlayerPlaying()) {
          try { activeYtPlayer?.pauseVideo(); } catch {}
        } else {
          try { activeYtPlayer?.playVideo(); } catch {}
        }
        return true;
      }
      if (code === 'BracketLeft' || key === '[' || k === 'х') {
        const speeds = [0.6, 0.75, 0.85, 1.0, 1.15, 1.25, 1.5];
        const curI = speeds.indexOf(Number(prefs.speed));
        const i = Math.max(0, (curI < 0 ? 3 : curI) - 1);
        prefs.speed = speeds[i];
        saveCinemaPrefs(prefs);
        const sel = container.querySelector('#cin-speed');
        if (sel) sel.value = String(prefs.speed);
        try { activeYtPlayer?.setPlaybackRate(prefs.speed); } catch {}
        app.toast(`Швидкість: ${prefs.speed}x`, 'info');
        return true;
      }
      if (code === 'BracketRight' || key === ']' || k === 'ї' || k === 'ъ') {
        const speeds = [0.6, 0.75, 0.85, 1.0, 1.15, 1.25, 1.5];
        const curI = speeds.indexOf(Number(prefs.speed));
        const i = Math.min(speeds.length - 1, (curI < 0 ? 3 : curI) + 1);
        prefs.speed = speeds[i];
        saveCinemaPrefs(prefs);
        const sel = container.querySelector('#cin-speed');
        if (sel) sel.value = String(prefs.speed);
        try { activeYtPlayer?.setPlaybackRate(prefs.speed); } catch {}
        app.toast(`Швидкість: ${prefs.speed}x`, 'info');
        return true;
      }
      if (code === 'Escape' || key === 'Escape') {
        closeInteractivePopover();
        return true;
      }
      return false;
    }

    // Global Cinema Hotkeys (capture phase + layout-independent ev.code!)
    cinemaKeyHandler = (ev) => {
      const el = document.activeElement;
      const tag = el?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el?.isContentEditable) return;
      const modalRoot = document.querySelector('#modal-root');
      if (modalRoot && !modalRoot.hidden) return;
      if (ev.ctrlKey || ev.altKey || ev.metaKey) return;

      if (handleCinemaShortcut(ev.code, ev.key, ev.shiftKey)) {
        ev.preventDefault();
        ev.stopPropagation();
      }
    };
    window.addEventListener('keydown', cinemaKeyHandler, true);

    // Receive forwarded hotkeys from YouTube embed iframe when LexiQuest Chrome Extension is active!
    cinemaMsgHandler = (ev) => {
      const d = ev?.data;
      if (!d || d.type !== 'LQ_IFRAME_KEY') return;
      const modalRoot = document.querySelector('#modal-root');
      if (modalRoot && !modalRoot.hidden) return;
      handleCinemaShortcut(d.code || '', d.key || '', Boolean(d.shiftKey));
    };
    window.addEventListener('message', cinemaMsgHandler);

    // Mount YouTube IFrame Player
    mountYouTubePlayer();
  }

  function renderTranscriptList() {
    const listEl = container.querySelector('#cin-transcript-list');
    if (!listEl || !activeVideo) return;
    const cues = activeVideo.cues || [];
    if (!cues.length) {
      listEl.innerHTML = `<div style="padding:16px; color:var(--text-muted); font-size:13px;">Субтитрів немає.</div>`;
      return;
    }
    const filtered = transcriptQuery
      ? cues.map((c, idx) => ({ ...c, idx })).filter((c) => c.text.toLowerCase().includes(transcriptQuery))
      : cues.map((c, idx) => ({ ...c, idx }));

    listEl.innerHTML = filtered.slice(0, 600).map((c) => `
      <div class="cin-cue-row ${c.idx === currentCueIdx ? 'active' : ''}" data-cue-idx="${c.idx}" data-itxt-block="1">
        <button class="cin-cue-time" data-jump-cue="${c.idx}" title="Перейти на ${formatTime(c.start)}">${formatTime(c.start)}</button>
        <div class="cin-cue-text">${renderInteractiveText(c.text, knownWords, true)}</div>
      </div>
    `).join('');

    listEl.querySelectorAll('[data-jump-cue]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        seekToCue(Number(btn.dataset.jumpCue), true);
      });
    });
  }

  function openImportSubtitlesModal() {
    if (!activeVideo) return;
    try { activeYtPlayer?.pauseVideo(); } catch {}
    const ytUrl = `https://www.youtube.com/watch?v=${encodeURIComponent(activeVideo.video_id)}`;
    app.openModal(
      `
        <div class="modal-header">
          <div>
            <h2 style="font-size:19px;">📋 Імпорт субтитрів для відео</h2>
            <div style="font-size:12.5px; color:var(--text-secondary);">
              Підтримується копіювання з YouTube «Показати текст відео» (0:00 ...) або файли .SRT / .VTT
            </div>
          </div>
          <button class="icon-btn" id="cin-imp-close" style="width:34px;">✕</button>
        </div>
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div style="font-size:12.5px; background:var(--surface-2); padding:10px 12px; border-radius:10px; line-height:1.55; color:var(--text-secondary);">
            <strong>Як взяти скрипт за 10 секунд:</strong><br/>
            1. <a href="${ytUrl}" target="_blank" rel="noopener" style="color:var(--accent); font-weight:600;">Відкрий це відео на YouTube ↗</a><br/>
            2. Під відео розгорни опис (<strong>«…ще»</strong>) → натисни <strong>«Показати текст відео»</strong> (Show transcript)<br/>
            3. Виділи текст із таймкодами, скопіюй (Ctrl+C) і встав у поле нижче:
          </div>
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <label class="btn btn-secondary btn-sm" style="cursor:pointer;">
              📂 Або вибери файл .SRT / .VTT
              <input type="file" id="cin-imp-file" accept=".srt,.vtt,.txt" style="display:none;" />
            </label>
          </div>
          <textarea class="input" id="cin-imp-text" rows="9" placeholder="0:00&#10;Welcome back to the channel!&#10;0:04&#10;Today we're looking at..."></textarea>
          <div id="cin-imp-err" style="display:none; color:var(--rose); font-size:12.5px;"></div>
          <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:4px;">
            <button class="btn btn-secondary btn-sm" id="cin-imp-cancel">Скасувати</button>
            <button class="btn btn-primary btn-sm" id="cin-imp-save">✅ Зберегти субтитри</button>
          </div>
        </div>
      `,
      (modal) => {
        modal.querySelector('#cin-imp-close')?.addEventListener('click', () => app.closeModal());
        modal.querySelector('#cin-imp-cancel')?.addEventListener('click', () => app.closeModal());

        const textarea = modal.querySelector('#cin-imp-text');
        const errEl = modal.querySelector('#cin-imp-err');
        modal.querySelector('#cin-imp-file')?.addEventListener('change', async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          textarea.value = await f.text();
        });

        modal.querySelector('#cin-imp-save')?.addEventListener('click', async () => {
          const raw = (textarea.value || '').trim();
          if (!raw) {
            errEl.textContent = 'Встав текст транскрипту або .SRT/.VTT.';
            errEl.style.display = 'block';
            return;
          }
          const btn = modal.querySelector('#cin-imp-save');
          btn.disabled = true;
          btn.textContent = 'Збереження...';
          errEl.style.display = 'none';
          try {
            const res = await api.importYoutubeSubtitles(activeVideo.video_id, raw);
            activeVideo = res.video;
            knownWords = res.known_words || knownWords;
            currentCueIdx = -1;
            lastSpokenCueIdx = -1;
            peekCueIdx = -1;
            ukCache = new Map();
            app.closeModal();
            app.toast(`✅ Імпортовано ${res.imported_count} реплік!`, 'ok');
            renderPlayerView();
          } catch (err) {
            errEl.textContent = err.message || 'Не вдалося розпізнати субтитри';
            errEl.style.display = 'block';
            btn.disabled = false;
            btn.textContent = '✅ Зберегти субтитри';
          }
        });
      }
    );
  }

  async function mountYouTubePlayer() {
    const YT = await loadYouTubeIframeAPI();
    const mount = container.querySelector('#cin-yt-mount');
    if (!mount || !activeVideo) return;

    if (!YT || typeof YT.Player !== 'function') {
      mount.innerHTML = `
        <div style="padding:40px; text-align:center; color:#cbd5e1;">
          Не вдалося завантажити YouTube IFrame API (перевір інтернет або блокувальник реклами).
        </div>
      `;
      return;
    }

    const startSec = Math.floor(Number(activeVideo.current_sec || 0));
    activeYtPlayer = new YT.Player(mount, {
      videoId: activeVideo.video_id,
      playerVars: {
        autoplay: 0,
        cc_load_policy: 0,
        disablekb: 1,
        iv_load_policy: 3,
        rel: 0,
        modestbranding: 1,
        start: startSec > 3 ? startSec : 0,
      },
      events: {
        onReady: (ev) => {
          try {
            if (prefs.speed && prefs.speed !== 1.0) ev.target.setPlaybackRate(prefs.speed);
          } catch {}
        },
        onStateChange: (ev) => {
          // Return keyboard focus from YouTube iframe back to LexiQuest so S/U/A/R/D/Space always work!
          if (ev.data === 1 || ev.data === 2) {
            setTimeout(() => {
              if (document.activeElement && document.activeElement.tagName === 'IFRAME') {
                try { document.activeElement.blur(); } catch {}
                try { window.focus(); } catch {}
              }
            }, 80);
          }
          // 2 = PAUSED, 0 = ENDED
          if (ev.data === 2 || ev.data === 0) {
            saveProgressNow(0);
          }
        },
      },
    });

    pollTimer = setInterval(() => {
      if (!activeVideo || !activeYtPlayer) return;
      if (Date.now() < seekLockUntil) return;
      const t = getPlayerTime();
      const idx = findCueIndexAt(t);
      const lastIdx = idx >= 0 ? idx : findLastSpokenIndexAt(t);

      if (idx !== currentCueIdx || lastIdx !== lastSpokenCueIdx) {
        const cueChanged = idx !== currentCueIdx && idx >= 0;
        currentCueIdx = idx;
        lastSpokenCueIdx = lastIdx;
        // In Peek mode, automatically hide the previous peeked cue when a NEW cue starts playing!
        if (prefs.subtitleMode === 'peek' && cueChanged && peekCueIdx >= 0 && peekCueIdx !== idx) {
          peekCueIdx = -1;
          peekUkVisible = false;
        }
        if (cueChanged && prefs.subtitleMode !== 'dual') {
          peekUkVisible = false;
        }
        updateSubtitleStage();
        if (idx >= 0) {
          highlightTranscriptRow(idx, isPlayerPlaying());
          prefetchUpcomingCues(idx);
        }
      }
    }, 120);

    progressSaveTimer = setInterval(() => {
      if (isPlayerPlaying()) {
        saveProgressNow(0);
        activeWatchSec += 6.5;
        if (activeWatchSec >= 300) {
          activeWatchSec -= 300;
          api.trackActivity('video', 1.0, `YouTube: ${(activeVideo?.title || '').slice(0, 40)}`).catch(() => {});
        }
      }
    }, 6500);
  }

  // ---------------- Hub View (URL Input + History + Curated + Chrome Extension Info) ----------------

  function renderHub() {
    cleanupCinemaListeners();
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">🎬 YouTube-Кіно</h1>
          <p class="page-subtitle">Дивись будь-яке YouTube-відео з інтерактивними субтитрами, режимом «На слух» (відкриття репліки по клавіші S) та миттєвим додаванням у словник</p>
        </div>
      </div>

      <!-- Paste YouTube Link Card -->
      <div class="card" style="margin-bottom:20px;">
        <form id="cin-url-form" style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <input class="input" id="cin-url-input" placeholder="Встав посилання YouTube (напр. https://www.youtube.com/watch?v=UF8uR6Z6KLc або youtu.be/...)" style="flex:1; min-width:260px; font-size:14.5px;" autocomplete="off" />
          <button class="btn btn-primary" type="submit">▶ Відкрити з субтитрами</button>
        </form>
        <div style="display:flex; gap:14px; flex-wrap:wrap; margin-top:11px; font-size:12px; color:var(--text-muted);">
          <span>👁 <kbd class="kbd-mini">S</kbd> відкрити/сховати репліку</span>
          <span>🔁 <kbd class="kbd-mini">R</kbd> повторити фразу</span>
          <span>⏮⏭ <kbd class="kbd-mini">A</kbd> / <kbd class="kbd-mini">D</kbd> попередня/наступна</span>
          <span>🇺🇦 <kbd class="kbd-mini">U</kbd> переклад репліки</span>
          <span>⏸ Автопауза при кліку на слово</span>
        </div>
      </div>

      <!-- Recent History -->
      ${videos.length ? `
        <div style="margin-bottom:24px;">
          <h2 style="font-size:16.5px; font-weight:700; margin-bottom:12px;">🕒 Продовжити перегляд</h2>
          <div class="grid-3">
            ${videos.map((v) => {
              const pct = v.duration_sec > 0 ? Math.min(100, Math.round((v.current_sec / v.duration_sec) * 100)) : 0;
              return `
                <div class="card card-hover cinema-hub-card">
                  <div class="cinema-thumb-wrap" data-open-yt="${esc(v.video_id)}">
                    <img src="${esc(v.thumbnail_url || `https://i.ytimg.com/vi/${v.video_id}/hqdefault.jpg`)}" alt="" loading="lazy" />
                    ${v.duration_sec ? `<span class="cinema-thumb-dur">${formatTime(v.duration_sec)}</span>` : ''}
                    ${v.current_sec > 3 ? `<span class="cinema-thumb-resume">▶ ${formatTime(v.current_sec)}</span>` : ''}
                  </div>
                  <div style="padding-top:10px; display:flex; flex-direction:column; flex:1;">
                    <h3 style="font-size:14.5px; font-weight:700; line-height:1.3; margin-bottom:3px;">${esc(v.title)}</h3>
                    <div style="font-size:12px; color:var(--text-secondary); margin-bottom:8px;">
                      ${esc(v.channel || 'YouTube')}${v.words_saved ? ` · +${v.words_saved} слів` : ''}
                    </div>
                    ${pct > 0 ? `<div class="prog-track" style="margin-bottom:10px;"><div class="prog-fill" style="width:${pct}%;"></div></div>` : ''}
                    <div style="margin-top:auto; display:flex; gap:8px;">
                      <button class="btn btn-primary btn-sm" style="flex:1;" data-open-yt="${esc(v.video_id)}">${v.current_sec > 3 ? '▶ Продовжити' : '▶ Дивитись'}</button>
                      <button class="btn btn-ghost btn-sm" data-del-yt="${esc(v.video_id)}" title="Видалити з історії">🗑️</button>
                    </div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      ` : ''}

      <!-- Curated Picks -->
      <div style="margin-bottom:24px;">
        <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:12px; flex-wrap:wrap; gap:8px;">
          <h2 style="font-size:16.5px; font-weight:700;">⭐ Рекомендовані YouTube-відео з чіткими субтитрами</h2>
          <span class="chip chip-emerald">1 клік · Безкоштовно</span>
        </div>
        <div class="grid-2">
          ${curated.map((c) => `
            <div class="card card-hover" style="display:flex; gap:14px; align-items:center; cursor:pointer;" data-open-yt="${esc(c.video_id)}">
              <img src="https://i.ytimg.com/vi/${esc(c.video_id)}/mqdefault.jpg" alt="" style="width:144px; height:81px; object-fit:cover; border-radius:10px; flex-shrink:0;" loading="lazy" />
              <div style="flex:1; min-width:0;">
                <div style="display:flex; gap:6px; margin-bottom:5px; flex-wrap:wrap;">
                  <span class="chip chip-accent" style="padding:1px 7px; font-size:10.5px;">${esc(c.cefr)}</span>
                  <span class="chip" style="padding:1px 7px; font-size:10.5px;">${esc(c.tag)}</span>
                </div>
                <div style="font-weight:700; font-size:14px; line-height:1.3; color:var(--text);">${esc(c.title)}</div>
                <div style="font-size:12px; color:var(--text-muted); margin-top:3px;">📺 ${esc(c.channel)}</div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>

      <!-- Kinogo Chrome Extension Helper Card -->
      <div class="card" style="border-left:4px solid var(--accent);">
        <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:16px; flex-wrap:wrap;">
          <div style="flex:1; min-width:260px;">
            <div style="font-weight:800; font-size:15.5px; margin-bottom:5px;">🧩 Хочеш дивитися фільми та серіали з субтитрами на Kinogo?</div>
            <p style="font-size:13px; color:var(--text-secondary); line-height:1.5; margin:0;">
              У папці проєкту лежить готове Chrome-розширення <code>extension/</code>! Встанови його в Chrome за 15 секунд
              (<code>chrome://extensions</code> → <strong>Режим розробника</strong> → <strong>Завантажити розпаковане</strong> → обери папку <code>extension</code>):
              воно знаходить англійські субтитри для будь-якого фільму/серіалу на Kinogo, працює поверх плеєра навіть у повноекранному режимі, підтримує режим «На слух» (<code>S</code>) і додає слова прямо в твій LexiQuest-словник!
            </p>
          </div>
        </div>
      </div>
    `;

    container.querySelector('#cin-url-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      sfx.click();
      openVideo(container.querySelector('#cin-url-input').value.trim(), false);
    });

    container.querySelectorAll('[data-open-yt]').forEach((el) => {
      el.addEventListener('click', () => {
        sfx.click();
        openVideo(el.dataset.openYt, false);
      });
    });

    container.querySelectorAll('[data-del-yt]').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        await api.deleteYoutubeVideo(btn.dataset.delYt);
        await refreshHub();
        app.toast('Відео видалено з історії', 'info');
        renderHub();
      });
    });
  }

  await refreshHub();
  if (params.videoId || params.url) {
    await openVideo(params.videoId || params.url);
  } else {
    renderHub();
  }
}
