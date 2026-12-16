/**
 * Language Depth Studio & CEFR Placement Test ("🧠 Глибина мови"):
 *  - Tab 1: Collocations (make vs do, heavy rain, meet a deadline...) + 1-click Save + Quiz
 *  - Tab 2: Phrasal Verbs (grouped & searchable) + 1-click Save + Quiz
 *  - Tab 3: False Friends for Ukrainians (actually, sensible, fabric, sympathetic...) + 1-click Save + Quiz
 *  - Tab 4: 5-Minute CEFR Placement Test (18 calibrated questions: Vocab + Grammar + Neural Listening) + History
 */

import { api } from '../api.js';
import { launchConfetti, sfx, speakEnglish, stopSpeech } from '../audio.js';
import { esc } from '../utils.js';

export function cleanupDepthListeners() {
  stopSpeech();
}

export async function renderDepthView(container, app, params = {}) {
  cleanupDepthListeners();
  container.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Завантажуємо лабораторію глибини мови...</p></div>`;

  let activeTab = params.tab || 'collocations'; // 'collocations' | 'phrasal' | 'false_friends' | 'placement'
  let searchQ = '';
  let hub;
  let placementData;

  try {
    [hub, placementData] = await Promise.all([api.getDepthHub(), api.getPlacement()]);
  } catch (err) {
    container.innerHTML = `<div class="card"><p style="color:var(--rose);">Помилка: ${esc(err.message)}</p></div>`;
    return;
  }

  function renderShell() {
    cleanupDepthListeners();
    const c = hub.counts || {};
    const latest = placementData.latest;

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">🧠 Глибина мови та Тест рівня CEFR</h1>
          <p class="page-subtitle">Колокації, фразові дієслова, «фальшиві друзі перекладача» та діагностичний тест рівня A1–C1</p>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          ${latest ? `<span class="chip chip-emerald">🎯 Твій рівень: ${esc(latest.overall_cefr)} (~${Number(latest.estimated_vocab_size || 0).toLocaleString('uk-UA')} слів)</span>` : ''}
          <button class="btn btn-primary btn-sm" id="dp-mixed-quiz">⚡ Мікс-квіз (8)</button>
        </div>
      </div>

      <div class="segmented" style="margin-bottom:18px; flex-wrap:wrap;">
        <button class="seg-btn ${activeTab === 'collocations' ? 'active' : ''}" data-dtab="collocations">🎯 Колокації (${c.collocations || 0})</button>
        <button class="seg-btn ${activeTab === 'phrasal' ? 'active' : ''}" data-dtab="phrasal">🧩 Фразові дієслова (${c.phrasal_verbs || 0})</button>
        <button class="seg-btn ${activeTab === 'false_friends' ? 'active' : ''}" data-dtab="false_friends">⚠️ Фальшиві друзі (${c.false_friends || 0})</button>
        <button class="seg-btn ${activeTab === 'placement' ? 'active' : ''}" data-dtab="placement">📊 CEFR Тест рівня</button>
      </div>

      <div id="depth-slot"></div>
    `;

    container.querySelectorAll('[data-dtab]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        activeTab = b.dataset.dtab;
        searchQ = '';
        renderShell();
      });
    });

    container.querySelector('#dp-mixed-quiz')?.addEventListener('click', () => {
      sfx.click();
      startDepthQuiz('mixed', '⚡ Мікс: Колокації + Фразові + Фальшиві друзі');
    });

    const slot = container.querySelector('#depth-slot');
    if (activeTab === 'collocations') renderCollocationsTab(slot);
    else if (activeTab === 'phrasal') renderPhrasalTab(slot);
    else if (activeTab === 'false_friends') renderFalseFriendsTab(slot);
    else renderPlacementTab(slot);
  }

  async function quickSaveExpression(btn, word, uk, example, category) {
    btn.disabled = true;
    btn.textContent = '⏳';
    try {
      await api.quickSaveFromContext({
        text: word,
        translation: uk,
        context_sentence: example,
        category,
      });
      sfx.correct(2);
      btn.className = 'btn btn-emerald btn-sm';
      btn.textContent = '✓ У словнику';
      app.toast(`Додано «${word}» у словник!`, 'ok');
      app.refreshBootstrap(true);
    } catch (err) {
      btn.disabled = false;
      btn.textContent = '+ У словник';
      app.toast(err.message, 'err');
    }
  }

  // ==================== TAB 1: COLLOCATIONS ====================
  function renderCollocationsTab(slot) {
    const q = searchQ.trim().toLowerCase();
    const list = (hub.collocations || []).filter((x) =>
      !q || x.phrase.toLowerCase().includes(q) || x.uk.toLowerCase().includes(q) || x.group.toLowerCase().includes(q)
    );

    slot.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:14px;">
        <input class="input" id="dp-search" value="${esc(searchQ)}" placeholder="Пошук колокації (напр. make, heavy, deadline)..." style="max-width:340px;" />
        <button class="btn btn-emerald btn-sm" id="dp-quiz-col">🎯 Тренувати колокації (8)</button>
      </div>
      <div class="grid-2">
        ${list.map((c, idx) => `
          <div class="card depth-card">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:6px;">
              <div>
                <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
                  <strong style="font-size:17px; color:var(--text);">${esc(c.phrase)}</strong>
                  <span class="chip chip-accent" style="font-size:10.5px; padding:1px 7px;">${esc(c.cefr)}</span>
                  <span class="chip" style="font-size:10.5px; padding:1px 7px;">${esc(c.group)}</span>
                </div>
                <div style="font-size:14px; font-weight:600; color:var(--emerald-text); margin-top:3px;">${esc(c.uk)}</div>
              </div>
              <button class="icon-btn" data-say-text="${esc(c.phrase)}" style="width:32px; height:32px;" title="Озвучити">🔊</button>
            </div>
            <div style="font-size:12px; color:var(--rose-text); margin-bottom:6px;">✗ Не кажи: <s>${esc(c.wrong)}</s></div>
            <div class="example-mini" style="margin:0 0 8px;">
              <div style="font-size:13px;">${esc(c.example)}</div>
              <div style="font-size:11.5px; color:var(--text-secondary); margin-top:3px;">💡 ${esc(c.tip)}</div>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:auto;">
              <button class="btn btn-ghost btn-sm" data-say-text="${esc(c.example)}">🔊 Приклад</button>
              <button class="btn ${c.in_vocabulary ? 'btn-emerald' : 'btn-secondary'} btn-sm" data-save-col="${idx}" ${c.in_vocabulary ? 'disabled' : ''}>
                ${c.in_vocabulary ? '✓ У словнику' : '+ У словник'}
              </button>
            </div>
          </div>
        `).join('')}
      </div>
    `;

    slot.querySelector('#dp-search')?.addEventListener('input', (e) => { searchQ = e.target.value; renderCollocationsTab(slot); });
    slot.querySelector('#dp-quiz-col')?.addEventListener('click', () => { sfx.click(); startDepthQuiz('collocations', '🎯 Тренажер колокацій'); });
    slot.querySelectorAll('[data-say-text]').forEach((b) => b.addEventListener('click', () => speakEnglish(b.dataset.sayText)));
    slot.querySelectorAll('[data-save-col]').forEach((b) => {
      const item = list[Number(b.dataset.saveCol)];
      b.addEventListener('click', () => {
        if (item) { item.in_vocabulary = true; quickSaveExpression(b, item.phrase, item.uk, item.example, 'Колокації'); }
      });
    });
  }

  // ==================== TAB 2: PHRASAL VERBS ====================
  function renderPhrasalTab(slot) {
    const q = searchQ.trim().toLowerCase();
    const list = (hub.phrasal_verbs || []).filter((x) =>
      !q || x.verb.toLowerCase().includes(q) || x.uk.toLowerCase().includes(q) || x.base.toLowerCase().includes(q)
    );

    slot.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:14px;">
        <input class="input" id="dp-search" value="${esc(searchQ)}" placeholder="Пошук фразового дієслова (get, put, take, look, run)..." style="max-width:360px;" />
        <button class="btn btn-emerald btn-sm" id="dp-quiz-pv">🧩 Тренувати фразові (8)</button>
      </div>
      <div class="grid-3">
        ${list.map((p, idx) => `
          <div class="card depth-card">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
              <div>
                <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                  <strong style="font-size:17px; color:var(--accent);">${esc(p.verb)}</strong>
                  <span class="chip" style="font-size:10.5px; padding:1px 6px;">${esc(p.cefr)}</span>
                </div>
                <div style="font-size:13.5px; font-weight:600; margin-top:4px; color:var(--text);">${esc(p.uk)}</div>
              </div>
              <button class="icon-btn" data-say-text="${esc(p.verb)}" style="width:30px; height:30px;">🔊</button>
            </div>
            <div class="example-mini" style="margin:8px 0 10px; font-size:12.5px;">${esc(p.example)}</div>
            <div style="display:flex; justify-content:space-between; margin-top:auto;">
              <button class="btn btn-ghost btn-sm" data-say-text="${esc(p.example)}">🔊 Приклад</button>
              <button class="btn ${p.in_vocabulary ? 'btn-emerald' : 'btn-secondary'} btn-sm" data-save-pv="${idx}" ${p.in_vocabulary ? 'disabled' : ''}>
                ${p.in_vocabulary ? '✓ У словнику' : '+ У словник'}
              </button>
            </div>
          </div>
        `).join('')}
      </div>
    `;

    slot.querySelector('#dp-search')?.addEventListener('input', (e) => { searchQ = e.target.value; renderPhrasalTab(slot); });
    slot.querySelector('#dp-quiz-pv')?.addEventListener('click', () => { sfx.click(); startDepthQuiz('phrasal_verbs', '🧩 Тренажер фразових дієслів'); });
    slot.querySelectorAll('[data-say-text]').forEach((b) => b.addEventListener('click', () => speakEnglish(b.dataset.sayText)));
    slot.querySelectorAll('[data-save-pv]').forEach((b) => {
      const item = list[Number(b.dataset.savePv)];
      b.addEventListener('click', () => {
        if (item) { item.in_vocabulary = true; quickSaveExpression(b, item.verb, item.uk, item.example, 'Фразові дієслова'); }
      });
    });
  }

  // ==================== TAB 3: FALSE FRIENDS ====================
  function renderFalseFriendsTab(slot) {
    const q = searchQ.trim().toLowerCase();
    const list = (hub.false_friends || []).filter((x) =>
      !q || x.word.toLowerCase().includes(q) || x.real_uk.toLowerCase().includes(q) || x.trap_uk.toLowerCase().includes(q)
    );

    slot.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:14px;">
        <input class="input" id="dp-search" value="${esc(searchQ)}" placeholder="Пошук пастки (actually, sensible, fabric, magazine)..." style="max-width:360px;" />
        <button class="btn btn-emerald btn-sm" id="dp-quiz-ff">⚠️ Квіз «Фальшиві друзі» (8)</button>
      </div>
      <div class="grid-2">
        ${list.map((f, idx) => `
          <div class="card depth-card" style="border-left:4px solid var(--rose);">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:6px;">
              <div>
                <div style="display:flex; align-items:center; gap:7px;">
                  <strong style="font-size:18px;">${esc(f.word)}</strong>
                  <span class="chip" style="font-size:10.5px; padding:1px 6px;">${esc(f.cefr)}</span>
                </div>
                <div style="font-size:14px; font-weight:700; color:var(--emerald-text); margin-top:3px;">✓ Насправді: ${esc(f.real_uk)}</div>
                <div style="font-size:12.5px; color:var(--rose-text); margin-top:2px;">✗ Пастка: НЕ ${esc(f.trap_uk)}</div>
              </div>
              <button class="icon-btn" data-say-text="${esc(f.word)}" style="width:32px; height:32px;">🔊</button>
            </div>
            <div class="example-mini" style="margin:6px 0 10px; font-size:13px;">${esc(f.example)}</div>
            <div style="display:flex; justify-content:space-between; margin-top:auto;">
              <button class="btn btn-ghost btn-sm" data-say-text="${esc(f.example)}">🔊 Приклад</button>
              <button class="btn ${f.in_vocabulary ? 'btn-emerald' : 'btn-secondary'} btn-sm" data-save-ff="${idx}" ${f.in_vocabulary ? 'disabled' : ''}>
                ${f.in_vocabulary ? '✓ У словнику' : '+ У словник'}
              </button>
            </div>
          </div>
        `).join('')}
      </div>
    `;

    slot.querySelector('#dp-search')?.addEventListener('input', (e) => { searchQ = e.target.value; renderFalseFriendsTab(slot); });
    slot.querySelector('#dp-quiz-ff')?.addEventListener('click', () => { sfx.click(); startDepthQuiz('false_friends', '⚠️ Викрий Фальшивих друзів'); });
    slot.querySelectorAll('[data-say-text]').forEach((b) => b.addEventListener('click', () => speakEnglish(b.dataset.sayText)));
    slot.querySelectorAll('[data-save-ff]').forEach((b) => {
      const item = list[Number(b.dataset.saveFf)];
      b.addEventListener('click', () => {
        if (item) { item.in_vocabulary = true; quickSaveExpression(b, item.word, item.real_uk, item.example, 'Фальшиві друзі'); }
      });
    });
  }

  // ==================== INTERACTIVE DEPTH QUIZ ====================
  async function startDepthQuiz(kind, title) {
    cleanupDepthListeners();
    container.innerHTML = `<div class="loading-splash"><div class="spinner"></div></div>`;
    const qRes = await api.getDepthQuiz(kind, 8);
    const items = qRes.items || [];
    if (!items.length) { renderShell(); return; }

    let idx = 0;
    let correct = 0;

    function renderQ() {
      if (idx >= items.length) {
        finishQuiz();
        return;
      }
      const it = items[idx];
      const pct = Math.round((idx / items.length) * 100);
      let answered = false;

      container.innerHTML = `
        <div class="game-stage">
          <div class="game-hud">
            <button class="btn btn-ghost btn-sm" id="dq-exit">← Назад</button>
            <div class="game-progress-bar"><div class="game-progress-fill" style="width:${pct}%"></div></div>
            <span class="chip">${idx + 1} / ${items.length}</span>
            <span class="chip chip-emerald">✓ ${correct}</span>
          </div>

          <div class="game-card">
            <div class="mode-pill-header">
              <span class="chip chip-accent">${esc(title)}</span>
              <span class="chip">${esc(it.badge)}</span>
            </div>

            <div class="game-prompt-big" style="font-size:21px; margin-top:8px;">${esc(it.prompt)}</div>
            ${it.context ? `<div class="cloze-sentence-box" style="font-size:17px; margin:12px auto 16px;">${esc(it.context)}</div>` : ''}

            <div class="options-grid">
              ${it.options.map((opt, i) => `
                <button class="option-btn" data-dopt="${i}">
                  <span class="option-key">${i + 1}</span>
                  <span class="option-label">${esc(opt)}</span>
                </button>
              `).join('')}
            </div>

            <div id="dq-fb" style="margin-top:16px;"></div>
          </div>
        </div>
      `;

      container.querySelector('#dq-exit')?.addEventListener('click', () => { sfx.click(); renderShell(); });
      container.querySelectorAll('[data-dopt]').forEach((b) => {
        b.addEventListener('click', () => {
          if (answered) return;
          answered = true;
          const picked = it.options[Number(b.dataset.dopt)];
          const ok = picked === it.answer;
          if (ok) { correct += 1; sfx.correct(Math.min(6, correct)); }
          else { sfx.wrong(); }
          speakEnglish(it.save_word || it.answer);

          container.querySelectorAll('[data-dopt]').forEach((btn, i) => {
            btn.disabled = true;
            if (it.options[i] === it.answer) btn.classList.add('correct');
            else if (btn === b && !ok) btn.classList.add('wrong');
          });

          const fb = container.querySelector('#dq-fb');
          fb.innerHTML = `
            <div class="feedback-banner ${ok ? 'ok' : 'err'}">
              <div>
                <strong>${ok ? '✅ Точно!' : `❌ Правильна відповідь: «${esc(it.answer)}»`}</strong>
                <div style="font-size:13px; color:var(--text-secondary); margin-top:4px;">${esc(it.explanation_uk)}</div>
              </div>
              <div style="display:flex; gap:8px; flex-wrap:wrap;">
                <button class="btn btn-secondary btn-sm" id="dq-save">+ У словник</button>
                <button class="btn btn-primary" id="dq-next">Далі →</button>
              </div>
            </div>
          `;
          fb.querySelector('#dq-save')?.addEventListener('click', (e) => {
            quickSaveExpression(e.target, it.save_word, it.save_uk, it.save_example, it.badge);
          });
          fb.querySelector('#dq-next')?.addEventListener('click', () => { idx += 1; renderQ(); });
        });
      });
    }

    async function finishQuiz() {
      let xp = 0;
      try {
        const r = await api.completeDepthQuiz(correct, items.length);
        xp = r.xp_earned || 0;
        if (r.profile) app.updateProfileState(r.profile);
      } catch {}
      const acc = Math.round((correct / Math.max(1, items.length)) * 100);
      if (acc >= 80) { sfx.victory(); launchConfetti(75); }
      container.innerHTML = `
        <div class="card" style="max-width:520px; margin:24px auto; text-align:center; padding:30px;">
          <div style="font-size:48px; margin-bottom:8px;">${acc >= 80 ? '🏆' : '🎯'}</div>
          <h2>Квіз завершено!</h2>
          <p style="color:var(--text-secondary); margin:6px 0 18px;">${esc(title)}</p>
          <div class="grid-3" style="margin-bottom:20px;">
            <div class="kpi-card"><div class="kpi-label">Правильно</div><div class="kpi-value">${correct}/${items.length}</div></div>
            <div class="kpi-card"><div class="kpi-label">Точність</div><div class="kpi-value" style="color:var(--emerald);">${acc}%</div></div>
            <div class="kpi-card"><div class="kpi-label">Досвід</div><div class="kpi-value" style="color:var(--amber);">+${xp} XP</div></div>
          </div>
          <div style="display:flex; gap:10px; justify-content:center;">
            <button class="btn btn-primary" id="dq-again">🔄 Ще раз</button>
            <button class="btn btn-secondary" id="dq-back">← Повернутися</button>
          </div>
        </div>
      `;
      container.querySelector('#dq-again')?.addEventListener('click', () => startDepthQuiz(kind, title));
      container.querySelector('#dq-back')?.addEventListener('click', () => renderShell());
    }

    renderQ();
  }

  // ==================== TAB 4: CEFR PLACEMENT TEST ====================
  function renderPlacementTab(slot) {
    const latest = placementData.latest;
    const history = placementData.history || [];

    slot.innerHTML = `
      <div class="card" style="margin-bottom:18px; border-left:4px solid var(--accent);">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap;">
          <div style="flex:1; min-width:240px;">
            <h2 style="font-size:19px; margin-bottom:5px;">📊 Діагностичний тест рівня англійської (CEFR A1–C1)</h2>
            <p style="font-size:13.5px; color:var(--text-secondary); line-height:1.55;">
              18 збалансованих завдань за 4–5 хвилин: <strong>6 Словниковий запас</strong> + <strong>6 Граматика</strong> + <strong>6 Аудіювання</strong> (з нейронним голосом).
              Визначає твій рівень по кожній навичці окремо, орієнтовний словниковий запас і будує рекомендацію на Головній!
            </p>
          </div>
          <button class="btn btn-primary" id="pl-start-btn">${latest ? '🔄 Пройти тест повторно' : '🚀 Почати 5-хвилинний тест →'}</button>
        </div>
      </div>

      ${latest ? `
        <div class="card" style="margin-bottom:18px;">
          <div class="card-title">
            <span>🎯 Твій актуальний мовний профіль</span>
            <span class="chip chip-emerald" style="font-size:13px; font-weight:800;">Загальний рівень: ${esc(latest.overall_cefr)}</span>
          </div>

          <div class="kpi-grid" style="margin-bottom:16px;">
            <div class="kpi-card">
              <div class="kpi-label">📚 Словниковий запас</div>
              <div class="kpi-value" style="color:var(--accent);">${esc(latest.vocab_cefr)}</div>
              <div class="kpi-sub">~${Number(latest.estimated_vocab_size || 0).toLocaleString('uk-UA')} слів (${latest.vocab_pct}%)</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">🎓 Граматика</div>
              <div class="kpi-value" style="color:var(--emerald);">${esc(latest.grammar_cefr)}</div>
              <div class="kpi-sub">Точність блоку: ${latest.grammar_pct}%</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">🎧 Аудіювання</div>
              <div class="kpi-value" style="color:var(--sky);">${esc(latest.listening_cefr)}</div>
              <div class="kpi-sub">Точність блоку: ${latest.listening_pct}%</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">✅ Загальний бал</div>
              <div class="kpi-value">${latest.correct_count} / ${latest.total_count}</div>
              <div class="kpi-sub">${latest.overall_pct}% з урахуванням ваги рівнів</div>
            </div>
          </div>

          <div class="example-mini" style="border-left-color:var(--emerald);">
            <strong>💡 Персональна порада для найшвидшого росту:</strong><br>
            ${esc(latest.recommendation_uk)}
          </div>
        </div>
      ` : ''}

      ${history.length > 1 ? `
        <div class="card">
          <div class="card-title"><span>📈 Історія твоїх замірів (${history.length})</span></div>
          <div style="display:flex; flex-direction:column; gap:8px;">
            ${history.map((h) => `
              <div class="preteach-row">
                <div>
                  <strong>${esc((h.created_at || '').slice(0, 10))}</strong>
                  <span class="chip chip-accent" style="margin-left:8px;">${esc(h.overall_cefr)}</span>
                </div>
                <div style="font-size:13px; color:var(--text-secondary);">
                  Словник: <strong>${esc(h.vocab_cefr)}</strong> (~${Number(h.estimated_vocab_size || 0).toLocaleString('uk-UA')}) ·
                  Граматика: <strong>${esc(h.grammar_cefr)}</strong> ·
                  Аудіювання: <strong>${esc(h.listening_cefr)}</strong> ·
                  ${h.correct_count}/${h.total_count}
                </div>
              </div>
            `).join('')}
          </div>
        </div>
      ` : ''}
    `;

    slot.querySelector('#pl-start-btn')?.addEventListener('click', () => {
      sfx.click();
      runPlacementExam();
    });
  }

  function runPlacementExam() {
    cleanupDepthListeners();
    const questions = (placementData.questions || []).map((q) => {
      // Shuffle options while remembering original index so submission matches server answer_idx!
      const indexed = q.options.map((txt, origIdx) => ({ txt, origIdx }));
      for (let i = indexed.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [indexed[i], indexed[j]] = [indexed[j], indexed[i]];
      }
      return { ...q, shuffledOptions: indexed };
    });

    let idx = 0;
    const answers = {};
    const skillMeta = {
      vocab: { icon: '📚', label: 'Блок 1/3 · Словниковий запас' },
      grammar: { icon: '🎓', label: 'Блок 2/3 · Граматика' },
      listening: { icon: '🎧', label: 'Блок 3/3 · Аудіювання' },
    };

    function renderStep() {
      stopSpeech();
      if (idx >= questions.length) {
        submitExam();
        return;
      }
      const q = questions[idx];
      const sm = skillMeta[q.skill] || skillMeta.vocab;
      const pct = Math.round((idx / questions.length) * 100);

      container.innerHTML = `
        <div class="game-stage">
          <div class="game-hud">
            <button class="btn btn-ghost btn-sm" id="pe-exit">← Скасувати</button>
            <div class="game-progress-bar"><div class="game-progress-fill" style="width:${pct}%"></div></div>
            <span class="chip">${idx + 1} / ${questions.length}</span>
          </div>

          <div class="game-card">
            <div class="mode-pill-header">
              <span class="chip chip-accent">${sm.icon} ${sm.label}</span>
              <span class="chip">Рівень завдання: ${esc(q.cefr)}</span>
            </div>

            <div class="game-prompt-big" style="font-size:20px; margin-top:8px;">${esc(q.prompt)}</div>

            ${q.context ? `<div class="cloze-sentence-box" style="font-size:18px; margin:12px auto 16px;">${esc(q.context)}</div>` : ''}

            ${q.listen_text ? `
              <div class="sonic-stage" style="margin:10px 0 16px;">
                <button class="sonic-play-btn" id="pe-play" title="Прослухати">🔊</button>
                <div style="display:flex; gap:8px;">
                  <button class="btn btn-secondary btn-sm" id="pe-play-norm">▶ Звичайно</button>
                  <button class="btn btn-ghost btn-sm" id="pe-play-slow">🐢 Повільно</button>
                </div>
              </div>
            ` : ''}

            <div class="options-grid">
              ${q.shuffledOptions.map((opt, i) => `
                <button class="option-btn" data-pchoice="${opt.origIdx}">
                  <span class="option-key">${i + 1}</span>
                  <span class="option-label">${esc(opt.txt)}</span>
                </button>
              `).join('')}
            </div>
          </div>
        </div>
      `;

      if (q.listen_text) {
        const playBtn = container.querySelector('#pe-play');
        const play = (slow = false) => {
          speakEnglish(q.listen_text, {
            slow,
            onStart: () => playBtn?.classList.add('playing'),
            onEnd: () => playBtn?.classList.remove('playing'),
          });
        };
        playBtn?.addEventListener('click', () => play(false));
        container.querySelector('#pe-play-norm')?.addEventListener('click', () => play(false));
        container.querySelector('#pe-play-slow')?.addEventListener('click', () => play(true));
        setTimeout(() => play(false), 200);
      }

      container.querySelector('#pe-exit')?.addEventListener('click', () => {
        if (confirm('Перервати тест рівня?')) renderShell();
      });
      container.querySelectorAll('[data-pchoice]').forEach((b) => {
        b.addEventListener('click', () => {
          sfx.click();
          answers[q.id] = Number(b.dataset.pchoice);
          idx += 1;
          renderStep();
        });
      });
    }

    async function submitExam() {
      container.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Обчислюємо твій CEFR-профіль...</p></div>`;
      try {
        const res = await api.submitPlacement(answers);
        placementData.latest = res.result;
        placementData.history = res.history || placementData.history;
        sfx.victory();
        launchConfetti(90);
        await app.refreshBootstrap(true);
        activeTab = 'placement';
        renderShell();
        app.toast(`🎯 Твій результат CEFR: ${res.result.overall_cefr}!`, 'ok');
      } catch (err) {
        app.toast(err.message, 'err');
        renderShell();
      }
    }

    renderStep();
  }

  renderShell();
}
