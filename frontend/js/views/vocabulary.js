/**
 * Vocabulary Manager & Themed Word Packs Store.
 */

import { api } from '../api.js';
import { sfx, speakEnglish } from '../audio.js';
import { openMemoryClipModal } from '../memory_clip.js';
import { esc, formatNextReview, highlightWord, masteryDotsHtml, masteryLabel, retrievabilityBadgeHtml } from '../utils.js';
import { openVideoPronunciationModal } from '../video_modal.js';

export async function renderVocabularyView(container, app, params = {}) {
  let activeTab = 'words'; // 'words' | 'packs'
  const filters = { search: params.initialSearch || '', stage: 'all', scope: 'all', category: '', sort: 'recent' };
  let wordsCache = [];
  let packsCache = [];

  async function loadAndRender() {
    const [wRes, cRes, pRes] = await Promise.all([
      api.listWords(filters),
      api.listCategories(),
      api.listPacks(),
    ]);
    wordsCache = wRes.words || [];
    packsCache = pRes.packs || [];
    const categories = cRes.categories || [];

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">📚 Словник та Набори</h1>
          <p class="page-subtitle">Керуй спільними та особистими словами, редагуй 3 речення-приклади або додавай готові тематичні набори</p>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn btn-primary" id="voc-add-btn">✨ Додати слово</button>
          <button class="btn btn-secondary btn-sm" id="voc-export-btn">⬇️ Експорт JSON</button>
          <label class="btn btn-ghost btn-sm" style="cursor:pointer;">
            ⬆️ Імпорт JSON
            <input type="file" id="voc-import-input" accept=".json" hidden />
          </label>
        </div>
      </div>

      <div style="display:flex; gap:8px; margin-bottom:18px;">
        <button class="btn ${activeTab === 'words' ? 'btn-primary' : 'btn-secondary'}" data-tab="words">📖 Мої та спільні слова (${wordsCache.length})</button>
        <button class="btn ${activeTab === 'packs' ? 'btn-primary' : 'btn-secondary'}" data-tab="packs">📦 Тематичні набори (${packsCache.length})</button>
      </div>

      <div id="voc-tab-content"></div>
    `;

    container.querySelectorAll('[data-tab]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        activeTab = b.dataset.tab;
        renderTab(categories);
        container.querySelectorAll('[data-tab]').forEach((x) => {
          x.className = `btn ${x.dataset.tab === activeTab ? 'btn-primary' : 'btn-secondary'}`;
        });
      });
    });

    container.querySelector('#voc-add-btn')?.addEventListener('click', () => app.navigate('add'));

    container.querySelector('#voc-export-btn')?.addEventListener('click', async () => {
      const data = await api.exportVocab();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `lexiquest_vocabulary_${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      app.toast(`Експортовано ${data.word_count} слів!`, 'ok');
    });

    container.querySelector('#voc-import-input')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const parsed = JSON.parse(await file.text());
        const list = Array.isArray(parsed) ? parsed : (parsed.words || []);
        const res = await api.importVocab(list, true);
        app.toast(`Імпортовано: +${res.added} нових слів (пропущено дублів: ${res.skipped})`, 'ok');
        await app.refreshBootstrap(true);
        loadAndRender();
      } catch {
        app.toast('Невірний формат JSON-файлу', 'err');
      }
    });

    renderTab(categories);
  }

  function renderTab(categories) {
    const slot = container.querySelector('#voc-tab-content');
    if (activeTab === 'packs') {
      slot.innerHTML = `
        <div class="grid-3">
          ${packsCache.map((pk) => `
            <div class="card card-hover" style="display:flex; flex-direction:column; gap:10px;">
              <div style="display:flex; justify-content:space-between; align-items:center;">
                <span style="font-size:32px;">${pk.icon}</span>
                <span class="chip">${esc(pk.cefr)} · ${pk.word_count} слів</span>
              </div>
              <h3 style="font-size:17px;">${esc(pk.title)}</h3>
              <p style="font-size:13px; color:var(--text-secondary); flex:1;">${esc(pk.description)}</p>
              <div style="display:flex; gap:5px; flex-wrap:wrap;">
                ${pk.preview_words.map((w) => `<span class="chip">${esc(w)}</span>`).join('')}
              </div>
              <button class="btn ${pk.is_installed ? 'btn-ghost' : 'btn-primary'}" data-install-pack="${esc(pk.id)}" ${pk.is_installed ? 'disabled' : ''}>
                ${pk.is_installed ? '✓ Вже додано у словник' : `➕ Додати набір (${pk.word_count - pk.installed_count} слів)`}
              </button>
            </div>
          `).join('')}
        </div>
      `;
      slot.querySelectorAll('[data-install-pack]').forEach((b) => {
        b.addEventListener('click', async () => {
          const res = await api.installPack(b.dataset.installPack, true);
          sfx.correct(3);
          app.toast(`Набір «${res.title}»: додано +${res.added} слів із 3 прикладами кожне!`, 'ok');
          await app.refreshBootstrap(true);
          loadAndRender();
        });
      });
      return;
    }

    slot.innerHTML = `
      <div class="card" style="margin-bottom:16px; padding:16px;">
        <div class="filter-bar" style="margin-bottom:12px;">
          <input class="input" id="vf-search" style="flex:1; min-width:200px;" placeholder="🔍 Пошук слова, перекладу або теми..." value="${esc(filters.search)}" />
          <select class="select" id="vf-cat" style="width:auto; min-width:170px;">
            <option value="">Усі теми</option>
            ${categories.map((c) => `<option value="${esc(c.category)}" ${filters.category === c.category ? 'selected' : ''}>${esc(c.category)} (${c.total})</option>`).join('')}
          </select>
          <select class="select" id="vf-sort" style="width:auto; min-width:170px;">
            <option value="recent" ${filters.sort === 'recent' ? 'selected' : ''}>Спочатку новіші</option>
            <option value="alpha" ${filters.sort === 'alpha' ? 'selected' : ''}>За алфавітом (A–Z)</option>
            <option value="due" ${filters.sort === 'due' ? 'selected' : ''}>Спочатку до повторення</option>
            <option value="mastery_desc" ${filters.sort === 'mastery_desc' ? 'selected' : ''}>Найкраще засвоєні</option>
            <option value="weak" ${filters.sort === 'weak' ? 'selected' : ''}>Найскладніші</option>
          </select>
        </div>

        <div style="display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; align-items:center;">
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            ${[
              ['all', 'Усі'],
              ['due', '🔄 До повторення'],
              ['new', '🌱 Нові'],
              ['learning', '📖 Вивчаються'],
              ['practiced', '⚡ Впевнені'],
              ['mastered', '🏆 Засвоєні'],
              ['weak', '🩺 Складні'],
            ].map(([id, lbl]) => `<button class="chip chip-btn ${filters.stage === id ? 'chip-accent' : ''}" data-stage="${id}">${lbl}</button>`).join('')}
          </div>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            ${[
              ['all', 'Усі'],
              ['shared', '💑 Спільні'],
              ['personal', '🔒 Мої'],
              ['favorites', '⭐ Обрані'],
            ].map(([id, lbl]) => `<button class="chip chip-btn ${filters.scope === id ? 'chip-sky' : ''}" data-scope="${id}">${lbl}</button>`).join('')}
          </div>
        </div>
      </div>

      ${wordsCache.length === 0 ? `
        <div class="card" style="text-align:center; padding:42px;">
          <div style="font-size:44px; margin-bottom:8px;">🔎</div>
          <h3>Слів за цим фільтром не знайдено</h3>
          <p style="color:var(--text-secondary); margin-top:6px;">Спробуй скинути фільтри або додай нове слово!</p>
        </div>
      ` : `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
          <span style="font-size:13px; color:var(--text-secondary);">Знайдено слів: <strong>${wordsCache.length}</strong></span>
          <button class="btn btn-emerald btn-sm" id="voc-practice-filtered">🎮 Тренувати цей список (${Math.min(9, wordsCache.length)})</button>
        </div>
        <div class="vocab-grid">
          ${wordsCache.map((w) => {
            const mInfo = masteryLabel(w.mastery_level);
            const ex1 = w.examples?.[0];
            return `
              <div class="word-card">
                <div class="word-card-head">
                  <div>
                    <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
                      <span class="word-card-en">${esc(w.word)}</span>
                      <button class="icon-btn" style="width:28px; height:28px; font-size:13px;" data-say="${w.id}" title="Озвучити">🔊</button>
                      <button class="icon-btn" style="width:28px; height:28px; font-size:13px;" data-vid="${w.id}" title="Відео-вимова від носіїв">🎬</button>
                      <button class="icon-btn" style="width:28px; height:28px; font-size:13px;" data-fav="${w.id}" title="В обране">${w.is_favorite ? '⭐' : '☆'}</button>
                    </div>
                    <div style="font-size:12px; color:var(--text-muted); margin-top:2px;">
                      ${esc(w.phonetic || '')} ${w.part_of_speech ? `· ${esc(w.part_of_speech)}` : ''} · ${esc(w.cefr)}
                    </div>
                    <div class="word-card-uk" style="margin-top:4px;">${esc(w.translation)}</div>
                  </div>
                  <div style="text-align:right; display:flex; flex-direction:column; align-items:flex-end; gap:5px;">
                    ${masteryDotsHtml(w.mastery_level)}
                    <div style="display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end;">
                      ${retrievabilityBadgeHtml(w)}
                      <span class="chip ${mInfo.cls}" style="font-size:10.5px; padding:2px 7px;">${mInfo.label}</span>
                    </div>
                  </div>
                </div>

                ${ex1 ? `
                  <div class="example-mini" style="margin-top:0;">
                    <div class="example-mini-en">${highlightWord(ex1.en, w.word)}</div>
                    ${ex1.uk ? `<div class="example-mini-uk">${esc(ex1.uk)}</div>` : ''}
                    ${ex1.source_video_id ? `
                      <div style="margin-top:6px;">
                        <button type="button" class="btn btn-outline-accent btn-sm" data-mem-clip="${w.id}" style="padding:3px 9px; font-size:11.5px;">
                          🎬 Кліп із YouTube${ex1.source_title ? ` · ${esc(ex1.source_title.slice(0, 24))}` : ''}
                        </button>
                      </div>
                    ` : ''}
                  </div>
                ` : ''}

                <div style="display:flex; align-items:center; justify-content:space-between; gap:6px; margin-top:auto; padding-top:6px; border-top:1px solid var(--border); font-size:11.5px; color:var(--text-muted);">
                  <span>${w.is_shared ? '💑 Спільне' : '🔒 Особисте'} · ${w.examples?.length || 0} прикл. · ${w.is_due ? '<strong style="color:var(--rose);">Повторити!</strong>' : formatNextReview(w.next_review_at)}</span>
                  <div style="display:flex; gap:5px;">
                    <button class="btn btn-ghost btn-sm" data-view="${w.id}" style="padding:4px 8px;">👁️ / ✏️</button>
                    <button class="btn btn-primary btn-sm" data-train="${w.id}" style="padding:4px 9px;">▶</button>
                  </div>
                </div>
              </div>
            `;
          }).join('')}
        </div>
      `}
    `;

    let searchDeb = null;
    slot.querySelector('#vf-search')?.addEventListener('input', (e) => {
      filters.search = e.target.value;
      clearTimeout(searchDeb);
      searchDeb = setTimeout(loadAndRender, 220);
    });
    slot.querySelector('#vf-cat')?.addEventListener('change', (e) => {
      filters.category = e.target.value;
      loadAndRender();
    });
    slot.querySelector('#vf-sort')?.addEventListener('change', (e) => {
      filters.sort = e.target.value;
      loadAndRender();
    });
    slot.querySelectorAll('[data-stage]').forEach((b) => {
      b.addEventListener('click', () => {
        filters.stage = b.dataset.stage;
        loadAndRender();
      });
    });
    slot.querySelectorAll('[data-scope]').forEach((b) => {
      b.addEventListener('click', () => {
        filters.scope = b.dataset.scope;
        loadAndRender();
      });
    });

    slot.querySelector('#voc-practice-filtered')?.addEventListener('click', () => {
      const ids = wordsCache.slice(0, 9).map((w) => w.id);
      app.navigate('game', { autoStart: true, session_type: 'weak_words', affects_progress: false, word_ids: ids, length: 'standard' });
    });

    slot.querySelectorAll('[data-say]').forEach((b) => {
      b.addEventListener('click', () => {
        const w = wordsCache.find((x) => x.id === Number(b.dataset.say));
        if (w) speakEnglish(w.word, { audioUrl: w.audio_url });
      });
    });

    slot.querySelectorAll('[data-vid]').forEach((b) => {
      b.addEventListener('click', () => {
        const w = wordsCache.find((x) => x.id === Number(b.dataset.vid));
        if (w) openVideoPronunciationModal(w.word, app);
      });
    });

    slot.querySelectorAll('[data-mem-clip]').forEach((b) => {
      b.addEventListener('click', () => {
        const w = wordsCache.find((x) => x.id === Number(b.dataset.memClip));
        const exClip = w?.examples?.find((e) => e.source_video_id);
        if (w && exClip) {
          openMemoryClipModal({
            videoId: exClip.source_video_id,
            startSec: exClip.source_start_sec,
            endSec: exClip.source_end_sec,
            sentenceEn: exClip.en,
            sentenceUk: exClip.uk,
            word: w.word,
            sourceTitle: exClip.source_title,
          }, app);
        }
      });
    });

    slot.querySelectorAll('[data-fav]').forEach((b) => {
      b.addEventListener('click', async () => {
        const w = wordsCache.find((x) => x.id === Number(b.dataset.fav));
        if (!w) return;
        sfx.click();
        await api.updateWord(w.id, { is_favorite: !w.is_favorite });
        loadAndRender();
      });
    });

    slot.querySelectorAll('[data-train]').forEach((b) => {
      b.addEventListener('click', () => {
        app.navigate('game', { autoStart: true, session_type: 'weak_words', affects_progress: false, word_ids: [Number(b.dataset.train)], length: 'quick' });
      });
    });

    slot.querySelectorAll('[data-view]').forEach((b) => {
      b.addEventListener('click', () => {
        const w = wordsCache.find((x) => x.id === Number(b.dataset.view));
        if (w) openWordEditorModal(w, app, loadAndRender);
      });
    });
  }

  await loadAndRender();
}

