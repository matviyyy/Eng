/**
 * Smart Word Forge ("Додати слово"):
 * - Live automatic spelling variants (typo fixes, UK/US pairs, prefix completions, Ukrainian->English)
 * - Auto translation, IPA, pronunciation audio, CEFR, part of speech
 * - Guaranteed 3 editable example sentences with Ukrainian translations & 1-click regenerate!
 */

import { api } from '../api.js';
import { sfx, speakEnglish } from '../audio.js';
import { esc } from '../utils.js';
import { openVideoPronunciationModal } from '../video_modal.js';

export async function renderAddWordView(container, app, params = {}) {
  const categories = (app.state.categories || []).map((c) => c.category);
  let suggestTimer = null;
  let currentLookup = null;
  let shownExampleTexts = [];
  let lastSavedWord = null;
  let enrichToken = 0;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">✨ Додати нове слово</h1>
        <p class="page-subtitle">Почни друкувати — програма автоматично запропонує варіанти написання та додасть 3 речення-приклади для ігор</p>
      </div>
    </div>

    <div class="card" style="margin-bottom:18px;">
      <label class="label" for="forge-word-input">Введи слово англійською (або українською — підберемо англійські варіанти!)</label>
      <div class="forge-search-wrap">
        <input class="input forge-big-input" id="forge-word-input" placeholder="Наприклад: resilient, recieve, color, натхнення..." autocomplete="off" value="${esc(params.initialQuery || '')}" />
        <div class="forge-spinner" id="forge-spinner" hidden></div>
      </div>

      <div id="suggestions-wrap" class="suggestions-panel" hidden>
        <div class="suggestions-title" id="suggestions-title">Варіанти написання (натисни, щоб обрати):</div>
        <div class="suggestions-grid" id="suggestions-grid"></div>
      </div>
    </div>

    <div id="forge-duplicate-warn" hidden style="margin-bottom:16px;"></div>
    <div id="forge-success-banner" hidden style="margin-bottom:16px;"></div>

    <form id="word-forge-form" class="card">
      <div class="card-title">
        <span>📋 Картка слова та 3 речення-приклади</span>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <button type="button" class="btn btn-secondary btn-sm" id="btn-auto-enrich">🪄 Автозаповнити</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btn-play-preview">🔊 Прослухати</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btn-video-preview">🎬 Відео</button>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom:14px;">
        <div>
          <label class="label">Англійське слово *</label>
          <input class="input" id="f-word" required placeholder="resilient" />
        </div>
        <div>
          <label class="label">Український переклад *</label>
          <input class="input" id="f-translation" required placeholder="стійкий" />
          <div id="alt-trans-chips" style="display:flex; gap:6px; flex-wrap:wrap; margin-top:7px;"></div>
        </div>
      </div>

      <div class="grid-4" style="margin-bottom:14px;">
        <div>
          <label class="label">Транскрипція (IPA)</label>
          <input class="input" id="f-phonetic" placeholder="/rɪˈzɪl.jənt/" />
        </div>
        <div>
          <label class="label">Частина мови</label>
          <select class="select" id="f-pos">
            <option value="">Авто / Інше</option>
            <option value="noun">noun (іменник)</option>
            <option value="verb">verb (дієслово)</option>
            <option value="adjective">adjective (прикметник)</option>
            <option value="adverb">adverb (прислівник)</option>
            <option value="phrase">phrase (фраза / ідіома)</option>
          </select>
        </div>
        <div>
          <label class="label">Рівень CEFR</label>
          <select class="select" id="f-cefr">
            <option value="A1">A1</option>
            <option value="A2">A2</option>
            <option value="B1" selected>B1</option>
            <option value="B2">B2</option>
            <option value="C1">C1</option>
            <option value="C2">C2</option>
          </select>
        </div>
        <div>
          <label class="label">Тема / Категорія</label>
          <input class="input" id="f-category" list="cat-datalist" value="Мій словник" />
          <datalist id="cat-datalist">
            <option value="Мій словник"></option>
            ${categories.map((c) => `<option value="${esc(c)}"></option>`).join('')}
          </datalist>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom:16px;">
        <div>
          <label class="label">Варіанти написання / форми (через кому, напр. UK/US)</label>
          <input class="input" id="f-variants" placeholder="colour, resilience, resiliently" />
        </div>
        <div>
          <label class="label">Англійське тлумачення (необов'язково)</label>
          <input class="input" id="f-def" placeholder="Able to recover quickly from difficulties..." />
        </div>
      </div>

      <!-- 3 Example Sentences Section -->
      <div style="margin-bottom:18px;">
        <div class="card-title" style="margin-bottom:10px; gap:8px; flex-wrap:wrap;">
          <span style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <span>📖 3 речення-приклади (використовуються в іграх!)</span>
            <span id="ex-load-badge" class="chip" hidden style="font-size:11.5px;"></span>
          </span>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-regen-examples">↻ Інші 3 приклади</button>
        </div>

        <div style="display:flex; flex-direction:column; gap:12px;">
          ${[0, 1, 2].map((i) => `
            <div class="example-editor-card">
              <div class="example-editor-header">
                <span>Приклад #${i + 1}</span>
                <button type="button" class="btn btn-ghost btn-sm" data-play-ex="${i}">🔊 Послухати</button>
              </div>
              <input class="input" id="f-ex-en-${i}" placeholder="Підтягнеться автоматично (можна зберегти слово вже зараз — довантажиться у фоні!)" />
              <input class="input" id="f-ex-uk-${i}" placeholder="Український переклад речення..." />
            </div>
          `).join('')}
        </div>
      </div>

      <div style="display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; padding-top:12px; border-top:1px solid var(--border);">
        <label style="display:flex; align-items:center; gap:9px; cursor:pointer; font-size:14px;">
          <input type="checkbox" id="f-shared" checked style="width:18px; height:18px; accent-color:var(--accent);" />
          <span>💑 <strong>Спільне слово</strong> (буде доступне і тобі, і твоїй дівчині з окремим прогресом)</span>
        </label>

        <div style="display:flex; gap:10px;">
          <button type="button" class="btn btn-ghost" id="btn-reset-forge">Очистити</button>
          <button type="submit" class="btn btn-primary btn-lg" id="btn-save-word">💾 Зберегти слово + 3 приклади</button>
        </div>
      </div>
    </form>
  `;

  const searchInp = container.querySelector('#forge-word-input');
  const spinner = container.querySelector('#forge-spinner');
  const sugWrap = container.querySelector('#suggestions-wrap');
  const sugGrid = container.querySelector('#suggestions-grid');
  const sugTitle = container.querySelector('#suggestions-title');
  const dupWarn = container.querySelector('#forge-duplicate-warn');
  const okBanner = container.querySelector('#forge-success-banner');

  const fWord = container.querySelector('#f-word');
  const fTrans = container.querySelector('#f-translation');
  const fPhon = container.querySelector('#f-phonetic');
  const fPos = container.querySelector('#f-pos');
  const fCefr = container.querySelector('#f-cefr');
  const fCat = container.querySelector('#f-category');
  const fVars = container.querySelector('#f-variants');
  const fDef = container.querySelector('#f-def');
  const altChips = container.querySelector('#alt-trans-chips');
  const exLoadBadge = container.querySelector('#ex-load-badge');

  function setExBadge(text = '', cls = 'chip') {
    if (!exLoadBadge) return;
    if (!text) {
      exLoadBadge.hidden = true;
      return;
    }
    exLoadBadge.className = cls;
    exLoadBadge.textContent = text;
    exLoadBadge.hidden = false;
  }

  function renderAltChips(data) {
    const alts = [data.translation, ...(data.alt_translations || [])].filter(Boolean);
    const uniqueAlts = [...new Set(alts)];
    altChips.innerHTML = uniqueAlts.length > 1
      ? `<span style="font-size:11.5px; color:var(--text-muted); align-self:center;">Варіанти перекладу:</span>` +
        uniqueAlts.map((t) => `<button type="button" class="chip chip-btn" data-alt-tr="${esc(t)}">${esc(t)}</button>`).join('')
      : '';
    altChips.querySelectorAll('[data-alt-tr]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        fTrans.value = b.dataset.altTr;
      });
    });
  }

  function renderDuplicateNotice(data) {
    if (data.already_in_vocabulary) {
      dupWarn.hidden = false;
      dupWarn.innerHTML = `
        <div class="feedback-banner err" style="margin-top:0; border-color:var(--amber); background:var(--amber-soft);">
          <div>⚠️ Слово <strong>${esc(data.word)}</strong> вже є у твоєму словнику! Ти можеш потренувати його або відредагувати у розділі «Словник».</div>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-go-existing">▶ Тренувати</button>
        </div>
      `;
      dupWarn.querySelector('#btn-go-existing')?.addEventListener('click', () => {
        app.navigate('game', { autoStart: true, word_ids: [data.existing_word_id], length: 'quick' });
      });
    } else {
      dupWarn.hidden = true;
    }
  }

  function fillExamples(exs, overwriteExisting = true) {
    for (let i = 0; i < 3; i++) {
      const ex = exs[i] || { en: '', uk: '' };
      const enInp = container.querySelector(`#f-ex-en-${i}`);
      const ukInp = container.querySelector(`#f-ex-uk-${i}`);
      if (!enInp || !ukInp) continue;
      if (overwriteExisting || !enInp.value.trim()) {
        enInp.value = ex.en || '';
        ukInp.value = ex.uk || '';
      }
      if (ex.en) shownExampleTexts.push(ex.en);
    }
  }

  async function runSuggest(query) {
    const q = query.trim();
    if (q.length < 2) {
      sugWrap.hidden = true;
      return;
    }
    spinner.hidden = false;
    try {
      const res = await api.suggestSpellings(q);
      const list = res.suggestions || [];
      if (!list.length) {
        sugWrap.hidden = true;
        return;
      }
      sugTitle.textContent = res.is_ukrainian
        ? '🇺🇦→🇬🇧 Підібрані англійські варіанти (натисни, щоб заповнити картку):'
        : '✨ Автоматичні варіанти написання (виправлення, UK/US, схожі слова — натисни на варіант):';

      sugGrid.innerHTML = list.map((s) => `
        <button type="button" class="sug-pill kind-${esc(s.kind)}" data-pick-word="${esc(s.word)}">
          <span class="sug-word">${esc(s.word)}</span>
          <span class="sug-badge">${esc(s.badge)}</span>
          ${s.hint ? `<span class="sug-hint">${esc(s.hint)}</span>` : ''}
        </button>
      `).join('');
      sugWrap.hidden = false;

      sugGrid.querySelectorAll('[data-pick-word]').forEach((btn) => {
        btn.addEventListener('click', () => {
          sfx.click();
          const chosen = btn.dataset.pickWord;
          searchInp.value = chosen;
          enrichWord(chosen, false);
        });
      });
    } catch {
      // Ignore transient abort/error
    } finally {
      spinner.hidden = true;
    }
  }

  async function enrichWord(word, refreshExamples = false) {
    const clean = (word || '').trim();
    if (!clean) return;
    const myToken = ++enrichToken;
    spinner.hidden = false;
    okBanner.hidden = true;

    try {
      // PHASE 1 (Instant: 1-250 ms): fill translation, IPA, POS, CEFR, variants immediately!
      if (!refreshExamples) {
        fWord.value = clean;
        const fast = await api.fastLookupWord(clean, true);
        if (myToken !== enrichToken) return;

        currentLookup = fast;
        fWord.value = fast.word || clean;
        fTrans.value = fast.translation || '';
        fPhon.value = fast.phonetic || '';
        fDef.value = fast.definition_en || '';
        fVars.value = (fast.spelling_variants || []).join(', ');
        if (fast.cefr) fCefr.value = fast.cefr;
        const posVal = (fast.part_of_speech || '').toLowerCase();
        if (['noun', 'verb', 'adjective', 'adverb', 'phrase'].includes(posVal)) fPos.value = posVal;
        else fPos.value = '';
        shownExampleTexts = [];
        renderAltChips(fast);
        renderDuplicateNotice(fast);
        spinner.hidden = true;

        if (fast.examples_ready && (fast.examples || []).length >= 3) {
          fillExamples(fast.examples, true);
          setExBadge('✓ 3 приклади готові', 'chip chip-emerald');
          app.toast(`Миттєво підібрано переклад і 3 приклади для «${fast.word}»!`, 'ok');
          return;
        }

        // Clear old examples & let user save IMMEDIATELY while examples load in background!
        fillExamples([], true);
        setExBadge('⏳ Підбираємо 3 приклади... (можна вже тиснути «Зберегти»!)', 'chip chip-sky');
      } else {
        setExBadge('⏳ Підбираємо 3 нові приклади...', 'chip chip-sky');
      }

      // PHASE 2 (Non-blocking background): fetch full 3 CEFR examples + forms + IPA
      const data = await api.lookupWord(clean, refreshExamples, refreshExamples ? shownExampleTexts : []);
      if (myToken !== enrichToken) return;

      currentLookup = data;
      if (!refreshExamples) {
        // Fill any missing metadata without clobbering user's edits
        if (!fTrans.value.trim() && data.translation) fTrans.value = data.translation;
        if (!fPhon.value.trim() && data.phonetic) fPhon.value = data.phonetic;
        if (!fDef.value.trim() && data.definition_en) fDef.value = data.definition_en;
        if (!fVars.value.trim() && (data.spelling_variants || []).length) fVars.value = data.spelling_variants.join(', ');
        if (data.cefr) fCefr.value = data.cefr;
        const posVal = (data.part_of_speech || '').toLowerCase();
        if (!fPos.value && ['noun', 'verb', 'adjective', 'adverb', 'phrase'].includes(posVal)) fPos.value = posVal;
        renderAltChips(data);
        renderDuplicateNotice(data);
      }

      fillExamples(data.examples || [], refreshExamples);
      setExBadge('✓ 3 приклади готові', 'chip chip-emerald');
      if (refreshExamples) {
        app.toast('Оновлено 3 нові речення-приклади!', 'ok');
      }
    } catch (err) {
      if (myToken === enrichToken) {
        setExBadge('⚠️ Можна зберегти без очікування', 'chip');
        app.toast(`Не вдалося завантажити дані: ${err.message}`, 'err');
      }
    } finally {
      if (myToken === enrichToken) {
        spinner.hidden = true;
      }
    }
  }

  searchInp.addEventListener('input', () => {
    clearTimeout(suggestTimer);
    const val = searchInp.value;
    suggestTimer = setTimeout(() => runSuggest(val), 210);
  });

  searchInp.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const firstSug = sugGrid.querySelector('[data-pick-word]');
      if (firstSug && !searchInp.value.includes(' ')) {
        firstSug.click();
      } else {
        enrichWord(searchInp.value, false);
      }
    }
  });

  container.querySelector('#btn-auto-enrich')?.addEventListener('click', () => {
    enrichWord(fWord.value.trim() || searchInp.value.trim(), false);
  });

  container.querySelector('#btn-regen-examples')?.addEventListener('click', () => {
    const w = fWord.value.trim() || searchInp.value.trim();
    if (!w) {
      app.toast('Спочатку введи англійське слово!', 'err');
      return;
    }
    enrichWord(w, true);
  });

  container.querySelector('#btn-play-preview')?.addEventListener('click', () => {
    const w = fWord.value.trim() || searchInp.value.trim();
    if (w) speakEnglish(w, { audioUrl: currentLookup?.audio_url || '' });
  });

  container.querySelector('#btn-video-preview')?.addEventListener('click', () => {
    const w = fWord.value.trim() || searchInp.value.trim();
    if (!w) {
      app.toast('Спочатку введи англійське слово!', 'err');
      return;
    }
    openVideoPronunciationModal(w, app);
  });

  container.querySelectorAll('[data-play-ex]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const txt = container.querySelector(`#f-ex-en-${btn.dataset.playEx}`).value.trim();
      if (txt) speakEnglish(txt);
    });
  });

  container.querySelector('#btn-reset-forge')?.addEventListener('click', () => {
    enrichToken++;
    searchInp.value = '';
    container.querySelector('#word-forge-form').reset();
    altChips.innerHTML = '';
    setExBadge('');
    sugWrap.hidden = true;
    dupWarn.hidden = true;
    currentLookup = null;
    shownExampleTexts = [];
    searchInp.focus();
  });

  container.querySelector('#word-forge-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const word = fWord.value.trim();
    const translation = fTrans.value.trim();
    if (!word || !translation) {
      app.toast('Заповни слово та український переклад!', 'err');
      return;
    }
    // Cancel any in-flight Phase-2 UI update for this word; server handles background enrichment!
    enrichToken++;
    const examples = [0, 1, 2].map((i) => ({
      en: container.querySelector(`#f-ex-en-${i}`).value.trim(),
      uk: container.querySelector(`#f-ex-uk-${i}`).value.trim(),
    })).filter((ex) => ex.en);

    const payload = {
      word,
      translation,
      alt_translations: currentLookup?.alt_translations || [],
      phonetic: fPhon.value.trim(),
      audio_url: currentLookup?.audio_url || '',
      part_of_speech: fPos.value,
      cefr: fCefr.value,
      category: fCat.value.trim() || 'Мій словник',
      spelling_variants: fVars.value.split(',').map((s) => s.trim()).filter(Boolean),
      definition_en: fDef.value.trim(),
      is_shared: container.querySelector('#f-shared').checked,
      examples,
    };

    try {
      const res = await api.addWord(payload);
      if (!res.created) {
        app.toast(`Слово «${word}» вже є у словнику.`, 'info');
        return;
      }
      sfx.correct(3);
      lastSavedWord = res.word;
      await app.refreshBootstrap(true);

      const bgNote = res.enriching_in_background
        ? ' · ⏳ 3 живі приклади та транскрипція довантажуються у фоні!'
        : '';

      okBanner.hidden = false;
      okBanner.innerHTML = `
        <div class="feedback-banner ok" style="margin-top:0;">
          <div>
            <strong>🎉 Слово «${esc(res.word.word)}» збережено! (+10 XP · +5 Іскор)</strong>
            <div style="font-size:13px; color:var(--text-secondary); margin-top:2px;">
              ${res.word.is_shared ? '💑 Доступно в обох профілях!' : '🔒 Збережено в твоєму особистому словнику.'}${bgNote}
            </div>
          </div>
          <div style="display:flex; gap:8px;">
            <button type="button" class="btn btn-primary btn-sm" id="btn-practice-new">🎮 Потренувати зараз</button>
          </div>
        </div>
      `;
      okBanner.querySelector('#btn-practice-new')?.addEventListener('click', () => {
        app.navigate('game', { autoStart: true, word_ids: [lastSavedWord.id], length: 'quick' });
      });

      // Ready for next word immediately
      searchInp.value = '';
      container.querySelector('#word-forge-form').reset();
      container.querySelector('#f-shared').checked = true;
      altChips.innerHTML = '';
      setExBadge('');
      sugWrap.hidden = true;
      dupWarn.hidden = true;
      currentLookup = null;
      shownExampleTexts = [];
      searchInp.focus();
    } catch (err) {
      app.toast(err.message, 'err');
    }
  });

  // Trigger immediately if opened with an initial query from Dashboard
  if (params.initialQuery) {
    runSuggest(params.initialQuery);
  } else {
    searchInp.focus();
  }
}
