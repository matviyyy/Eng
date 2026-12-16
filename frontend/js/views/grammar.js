/**
 * Grammar Academy View ("Граматика A1–C1"):
 * - Interactive 24-topic CEFR Roadmap (A1, A2, B1, B2, C1) with mastery progress & spaced review
 * - Mixed CEFR / All-Topics Grammar Exam launcher
 * - Rich Ukrainian Rule Cards: Formulas (+ / − / ?), Signal Words, Comparison Tables, Common Traps, Clickable Examples!
 * - Procedural Exercise Trainer (4 formats: Choice, Type-In, Error Spot, Transform + Optional AI-personalized drills)
 * - Live Free Sentence Checker (LanguageTool Public API — NO key required! + Optional Gemini/Groq AI Tutor paraphrase!)
 */

import { api } from '../api.js';
import { launchConfetti, sfx, speakEnglish } from '../audio.js';
import { attachInteractiveText, closeInteractivePopover, renderInteractiveText } from '../interactive_text.js';
import { esc } from '../utils.js';

const FORMAT_LABELS = {
  choice: '🎯 Вибір форми',
  type_in: '⌨️ Впиши форму',
  error_spot: '🔎 Знайди помилку',
  transform: '🔄 Трансформація',
};

function normalizeAns(text) {
  let s = String(text || '').trim().toLowerCase().replace(/\s+/g, ' ').replace(/[’`]/g, "'");
  const reps = [
    ['do not', "don't"], ['does not', "doesn't"], ['did not', "didn't"],
    ['is not', "isn't"], ['are not', "aren't"], ['was not', "wasn't"], ['were not', "weren't"],
    ['have not', "haven't"], ['has not', "hasn't"], ['had not', "hadn't"],
    ['will not', "won't"], ['would not', "wouldn't"], ['cannot', "can't"], ['can not', "can't"],
    ['must not', "mustn't"], ['should not', "shouldn't"],
  ];
  for (const [full, short] of reps) {
    s = s.replace(new RegExp(`\\b${full}\\b`, 'g'), short);
  }
  return s.replace(/^[ .,!?]+|[ .,!?]+$/g, '');
}

function cefrChipClass(cefr) {
  if (cefr === 'A1' || cefr === 'A2') return 'chip-emerald';
  if (cefr === 'B1') return 'chip-sky';
  if (cefr === 'B2') return 'chip-accent';
  return 'chip-amber';
}

function isSavedGrammarValid(sg) {
  return Boolean(
    sg
    && Array.isArray(sg.drillItems)
    && sg.drillItems.length > 0
    && Number(sg.drillIdx || 0) < sg.drillItems.length
  );
}

export async function renderGrammarView(container, app, params = {}) {
  closeInteractivePopover();

  let topics = [];
  let summary = {};
  let aiConfig = { provider: 'gemini', configured: false };
  let knownWords = {};

  // Navigation state within Grammar Academy
  let screen = params.sandbox ? 'sandbox' : 'map'; // 'map' | 'topic' | 'sandbox' | 'mixed_drill'
  let cefrFilter = 'ALL';
  let activeTopic = null;
  let topicTab = 'rule'; // 'rule' | 'drill' | 'write'

  // Active drill state
  let drillItems = null;
  let drillSource = 'procedural';
  let drillIdx = 0;
  let drillAnswered = false;
  let drillIsCorrect = false;
  let drillUserAns = '';
  let drillResults = [];
  let drillFinished = false;
  let drillSummary = null;
  let drillCount = 8;
  let drillMode = 'mixed';

  // Sentence checker state
  let checkText = '';
  let checkLoading = false;
  let checkResult = null;

  async function loadTopics() {
    const res = await api.listGrammarTopics();
    topics = res.topics || [];
    summary = res.summary || {};
    aiConfig = res.ai_config || { provider: 'gemini', configured: false };
    knownWords = res.known_words || {};
    if (res.active_grammar !== undefined) {
      app.setActiveGrammarState(res.active_grammar || null);
    }
    if (activeTopic) {
      activeTopic = topics.find((t) => t.id === activeTopic.id) || activeTopic;
    }
  }

  function resetDrill() {
    drillItems = null;
    drillIdx = 0;
    drillAnswered = false;
    drillIsCorrect = false;
    drillUserAns = '';
    drillResults = [];
    drillFinished = false;
    drillSummary = null;
  }

  function buildDrillSnapshot(overrides = {}) {
    if (!drillItems || !drillItems.length || drillFinished) return null;
    const isMixed = screen === 'mixed_drill' || !activeTopic;
    const advanceOnSave = drillAnswered && drillIdx < drillItems.length - 1;
    return {
      screen: isMixed ? 'mixed_drill' : 'topic',
      topicId: isMixed ? 'mixed' : activeTopic.id,
      topicTitle: isMixed
        ? `Мікс-тренажер (${cefrFilter === 'ALL' ? 'A1–C1' : cefrFilter})`
        : activeTopic.title,
      topicIcon: isMixed ? '⚡' : (activeTopic.icon || '📖'),
      cefrFilter,
      drillSource,
      drillMode,
      drillCount,
      drillItems,
      drillIdx: advanceOnSave ? drillIdx + 1 : drillIdx,
      drillAnswered: advanceOnSave ? false : drillAnswered,
      drillIsCorrect: advanceOnSave ? false : drillIsCorrect,
      drillUserAns: advanceOnSave ? '' : drillUserAns,
      drillResults,
      ...overrides,
    };
  }

  function persistDrillProgress(overrides = {}) {
    const snap = buildDrillSnapshot(overrides);
    if (!snap) return Promise.resolve();
    app.setActiveGrammarState(snap);
    return api.saveActiveGrammar(snap).catch(() => {});
  }

  async function clearSavedDrill() {
    app.setActiveGrammarState(null);
    await api.clearActiveGrammar().catch(() => {});
  }

  function restoreSavedDrill(saved) {
    if (!isSavedGrammarValid(saved)) return false;
    cefrFilter = saved.cefrFilter || 'ALL';
    drillSource = saved.drillSource || 'procedural';
    drillMode = saved.drillMode || 'mixed';
    drillCount = Number(saved.drillCount || saved.drillItems.length || 8);
    drillItems = [...saved.drillItems];
    drillIdx = Math.max(0, Math.min(Number(saved.drillIdx || 0), drillItems.length - 1));
    drillAnswered = Boolean(saved.drillAnswered);
    drillIsCorrect = Boolean(saved.drillIsCorrect);
    drillUserAns = String(saved.drillUserAns || '');
    drillResults = Array.isArray(saved.drillResults) ? [...saved.drillResults] : [];
    drillFinished = false;
    drillSummary = null;

    if (saved.screen === 'mixed_drill' || saved.topicId === 'mixed') {
      activeTopic = null;
      screen = 'mixed_drill';
    } else {
      activeTopic = topics.find((t) => t.id === saved.topicId) || null;
      if (activeTopic) {
        screen = 'topic';
        topicTab = 'drill';
      } else {
        screen = 'mixed_drill';
      }
    }
    return true;
  }

  async function startDrill({ topicId, cefr = '', useAi = false }) {
    sfx.click();
    resetDrill();
    const slot = container.querySelector('#gr-drill-slot') || container;
    slot.innerHTML = `<div class="loading-splash" style="padding:44px;"><div class="spinner"></div><p>${useAi ? 'AI генерує персональні завдання на базі твоїх слів...' : 'Генеруємо свіжі граматичні завдання...'}</p></div>`;
    try {
      const res = await api.generateGrammarExercises({
        topic_id: topicId,
        count: drillCount,
        mode: drillMode,
        cefr,
        use_ai: useAi,
      });
      drillItems = res.exercises || [];
      drillSource = res.source || 'procedural';
      if (!drillItems.length) {
        app.toast('Не вдалося згенерувати вправи', 'err');
        render();
        return;
      }
      persistDrillProgress();
      render();
    } catch (err) {
      app.toast(err.message || 'Помилка генерації вправ', 'err');
      resetDrill();
      render();
    }
  }

  function render() {
    closeInteractivePopover();
    if (screen === 'map') renderMap();
    else if (screen === 'sandbox') renderSandbox();
    else if (screen === 'mixed_drill') renderMixedDrill();
    else if (screen === 'topic' && activeTopic) renderTopicWorkspace();
    else renderMap();
  }

  // ===================== 1. GRAMMAR ROADMAP =====================

  function renderMap() {
    const filtered = cefrFilter === 'ALL'
      ? topics
      : topics.filter((t) => t.cefr === cefrFilter);
    const savedGr = app.state.activeGrammar;
    const hasSaved = isSavedGrammarValid(savedGr);
    const savedCorrect = hasSaved ? (savedGr.drillResults || []).filter((r) => r.is_correct).length : 0;

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Академія Граматики (A1–C1)</h1>
          <p class="page-subtitle">24 ключові правила англійської українською, процедурний генератор завдань та жива перевірка власних речень · прогрес тренування автоматично зберігається</p>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn btn-secondary" id="gr-open-sandbox">✍️ Перевірити своє речення</button>
          <button class="btn btn-primary" id="gr-start-mixed">⚡ Мікс-тренажер (${cefrFilter === 'ALL' ? 'A1–C1' : cefrFilter})</button>
        </div>
      </div>

      ${hasSaved ? `
        <div class="card" style="margin-bottom:20px; border-color:var(--emerald); background:linear-gradient(135deg, rgba(16,185,129,0.14), var(--bg-card));">
          <div style="display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap;">
            <div>
              <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:4px;">
                <span class="chip chip-emerald">⏸ Збережене тренування</span>
                <strong>${esc(savedGr.topicIcon || '📖')} ${esc(savedGr.topicTitle || 'Тренування граматики')}</strong>
              </div>
              <div style="font-size:13.5px; color:var(--text-secondary);">
                Завдання <strong>${Number(savedGr.drillIdx || 0) + 1} з ${savedGr.drillItems.length}</strong> · Правильних: <strong>${savedCorrect}</strong>
              </div>
            </div>
            <div style="display:flex; gap:8px;">
              <button class="btn btn-emerald" id="gr-resume-saved">▶ Продовжити</button>
              <button class="btn btn-ghost btn-sm" id="gr-discard-saved">✕ Скинути</button>
            </div>
          </div>
        </div>
      ` : ''}

      <!-- Summary KPI Strip -->
      <div class="grid-4" style="margin-bottom:20px;">
        <div class="kpi-card">
          <div class="kpi-top"><span>Опановано тем</span></div>
          <div class="kpi-val">${summary.learned_topics || 0} <span class="kpi-val-unit">/ ${summary.total_topics || topics.length}</span></div>
          <div class="prog-track"><div class="prog-fill" style="width:${Math.round(((summary.learned_topics || 0) / Math.max(1, summary.total_topics || 1)) * 100)}%;"></div></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top"><span>Точність у граматиці</span></div>
          <div class="kpi-val">${summary.accuracy_pct || 0}%</div>
          <div class="kpi-sub">Виконано вправ: ${summary.total_exercises || 0}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top"><span>Теми на повторення</span></div>
          <div class="kpi-val" style="color:${(summary.due_topics || 0) > 0 ? 'var(--amber-text)' : 'var(--emerald-text)'};">${summary.due_topics || 0}</div>
          <div class="kpi-sub">Інтервальне закріплення правил</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-top"><span>Жива перевірка речень</span></div>
          <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:2px;">
            <span class="chip chip-emerald">✓ LanguageTool</span>
            ${aiConfig.configured ? `<span class="chip chip-accent">✨ ${esc(aiConfig.provider.toUpperCase())}</span>` : ''}
          </div>
          <div class="kpi-sub">Без ключа · пояснення українською</div>
        </div>
      </div>

      <!-- CEFR Filter Bar -->
      <div style="display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:16px;">
        <div class="segmented">
          ${['ALL', 'A1', 'A2', 'B1', 'B2', 'C1'].map((lvl) => `
            <button class="seg-btn ${cefrFilter === lvl ? 'active' : ''}" data-gcefr="${lvl}">
              ${lvl === 'ALL' ? `Усі (${topics.length})` : lvl}
            </button>
          `).join('')}
        </div>
        <span style="font-size:12.5px; color:var(--text-muted);">Показано тем: <strong>${filtered.length}</strong></span>
      </div>

      <!-- Topics Grid -->
      <div class="grid-3">
        ${filtered.map((t) => {
          const pr = t.progress || {};
          const mPct = Number(pr.mastery_pct || 0);
          const isDue = Boolean(pr.is_due);
          return `
            <div class="card card-hover grammar-topic-card">
              <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:8px;">
                <div style="display:flex; align-items:center; gap:6px;">
                  <span style="font-size:20px;">${t.icon}</span>
                  <span class="chip ${cefrChipClass(t.cefr)}" style="padding:2px 8px; font-size:11px;">${esc(t.cefr)}</span>
                </div>
                ${isDue
                  ? `<span class="chip chip-amber" style="padding:2px 8px; font-size:10.5px;">Повторити</span>`
                  : mPct >= 80
                    ? `<span class="chip chip-emerald" style="padding:2px 8px; font-size:10.5px;">✓ Засвоєно</span>`
                    : `<span style="font-size:11.5px; color:var(--text-muted); font-weight:600;">${mPct}%</span>`}
              </div>

              <h3 style="font-size:15.5px; font-weight:700; color:var(--text); line-height:1.3;">${esc(t.title)}</h3>
              <div style="font-size:13px; font-weight:600; color:var(--accent); margin-top:2px;">${esc(t.title_uk)}</div>
              <p style="font-size:12.5px; color:var(--text-secondary); line-height:1.45; margin:8px 0 12px; flex:1;">${esc(t.short_desc)}</p>

              <div class="prog-track" style="margin-bottom:12px;">
                <div class="prog-fill" style="width:${mPct}%; background:${mPct >= 80 ? 'var(--emerald)' : 'var(--accent)'};"></div>
              </div>

              <div style="display:flex; gap:8px;">
                <button class="btn btn-secondary btn-sm" style="flex:1;" data-open-rule="${esc(t.id)}">📖 Правило</button>
                <button class="btn ${hasSaved && savedGr.topicId === t.id ? 'btn-emerald' : 'btn-primary'} btn-sm" style="flex:1;" data-open-drill="${esc(t.id)}">
                  ${hasSaved && savedGr.topicId === t.id ? `▶ Продовжити (${Number(savedGr.drillIdx || 0) + 1}/${savedGr.drillItems.length})` : '🎮 Тренувати'}
                </button>
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    container.querySelector('#gr-resume-saved')?.addEventListener('click', () => {
      sfx.click();
      if (restoreSavedDrill(app.state.activeGrammar)) render();
    });

    container.querySelector('#gr-discard-saved')?.addEventListener('click', async () => {
      sfx.click();
      await clearSavedDrill();
      resetDrill();
      renderMap();
    });

    container.querySelectorAll('[data-gcefr]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        cefrFilter = b.dataset.gcefr;
        renderMap();
      });
    });

    container.querySelector('#gr-open-sandbox')?.addEventListener('click', () => {
      sfx.click();
      activeTopic = null;
      checkResult = null;
      screen = 'sandbox';
      render();
    });

    container.querySelector('#gr-start-mixed')?.addEventListener('click', () => {
      activeTopic = null;
      screen = 'mixed_drill';
      startDrill({ topicId: 'mixed', cefr: cefrFilter === 'ALL' ? '' : cefrFilter, useAi: false });
    });

    container.querySelectorAll('[data-open-rule]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        activeTopic = topics.find((x) => x.id === b.dataset.openRule);
        topicTab = 'rule';
        resetDrill();
        checkResult = null;
        screen = 'topic';
        render();
      });
    });

    container.querySelectorAll('[data-open-drill]').forEach((b) => {
      b.addEventListener('click', () => {
        const targetId = b.dataset.openDrill;
        const sg = app.state.activeGrammar;
        if (isSavedGrammarValid(sg) && sg.topicId === targetId) {
          sfx.click();
          restoreSavedDrill(sg);
          render();
          return;
        }
        activeTopic = topics.find((x) => x.id === targetId);
        topicTab = 'drill';
        screen = 'topic';
        startDrill({ topicId: activeTopic.id, useAi: false });
      });
    });
  }

  // ===================== 2. TOPIC WORKSPACE (RULE / DRILL / WRITE) =====================

  function renderTopicWorkspace() {
    const t = activeTopic;
    const pr = t.progress || {};
    container.innerHTML = `
      <div class="page-header">
        <div>
          <div style="display:flex; align-items:center; gap:8px; margin-bottom:6px; flex-wrap:wrap;">
            <button class="btn btn-secondary btn-sm" id="gr-back-map">← Усі правила</button>
            <span class="chip ${cefrChipClass(t.cefr)}">${esc(t.cefr)}</span>
            <span class="chip">${esc(t.category)}</span>
            <span class="chip chip-accent">Опановано: ${pr.mastery_pct || 0}%</span>
          </div>
          <h1 class="page-title">${t.icon} ${esc(t.title)}</h1>
          <p class="page-subtitle">${esc(t.title_uk)} — ${esc(t.short_desc)}</p>
        </div>

        <div class="segmented">
          <button class="seg-btn ${topicTab === 'rule' ? 'active' : ''}" data-ttab="rule">📖 Правило</button>
          <button class="seg-btn ${topicTab === 'drill' ? 'active' : ''}" data-ttab="drill">🎮 Тренажер</button>
          <button class="seg-btn ${topicTab === 'write' ? 'active' : ''}" data-ttab="write">✍️ Склади речення</button>
        </div>
      </div>

      <div id="gr-drill-slot"></div>
    `;

    container.querySelector('#gr-back-map')?.addEventListener('click', async () => {
      sfx.click();
      if (drillItems && !drillFinished) {
        await persistDrillProgress();
      }
      screen = 'map';
      resetDrill();
      await loadTopics();
      render();
    });

    container.querySelectorAll('[data-ttab]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        topicTab = b.dataset.ttab;
        if (topicTab === 'drill' && !drillItems) {
          const sg = app.state.activeGrammar;
          if (isSavedGrammarValid(sg) && sg.topicId === t.id) {
            restoreSavedDrill(sg);
            render();
            return;
          }
          startDrill({ topicId: t.id, useAi: false });
          return;
        }
        render();
      });
    });

    const slot = container.querySelector('#gr-drill-slot');
    if (topicTab === 'rule') renderRuleContent(slot, t);
    else if (topicTab === 'drill') renderDrillRunner(slot, t.id);
    else renderSentenceWriter(slot, t);
  }

  function renderRuleContent(slot, t) {
    const f = t.formulas || {};
    slot.innerHTML = `
      <div class="grid-split">
        <!-- Left: When to use, Formulas, Examples -->
        <div style="display:flex; flex-direction:column; gap:16px;">
          <div class="card">
            <div class="card-title"><span>🎯 Коли використовується</span></div>
            <ul class="grammar-list">
              ${(t.when_to_use || []).map((line) => `<li>${esc(line)}</li>`).join('')}
            </ul>
          </div>

          <div class="card">
            <div class="card-title"><span>📐 Формули побудови</span></div>
            <div style="display:flex; flex-direction:column; gap:9px;">
              ${f.aff ? `<div class="formula-row f-aff"><span class="formula-badge">+</span><code>${esc(f.aff)}</code></div>` : ''}
              ${f.neg ? `<div class="formula-row f-neg"><span class="formula-badge">−</span><code>${esc(f.neg)}</code></div>` : ''}
              ${f.ques ? `<div class="formula-row f-ques"><span class="formula-badge">?</span><code>${esc(f.ques)}</code></div>` : ''}
            </div>
          </div>

          ${(t.comparison || []).length > 1 ? `
            <div class="card">
              <div class="card-title"><span>⚖️ Порівняння</span></div>
              <table class="grammar-cmp-table">
                <thead>
                  <tr>
                    <th>${esc(t.comparison[0].left_h)}</th>
                    <th>${esc(t.comparison[0].right_h)}</th>
                  </tr>
                </thead>
                <tbody>
                  ${t.comparison.slice(1).map((row) => `
                    <tr><td>${esc(row.left)}</td><td>${esc(row.right)}</td></tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          ` : ''}

          <div class="card" id="gr-rule-examples">
            <div class="card-title">
              <span>💬 Живі приклади</span>
              <span style="font-size:11.5px; color:var(--text-muted); font-weight:500;">Клікни на будь-яке слово для перекладу</span>
            </div>
            <div style="display:flex; flex-direction:column; gap:8px;">
              ${(t.examples || []).map((ex, idx) => `
                <div class="example-mini" style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:0;">
                  <div data-itxt-block="1">
                    <div class="example-mini-en">${renderInteractiveText(ex.en, knownWords, true)}</div>
                    <div class="example-mini-uk">${esc(ex.uk)}</div>
                  </div>
                  <button class="icon-btn" data-gex-say="${idx}" style="flex-shrink:0;" title="Озвучити">🔊</button>
                </div>
              `).join('')}
            </div>
          </div>
        </div>

        <!-- Right: Signal Words, Common Mistakes & Quick Start -->
        <div style="display:flex; flex-direction:column; gap:16px;">
          <div class="card">
            <div class="card-title"><span>🧭 Слова-маркери</span></div>
            <div style="display:flex; flex-wrap:wrap; gap:7px;">
              ${(t.signal_words || []).map((sw) => `<span class="chip chip-accent">${esc(sw)}</span>`).join('')}
            </div>
          </div>

          <div class="card">
            <div class="card-title"><span>⚠️ Типові помилки українців</span></div>
            <div style="display:flex; flex-direction:column; gap:10px;">
              ${(t.common_mistakes || []).map((cm) => `
                <div class="mistake-box">
                  <div style="color:var(--rose-text); font-size:13px; text-decoration:line-through;">✗ ${esc(cm.wrong)}</div>
                  <div style="color:var(--emerald-text); font-weight:700; font-size:13.5px; margin-top:2px;">✓ ${esc(cm.right)}</div>
                  <div style="font-size:12px; color:var(--text-secondary); margin-top:4px;">${esc(cm.why)}</div>
                </div>
              `).join('')}
            </div>
          </div>

          <div class="card" style="background:var(--accent-soft); border-color:var(--accent);">
            <h3 style="font-size:15.5px; font-weight:700; margin-bottom:6px;">Готовий закріпити на практиці?</h3>
            <p style="font-size:12.5px; color:var(--text-secondary); margin-bottom:14px;">
              Генератор створить свіжі завдання саме на це правило у 4 форматах (вибір, ввід, пошук помилки, трансформація).
            </p>
            <div style="display:flex; flex-direction:column; gap:8px;">
              <button class="btn btn-primary btn-block" id="gr-rule-go-drill">🎮 Почати тренування (${drillCount} завдань)</button>
              <button class="btn btn-secondary btn-block" id="gr-rule-go-write">✍️ Скласти своє речення</button>
            </div>
          </div>
        </div>
      </div>
    `;

    attachInteractiveText(slot.querySelector('#gr-rule-examples'), {
      app,
      category: `Граматика (${t.cefr})`,
      onWordSaved: (_w, map) => { if (map) knownWords = map; },
    });

    slot.querySelectorAll('[data-gex-say]').forEach((b) => {
      b.addEventListener('click', () => speakEnglish(t.examples[Number(b.dataset.gexSay)]?.en || ''));
    });
    slot.querySelector('#gr-rule-go-drill')?.addEventListener('click', () => {
      const sg = app.state.activeGrammar;
      if (isSavedGrammarValid(sg) && sg.topicId === t.id) {
        sfx.click();
        restoreSavedDrill(sg);
        render();
        return;
      }
      topicTab = 'drill';
      startDrill({ topicId: t.id, useAi: false });
    });
    slot.querySelector('#gr-rule-go-write')?.addEventListener('click', () => {
      sfx.click();
      topicTab = 'write';
      render();
    });
  }

  // ===================== 3. MIXED DRILL SCREEN =====================

  function renderMixedDrill() {
    container.innerHTML = `
      <div class="page-header">
        <div>
          <button class="btn btn-secondary btn-sm" id="gr-mix-back" style="margin-bottom:8px;">← Усі правила</button>
          <h1 class="page-title">⚡ Мікс-тренажер граматики (${cefrFilter === 'ALL' ? 'A1–C1' : cefrFilter})</h1>
          <p class="page-subtitle">Перевір себе одразу по всіх правилах рівня в різних інтерактивних форматах</p>
        </div>
      </div>
      <div id="gr-drill-slot"></div>
    `;
    container.querySelector('#gr-mix-back')?.addEventListener('click', async () => {
      sfx.click();
      if (drillItems && !drillFinished) {
        await persistDrillProgress();
      }
      screen = 'map';
      resetDrill();
      await loadTopics();
      render();
    });
    renderDrillRunner(container.querySelector('#gr-drill-slot'), 'mixed');
  }

  // ===================== 4. PROCEDURAL / AI DRILL RUNNER =====================

  function renderDrillRunner(slot, topicId) {
    if (!drillItems) {
      slot.innerHTML = `
        <div class="card" style="max-width:680px; margin:0 auto;">
          <div class="card-title"><span>🎮 Налаштування генератора завдань</span></div>
          <div class="grid-2" style="margin-bottom:16px;">
            <div>
              <label class="label">Кількість завдань</label>
              <select class="select" id="gd-count">
                <option value="6" ${drillCount === 6 ? 'selected' : ''}>6 завдань (швидко)</option>
                <option value="8" ${drillCount === 8 ? 'selected' : ''}>8 завдань (стандарт)</option>
                <option value="12" ${drillCount === 12 ? 'selected' : ''}>12 завдань (глибоко)</option>
              </select>
            </div>
            <div>
              <label class="label">Формат вправ</label>
              <select class="select" id="gd-mode">
                <option value="mixed" ${drillMode === 'mixed' ? 'selected' : ''}>🌟 Розумний мікс (усі 4 формати)</option>
                <option value="choice" ${drillMode === 'choice' ? 'selected' : ''}>🎯 Лише вибір варіанту</option>
                <option value="type_in" ${drillMode === 'type_in' ? 'selected' : ''}>⌨️ Лише активний ввід</option>
                <option value="error_spot" ${drillMode === 'error_spot' ? 'selected' : ''}>🔎 Лише «Знайди помилку»</option>
              </select>
            </div>
          </div>
          <div style="display:flex; gap:10px; flex-wrap:wrap;">
            <button class="btn btn-primary" style="flex:1;" id="gd-launch">▶ Згенерувати завдання</button>
            ${aiConfig.configured && topicId !== 'mixed'
              ? `<button class="btn btn-outline-accent" id="gd-launch-ai">🤖 AI-вправи (на моїх словах)</button>`
              : ''}
          </div>
        </div>
      `;
      slot.querySelector('#gd-launch')?.addEventListener('click', () => {
        drillCount = Number(slot.querySelector('#gd-count').value || 8);
        drillMode = slot.querySelector('#gd-mode').value;
        startDrill({ topicId, cefr: cefrFilter === 'ALL' ? '' : cefrFilter, useAi: false });
      });
      slot.querySelector('#gd-launch-ai')?.addEventListener('click', () => {
        drillCount = Number(slot.querySelector('#gd-count').value || 8);
        startDrill({ topicId, useAi: true });
      });
      return;
    }

    // Finished Summary
    if (drillFinished && drillSummary) {
      const pct = drillSummary.accuracy_pct || 0;
      slot.innerHTML = `
        <div class="card" style="max-width:620px; margin:0 auto; text-align:center; padding:32px 24px;">
          <div style="font-size:52px; margin-bottom:10px;">${pct >= 80 ? '🏆' : pct >= 50 ? '💪' : '📖'}</div>
          <h2 style="font-size:22px; font-weight:800; margin-bottom:6px;">Тренування завершено!</h2>
          <p style="font-size:14px; color:var(--text-secondary); margin-bottom:18px;">
            Правильних відповідей: <strong>${drillSummary.total_correct}</strong> із <strong>${drillSummary.total_items}</strong> (${pct}%).
            Прогрес теми та графік повторення оновлено!
          </p>
          <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap; margin-bottom:22px;">
            <span class="chip chip-emerald" style="font-size:13px; padding:6px 14px;">✓ Точність: ${pct}%</span>
            <span class="chip chip-accent" style="font-size:13px; padding:6px 14px;">✨ +${drillSummary.xp_earned} XP</span>
          </div>
          <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap;">
            <button class="btn btn-primary" id="gd-again">🔄 Згенерувати нові завдання</button>
            ${activeTopic ? `<button class="btn btn-secondary" id="gd-to-write">✍️ Скласти своє речення</button>` : ''}
            <button class="btn btn-ghost" id="gd-to-map">← До карти правил</button>
          </div>
        </div>
      `;
      slot.querySelector('#gd-again')?.addEventListener('click', () => {
        startDrill({ topicId, cefr: cefrFilter === 'ALL' ? '' : cefrFilter, useAi: false });
      });
      slot.querySelector('#gd-to-write')?.addEventListener('click', () => {
        sfx.click();
        resetDrill();
        topicTab = 'write';
        render();
      });
      slot.querySelector('#gd-to-map')?.addEventListener('click', async () => {
        sfx.click();
        screen = 'map';
        resetDrill();
        await loadTopics();
        render();
      });
      return;
    }

    // Active Exercise Card
    const item = drillItems[drillIdx];
    const pct = Math.round(((drillIdx + (drillAnswered ? 1 : 0)) / Math.max(1, drillItems.length)) * 100);
    const isChoiceLike = Array.isArray(item.options) && item.options.length > 0;
    const correctSoFar = drillResults.filter((r) => r.is_correct).length;

    slot.innerHTML = `
      <div class="card" style="max-width:760px; margin:0 auto;">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin-bottom:12px;">
          <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
            <span class="chip chip-accent">Завдання ${drillIdx + 1} / ${drillItems.length}</span>
            <span class="chip">${FORMAT_LABELS[item.format] || '🎯 Вправа'}</span>
            <span class="chip ${cefrChipClass(item.cefr)}">${esc(item.cefr)} · ${esc(item.topic_title)}</span>
            ${item.ai_generated ? `<span class="chip chip-sky">🤖 AI</span>` : ''}
          </div>
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <span style="font-size:13px; font-weight:700; color:var(--emerald-text);">✓ ${correctSoFar}</span>
            ${aiConfig.configured && topicId !== 'mixed' && drillSource === 'procedural'
              ? `<button class="btn btn-ghost btn-sm" id="gd-switch-ai" title="Згенерувати нові вправи через AI на базі твоїх слів">🤖 AI</button>`
              : ''}
            <button class="btn btn-ghost btn-sm" id="gd-reconfig">⚙️ Формат</button>
            <button class="btn btn-secondary btn-sm" id="gd-pause" title="Зберегти тренування і вийти (можна повернутися пізніше!)">⏸ Пауза</button>
            <button class="btn btn-ghost btn-sm" id="gd-cancel" title="Завершити і скинути поточне тренування">✕</button>
          </div>
        </div>

        <div class="prog-track" style="margin-bottom:20px;">
          <div class="prog-fill" style="width:${pct}%;"></div>
        </div>

        <div style="font-size:19px; font-weight:700; line-height:1.5; color:var(--text); margin-bottom:18px; white-space:pre-line;">
          ${esc(item.prompt)}
        </div>

        ${isChoiceLike ? `
          <div class="grid-2" style="gap:10px; margin-bottom:14px;">
            ${item.options.map((opt, i) => {
              let cls = 'option-btn';
              if (drillAnswered) {
                if (opt === item.answer) cls += ' correct';
                else if (opt === drillUserAns) cls += ' wrong';
              }
              return `
                <button class="${cls}" data-gd-opt="${i}" ${drillAnswered ? 'disabled' : ''}>
                  <span class="option-key">${i + 1}</span>
                  <span>${esc(opt)}</span>
                </button>
              `;
            }).join('')}
          </div>
        ` : `
          <form id="gd-type-form" style="display:flex; gap:10px; margin-bottom:14px; flex-wrap:wrap;">
            <input class="input" id="gd-type-input" value="${esc(drillUserAns)}" placeholder="${esc(item.hint || 'Впиши правильну форму...')}"
              ${drillAnswered ? 'disabled' : ''} autocomplete="off" style="flex:1; font-size:16px; font-weight:600;" />
            <button class="btn btn-primary" type="submit" ${drillAnswered ? 'disabled' : ''}>Перевірити ✓</button>
          </form>
        `}

        ${drillAnswered ? `
          <div class="feedback-banner ${drillIsCorrect ? 'ok' : 'err'}">
            <div style="flex:1;">
              <strong>${drillIsCorrect ? '✓ Правильно! Чудово!' : `✗ Правильна відповідь: ${esc(item.answer)}`}</strong>
              <div style="font-size:13.5px; color:var(--text-secondary); margin-top:4px; line-height:1.45;">
                💡 ${esc(item.explanation_uk)}
              </div>
              ${item.fixed_sentence ? `
                <div style="font-size:13px; color:var(--emerald-text); font-weight:600; margin-top:5px;">
                  Правильне речення: ${esc(item.fixed_sentence)}
                </div>
              ` : ''}
            </div>
            <div style="display:flex; flex-direction:column; gap:6px; flex-shrink:0;">
              <button class="btn btn-primary" id="gd-next">${drillIdx < drillItems.length - 1 ? 'Далі →' : 'Завершити →'}</button>
              <button class="btn btn-ghost btn-sm" id="gd-say">🔊 Озвучити</button>
            </div>
          </div>
        ` : ''}
      </div>
    `;

    slot.querySelector('#gd-reconfig')?.addEventListener('click', async () => {
      await clearSavedDrill();
      resetDrill();
      render();
    });
    slot.querySelector('#gd-pause')?.addEventListener('click', async () => {
      sfx.click();
      await persistDrillProgress();
      app.toast('⏸ Тренування граматики збережено! Можеш перейти в будь-яке меню і повернутися пізніше.', 'info');
      screen = 'map';
      resetDrill();
      await loadTopics();
      render();
    });
    slot.querySelector('#gd-cancel')?.addEventListener('click', async () => {
      if (!confirm('Скинути поточне незавершене тренування граматики?')) return;
      sfx.click();
      await clearSavedDrill();
      resetDrill();
      screen = 'map';
      await loadTopics();
      render();
    });
    slot.querySelector('#gd-switch-ai')?.addEventListener('click', () => {
      startDrill({ topicId, useAi: true });
    });

    function recordAnswer(ok, chosenVal) {
      drillAnswered = true;
      drillIsCorrect = ok;
      drillUserAns = chosenVal;
      drillResults.push({ topic_id: item.topic_id, is_correct: ok });
      if (ok) sfx.correct(2);
      else sfx.wrong();
      persistDrillProgress();
      render();
    }

    slot.querySelectorAll('[data-gd-opt]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (drillAnswered) return;
        const chosen = item.options[Number(btn.dataset.gdOpt)];
        recordAnswer(chosen === item.answer, chosen);
      });
    });

    const inp = slot.querySelector('#gd-type-input');
    if (inp && !drillAnswered) setTimeout(() => inp.focus(), 20);
    slot.querySelector('#gd-type-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      if (drillAnswered) return;
      const val = inp.value.trim();
      if (!val) return;
      const accepted = (item.accepted_answers || [item.answer]).map(normalizeAns);
      recordAnswer(accepted.includes(normalizeAns(val)), val);
    });

    slot.querySelector('#gd-say')?.addEventListener('click', () => {
      const full = item.fixed_sentence || item.prompt.replace('___', item.answer).replace(/\([^)]*\)/g, '');
      speakEnglish(full);
    });

    slot.querySelector('#gd-next')?.addEventListener('click', async () => {
      sfx.click();
      if (drillIdx < drillItems.length - 1) {
        drillIdx += 1;
        drillAnswered = false;
        drillIsCorrect = false;
        drillUserAns = '';
        persistDrillProgress();
        render();
      } else {
        try {
          const fin = await api.completeGrammarSession(drillResults);
          drillSummary = fin;
          app.setActiveGrammarState(null);
          if (fin.profile) app.updateProfileState(fin.profile);
          await loadTopics();
        } catch {
          await clearSavedDrill();
          const corr = drillResults.filter((x) => x.is_correct).length;
          drillSummary = { total_correct: corr, total_items: drillResults.length, accuracy_pct: Math.round((corr / Math.max(1, drillResults.length)) * 100), xp_earned: corr * 6 };
        }
        drillFinished = true;
        if ((drillSummary.accuracy_pct || 0) >= 80) {
          launchConfetti();
          sfx.victory();
        }
        render();
      }
    });
  }

  // ===================== 5. LIVE SENTENCE CHECKER (LanguageTool + Optional AI) =====================

  function renderSandbox() {
    container.innerHTML = `
      <div class="page-header">
        <div>
          <button class="btn btn-secondary btn-sm" id="gr-sb-back" style="margin-bottom:8px;">← Усі правила</button>
          <h1 class="page-title">✍️ Перевірка власних речень (LanguageTool)</h1>
          <p class="page-subtitle">Напиши будь-яке англійське речення — безкоштовний LanguageTool знайде граматичні помилки й пояснить їх українською!</p>
        </div>
      </div>
      <div id="gr-drill-slot"></div>
    `;
    container.querySelector('#gr-sb-back')?.addEventListener('click', () => {
      sfx.click();
      screen = 'map';
      render();
    });
    renderSentenceWriter(container.querySelector('#gr-drill-slot'), null);
  }

  function renderSentenceWriter(slot, topic) {
    slot.innerHTML = `
      <div class="card" style="max-width:780px; margin:0 auto;">
        <div class="card-title">
          <span>✍️ ${topic ? `Склади своє речення за правилом «${esc(topic.title)}»` : 'Напиши будь-яке англійське речення для перевірки'}</span>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <span class="chip chip-emerald">LanguageTool (без ключа)</span>
            ${aiConfig.configured ? `<span class="chip chip-accent">✨ + AI (${esc(aiConfig.provider.toUpperCase())})</span>` : ''}
          </div>
        </div>

        ${topic ? `
          <div style="padding:10px 12px; border-radius:10px; background:var(--accent-soft); font-size:12.5px; color:var(--text-secondary); margin-bottom:14px;">
            <strong>Формула:</strong> <code>${esc(topic.formulas?.aff || '')}</code>
            ${topic.signal_words?.length ? ` · <strong>Маркери:</strong> ${esc(topic.signal_words.slice(0, 4).join(', '))}` : ''}
          </div>
        ` : ''}

        <form id="gr-check-form" style="display:flex; flex-direction:column; gap:12px;">
          <textarea class="textarea" id="gr-check-input" rows="3" placeholder="Наприклад: She don't went to the cinema yesterday because she was busy..." style="font-size:15.5px;">${esc(checkText)}</textarea>
          <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap;">
            <span style="font-size:12px; color:var(--text-muted);">
              ${aiConfig.configured ? 'AI також запропонує природний варіант від носія (Paraphrase).' : 'Можеш підключити безкоштовний Gemini / Groq у Налаштуваннях для AI-парафразу.'}
            </span>
            <button class="btn btn-primary" type="submit" id="gr-check-btn" ${checkLoading ? 'disabled' : ''}>
              ${checkLoading ? '⏳ Перевіряємо...' : '🔍 Перевірити граматику'}
            </button>
          </div>
        </form>

        ${checkResult ? renderCheckResultBox(checkResult) : ''}
      </div>
    `;

    slot.querySelector('#gr-check-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const val = slot.querySelector('#gr-check-input').value.trim();
      if (!val) {
        app.toast('Напиши англійське речення!', 'err');
        return;
      }
      checkText = val;
      checkLoading = true;
      render();
      try {
        checkResult = await api.checkGrammarSentence({
          sentence: val,
          topic_id: topic ? topic.id : '',
          include_ai: true,
        });
        if (checkResult.is_perfect) sfx.correct(3);
        else sfx.click();
      } catch (err) {
        app.toast(err.message || 'Помилка перевірки', 'err');
      } finally {
        checkLoading = false;
        render();
      }
    });

    slot.querySelector('#gr-apply-fix')?.addEventListener('click', () => {
      if (checkResult?.corrected) {
        checkText = checkResult.corrected;
        sfx.click();
        render();
      }
    });
    slot.querySelector('#gr-say-corrected')?.addEventListener('click', () => {
      speakEnglish(checkResult?.corrected || checkText);
    });
  }

  function renderCheckResultBox(res) {
    const issues = res.issues || [];
    return `
      <div style="margin-top:18px; padding-top:16px; border-top:1px solid var(--border); display:flex; flex-direction:column; gap:12px;">
        <div class="feedback-banner ${res.is_perfect ? 'ok' : 'err'}" style="margin-top:0;">
          <div>
            <strong>
              ${res.is_perfect
                ? '🎉 Ідеально! Жодної граматичної помилки не знайдено!'
                : issues.length > 0
                  ? `🔎 Знайдено зауважень: ${issues.length}`
                  : '👍 Граматично чисто, але перевір умову правила нижче!'}
            </strong>
            ${!res.rule_used && res.rule_tip ? `<div style="font-size:13px; color:var(--amber-text); margin-top:4px;">⚠️ ${esc(res.rule_tip)}</div>` : ''}
          </div>
          <button class="btn btn-secondary btn-sm" id="gr-say-corrected">🔊 Озвучити</button>
        </div>

        ${res.corrected && res.corrected !== res.original ? `
          <div class="example-mini" style="border-left-color:var(--emerald); display:flex; align-items:center; justify-content:space-between; gap:10px; margin-top:0;">
            <div>
              <div style="font-size:11.5px; color:var(--emerald-text); font-weight:700; margin-bottom:2px;">✓ Виправлений варіант:</div>
              <div style="font-size:15px; font-weight:600; color:var(--text);">${esc(res.corrected)}</div>
            </div>
            <button class="btn btn-emerald btn-sm" id="gr-apply-fix">Підставити</button>
          </div>
        ` : ''}

        ${issues.length > 0 ? `
          <div style="display:flex; flex-direction:column; gap:8px;">
            ${issues.map((iss) => `
              <div class="mistake-box">
                <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
                  <span style="font-weight:700; color:var(--rose-text); font-size:13.5px;">«${esc(iss.bad_text || '...')}»</span>
                  <span class="chip" style="font-size:10.5px; padding:1px 7px;">${esc(iss.category)}</span>
                </div>
                <div style="font-size:13px; color:var(--text); margin-top:4px;">${esc(iss.message_uk || iss.message_en)}</div>
                ${iss.replacements?.length ? `
                  <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-top:6px;">
                    <span style="font-size:11.5px; color:var(--text-muted);">Заміна:</span>
                    ${iss.replacements.map((r) => `<span class="chip chip-emerald" style="padding:2px 8px;">${esc(r)}</span>`).join('')}
                  </div>
                ` : ''}
              </div>
            `).join('')}
          </div>
        ` : ''}

        ${res.ai_feedback ? `
          <div class="example-mini" style="border-left-color:var(--accent); margin-top:0;">
            <div style="font-size:12px; font-weight:700; color:var(--accent); margin-bottom:4px;">🤖 Порада AI-репетитора:</div>
            ${res.ai_feedback.verdict_uk ? `<div style="font-size:13px; color:var(--text); margin-bottom:5px;">${esc(res.ai_feedback.verdict_uk)}</div>` : ''}
            ${res.ai_feedback.natural_paraphrase ? `<div style="font-size:13.5px; color:var(--emerald-text); font-weight:600;">Як скаже носій: «${esc(res.ai_feedback.natural_paraphrase)}»</div>` : ''}
            ${res.ai_feedback.tip_uk ? `<div style="font-size:12px; color:var(--text-secondary); margin-top:4px;">💡 ${esc(res.ai_feedback.tip_uk)}</div>` : ''}
          </div>
        ` : ''}
      </div>
    `;
  }

  await loadTopics();
  if (!params.sandbox && !params.showMap && isSavedGrammarValid(app.state.activeGrammar)) {
    restoreSavedDrill(app.state.activeGrammar);
  }
  render();
}
