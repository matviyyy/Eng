/**
 * Reusable Interactive English Text Engine:
 * - Renders English text with clickable word tokens & subtle vocabulary mastery highlights.
 * - Supports BOTH:
 *     1) Clicking any single word -> instant floating translation card
 *     2) Drag-selecting ANY multi-word phrase / collocation -> instant phrase translation card
 * - Automatically extracts the exact surrounding sentence for 1-click "Add to Vocabulary" (as Example #1!).
 * - Integrates instant TTS playback and Native Video Pronunciation modal!
 */

import { api } from './api.js';
import { sfx, speakEnglish } from './audio.js';
import { esc } from './utils.js';
import { openVideoPronunciationModal } from './video_modal.js';

let activePopoverEl = null;
let outsideClickHandler = null;
let escKeyHandler = null;

export function closeInteractivePopover() {
  if (activePopoverEl) {
    activePopoverEl.remove();
    activePopoverEl = null;
  }
  if (outsideClickHandler) {
    document.removeEventListener('mousedown', outsideClickHandler);
    outsideClickHandler = null;
  }
  if (escKeyHandler) {
    document.removeEventListener('keydown', escKeyHandler);
    escKeyHandler = null;
  }
}

/**
 * Tokenizes English prose into clickable `.itok` spans while preserving exact spaces & punctuation
 * so native multi-word text selection works seamlessly.
 */
