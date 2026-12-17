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
            ? `Незнайомих слів (B2–C2): <strong>${unkCount}</strong> · ${esc(z.desc)}`
            : 'Ти знаєш практично всю лексику B2–C2 цього фрагмента! 🌟'}
        </span>
      </div>
      ${unkCount > 0 ? `
        <button type="button" class="btn btn-primary btn-sm" id="${idPrefix}-preteach-btn" style="white-space:nowrap;">
          ⚡ Pre-teach (B2–C2 · топ ${Math.min(10, analysis.top_unknown?.length || unkCount)})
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
  const MAX_POOL = 20;
  const VISIBLE_SLOTS = 10;
  const MAX_SAVES = 10;

  app.openModal(
    `
      <div class="modal-header">
        <div>
          <h2 style="font-size:19px;">⚡ Pre-teach (B2–C2): ${esc(title)}</h2>
          <div style="font-size:12.5px; color:var(--text-secondary);">
            Топ-20 найчастіших слів рівня B2–C2 · у словник можна додати до ${MAX_SAVES} слів
          </div>
        </div>
        <button class="icon-btn" id="pt-close" style="width:34px;">✕</button>
      </div>
      <div id="pt-body" style="min-height:180px;">
        <div class="loading-splash" style="padding:36px 0;">
          <div class="spinner"></div>
          <p>Фільтруємо слова рівня B2–C2 за частотою...</p>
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
          top_n: 25,
        });
      } catch (err) {
        body.innerHTML = `<p style="color:var(--rose);">Помилка аналізу: ${esc(err.message)}</p>`;
        return;
      }

      // Keep top 20 B2-C2 unknown words strictly ordered from most repeated to least repeated
      const rankedPool = (analysis.top_unknown || [])
        .filter((x) => !x.in_vocabulary)
        .sort((a, b) => (b.count || 0) - (a.count || 0))
        .slice(0, MAX_POOL);

      const savedSet = new Set();
      const knownSet = new Set();

      function renderList() {
        const z = analysis.zone || { label: 'i+1', color: 'accent', desc: '' };
        const activeQueue = rankedPool.filter((it) => !knownSet.has(it.lemma));
        const visibleItems = activeQueue.slice(0, VISIBLE_SLOTS);
        const reserveCount = Math.max(0, activeQueue.length - visibleItems.length);
        const limitReached = savedSet.size >= MAX_SAVES;

        if (!visibleItems.length) {
          body.innerHTML = `
            <div style="text-align:center; padding:26px 12px;">
              <div style="font-size:40px; margin-bottom:8px;">🌟</div>
              <h3>Усі ключові слова B2–C2 опрацьовано!</h3>
              <p style="font-size:13.5px; color:var(--text-secondary); margin:8px 0 18px;">
                Додано в словник: <strong>${savedSet.size}</strong> · позначено знайомими: <strong>${knownSet.size}</strong>.
              </p>
              <button class="btn btn-primary" id="pt-done-ok">Почати занурення →</button>
            </div>
          `;
          body.querySelector('#pt-done-ok')?.addEventListener('click', () => app.closeModal());
          return;
        }

        body.innerHTML = `
          <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
            <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
              <span class="chip chip-${esc(z.color || 'accent')}">🎯 ${analysis.coverage_pct}% (${esc(z.label)})</span>
              <span class="chip ${limitReached ? 'chip-emerald' : ''}" style="font-weight:700;">
                📚 У словник: ${savedSet.size} / ${MAX_SAVES}
              </span>
              ${reserveCount > 0 ? `<span class="chip" style="font-size:11.5px;">📋 У резерві ще ${reserveCount} слів</span>` : ''}
            </div>
            <span style="font-size:12px; color:var(--text-muted);">
              Натисни «✓ Вже знаю» — з’явиться наступне слово за популярністю
            </span>
          </div>

          ${limitReached ? `
            <div style="margin-bottom:10px; padding:9px 12px; border-radius:10px; background:rgba(16,185,129,0.12); border:1px solid rgba(16,185,129,0.35); color:var(--emerald); font-size:12.5px; font-weight:600;">
              🎯 Досягнуто ліміт ${MAX_SAVES}/${MAX_SAVES} слів у словник — цього достатньо перед стартом! Решту знайомих можна відмітити «✓ Вже знаю».
            </div>
          ` : ''}

          <div class="preteach-list">
            ${visibleItems.map((it, idx) => {
              const isSaved = savedSet.has(it.lemma);
              const saveDisabled = isSaved || limitReached;
              return `
                <div class="preteach-row" data-pt-lemma="${esc(it.lemma)}">
                  <div style="flex:1; min-width:180px;">
                    <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
                      <span style="font-size:11.5px; color:var(--text-muted); font-weight:700; min-width:20px;">#${idx + 1}</span>
                      <strong style="font-size:15.5px;">${esc(it.word)}</strong>
                      ${it.phonetic ? `<span style="font-size:12px; color:var(--text-muted);">${esc(it.phonetic)}</span>` : ''}
                      <span class="chip" style="font-size:10.5px; padding:1px 6px;" title="Зустрічається разів у цьому тексті">×${it.count}</span>
                      <span class="chip chip-accent" style="font-size:10px; padding:1px 6px;">B2–C2</span>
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
                    <button type="button" class="btn btn-secondary btn-sm" data-pt-known="${esc(it.lemma)}" title="Позначити як вже знайоме та підтягнути наступне за популярністю">✓ Вже знаю</button>
                    <button type="button" class="btn ${isSaved ? 'btn-emerald' : 'btn-primary'} btn-sm" data-pt-save="${esc(it.lemma)}" ${saveDisabled ? 'disabled' : ''}>
                      ${isSaved ? '✓ У словнику' : (limitReached ? 'Ліміт 10/10' : '+ У словник')}
                    </button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:14px; flex-wrap:wrap;">
            <span style="font-size:12px; color:var(--text-muted);">
              Показано ${visibleItems.length} із ${activeQueue.length} слів у черзі (від найчастіших до рідших)
            </span>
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
            if (savedSet.size >= MAX_SAVES) {
              app.toast(`Ліміт Pre-teach: максимум ${MAX_SAVES} слів за раз.`, 'info');
              return;
            }
            const lem = b.dataset.ptSave;
            const it = rankedPool.find((x) => x.lemma === lem);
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
