/**
 * Reusable i+1 Comprehension Coverage Radar Bar & 1-Click Pre-teach Modal.
 * Shared across Reader (per chapter) and YouTube Cinema (per video script).
 */

import { api } from './api.js';
import { sfx, speakEnglish } from './audio.js';
import { esc, highlightWord } from './utils.js';

export function renderCoverageBarHtml(analysis, idPrefix = 'i1') {
  if (!analysis || !analysis.total_tokens) return '';
  const z = analysis.zone || { label: 'i+1', color: 'accent', desc: '' };
  const pct = Number(analysis.coverage_pct ?? 100);
  const unkCount = Number(analysis.unique_unknown || 0);
  const chipCls = `chip-${z.color || 'accent'}`;

  return `
    <div class="i1-radar-bar" id="${idPrefix}-radar-bar">
      <div class="i1-radar-left">
        <span class="chip ${chipCls}" style="font-weight:700;">🎯 ${pct}% · ${esc(z.label)}</span>
        <span class="i1-radar-meta">
          ${unkCount > 0
            ? `Незнайомих унікальних слів: <strong>${unkCount}</strong> · ${esc(z.desc)}`
            : 'Ти знаєш практично всю лексику цього фрагмента! 🌟'}
        </span>
      </div>
      ${unkCount > 0 ? `
        <button type="button" class="btn btn-primary btn-sm" id="${idPrefix}-preteach-btn" style="white-space:nowrap;">
          ⚡ Pre-teach (${Math.min(12, analysis.top_unknown?.length || unkCount)} слів)
        </button>
      ` : ''}
    </div>
  `;
}