export function renderInteractiveText(text, knownWordsMap = {}, highlightKnown = true) {
  const src = String(text || '');
  const re = /([A-Za-z]+(?:['’-][A-Za-z]+)*)/g;
  let out = '';
  let lastIdx = 0;
  let m;
  while ((m = re.exec(src)) !== null) {
    if (m.index > lastIdx) {
      out += esc(src.slice(lastIdx, m.index));
    }
    const token = m[0];
    const low = token.toLowerCase();
    const known = knownWordsMap?.[low];
    let cls = 'itok';
    if (highlightKnown && known) {
      cls += known.mastery_level >= 4 ? ' itok-mastered' : ' itok-known';
    }
    out += `<span class="${cls}" data-word="${esc(token)}">${esc(token)}</span>`;
    lastIdx = re.lastIndex;
  }
  if (lastIdx < src.length) {
    out += esc(src.slice(lastIdx));
  }
  return out;
}

/**
 * Extracts the surrounding sentence containing the clicked/selected phrase from its parent block.
 */
function extractContextSentence(blockText, targetPhrase) {
  const full = String(blockText || '').replace(/\s+/g, ' ').trim();
  if (!full) return '';
  if (full.length <= 220) return full;
  const sentences = full.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || [full];
  const lowTarget = targetPhrase.toLowerCase().trim();
  const match = sentences.find((s) => s.toLowerCase().includes(lowTarget));
  const best = (match || sentences[0] || full).trim();
  return best.length > 250 ? best.slice(0, 247).trim() + '...' : best;
}

function positionPopover(pop, rect) {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const pw = Math.min(360, vw - 24);
  pop.style.width = `${pw}px`;
  // Measure height after mount
  const ph = pop.offsetHeight || 220;
  let left = rect.left + rect.width / 2 - pw / 2;
  left = Math.max(12, Math.min(vw - pw - 12, left));
  let top = rect.bottom + 10;
  if (top + ph > vh - 14) {
    top = Math.max(12, rect.top - ph - 10);
  }
  pop.style.left = `${Math.round(left)}px`;
  pop.style.top = `${Math.round(top)}px`;
}

/**
 * Attaches click-word & drag-select-phrase translation popover to a container with `.itok` spans.
 *
 * opts:
 *   - app: LexiQuestApp instance
 *   - category: string (e.g. 'Читалка' | 'Вікторина' | 'Прислів\'я' | 'Факти')
 *   - bookId: optional number
 *   - getProgress: optional () => { chapter_index, page_index, scroll_pct }
 *   - onWordSaved: optional (word, knownWordsMap) => void
 */
export function attachInteractiveText(rootEl, opts = {}) {
  if (!rootEl) return;

  async function openLookupPopover(selectedText, contextSentence, anchorRect) {
    const clean = String(selectedText || '').replace(/\s+/g, ' ').trim();
    if (!clean || !/[A-Za-z]/.test(clean) || clean.length > 110) return;

    closeInteractivePopover();

    const pop = document.createElement('div');
    pop.className = 'reader-popover';
    pop.innerHTML = `
      <div class="reader-pop-top">
        <div style="font-weight:800; font-size:16px; color:var(--text);">${esc(clean)}</div>
        <button class="icon-btn" id="rp-close" style="width:26px; height:26px; font-size:12px;">✕</button>
      </div>
      <div style="display:flex; align-items:center; gap:8px; padding:10px 0; color:var(--text-secondary); font-size:13px;">
        <div class="spinner" style="width:16px; height:16px; border-width:2px;"></div>
        <span>Перекладаємо...</span>
      </div>
    `;
    document.body.appendChild(pop);
    activePopoverEl = pop;
    positionPopover(pop, anchorRect);

    pop.querySelector('#rp-close')?.addEventListener('click', closeInteractivePopover);

    outsideClickHandler = (ev) => {
      if (activePopoverEl && !activePopoverEl.contains(ev.target)) {
        closeInteractivePopover();
      }
    };
    setTimeout(() => document.addEventListener('mousedown', outsideClickHandler), 30);

    escKeyHandler = (ev) => {
      if (ev.key === 'Escape') closeInteractivePopover();
    };
    document.addEventListener('keydown', escKeyHandler);

    try {
      const prog = opts.getProgress ? opts.getProgress() : {};
      const res = await api.inlineLookup({
        text: clean,
        context_sentence: contextSentence,
        book_id: opts.bookId || undefined,
        chapter_index: prog.chapter_index || 0,
        page_index: prog.page_index || 0,
        scroll_pct: prog.scroll_pct || 0,
      });

      if (!activePopoverEl || activePopoverEl !== pop) return;

      const alts = (res.alt_translations || []).filter((a) => a && a !== res.translation).slice(0, 3);
      const isSaved = Boolean(res.in_vocabulary);

      pop.innerHTML = `
        <div class="reader-pop-top">
          <div style="min-width:0;">
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
              <span style="font-weight:800; font-size:17px; color:var(--text);">${esc(res.text || clean)}</span>
              ${res.cefr ? `<span class="chip chip-accent" style="padding:1px 7px; font-size:10.5px;">${esc(res.cefr)}</span>` : ''}
              ${res.is_phrase ? `<span class="chip chip-sky" style="padding:1px 7px; font-size:10.5px;">Вираз</span>` : ''}
            </div>
            ${res.phonetic || res.part_of_speech ? `
              <div style="font-size:12px; color:var(--text-muted); margin-top:2px;">
                ${esc(res.phonetic || '')} ${res.part_of_speech ? `· ${esc(res.part_of_speech)}` : ''}
              </div>
            ` : ''}
          </div>
          <button class="icon-btn" id="rp-close" style="width:26px; height:26px; font-size:12px; flex-shrink:0;">✕</button>
        </div>

        <div style="font-size:16px; font-weight:700; color:var(--accent); margin:8px 0 4px;">
          ${esc(res.translation || 'Переклад не знайдено')}
        </div>
        ${alts.length ? `<div style="font-size:12px; color:var(--text-secondary); margin-bottom:6px;">Також: ${esc(alts.join(', '))}</div>` : ''}
        ${res.definition_en ? `<div style="font-size:12px; color:var(--text-muted); line-height:1.4; margin-bottom:8px;">${esc(res.definition_en)}</div>` : ''}

        <div class="reader-pop-actions">
          <button class="btn btn-secondary btn-sm" id="rp-speak" title="Озвучити">🔊</button>
          <button class="btn btn-secondary btn-sm" id="rp-video" title="Відео-вимова від носіїв">🎬 Відео</button>
          <button class="btn ${isSaved ? 'btn-emerald' : 'btn-primary'} btn-sm" id="rp-save" style="flex:1;" ${isSaved ? 'disabled' : ''}>
            ${isSaved ? '✓ Вже у словнику' : '+ У словник'}
          </button>
        </div>
        ${contextSentence && !isSaved ? `
          <div style="font-size:11px; color:var(--text-muted); margin-top:7px; line-height:1.35;">
            Контекстне речення збережеться як Приклад #1 ✨
          </div>
        ` : ''}
      `;

      positionPopover(pop, anchorRect);
      pop.querySelector('#rp-close')?.addEventListener('click', closeInteractivePopover);
      pop.querySelector('#rp-speak')?.addEventListener('click', () => {
        speakEnglish(res.text || clean, { audioUrl: res.audio_url || '' });
      });
      pop.querySelector('#rp-video')?.addEventListener('click', () => {
        const w = res.text || clean;
        closeInteractivePopover();
        openVideoPronunciationModal(w, opts.app);
      });

      const saveBtn = pop.querySelector('#rp-save');
      saveBtn?.addEventListener('click', async () => {
        saveBtn.disabled = true;
        saveBtn.textContent = '⏳ Зберігаємо...';
        try {
          const curProg = opts.getProgress ? opts.getProgress() : {};
          const saved = await api.quickSaveFromContext({
            text: res.text || clean,
            translation: res.translation || '',
            context_sentence: contextSentence || '',
            category: opts.category || 'Читалка',
            book_id: opts.bookId || undefined,
            chapter_index: curProg.chapter_index || 0,
            page_index: curProg.page_index || 0,
            scroll_pct: curProg.scroll_pct || 0,
          });
          sfx.correct(2);
          saveBtn.className = 'btn btn-emerald btn-sm';
          saveBtn.textContent = '✓ Додано у словник!';
          opts.app?.toast(`Додано «${saved.word?.word || clean}» із 3 прикладами!`, 'ok');
          opts.onWordSaved?.(saved.word, saved.known_words);
          opts.app?.refreshBootstrap(true);
        } catch (err) {
          saveBtn.disabled = false;
          saveBtn.textContent = '+ У словник';
          opts.app?.toast(err.message || 'Помилка збереження', 'err');
        }
      });
    } catch (err) {
      if (activePopoverEl === pop) {
        pop.innerHTML = `
          <div class="reader-pop-top">
            <strong>${esc(clean)}</strong>
            <button class="icon-btn" id="rp-close" style="width:26px; height:26px; font-size:12px;">✕</button>
          </div>
          <div style="font-size:12.5px; color:var(--rose-text); padding-top:6px;">${esc(err.message || 'Не вдалося перекласти')}</div>
        `;
        pop.querySelector('#rp-close')?.addEventListener('click', closeInteractivePopover);
      }
    }
  }

  // Handle BOTH drag-selection of phrases AND single-click on words!
  rootEl.addEventListener('mouseup', (e) => {
    if (e.target.closest('button, a, input, select, textarea, .reader-popover')) return;
    const sel = window.getSelection();
    const selStr = sel ? sel.toString().replace(/\s+/g, ' ').trim() : '';

    // Case 1: User dragged across multiple words (phrase / collocation!)
    if (selStr && selStr.split(/\s+/).length >= 2 && selStr.length <= 100 && /[A-Za-z]/.test(selStr)) {
      try {
        const range = sel.getRangeAt(0);
        const rect = range.getBoundingClientRect();
        if (rect && rect.width > 0) {
          const block = e.target.closest('[data-itxt-block]') || rootEl;
          const ctx = extractContextSentence(block.textContent || '', selStr);
          openLookupPopover(selStr, ctx, rect);
          return;
        }
      } catch {}
    }

    // Case 2: Single click on an English word token
    const tok = e.target.closest('.itok');
    if (tok && tok.dataset.word) {
      const rect = tok.getBoundingClientRect();
      const block = tok.closest('[data-itxt-block]') || rootEl;
      const ctx = extractContextSentence(block.textContent || '', tok.dataset.word);
      openLookupPopover(tok.dataset.word, ctx, rect);
    }
  });
}
