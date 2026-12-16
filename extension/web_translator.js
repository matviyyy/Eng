/**
 * LexiQuest Everywhere (v2.0) — Shadow-DOM Web Translator Overlay for ANY Website.
 *
 * Works cleanly on Reddit, BBC, Wikipedia, Medium, GitHub, docs, etc.:
 * - Zero CSS interference (fully isolated inside Shadow DOM)
 * - 3 trigger modes (configurable in popup):
 *     1) 'selection_btn' (default): highlight any English word/phrase -> tiny "LQ" pill appears -> click to translate
 *     2) 'dblclick': double-click any English word -> instant translation popover
 *     3) 'alt_click': hold Alt + click any English word -> instant translation popover
 * - Extracts the surrounding sentence automatically as Example #1
 * - 1-click "+ У словник" saves directly into local LexiQuest with source_type='web'
 * - Respects per-domain blacklist and never activates inside inputs/editors or LexiQuest itself.
 */

(() => {
  // Never run inside LexiQuest's own local web app or chrome:// pages
  if (/^(127\.0\.0\.1|localhost)$/.test(location.hostname) && location.port === '8795') {
    return;
  }
  // Only run Web Translator in top frame (keeps video iframes clean for content.js!)
  if (window !== window.top) {
    return;
  }

  const HOST = (location.hostname || '').toLowerCase();
  const lookupCache = new Map();

  let prefs = {
    enabled: true,
    trigger: 'selection_btn', // 'selection_btn' | 'dblclick' | 'alt_click'
    blacklist: [],
  };

  function isActiveOnThisSite() {
    if (!prefs.enabled) return false;
    if (!HOST) return true;
    return !(prefs.blacklist || []).includes(HOST);
  }

  function loadPrefs() {
    try {
      chrome.storage.local.get(['lq_web_enabled', 'lq_web_trigger', 'lq_web_blacklist'], (res) => {
        prefs.enabled = res.lq_web_enabled !== false;
        prefs.trigger = res.lq_web_trigger || 'selection_btn';
        prefs.blacklist = Array.isArray(res.lq_web_blacklist) ? res.lq_web_blacklist : [];
        if (!isActiveOnThisSite()) {
          hideFloatingTrigger();
          closePopover();
        }
      });
    } catch {}
  }

  loadPrefs();
  try {
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area !== 'local') return;
      if ('lq_web_enabled' in changes) prefs.enabled = changes.lq_web_enabled.newValue !== false;
      if ('lq_web_trigger' in changes) prefs.trigger = changes.lq_web_trigger.newValue || 'selection_btn';
      if ('lq_web_blacklist' in changes) prefs.blacklist = Array.isArray(changes.lq_web_blacklist.newValue) ? changes.lq_web_blacklist.newValue : [];
      if (!isActiveOnThisSite()) {
        hideFloatingTrigger();
        closePopover();
      }
    });
  } catch {}

  function lqApi(path, method = 'GET', body = null) {
    return new Promise((resolve, reject) => {
      chrome.runtime.sendMessage({ type: 'LQ_API', path, method, body }, (resp) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
          return;
        }
        if (!resp || !resp.ok) {
          reject(new Error(resp?.error || 'LexiQuest не відповідає'));
          return;
        }
        resolve(resp.data);
      });
    });
  }

  function speakBrowserNeural(text) {
    if (!('speechSynthesis' in window) || !text) return;
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = 'en-US';
      const voices = window.speechSynthesis.getVoices() || [];
      const best =
        voices.find((v) => /^en/i.test(v.lang) && /online\s*\(natural\)|\bnatural\b/i.test(v.name)) ||
        voices.find((v) => /^en/i.test(v.lang) && /google/i.test(v.name)) ||
        voices.find((v) => /^en/i.test(v.lang) && !/david|zira/i.test(v.name)) ||
        voices.find((v) => /^en/i.test(v.lang));
      if (best) u.voice = best;
      window.speechSynthesis.speak(u);
    } catch {}
  }

  function playPronunciation(text, audioUrl) {
    if (audioUrl && text.split(/\s+/).length <= 2) {
      chrome.runtime.sendMessage({ type: 'LQ_AUDIO_DATA_URL', url: audioUrl }, (resp) => {
        if (resp?.ok && resp.dataUrl) {
          const a = new Audio(resp.dataUrl);
          a.play().catch(() => speakBrowserNeural(text));
        } else {
          speakBrowserNeural(text);
        }
      });
      return;
    }
    speakBrowserNeural(text);
  }

  function esc(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function isEditable(el) {
    if (!el || el.nodeType !== 1) return false;
    const tag = el.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
    return Boolean(el.isContentEditable || el.closest?.('[contenteditable="true"], input, textarea'));
  }

  function extractContextSentence(node, targetText) {
    try {
      const el = node?.nodeType === 1 ? node : node?.parentElement;
      const block = el?.closest?.('p, li, blockquote, td, dd, h1, h2, h3, article, div') || el;
      const raw = (block?.textContent || '').replace(/\s+/g, ' ').trim();
      if (!raw || raw.length > 3500) return '';
      const sentences = raw.split(/(?<=[.!?])\s+/);
      const low = targetText.toLowerCase();
      for (const s of sentences) {
        if (s.toLowerCase().includes(low) && s.length >= 10 && s.length <= 280) {
          return s.trim();
        }
      }
      if (raw.length <= 260 && raw.toLowerCase().includes(low)) return raw;
    } catch {}
    return '';
  }

  function cleanSelectionText(raw) {
    const cleaned = String(raw || '')
      .replace(/\s+/g, ' ')
      .trim()
      .replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, '');
    if (!cleaned || cleaned.length < 2 || cleaned.length > 95) return '';
    // Must contain English letters and not be mostly Cyrillic
    if (!/[A-Za-z]{2,}/.test(cleaned)) return '';
    if (/[А-Яа-яІіЇїЄєҐґ]/.test(cleaned)) return '';
    if (cleaned.split(' ').length > 7) return '';
    return cleaned;
  }

  // ---------------- Isolated Shadow DOM Host ----------------
  let hostEl = null;
  let shadow = null;
  let triggerBtn = null;
  let popoverEl = null;
  let pendingSelection = null;

  function ensureShadowHost() {
    if (hostEl && hostEl.isConnected) return;
    hostEl = document.createElement('div');
    hostEl.id = 'lexiquest-everywhere-root';
    hostEl.style.cssText = 'position:fixed; inset:0; pointer-events:none; z-index:2147483647;';
    shadow = hostEl.attachShadow({ mode: 'open' });
    shadow.innerHTML = `
      <style>
        * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; }
        .lq-pill {
          position: fixed;
          pointer-events: auto;
          display: none;
          align-items: center;
          gap: 5px;
          padding: 5px 10px;
          border-radius: 99px;
          border: 1px solid rgba(123, 110, 255, 0.55);
          background: #141928;
          color: #f8fafc;
          font-size: 12px;
          font-weight: 700;
          cursor: pointer;
          box-shadow: 0 8px 22px rgba(15, 23, 42, 0.35);
          transition: transform 0.12s ease, background 0.12s ease;
        }
        .lq-pill:hover { transform: scale(1.06); background: #5b4ee6; }
        .lq-pop {
          position: fixed;
          pointer-events: auto;
          display: none;
          width: 310px;
          max-width: calc(100vw - 20px);
          background: #121726;
          color: #f1f5f9;
          border: 1px solid #2b3550;
          border-radius: 14px;
          padding: 13px 14px;
          box-shadow: 0 18px 44px rgba(0, 0, 0, 0.48);
          font-size: 13px;
          line-height: 1.45;
        }
        .lq-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
        .lq-word { font-size: 17px; font-weight: 800; color: #fff; word-break: break-word; }
        .lq-chip {
          display: inline-block;
          padding: 1px 7px;
          border-radius: 99px;
          font-size: 10.5px;
          font-weight: 700;
          background: rgba(123, 110, 255, 0.22);
          color: #c4b5fd;
          margin-left: 5px;
          vertical-align: middle;
        }
        .lq-meta { font-size: 11.5px; color: #94a3b8; margin-top: 2px; }
        .lq-tr { font-size: 16px; font-weight: 700; color: #818cf8; margin: 8px 0 4px; }
        .lq-alts { font-size: 12px; color: #cbd5e1; margin-bottom: 6px; }
        .lq-def { font-size: 11.5px; color: #94a3b8; margin-bottom: 8px; }
        .lq-ctx {
          font-size: 11.5px;
          color: #94a3b8;
          background: rgba(255,255,255,0.04);
          border-left: 2px solid #5b4ee6;
          padding: 5px 8px;
          border-radius: 6px;
          margin-bottom: 9px;
        }
        .lq-actions { display: flex; gap: 7px; align-items: center; }
        .lq-btn {
          border: 0;
          border-radius: 9px;
          padding: 7px 10px;
          font-size: 12.5px;
          font-weight: 700;
          cursor: pointer;
          transition: opacity 0.15s ease, background 0.15s ease;
        }
        .lq-btn:disabled { opacity: 0.72; cursor: default; }
        .lq-btn-primary { background: #5b4ee6; color: #fff; flex: 1; }
        .lq-btn-primary:hover:not(:disabled) { background: #6d61f0; }
        .lq-btn-ok { background: #10b981; color: #fff; flex: 1; }
        .lq-btn-sec { background: #1f273d; color: #e2e8f0; border: 1px solid #303b59; }
        .lq-btn-sec:hover { background: #2a3450; }
        .lq-close {
          background: transparent;
          border: 0;
          color: #94a3b8;
          font-size: 15px;
          cursor: pointer;
          padding: 2px 5px;
          border-radius: 6px;
        }
        .lq-close:hover { background: rgba(255,255,255,0.08); color: #fff; }
        .lq-err { color: #fb7185; font-size: 12px; margin-top: 6px; }
      </style>
      <button type="button" class="lq-pill" id="lq-pill">✨ LQ Переклад</button>
      <div class="lq-pop" id="lq-pop"></div>
    `;
    document.documentElement.appendChild(hostEl);
    triggerBtn = shadow.getElementById('lq-pill');
    popoverEl = shadow.getElementById('lq-pop');

    triggerBtn.addEventListener('mousedown', (e) => {
      e.preventDefault();
      e.stopPropagation();
    });
    triggerBtn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (pendingSelection) {
        const { text, context, rect } = pendingSelection;
        hideFloatingTrigger();
        openPopover(text, context, rect);
      }
    });
  }

  function positionBox(el, rect, widthEst, heightEst) {
    const pad = 10;
    let left = rect.left + rect.width / 2 - widthEst / 2;
    left = Math.max(pad, Math.min(window.innerWidth - widthEst - pad, left));
    let top = rect.bottom + 8;
    if (top + heightEst > window.innerHeight - pad) {
      top = Math.max(pad, rect.top - heightEst - 8);
    }
    el.style.left = `${Math.round(left)}px`;
    el.style.top = `${Math.round(top)}px`;
  }

  function showFloatingTrigger(text, context, rect) {
    ensureShadowHost();
    pendingSelection = { text, context, rect };
    triggerBtn.style.display = 'inline-flex';
    positionBox(triggerBtn, rect, 118, 30);
  }

  function hideFloatingTrigger() {
    pendingSelection = null;
    if (triggerBtn) triggerBtn.style.display = 'none';
  }

  function closePopover() {
    if (popoverEl) {
      popoverEl.style.display = 'none';
      popoverEl.innerHTML = '';
    }
  }

  function renderPopoverData(clean, res, context, rect) {
    const alts = (res.alt_translations || []).filter((x) => x && x !== res.translation).slice(0, 3);
    const inVocab = Boolean(res.in_vocabulary);
    const shortCtx = context && context.length > 150 ? `${context.slice(0, 148)}…` : context;

    popoverEl.innerHTML = `
      <div class="lq-top">
        <div style="min-width:0;">
          <div>
            <span class="lq-word">${esc(res.text || clean)}</span>
            ${res.cefr ? `<span class="lq-chip">${esc(res.cefr)}</span>` : ''}
          </div>
          ${res.phonetic || (res.part_of_speech && res.part_of_speech !== 'word') ? `
            <div class="lq-meta">${esc(res.phonetic || '')} ${res.part_of_speech && res.part_of_speech !== 'word' ? `· ${esc(res.part_of_speech)}` : ''}</div>
          ` : ''}
        </div>
        <button type="button" class="lq-close" id="lq-close">✕</button>
      </div>
      <div class="lq-tr">${esc(res.translation || 'Переклад не знайдено')}</div>
      ${alts.length ? `<div class="lq-alts">Також: ${esc(alts.join(', '))}</div>` : ''}
      ${res.definition_en ? `<div class="lq-def">${esc(res.definition_en)}</div>` : ''}
      ${shortCtx ? `<div class="lq-ctx">«${esc(shortCtx)}»</div>` : ''}
      <div class="lq-actions">
        <button type="button" class="lq-btn lq-btn-sec" id="lq-speak" title="Озвучити">🔊</button>
        <button type="button" class="lq-btn ${inVocab ? 'lq-btn-ok' : 'lq-btn-primary'}" id="lq-save" ${inVocab ? 'disabled' : ''}>
          ${inVocab ? '✓ Вже у словнику' : '+ У словник'}
        </button>
      </div>
    `;
    popoverEl.style.display = 'block';
    positionBox(popoverEl, rect, 310, Math.min(300, popoverEl.offsetHeight || 220));

    popoverEl.querySelector('#lq-close')?.addEventListener('click', closePopover);
    popoverEl.querySelector('#lq-speak')?.addEventListener('click', () => {
      playPronunciation(res.text || clean, res.audio_url || '');
    });

    const saveBtn = popoverEl.querySelector('#lq-save');
    saveBtn?.addEventListener('click', async () => {
      saveBtn.disabled = true;
      saveBtn.textContent = '⏳ Зберігаємо...';
      try {
        await lqApi('/api/reader/quick-save', 'POST', {
          text: res.text || clean,
          translation: res.translation || '',
          context_sentence: context || '',
          category: `Web: ${HOST.replace(/^www\./, '').slice(0, 24) || 'Інтернет'}`,
          source_type: 'web',
          source_title: (document.title || HOST).slice(0, 120),
        });
        saveBtn.className = 'lq-btn lq-btn-ok';
        saveBtn.textContent = '✓ Додано у LexiQuest!';
        const k = clean.toLowerCase();
        if (lookupCache.has(k)) lookupCache.set(k, { ...lookupCache.get(k), in_vocabulary: true });
      } catch (err) {
        saveBtn.disabled = false;
        saveBtn.textContent = '+ У словник';
        const errDiv = document.createElement('div');
        errDiv.className = 'lq-err';
        errDiv.textContent = err.message || 'Помилка збереження';
        popoverEl.appendChild(errDiv);
      }
    });
  }

  async function openPopover(text, context, rect) {
    ensureShadowHost();
    const low = text.toLowerCase();
    const cached = lookupCache.get(low);
    if (cached && cached.translation) {
      renderPopoverData(text, cached, context, rect);
      return;
    }

    popoverEl.innerHTML = `
      <div class="lq-top">
        <span class="lq-word">${esc(text)}</span>
        <button type="button" class="lq-close" id="lq-close">✕</button>
      </div>
      <div class="lq-meta" style="margin-top:8px;">⏳ Перекладаємо через LexiQuest...</div>
    `;
    popoverEl.style.display = 'block';
    positionBox(popoverEl, rect, 310, 110);
    popoverEl.querySelector('#lq-close')?.addEventListener('click', closePopover);

    try {
      const res = await lqApi('/api/reader/lookup', 'POST', {
        text,
        context_sentence: context || '',
      });
      if (res && res.translation) {
        lookupCache.set(low, res);
      }
      if (popoverEl.style.display !== 'none') {
        renderPopoverData(text, res || { text, translation: '' }, context, rect);
      }
    } catch (err) {
      if (popoverEl.style.display !== 'none') {
        popoverEl.innerHTML = `
          <div class="lq-top">
            <span class="lq-word">${esc(text)}</span>
            <button type="button" class="lq-close" id="lq-close">✕</button>
          </div>
          <div class="lq-err">⚠️ ${esc(err.message || 'Запусти LexiQuest.vbs!')}</div>
        `;
        popoverEl.querySelector('#lq-close')?.addEventListener('click', closePopover);
      }
    }
  }

  // ---------------- Event Listeners ----------------
  function getWordAtPoint(x, y) {
    let range = null;
    if (document.caretRangeFromPoint) {
      range = document.caretRangeFromPoint(x, y);
    } else if (document.caretPositionFromPoint) {
      const pos = document.caretPositionFromPoint(x, y);
      if (pos) {
        range = document.createRange();
        range.setStart(pos.offsetNode, pos.offset);
      }
    }
    if (!range || range.startContainer.nodeType !== 3) return null;
    const text = range.startContainer.textContent || '';
    let s = range.startOffset;
    let e = range.startOffset;
    const isWordCh = (ch) => /[A-Za-z'’-]/.test(ch);
    while (s > 0 && isWordCh(text[s - 1])) s--;
    while (e < text.length && isWordCh(text[e])) e++;
    const word = cleanSelectionText(text.slice(s, e));
    if (!word) return null;
    const wRange = document.createRange();
    wRange.setStart(range.startContainer, s);
    wRange.setEnd(range.startContainer, e);
    return { word, rect: wRange.getBoundingClientRect(), node: range.startContainer };
  }

  // Click outside shadow host closes popover/trigger
  document.addEventListener('mousedown', (e) => {
    if (hostEl && (e.target === hostEl || e.composedPath?.().includes(hostEl))) return;
    hideFloatingTrigger();
    closePopover();
  }, true);

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      hideFloatingTrigger();
      closePopover();
    }
  });

  // 1. Alt + Click (always available in alt_click mode, and as instant shortcut!)
  document.addEventListener('click', (e) => {
    if (!isActiveOnThisSite() || !e.altKey || isEditable(e.target)) return;
    if (hostEl && e.composedPath?.().includes(hostEl)) return;
    const hit = getWordAtPoint(e.clientX, e.clientY);
    if (!hit) return;
    e.preventDefault();
    e.stopPropagation();
    const ctx = extractContextSentence(hit.node, hit.word);
    openPopover(hit.word, ctx, hit.rect);
  }, true);

  // 2. Double-click on an English word
  document.addEventListener('dblclick', (e) => {
    if (!isActiveOnThisSite() || isEditable(e.target)) return;
    if (hostEl && e.composedPath?.().includes(hostEl)) return;
    if (prefs.trigger !== 'dblclick' && !e.altKey) return;
    const sel = window.getSelection();
    const clean = cleanSelectionText(sel ? sel.toString() : '');
    if (!clean) return;
    const rect = sel.rangeCount ? sel.getRangeAt(0).getBoundingClientRect() : null;
    if (!rect || (rect.width === 0 && rect.height === 0)) return;
    const ctx = extractContextSentence(sel.anchorNode || e.target, clean);
    hideFloatingTrigger();
    openPopover(clean, ctx, rect);
  });

  // 3. Selection highlight -> show tiny "✨ LQ Переклад" pill
  document.addEventListener('mouseup', (e) => {
    if (!isActiveOnThisSite() || isEditable(e.target)) return;
    if (hostEl && e.composedPath?.().includes(hostEl)) return;
    if (prefs.trigger !== 'selection_btn') return;

    setTimeout(() => {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed) {
        hideFloatingTrigger();
        return;
      }
      const clean = cleanSelectionText(sel.toString());
      if (!clean) {
        hideFloatingTrigger();
        return;
      }
      try {
        const rect = sel.getRangeAt(0).getBoundingClientRect();
        if (rect && (rect.width > 0 || rect.height > 0)) {
          const ctx = extractContextSentence(sel.anchorNode || e.target, clean);
          showFloatingTrigger(clean, ctx, rect);
        }
      } catch {}
    }, 20);
  });
})();