export async function openPreteachModal({
  title = 'Pre-teach перед стартом',
  analysisPayload = {},
  category = 'Читалка',
  bookId = undefined,
  getProgress = null,
  sourceType = '',
  sourceTitle = '',
  app,
  onChanged = null,
}) {
  if (!app) return;
  app.openModal(
    `
      <div class="modal-header">
        <div>
          <h2 style="font-size:19px;">⚡ Pre-teach: ${esc(title)}</h2>
          <div style="font-size:12.5px; color:var(--text-secondary);">Ключові незнайомі слова — пробіжи перед читанням чи переглядом!</div>
        </div>
        <button class="icon-btn" id="pt-close" style="width:34px;">✕</button>
      </div>
      <div id="pt-body" style="min-height:180px;">
        <div class="loading-splash" style="padding:36px 0;">
          <div class="spinner"></div>
          <p>Аналізуємо лексику та підбираємо переклади...</p>
        </div>
      </div>
    `,
    async (modal) => {
      modal.querySelector('#pt-close')?.addEventListener('click', () => app.closeModal());
      const body = modal.querySelector('#pt-body');
      let analysis;
      try {
        analysis = await api.analyzeCoverage({
          ...analysisPayload,
          translate_top: true,
          top_n: 15,
        });
      } catch (err) {
        body.innerHTML = `<p style="color:var(--rose);">Помилка аналізу: ${esc(err.message)}</p>`;
        return;
      }

      let items = (analysis.top_unknown || []).filter((x) => !x.in_vocabulary);
      const savedSet = new Set();
      const knownSet = new Set();

      function renderList() {
        const z = analysis.zone || { label: 'i+1', color: 'accent', desc: '' };
        const remaining = items.filter((it) => !knownSet.has(it.lemma));
        if (!remaining.length) {
          body.innerHTML = `
            <div style="text-align:center; padding:26px 12px;">
              <div style="font-size:40px; margin-bottom:8px;">🌟</div>
              <h3>Усі ключові слова опрацьовано!</h3>
              <p style="font-size:13.5px; color:var(--text-secondary); margin:8px 0 18px;">Тепер цей матеріал буде ще легшим і приємнішим для занурення.</p>
              <button class="btn btn-primary" id="pt-done-ok">Почати занурення →</button>
            </div>
          `;
          body.querySelector('#pt-done-ok')?.addEventListener('click', () => app.closeModal());
          return;
        }

        body.innerHTML = `
          <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
            <span class="chip chip-${esc(z.color || 'accent')}">🎯 Покриття зараз: ${analysis.coverage_pct}% (${esc(z.label)})</span>
            <span style="font-size:12px; color:var(--text-muted);">Натисни «✓ Вже знаю», якщо слово тобі знайоме — i+1 Radar запам'ятає це!</span>
          </div>

          <div class="preteach-list">
            ${remaining.map((it) => {
              const isSaved = savedSet.has(it.lemma);
              return `
                <div class="preteach-row" data-pt-lemma="${esc(it.lemma)}">
                  <div style="flex:1; min-width:180px;">
                    <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
                      <strong style="font-size:15.5px;">${esc(it.word)}</strong>
                      ${it.phonetic ? `<span style="font-size:12px; color:var(--text-muted);">${esc(it.phonetic)}</span>` : ''}
                      <span class="chip" style="font-size:10.5px; padding:1px 6px;" title="Зустрічається разів у цьому тексті">×${it.count}</span>
                    </div>
                    <div style="font-size:14px; font-weight:600; color:var(--accent); margin-top:2px;">
                      ${esc(it.translation || '—')}
                    </div>
                    ${it.context_sentence ? `
                      <div style="font-size:12px; color:var(--text-secondary); margin-top:4px; line-height:1.4;">
                        «${highlightWord(it.context_sentence, it.surface || it.word)}»
                      </div>
                    ` : ''}
                  </div>
                  <div style="display:flex; gap:6px; align-items:center; flex-shrink:0; flex-wrap:wrap;">
                    <button type="button" class="btn btn-ghost btn-sm" data-pt-say="${esc(it.word)}" data-pt-aud="${esc(it.audio_url || '')}" title="Озвучити">🔊</button>
                    <button type="button" class="btn btn-secondary btn-sm" data-pt-known="${esc(it.lemma)}" title="Позначити як вже знайоме (покращує i+1 Radar)">✓ Вже знаю</button>
                    <button type="button" class="btn ${isSaved ? 'btn-emerald' : 'btn-primary'} btn-sm" data-pt-save="${esc(it.lemma)}" ${isSaved ? 'disabled' : ''}>
                      ${isSaved ? '✓ У словнику' : '+ У словник'}
                    </button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>

          <div style="display:flex; justify-content:flex-end; margin-top:14px;">
            <button class="btn btn-primary" id="pt-finish">Готово — до матеріалу →</button>
          </div>
        `;

        body.querySelector('#pt-finish')?.addEventListener('click', () => app.closeModal());

        body.querySelectorAll('[data-pt-say]').forEach((b) => {
          b.addEventListener('click', () => speakEnglish(b.dataset.ptSay, { audioUrl: b.dataset.ptAud || '' }));
        });

        body.querySelectorAll('[data-pt-known]').forEach((b) => {
          b.addEventListener('click', async () => {
            const lem = b.dataset.ptKnown;
            b.disabled = true;
            try {
              await api.markLemmasKnown([lem]);
              knownSet.add(lem);
              sfx.click();
              onChanged?.();
              renderList();
            } catch (err) {
              b.disabled = false;
              app.toast(err.message, 'err');
            }
          });
        });

        body.querySelectorAll('[data-pt-save]').forEach((b) => {
          b.addEventListener('click', async () => {
            const lem = b.dataset.ptSave;
            const it = items.find((x) => x.lemma === lem);
            if (!it) return;
            b.disabled = true;
            b.textContent = '⏳';
            try {
              const prog = getProgress ? getProgress() : {};
              const saved = await api.quickSaveFromContext({
                text: it.word,
                translation: it.translation || '',
                context_sentence: it.context_sentence || '',
                category,
                book_id: bookId,
                chapter_index: prog.chapter_index || 0,
                page_index: prog.page_index || 0,
                scroll_pct: prog.scroll_pct || 0,
                source_type: it.source_type || sourceType || '',
                source_video_id: it.source_video_id || '',
                source_start_sec: it.source_start_sec,
                source_end_sec: it.source_end_sec,
                source_title: sourceTitle || '',
              });
              savedSet.add(lem);
              sfx.correct(2);
              app.refreshBootstrap(true);
              onChanged?.(saved.known_words);
              renderList();
            } catch (err) {
              b.disabled = false;
              b.textContent = '+ У словник';
              app.toast(err.message, 'err');
            }
          });
        });
      }

      renderList();
    }
  );
}