function openWordEditorModal(w, app, onChanged) {
  const exs = [0, 1, 2].map((i) => w.examples?.[i] || { en: '', uk: '' });
  app.openModal(`
    <div class="modal-header">
      <div>
        <h2 style="font-size:20px;">✏️ ${esc(w.word)}</h2>
        <div style="font-size:12.5px; color:var(--text-secondary);">Редагування картки та 3 речень-прикладів</div>
      </div>
      <button class="icon-btn" id="m-close" style="width:34px;">✕</button>
    </div>

    <form id="m-edit-word-form" style="display:flex; flex-direction:column; gap:12px;">
      <div class="grid-2">
        <div>
          <label class="label">Слово (EN)</label>
          <input class="input" id="me-word" value="${esc(w.word)}" required />
        </div>
        <div>
          <label class="label">Переклад (UA)</label>
          <input class="input" id="me-tr" value="${esc(w.translation)}" required />
        </div>
      </div>
      <div class="grid-3">
        <div>
          <label class="label">IPA</label>
          <input class="input" id="me-ipa" value="${esc(w.phonetic || '')}" />
        </div>
        <div>
          <label class="label">Тема</label>
          <input class="input" id="me-cat" value="${esc(w.category || '')}" />
        </div>
        <div>
          <label class="label">CEFR</label>
          <select class="select" id="me-cefr">
            ${['A1', 'A2', 'B1', 'B2', 'C1', 'C2'].map((c) => `<option ${w.cefr === c ? 'selected' : ''}>${c}</option>`).join('')}
          </select>
        </div>
      </div>
      <div>
        <label class="label">Варіанти написання (через кому)</label>
        <input class="input" id="me-vars" value="${esc((w.spelling_variants || []).join(', '))}" />
      </div>

      ${exs.map((ex, i) => `
        <div class="example-editor-card">
          <div class="example-editor-header">
            <span>Приклад #${i + 1}${ex.source_video_id ? ' · 🎬 YouTube кліп' : ''}</span>
            <div style="display:flex; gap:6px; align-items:center;">
              ${ex.source_video_id ? `<button type="button" class="btn btn-outline-accent btn-sm" data-m-clip="${i}" style="padding:3px 8px; font-size:11.5px;">🎬 Кліп</button>` : ''}
              <button type="button" class="btn btn-ghost btn-sm" data-m-say="${i}">🔊</button>
            </div>
          </div>
          <input class="input" id="me-ex-en-${i}" value="${esc(ex.en)}" placeholder="English sentence..." />
          <input class="input" id="me-ex-uk-${i}" value="${esc(ex.uk)}" placeholder="Український переклад..." />
        </div>
      `).join('')}

      <div id="me-word-depth-box" class="word-depth-box">
        <div style="font-size:12.5px; color:var(--text-muted);">🌳 Завантажуємо сім'ю слова та нюанси синонімів...</div>
      </div>

      <label style="display:flex; align-items:center; gap:8px; font-size:13.5px; cursor:pointer;">
        <input type="checkbox" id="me-shared" ${w.is_shared ? 'checked' : ''} style="width:17px; height:17px;" />
        <span>💑 Спільне слово для обох профілів</span>
      </label>

      <div style="display:flex; justify-content:space-between; gap:10px; margin-top:8px;">
        <button type="button" class="btn btn-danger btn-sm" id="me-delete">🗑️ Видалити</button>
        <div style="display:flex; gap:8px;">
          <button type="button" class="btn btn-ghost" id="me-cancel">Скасувати</button>
          <button type="submit" class="btn btn-primary">💾 Зберегти зміни</button>
        </div>
      </div>
    </form>
  `, (modalEl) => {
    modalEl.querySelector('#m-close')?.addEventListener('click', () => app.closeModal());
    modalEl.querySelector('#me-cancel')?.addEventListener('click', () => app.closeModal());
    modalEl.querySelectorAll('[data-m-say]').forEach((b) => {
      b.addEventListener('click', () => speakEnglish(modalEl.querySelector(`#me-ex-en-${b.dataset.mSay}`).value));
    });
    modalEl.querySelectorAll('[data-m-clip]').forEach((b) => {
      b.addEventListener('click', () => {
        const exClip = exs[Number(b.dataset.mClip)];
        if (exClip?.source_video_id) {
          openMemoryClipModal({
            videoId: exClip.source_video_id,
            startSec: exClip.source_start_sec,
            endSec: exClip.source_end_sec,
            sentenceEn: exClip.en,
            sentenceUk: exClip.uk,
            word: w.word,
            sourceTitle: exClip.source_title,
          }, app);
        }
      });
    });

    // Load Word Family & Synonym Nuances (instant offline/cached + 1-click AI deep breakdown)
    const depthBox = modalEl.querySelector('#me-word-depth-box');
    async function loadWordDepth(useAi = false) {
      if (!depthBox) return;
      if (useAi) {
        depthBox.innerHTML = `<div style="display:flex; align-items:center; gap:8px; font-size:12.5px; color:var(--text-secondary);"><div class="spinner" style="width:14px; height:14px; border-width:2px;"></div><span>Аналізуємо сім'ю слова та синоніми (збережеться в кеш назавжди)...</span></div>`;
      }
      try {
        const d = await api.getWordFamily(w.word, useAi);
        const fam = d.family || [];
        const nua = d.nuances || [];
        const cols = d.collocations || [];
        if (!fam.length && !nua.length) {
          depthBox.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">
              <span style="font-size:12.5px; color:var(--text-secondary);">🌳 <strong>Сім'я слова та нюанси синонімів</strong> (поки не в кеші)</span>
              ${d.ai_configured
                ? `<button type="button" class="btn btn-secondary btn-sm" id="me-depth-ai-btn">✨ Розібрати глибше (AI)</button>`
                : `<span style="font-size:11.5px; color:var(--text-muted);">Підключи безкоштовний AI-ключ у Налаштуваннях для розбору будь-якого слова</span>`}
            </div>
          `;
          depthBox.querySelector('#me-depth-ai-btn')?.addEventListener('click', () => loadWordDepth(true));
          return;
        }
        depthBox.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <strong style="font-size:13px;">🌳 Сім'я слова та нюанси синонімів</strong>
            <span class="chip" style="font-size:10.5px; padding:1px 7px;">${d.source === 'curated' ? 'Офлайн-база' : 'Кеш AI'}</span>
          </div>
          ${fam.length ? `
            <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px;">
              ${fam.map((f) => `
                <button type="button" class="story-word-pill" data-depth-say="${esc(f.word)}" title="Прослухати">
                  <span style="font-size:10.5px; color:var(--text-muted);">${esc(f.pos)}</span>
                  <strong>${esc(f.word)}</strong>
                  <span style="color:var(--accent);">${esc(f.uk)}</span>
                </button>
              `).join('')}
            </div>
          ` : ''}
          ${nua.length ? `
            <div style="display:flex; flex-direction:column; gap:4px; margin-bottom:6px; font-size:12.5px;">
              ${nua.map((n) => `
                <div><strong style="color:var(--emerald-text);">${esc(n.word)}</strong> — <span style="color:var(--text-secondary);">${esc(n.diff_uk)}</span></div>
              `).join('')}
            </div>
          ` : ''}
          ${cols.length ? `
            <div style="font-size:12px; color:var(--text-muted);">
              🔗 Колокації: ${cols.map((c) => `<strong style="color:var(--text);">${esc(c)}</strong>`).join(' · ')}
            </div>
          ` : ''}
        `;
        depthBox.querySelectorAll('[data-depth-say]').forEach((b) => {
          b.addEventListener('click', () => speakEnglish(b.dataset.depthSay));
        });
      } catch (err) {
        depthBox.innerHTML = `<div style="font-size:12px; color:var(--rose);">${esc(err.message)}</div>`;
      }
    }
    loadWordDepth(false);
    modalEl.querySelector('#me-delete')?.addEventListener('click', async () => {
      if (!confirm(`Видалити слово «${w.word}» зі словника?`)) return;
      await api.deleteWord(w.id);
      app.closeModal();
      app.toast(`Слово «${w.word}» видалено`, 'info');
      await app.refreshBootstrap(true);
      onChanged();
    });
    modalEl.querySelector('#m-edit-word-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await api.updateWord(w.id, {
        word: modalEl.querySelector('#me-word').value.trim(),
        translation: modalEl.querySelector('#me-tr').value.trim(),
        phonetic: modalEl.querySelector('#me-ipa').value.trim(),
        category: modalEl.querySelector('#me-cat').value.trim(),
        cefr: modalEl.querySelector('#me-cefr').value,
        spelling_variants: modalEl.querySelector('#me-vars').value.split(',').map((s) => s.trim()).filter(Boolean),
        is_shared: modalEl.querySelector('#me-shared').checked,
        examples: [0, 1, 2].map((i) => ({
          en: modalEl.querySelector(`#me-ex-en-${i}`).value.trim(),
          uk: modalEl.querySelector(`#me-ex-uk-${i}`).value.trim(),
        })).filter((x) => x.en),
      });
      app.closeModal();
      app.toast('Зміни збережено!', 'ok');
      onChanged();
    });
  });
}
