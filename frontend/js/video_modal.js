/**
 * Reusable Native Speaker Video Pronunciation Modal:
 * - Zero-key mode: Embedded YouGlish official player (US / UK / AUS / All accents!)
 * - Optional VocaFlare API mode: Direct timestamped YouTube clips cached permanently in SQLite!
 * - Always includes instant fallback links & TTS audio.
 */

import { api } from './api.js';
import { sfx, speakEnglish } from './audio.js';
import { esc } from './utils.js';

let ygScriptPromise = null;

function loadYouGlishScript() {
  if (window.YG && typeof window.YG.Widget === 'function') {
    return Promise.resolve(window.YG);
  }
  if (ygScriptPromise) return ygScriptPromise;
  ygScriptPromise = new Promise((resolve) => {
    const prevReady = window.onYouglishAPIReady;
    window.onYouglishAPIReady = () => {
      try { prevReady?.(); } catch {}
      resolve(window.YG || null);
    };
    const tag = document.createElement('script');
    tag.src = 'https://youglish.com/public/emb/widget.js';
    tag.async = true;
    tag.onerror = () => resolve(null);
    document.head.appendChild(tag);
    // Safety timeout in case user is offline
    setTimeout(() => resolve(window.YG || null), 6000);
  });
  return ygScriptPromise;
}

