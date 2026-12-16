/**
 * "✨ Історія з твоїх слів" — Long Personalized Stories (2-5 min reading) integrated into Reader.
 * - Generates engaging 450-900 word stories weaving 10-24 words from the learner's own dictionary.
 * - Highlights all target words inside interactive clickable prose (0ms translation + save).
 * - Paragraph-by-paragraph Neural TTS read-aloud + 1-click "Save to Library" (books table).
 */

import { api } from '../api.js';
import { sfx, speakEnglish, stopSpeech } from '../audio.js';
import { attachInteractiveText, prefetchTextWords, renderInteractiveText } from '../interactive_text.js';
import { esc } from '../utils.js';

let readingAloudActive = false;

export function stopStoryReadAloud() {
  readingAloudActive = false;
  stopSpeech();
}

export async function renderStoriesTab(slot, app, { onSavedToLibrary } = {}) {
  stopStoryReadAloud();
  slot.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Завантажуємо генератор історій...</p></div>`;

  let data;
  try {
    data = await api.listStories();
  } catch (err) {
    slot.innerHTML = `<div class="card"><p style="color:var(--rose);">Помилка: ${esc(err.message)}</p></div>`;
    return;
  }

  let genres = data.genres || [];
  let lengths = data.lengths || [];
  let stories = data.stories || [];
  let categories = data.categories || [];
  let knownWords = data.known_words || {};
  const aiConfig = data.ai_config || { configured: false, provider: 'gemini' };

  let selGenre = 'detective';
  let selLength = 'medium';
  let selCefr = 'B1';
  let selPool = 'smart';
  let selCategory = '';
  let selWordCount = 14;
  let customTopic = '';
  let generating = false;

  async function refreshStories() {
    try {
      const fresh = await api.listStories();
      stories = fresh.stories || [];
      knownWords = fresh.known_words || knownWords;
    } catch {}
  }

  function renderGenerator() {
    stopStoryReadAloud();
    slot.innerHTML = `
      ${!aiConfig.configured ? `
        <div class="card" style="margin-bottom:18px; border-left:4px solid var(--amber);">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
            <div>
              <strong>🤖 Для генерації персональних історій потрібен безкоштовний AI-ключ (Gemini або Groq)</strong>
              <div style="font-size:13px; color:var(--text-secondary); margin-top:3px;">
                Налаштуй ключ один раз у <em>Профілі та оновлення → AI-репетитор</em> — і зможеш створювати оповідання на 2–5 хвилин прямо зі своїх слів!
              </div>
            </div>
            <button class="btn btn-primary btn-sm" id="st-go-settings">⚙️ Налаштувати ключ →</button>
          </div>
        </div>
      ` : ''}

      <div class="card" style="margin-bottom:20px;">
        <div class="card-title">
          <span>✨ Створити оповідання зі своїх слів</span>
          <span class="chip chip-accent">2–5 хв читання · живий сюжет</span>
        </div>

        <form id="story-gen-form" style="display:flex; flex-direction:column; gap:14px;">
          <div class="grid-2">
            <div>
              <label class="label">Жанр історії</label>
              <select class="select" id="sg-genre">
                ${genres.map((g) => `<option value="${esc(g.id)}" ${selGenre === g.id ? 'selected' : ''}>${esc(g.label)}</option>`).join('')}
              </select>
            </div>
            <div>
              <label class="label">Обсяг оповідання</label>
              <select class="select" id="sg-length">
                ${lengths.map((l) => `<option value="${esc(l.id)}" ${selLength === l.id ? 'selected' : ''}>${esc(l.label)}</option>`).join('')}
              </select>
            </div>
          </div>

          <div class="grid-3">
            <div>
              <label class="label">Рівень англійської (CEFR)</label>
              <select class="select" id="sg-cefr">
                ${['A2', 'B1', 'B2', 'C1'].map((lv) => `<option value="${lv}" ${selCefr === lv ? 'selected' : ''}>${lv}</option>`).join('')}
              </select>
            </div>
            <div>
              <label class="label">Які слова вплести в сюжет</label>
              <select class="select" id="sg-pool">
                <option value="smart" ${selPool === 'smart' ? 'selected' : ''}>🧠 Розумний підбір (на повторенні + нові)</option>
                <option value="weak" ${selPool === 'weak' ? 'selected' : ''}>🩺 Найскладніші слова</option>
                <option value="recent" ${selPool === 'recent' ? 'selected' : ''}>🆕 Останні додані</option>
                <option value="random" ${selPool === 'random' ? 'selected' : ''}>🎲 Випадкові зі словника</option>
              </select>
            </div>
            <div>
              <label class="label">Кількість слів: <strong id="sg-wc-lbl">${selWordCount}</strong></label>
              <input type="range" id="sg-wc" min="8" max="24" step="2" value="${selWordCount}" style="width:100%; accent-color:var(--accent); margin-top:8px;" />
            </div>
          </div>

          <div class="grid-2">
            <div>
              <label class="label">Фільтр по категорії (необов'язково)</label>
              <select class="select" id="sg-cat">
                <option value="">Усі категорії словника</option>
                ${categories.map((c) => `<option value="${esc(c.category)}" ${selCategory === c.category ? 'selected' : ''}>${esc(c.category)} (${c.total})</option>`).join('')}
              </select>
            </div>
            <div>
              <label class="label">Побажання до сюжету (необов'язково)</label>
              <input class="input" id="sg-topic" value="${esc(customTopic)}" placeholder="Наприклад: про нічний потяг до Единбурга або стартап у кав'ярні..." />
            </div>
          </div>

          <div style="display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;">
            <span style="font-size:12.5px; color:var(--text-muted);">
              Усі вплетені слова будуть підсвічені, а будь-яке незнайоме слово в тексті перекладається в 1 клік!
            </span>
            <button type="submit" class="btn btn-primary" id="sg-submit" ${generating || !aiConfig.configured ? 'disabled' : ''}>
              ${generating ? '⏳ Пишемо оповідання (~10–20 сек)...' : '✨ Згенерувати історію'}
            </button>
          </div>
        </form>
      </div>

      ${stories.length ? `
        <div>
          <h2 style="font-size:15.5px; font-weight:700; margin-bottom:10px;">📚 Твої згенеровані історії (${stories.length})</h2>
          <div class="grid-2">
            ${stories.map((st) => {
              const mins = Math.max(1, Math.round((st.word_count || 400) / 180));
              const usedCnt = (st.target_words || []).filter((x) => x.used_in_story).length;
              return `
                <div class="card card-hover" style="display:flex; flex-direction:column; gap:8px;">
                  <div style="display:flex; justify-content:space-between; gap:8px; align-items:flex-start;">
                    <strong style="font-size:16px; line-height:1.3;">${esc(st.title)}</strong>
                    <span class="chip chip-accent" style="font-size:11px;">${esc(st.cefr)}</span>
                  </div>
                  ${st.summary_uk ? `<p style="font-size:13px; color:var(--text-secondary); line-height:1.45;">${esc(st.summary_uk)}</p>` : ''}
                  <div style="display:flex; gap:6px; flex-wrap:wrap; font-size:11.5px; color:var(--text-muted);">
                    <span>📖 ~${mins} хв (${st.word_count || 0} слів)</span>
                    <span>· 🎯 ${usedCnt}/${(st.target_words || []).length} твоїх слів</span>
                    ${st.saved_book_id ? `<span style="color:var(--emerald-text);">· ✓ У бібліотеці</span>` : ''}
                  </div>
                  <div style="display:flex; gap:8px; margin-top:auto; padding-top:6px;">
                    <button class="btn btn-primary btn-sm" style="flex:1;" data-open-story="${st.id}">📖 Читати історію</button>
                    <button class="btn btn-ghost btn-sm" data-del-story="${st.id}" title="Видалити">🗑️</button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      ` : ''}
    `;

    slot.querySelector('#st-go-settings')?.addEventListener('click', () => app.navigate('settings'));
    const lenEl = slot.querySelector('#sg-length');
    const wcEl = slot.querySelector('#sg-wc');
    const wcLbl = slot.querySelector('#sg-wc-lbl');
    lenEl?.addEventListener('change', () => {
      selLength = lenEl.value;
      selWordCount = selLength === 'long' ? 20 : 14;
      if (wcEl) wcEl.value = String(selWordCount);
      if (wcLbl) wcLbl.textContent = String(selWordCount);
    });
    wcEl?.addEventListener('input', () => {
      selWordCount = Number(wcEl.value);
      if (wcLbl) wcLbl.textContent = String(selWordCount);
    });

    slot.querySelector('#story-gen-form')?.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      if (generating) return;
      selGenre = slot.querySelector('#sg-genre').value;
      selLength = slot.querySelector('#sg-length').value;
      selCefr = slot.querySelector('#sg-cefr').value;
      selPool = slot.querySelector('#sg-pool').value;
      selCategory = slot.querySelector('#sg-cat').value;
      customTopic = slot.querySelector('#sg-topic').value.trim();

      generating = true;
      renderGenerator();
      try {
        const res = await api.generateStory({
          genre: selGenre,
          length_mode: selLength,
          cefr: selCefr,
          word_pool: selPool,
          category: selCategory,
          word_count: selWordCount,
          custom_topic: customTopic,
        });
        generating = false;
        if (res.story) {
          sfx.victory();
          await refreshStories();
          renderStoryReader(res.story);
        }
      } catch (err) {
        generating = false;
        app.toast(err.message || 'Не вдалося згенерувати історію', 'err');
        renderGenerator();
      }
    });

    slot.querySelectorAll('[data-open-story]').forEach((b) => {
      b.addEventListener('click', () => {
        const st = stories.find((x) => x.id === Number(b.dataset.openStory));
        if (st) { sfx.click(); renderStoryReader(st); }
      });
    });
    slot.querySelectorAll('[data-del-story]').forEach((b) => {
      b.addEventListener('click', async () => {
        if (!confirm('Видалити цю історію?')) return;
        await api.deleteStory(Number(b.dataset.delStory));
        await refreshStories();
        renderGenerator();
      });
    });
  }

  function renderStoryReader(story) {
    stopStoryReadAloud();
    const paras = story.paragraphs || [];
    const targets = story.target_words || [];
    const targetWordsLower = new Set();
    for (const tw of targets) {
      const wl = String(tw.word || '').toLowerCase().trim();
      if (wl) targetWordsLower.add(wl);
      for (const v of (tw.spelling_variants || [])) {
        const vl = String(v || '').toLowerCase().trim();
        if (vl) targetWordsLower.add(vl);
      }
    }
    const mins = Math.max(1, Math.round((story.word_count || 400) / 180));
    const revealedTargets = new Set();

    function draw() {
      slot.innerHTML = `
        <div class="story-reader-wrap">
          <div class="card reader-toolbar" style="margin-bottom:12px;">
            <div style="display:flex; align-items:center; gap:10px; flex:1; min-width:0;">
              <button class="btn btn-secondary btn-sm" id="sr-back">← Усі історії</button>
              <div style="min-width:0;">
                <div style="font-weight:700; font-size:15.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${esc(story.title)}</div>
                <div style="font-size:12px; color:var(--text-secondary);">CEFR ${esc(story.cefr)} · ~${mins} хв читання (${story.word_count || 0} слів)</div>
              </div>
            </div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <button class="btn btn-secondary btn-sm" id="sr-listen">${readingAloudActive ? '⏹ Зупинити озвучку' : '🔊 Слухати історію'}</button>
              <button class="btn ${story.saved_book_id ? 'btn-emerald' : 'btn-primary'} btn-sm" id="sr-save-lib" ${story.saved_book_id ? 'disabled' : ''}>
                ${story.saved_book_id ? '✓ Збережено в Бібліотеці' : '💾 Зберегти в Бібліотеку'}
              </button>
            </div>
          </div>

          <!-- Target Vocabulary Strip -->
          <div class="card" style="margin-bottom:14px; padding:12px 14px;">
            <div style="font-size:12.5px; font-weight:700; margin-bottom:8px; color:var(--text-secondary);">
              🎯 Твої слова в цій історії (натисни на слово, щоб підглянути переклад та послухати):
            </div>
            <div style="display:flex; gap:7px; flex-wrap:wrap;">
              ${targets.map((tw, idx) => {
                const open = revealedTargets.has(idx);
                return `
                  <button type="button" class="story-word-pill ${tw.used_in_story ? 'in-text' : ''}" data-tw-idx="${idx}">
                    <strong>${esc(tw.word)}</strong>
                    ${open ? `<span class="story-word-tr">— ${esc(tw.translation)}</span>` : ''}
                  </button>
                `;
              }).join('')}
            </div>
          </div>

          <!-- Interactive Prose Paper -->
          <article class="reader-paper reader-font-serif" style="font-size:18px;">
            <div class="reader-chapter-head">
              <span>${esc(story.title)}</span>
              <span class="chip chip-accent" style="font-size:11px;">Клікай на будь-яке слово для перекладу</span>
            </div>
            <div class="reader-prose" id="sr-prose">
              ${paras.map((p, idx) => `
                <p data-itxt-block="1" data-story-para="${idx}">${renderInteractiveText(p, knownWords, true)}</p>
              `).join('')}
            </div>
          </article>
        </div>
      `;

      // Highlight target dictionary words distinctly inside the interactive prose!
      const proseEl = slot.querySelector('#sr-prose');
      proseEl?.querySelectorAll('.itok').forEach((sp) => {
        const w = (sp.dataset.word || '').toLowerCase();
        if (targetWordsLower.has(w)) {
          sp.classList.add('itok-story-target');
        } else {
          // Also check stem prefix for inflected forms (e.g., negotiated -> negotiate)
          for (const tw of targetWordsLower) {
            if (!tw.includes(' ') && tw.length >= 4 && w.startsWith(tw.slice(0, -1)) && Math.abs(w.length - tw.length) <= 4) {
              sp.classList.add('itok-story-target');
              break;
            }
          }
        }
      });

      attachInteractiveText(proseEl, {
        app,
        category: `Історія: ${story.title.slice(0, 26)}`,
        getKnownWords: () => knownWords,
        getSourceMeta: () => ({ source_type: 'ai_story', source_title: story.title }),
        onWordSaved: (_w, updatedMap) => {
          if (updatedMap) knownWords = updatedMap;
        },
      });
      prefetchTextWords(paras.join(' '), knownWords);

      slot.querySelector('#sr-back')?.addEventListener('click', () => {
        sfx.click();
        stopStoryReadAloud();
        renderGenerator();
      });

      slot.querySelector('#sr-save-lib')?.addEventListener('click', async (e) => {
        const btn = e.target;
        btn.disabled = true;
        btn.textContent = '⏳ Зберігаємо...';
        try {
          const res = await api.saveStoryToLibrary(story.id);
          story.saved_book_id = res.book?.id || 1;
          sfx.correct(2);
          app.toast('Історію збережено у «Мою бібліотеку»!', 'ok');
          onSavedToLibrary?.();
          draw();
        } catch (err) {
          btn.disabled = false;
          btn.textContent = '💾 Зберегти в Бібліотеку';
          app.toast(err.message, 'err');
        }
      });

      slot.querySelector('#sr-listen')?.addEventListener('click', () => {
        if (readingAloudActive) {
          stopStoryReadAloud();
          proseEl?.querySelectorAll('.story-para-speaking').forEach((el) => el.classList.remove('story-para-speaking'));
          const b = slot.querySelector('#sr-listen');
          if (b) b.textContent = '🔊 Слухати історію';
          return;
        }
        readingAloudActive = true;
        const b = slot.querySelector('#sr-listen');
        if (b) b.textContent = '⏹ Зупинити озвучку';
        let pIdx = 0;
        function speakNext() {
          if (!readingAloudActive || pIdx >= paras.length) {
            readingAloudActive = false;
            proseEl?.querySelectorAll('.story-para-speaking').forEach((el) => el.classList.remove('story-para-speaking'));
            const btnNow = slot.querySelector('#sr-listen');
            if (btnNow) btnNow.textContent = '🔊 Слухати історію';
            return;
          }
          proseEl?.querySelectorAll('.story-para-speaking').forEach((el) => el.classList.remove('story-para-speaking'));
          const pEl = proseEl?.querySelector(`[data-story-para="${pIdx}"]`);
          if (pEl) {
            pEl.classList.add('story-para-speaking');
            pEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
          }
          const text = paras[pIdx];
          pIdx += 1;
          speakEnglish(text, {
            onEnd: () => {
              if (readingAloudActive) setTimeout(speakNext, 260);
            },
          });
        }
        speakNext();
      });

      slot.querySelectorAll('[data-tw-idx]').forEach((b) => {
        b.addEventListener('click', () => {
          const i = Number(b.dataset.twIdx);
          const tw = targets[i];
          if (revealedTargets.has(i)) revealedTargets.delete(i);
          else {
            revealedTargets.add(i);
            if (tw) speakEnglish(tw.word, { audioUrl: tw.audio_url || '' });
          }
          draw();
        });
      });
    }

    draw();
  }

  renderGenerator();
}