export async function openVideoPronunciationModal(word, app) {
  const cleanWord = String(word || '').trim();
  if (!cleanWord) return;
  sfx.click();

  let activeAccent = (app?.state?.profile?.voice_accent || 'en-US').toLowerCase().includes('gb') ? 'uk' : 'us';
  let activeClipIdx = 0;
  let activeProvider = 'auto'; // 'vocaflare' | 'youglish'
  let data = null;

  app.openModal(`
    <div class="modal-header">
      <div>
        <h2 style="display:flex; align-items:center; gap:8px;">
          <span>🎬 Жива вимова від носіїв:</span>
          <span style="color:var(--accent);">${esc(cleanWord)}</span>
        </h2>
        <p style="font-size:12.5px; color:var(--text-muted); margin-top:2px;">Реальні фрагменти YouTube-відео з субтитрами та акцентами</p>
      </div>
      <button class="icon-btn" id="vm-close" title="Закрити">✕</button>
    </div>
    <div id="vm-body" style="min-height:240px; display:flex; align-items:center; justify-content:center; flex-direction:column; gap:10px;">
      <div class="spinner"></div>
      <div style="font-size:13px; color:var(--text-secondary);">Завантажуємо реальні відео-приклади...</div>
    </div>
  `, (modalBox) => {
    modalBox.style.maxWidth = '720px';
    modalBox.querySelector('#vm-close')?.addEventListener('click', () => app.closeModal());
  });

  try {
    data = await api.getVideoClips(cleanWord);
  } catch {
    const enc = encodeURIComponent(cleanWord);
    data = {
      word: cleanWord,
      clips: [],
      source: 'youglish_widget',
      vocaflare_configured: false,
      youglish_urls: {
        all: `https://youglish.com/pronounce/${enc}/english`,
        us: `https://youglish.com/pronounce/${enc}/english/us`,
        uk: `https://youglish.com/pronounce/${enc}/english/uk`,
        aus: `https://youglish.com/pronounce/${enc}/english/aus`,
      },
      sayitvid_url: `https://sayitvid.com/search?q=${enc}`,
    };
  }

  const hasVfClips = Array.isArray(data.clips) && data.clips.length > 0;
  activeProvider = hasVfClips ? 'vocaflare' : 'youglish';

  function renderBody() {
    const body = document.querySelector('#vm-body');
    if (!body) return;
    body.style.display = 'block';

    const ygUrls = data.youglish_urls || {};
    const clips = data.clips || [];

    body.innerHTML = `
      <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin-bottom:12px;">
        <div class="segmented">
          ${hasVfClips ? `<button class="seg-btn ${activeProvider === 'vocaflare' ? 'active' : ''}" data-vp="vocaflare">⚡ VocaFlare (${clips.length})</button>` : ''}
          <button class="seg-btn ${activeProvider === 'youglish' ? 'active' : ''}" data-vp="youglish">▶️ YouGlish (без ключа)</button>
        </div>

        ${activeProvider === 'youglish' ? `
          <div class="segmented">
            <button class="seg-btn ${activeAccent === 'us' ? 'active' : ''}" data-acc="us">🇺🇸 US</button>
            <button class="seg-btn ${activeAccent === 'uk' ? 'active' : ''}" data-acc="uk">🇬🇧 UK</button>
            <button class="seg-btn ${activeAccent === 'aus' ? 'active' : ''}" data-acc="aus">🇦🇺 AUS</button>
            <button class="seg-btn ${activeAccent === 'all' ? 'active' : ''}" data-acc="all">🌍 Всі</button>
          </div>
        ` : `
          <div style="display:flex; gap:6px; align-items:center;">
            ${data.cached ? `<span class="chip chip-emerald" title="Збережено локально — ліміт API не витрачається">💾 З кешу</span>` : ''}
            <button class="btn btn-secondary btn-sm" id="vf-prev" ${activeClipIdx <= 0 ? 'disabled' : ''}>← Попер.</button>
            <span style="font-size:12.5px; color:var(--text-secondary); font-weight:600;">${activeClipIdx + 1} / ${clips.length}</span>
            <button class="btn btn-secondary btn-sm" id="vf-next" ${activeClipIdx >= clips.length - 1 ? 'disabled' : ''}>Наст. →</button>
          </div>
        `}
      </div>

      ${activeProvider === 'vocaflare' && clips[activeClipIdx] ? (() => {
        const clip = clips[activeClipIdx];
        const embedUrl = `https://www.youtube.com/embed/${encodeURIComponent(clip.video_id)}?start=${clip.start}&autoplay=1&rel=0&cc_load_policy=1`;
        return `
          <div class="video-embed-frame">
            <iframe src="${embedUrl}" title="Native pronunciation video" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen></iframe>
          </div>
          <div style="margin-top:12px; padding:12px 14px; border-radius:12px; background:var(--bg-input); border:1px solid var(--border);">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:5px; flex-wrap:wrap;">
              <span style="font-size:12px; font-weight:600; color:var(--text-secondary);">📺 ${esc(clip.channel || 'YouTube')}</span>
              <div style="display:flex; gap:6px;">
                ${clip.cefr ? `<span class="chip chip-accent">${esc(clip.cefr)}</span>` : ''}
                ${clip.accent ? `<span class="chip">${esc(clip.accent)}</span>` : ''}
              </div>
            </div>
            ${clip.text ? `<div style="font-size:14.5px; line-height:1.5; color:var(--text);">«${esc(clip.text)}»</div>` : ''}
          </div>
        `;
      })() : `
        <div id="yg-stage" class="video-yg-stage">
          <div id="yg-widget-mount"></div>
          <div id="yg-loading-note" style="padding:36px 16px; text-align:center; color:var(--text-secondary); font-size:13px;">
            <div class="spinner" style="margin:0 auto 10px;"></div>
            Підключаємо YouGlish-плеєр для «<strong>${esc(cleanWord)}</strong>»...
          </div>
        </div>
      `}

      <div style="margin-top:14px; padding-top:12px; border-top:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" id="vm-tts">🔊 Озвучити голосом</button>
        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          <a class="btn btn-ghost btn-sm" href="${esc(ygUrls[activeAccent] || ygUrls.all || '#')}" target="_blank" rel="noopener">YouGlish ↗</a>
          <a class="btn btn-ghost btn-sm" href="${esc(data.sayitvid_url || '#')}" target="_blank" rel="noopener">SayItVid ↗</a>
          ${!data.vocaflare_configured ? `<button class="btn btn-ghost btn-sm" id="vm-go-settings" title="Налаштувати VocaFlare API">⚙️ VocaFlare API</button>` : ''}
        </div>
      </div>
    `;

    body.querySelectorAll('[data-vp]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        activeProvider = b.dataset.vp;
        renderBody();
      });
    });

    body.querySelectorAll('[data-acc]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        activeAccent = b.dataset.acc;
        renderBody();
      });
    });

    body.querySelector('#vf-prev')?.addEventListener('click', () => {
      if (activeClipIdx > 0) {
        activeClipIdx -= 1;
        renderBody();
      }
    });
    body.querySelector('#vf-next')?.addEventListener('click', () => {
      if (activeClipIdx < clips.length - 1) {
        activeClipIdx += 1;
        renderBody();
      }
    });
    body.querySelector('#vm-tts')?.addEventListener('click', () => speakEnglish(cleanWord));
    body.querySelector('#vm-go-settings')?.addEventListener('click', () => {
      app.closeModal();
      app.navigate('settings');
    });

    if (activeProvider === 'youglish') {
      mountYouGlishWidget();
    }
  }

  async function mountYouGlishWidget() {
    const YG = await loadYouGlishScript();
    const mount = document.querySelector('#yg-widget-mount');
    const note = document.querySelector('#yg-loading-note');
    if (!mount) return;

    if (!YG || typeof YG.Widget !== 'function') {
      if (note) {
        note.innerHTML = `
          <div style="font-size:28px; margin-bottom:6px;">🎬</div>
          <div style="font-weight:600; color:var(--text); margin-bottom:4px;">Плеєр YouGlish не завантажився (перевір інтернет або блокувальник)</div>
          <p style="font-size:12.5px; color:var(--text-muted); margin-bottom:12px;">Ти можеш миттєво відкрити відео-вимову напряму на YouGlish або SayItVid:</p>
          <div style="display:flex; gap:8px; justify-content:center;">
            <a class="btn btn-primary btn-sm" href="${esc(data.youglish_urls?.[activeAccent] || data.youglish_urls?.all || '#')}" target="_blank" rel="noopener">Відкрити на YouGlish ↗</a>
            <a class="btn btn-secondary btn-sm" href="${esc(data.sayitvid_url || '#')}" target="_blank" rel="noopener">Відкрити на SayItVid ↗</a>
          </div>
        `;
      }
      return;
    }

    try {
      if (note) note.remove();
      const uid = `yg-player-${Date.now()}`;
      mount.innerHTML = `<div id="${uid}"></div>`;
      const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
      const widget = new YG.Widget(uid, {
        width: 540,
        components: 72, // video + caption + controls (clean, compact)
        backgroundColor: isDark ? '161b28' : 'ffffff',
        titleColor: isDark ? 'eef1f7' : '111827',
        captionColor: isDark ? 'eef1f7' : '111827',
        markerColor: isDark ? '7b6eff' : '5b4ee6',
        events: {
          onFetchDone: (ev) => {
            if (ev.totalResult === 0 && mount) {
              mount.innerHTML = `
                <div style="padding:28px; text-align:center; color:var(--text-secondary);">
                  Відео для «<strong>${esc(cleanWord)}</strong>» із цим акцентом не знайдено. Спробуй перемкнути на <strong>🌍 Всі</strong> або відкрий на SayItVid.
                </div>
              `;
            }
          },
        },
      });
      if (activeAccent === 'all') {
        widget.fetch(cleanWord, 'english');
      } else {
        widget.fetch(cleanWord, 'english', activeAccent);
      }
    } catch {
      if (note) note.textContent = 'Не вдалося ініціалізувати віджет. Скористайся посиланнями нижче.';
    }
  }

  renderBody();
}
