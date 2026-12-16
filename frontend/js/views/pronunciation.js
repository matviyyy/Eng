/**
 * Minimal Pairs Pronunciation Studio ("🎙️ Вимова — Minimal Pairs").
 * Tailored specifically for Ukrainian learners of English:
 *  - 8 curated contrast groups (60 pairs: ship/sheep, bad/bed, think/sink, wine/vine, work/walk, final voicing...)
 *  - Interactive Contrast Lab (listen A vs B back-to-back + articulation tips)
 *  - Ear Training Drill (10 rounds, Space replay, keys 1/2, side-by-side compare after answer)
 *  - Speak Drill (8 rounds via SpeechRecognition, detects confusing the "evil twin" with 1 instant retry)
 */

import { api } from '../api.js';
import { launchConfetti, sfx, speakEnglish, stopSpeech } from '../audio.js';
import { isSpeechRecognitionSupported, matchMinimalPair, startSpeechCapture } from '../speech.js';
import { esc } from '../utils.js';

let pronKeyHandler = null;
let pronSpeechCtrl = null;
let pronCompareTimer = null;

function stopPronSpeech() {
  if (pronSpeechCtrl) {
    try { pronSpeechCtrl.abort(); } catch {}
    pronSpeechCtrl = null;
  }
  if (pronCompareTimer) {
    clearTimeout(pronCompareTimer);
    pronCompareTimer = null;
  }
}

export function cleanupPronunciationListeners() {
  stopPronSpeech();
  stopSpeech();
  if (pronKeyHandler) {
    window.removeEventListener('keydown', pronKeyHandler);
    pronKeyHandler = null;
  }
}

function setPronKeyHandler(handler) {
  if (pronKeyHandler) {
    window.removeEventListener('keydown', pronKeyHandler);
    pronKeyHandler = null;
  }
  const wrapped = (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const modalRoot = document.querySelector('#modal-root');
    if (modalRoot && !modalRoot.hidden) return;
    const el = document.activeElement;
    if (el && ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) return;
    handler(e);
  };
  pronKeyHandler = wrapped;
  window.addEventListener('keydown', wrapped);
}

function playPairBackToBack(wordA, wordB) {
  stopPronSpeech();
  speakEnglish(wordA, {
    onEnd: () => {
      pronCompareTimer = setTimeout(() => {
        speakEnglish(wordB);
      }, 420);
    },
  });
}

function buildDrillItems(groups, groupId, count = 10) {
  const sourceGroups = groupId === 'mixed'
    ? groups
    : groups.filter((g) => g.id === groupId);

  const pool = [];
  for (const g of sourceGroups) {
    for (const pair of (g.pairs || [])) {
      pool.push({ group: g, pair });
    }
  }
  if (!pool.length) return [];

  // Shuffle pool and cycle if count > pool.length
  const items = [];
  while (items.length < count) {
    const batch = [...pool].sort(() => Math.random() - 0.5);
    for (const entry of batch) {
      if (items.length >= count) break;
      const pickA = Math.random() < 0.5;
      const target = pickA
        ? { word: entry.pair.a, ipa: entry.pair.a_ipa, uk: entry.pair.a_uk }
        : { word: entry.pair.b, ipa: entry.pair.b_ipa, uk: entry.pair.b_uk };
      const twin = pickA
        ? { word: entry.pair.b, ipa: entry.pair.b_ipa, uk: entry.pair.b_uk }
        : { word: entry.pair.a, ipa: entry.pair.a_ipa, uk: entry.pair.a_uk };
      items.push({
        group: entry.group,
        pair: entry.pair,
        target,
        twin,
        targetSide: pickA ? 'a' : 'b',
      });
    }
  }
  return items;
}

export async function renderPronunciationView(container, app) {
  cleanupPronunciationListeners();
  container.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Завантажуємо лабораторію вимови...</p></div>`;

  let data;
  try {
    data = await api.getPhoneticsGroups();
  } catch (err) {
    container.innerHTML = `<div class="card"><p style="color:var(--rose);">Помилка завантаження: ${esc(err.message)}</p></div>`;
    return;
  }

  let groups = data.groups || [];
  let summary = data.summary || {};
  const micStatus = isSpeechRecognitionSupported();

  async function refreshData() {
    try {
      const fresh = await api.getPhoneticsGroups();
      groups = fresh.groups || groups;
      summary = fresh.summary || summary;
    } catch {}
  }

  // ==================== 1. HUB VIEW ====================
  function renderHub() {
    cleanupPronunciationListeners();
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">🎙️ Вимова — Minimal Pairs</h1>
          <p class="page-subtitle">Тренуй слух та чітку вимову на 8 головних звукових пастках для україномовних (${summary.total_pairs || 60} пар слів)</p>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn btn-primary" id="mp-mixed-ear">👂 Мікс на слух (10)</button>
          <button class="btn btn-secondary" id="mp-mixed-speak" ${micStatus.supported ? '' : `disabled title="${esc(micStatus.reason)}"`}>🎙️ Мікс голосом (8)</button>
        </div>
      </div>

      ${!micStatus.supported ? `
        <div class="example-mini" style="margin-bottom:16px; border-left-color:var(--amber);">
          <strong>ℹ️ Режим мікрофона зараз недоступний:</strong> ${esc(micStatus.reason)} Режим <strong>«👂 На слух»</strong> та порівняння пар працюють на 100%!
        </div>
      ` : ''}

      <!-- KPI Strip -->
      <div class="kpi-grid" style="margin-bottom:20px;">
        <div class="kpi-card">
          <div class="kpi-label">Опановано груп</div>
          <div class="kpi-value">${summary.mastered_groups || 0} <span style="font-size:15px; color:var(--text-muted);">/ ${summary.total_groups || 8}</span></div>
          <div class="kpi-sub">≥8 вправ та ≥80% точність</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">👂 Точність на слух</div>
          <div class="kpi-value" style="color:var(--accent);">${summary.ear_done ? `${summary.ear_accuracy_pct}%` : '—'}</div>
          <div class="kpi-sub">Пройдено: ${summary.ear_done || 0} вправ</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">🎙️ Точність вимови</div>
          <div class="kpi-value" style="color:var(--emerald);">${summary.speak_done ? `${summary.speak_accuracy_pct}%` : '—'}</div>
          <div class="kpi-sub">Пройдено: ${summary.speak_done || 0} вправ</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">База контрастів</div>
          <div class="kpi-value">${summary.total_pairs || 60}</div>
          <div class="kpi-sub">специфічних пар для українців</div>
        </div>
      </div>

      <!-- Sound Contrast Cards -->
      <div class="grid-2">
        ${groups.map((g) => {
          const pr = g.progress || {};
          const earPct = pr.ear_done ? pr.ear_accuracy_pct : 0;
          const spkPct = pr.speak_done ? pr.speak_accuracy_pct : 0;
          const mastered = pr.total_done >= 8 && pr.accuracy_pct >= 80;
          return `
            <div class="card mp-group-card" style="border-top: 3px solid ${esc(g.color || 'var(--accent)')};">
              <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px; margin-bottom:8px;">
                <div style="display:flex; align-items:center; gap:10px;">
                  <span style="font-size:28px;">${esc(g.icon)}</span>
                  <div>
                    <div style="font-weight:700; font-size:16px;">${esc(g.title)}</div>
                    <div style="display:flex; gap:6px; align-items:center; margin-top:3px; flex-wrap:wrap;">
                      <span class="chip chip-accent" style="font-size:11px; padding:2px 8px;">${esc(g.phonemes)}</span>
                      <span class="chip" style="font-size:11px; padding:2px 7px;">${esc(g.cefr)}</span>
                      <span class="chip" style="font-size:11px; padding:2px 7px;">${(g.pairs || []).length} пар</span>
                      ${mastered ? `<span class="chip chip-emerald" style="font-size:11px; padding:2px 7px;">✓ Опановано</span>` : ''}
                    </div>
                  </div>
                </div>
              </div>

              <p style="font-size:13px; color:var(--text-secondary); line-height:1.5; margin-bottom:12px;">${esc(g.short_desc)}</p>

              <div class="mp-preview-pills" style="margin-bottom:12px;">
                ${(g.pairs || []).slice(0, 3).map((pair) => `
                  <button type="button" class="mp-mini-pair" data-quick-compare="${esc(pair.a)}|${esc(pair.b)}" title="Прослухати порівняння">
                    🔊 ${esc(pair.a)} <span>/</span> ${esc(pair.b)}
                  </button>
                `).join('')}
              </div>

              <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:14px; font-size:12px;">
                <div class="mp-meter-box">
                  <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
                    <span>👂 На слух</span>
                    <strong>${pr.ear_done ? `${earPct}%` : '—'}</strong>
                  </div>
                  <div class="mini-bar"><div class="mini-bar-fill" style="width:${earPct}%; background:var(--accent);"></div></div>
                </div>
                <div class="mp-meter-box">
                  <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
                    <span>🎙️ Вимова</span>
                    <strong>${pr.speak_done ? `${spkPct}%` : '—'}</strong>
                  </div>
                  <div class="mini-bar"><div class="mini-bar-fill" style="width:${spkPct}%; background:var(--emerald);"></div></div>
                </div>
              </div>

              <div style="display:flex; gap:8px; flex-wrap:wrap;">
                <button class="btn btn-primary btn-sm" data-start-ear="${esc(g.id)}">👂 На слух</button>
                <button class="btn btn-emerald btn-sm" data-start-speak="${esc(g.id)}" ${micStatus.supported ? '' : `disabled title="${esc(micStatus.reason)}"`}>🎙️ Скажи сам</button>
                <button class="btn btn-ghost btn-sm" data-open-lab="${esc(g.id)}">📖 Пари й порада</button>
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    container.querySelector('#mp-mixed-ear')?.addEventListener('click', () => { sfx.click(); startEarDrill('mixed'); });
    container.querySelector('#mp-mixed-speak')?.addEventListener('click', () => { sfx.click(); startSpeakDrill('mixed'); });

    container.querySelectorAll('[data-quick-compare]').forEach((b) => {
      b.addEventListener('click', () => {
        const [wA, wB] = (b.dataset.quickCompare || '').split('|');
        if (wA && wB) playPairBackToBack(wA, wB);
      });
    });
    container.querySelectorAll('[data-start-ear]').forEach((b) => {
      b.addEventListener('click', () => { sfx.click(); startEarDrill(b.dataset.startEar); });
    });
    container.querySelectorAll('[data-start-speak]').forEach((b) => {
      b.addEventListener('click', () => { sfx.click(); startSpeakDrill(b.dataset.startSpeak); });
    });
    container.querySelectorAll('[data-open-lab]').forEach((b) => {
      b.addEventListener('click', () => { sfx.click(); renderContrastLab(b.dataset.openLab); });
    });
  }

  // ==================== 2. INTERACTIVE CONTRAST LAB ====================
  function renderContrastLab(groupId) {
    cleanupPronunciationListeners();
    const g = groups.find((x) => x.id === groupId);
    if (!g) { renderHub(); return; }

    container.innerHTML = `
      <div class="page-header">
        <div>
          <button class="btn btn-ghost btn-sm" id="lab-back" style="margin-bottom:6px;">← Усі групи вимови</button>
          <h1 class="page-title">${esc(g.icon)} ${esc(g.title)} <span class="chip chip-accent" style="vertical-align:middle;">${esc(g.phonemes)}</span></h1>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn btn-primary" id="lab-ear">👂 Тренувати на слух</button>
          <button class="btn btn-emerald" id="lab-speak" ${micStatus.supported ? '' : `disabled title="${esc(micStatus.reason)}"`}>🎙️ Перевірити вимову</button>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom:18px;">
        <div class="card" style="border-left:4px solid var(--emerald);">
          <div class="card-title"><span>👅 Як правильно ставити язик і губи</span></div>
          <p style="font-size:14px; line-height:1.65; color:var(--text);">${esc(g.tip_uk)}</p>
        </div>
        <div class="card" style="border-left:4px solid var(--amber);">
          <div class="card-title"><span>⚠️ Чому українці це плутають</span></div>
          <p style="font-size:14px; line-height:1.65; color:var(--text-secondary);">${esc(g.trap_uk)}</p>
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>🎧 Інтерактивні пари — натискай слова або «Порівняти»</span>
          <span class="chip">${(g.pairs || []).length} пар</span>
        </div>
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${(g.pairs || []).map((pair) => `
            <div class="mp-lab-row">
              <button type="button" class="mp-lab-word" data-say="${esc(pair.a)}">
                <div style="display:flex; align-items:center; gap:8px;">
                  <span style="font-size:17px;">🔊</span>
                  <strong style="font-size:17px;">${esc(pair.a)}</strong>
                  <span style="font-size:12.5px; color:var(--accent); font-family:ui-monospace, monospace;">${esc(pair.a_ipa)}</span>
                </div>
                <span style="font-size:12.5px; color:var(--text-secondary);">${esc(pair.a_uk)}</span>
              </button>

              <button type="button" class="btn btn-secondary btn-sm mp-compare-btn" data-pair-cmp="${esc(pair.a)}|${esc(pair.b)}" title="Програти обидва слова поспіль">
                🔁 A → B
              </button>

              <button type="button" class="mp-lab-word" data-say="${esc(pair.b)}">
                <div style="display:flex; align-items:center; gap:8px;">
                  <span style="font-size:17px;">🔊</span>
                  <strong style="font-size:17px;">${esc(pair.b)}</strong>
                  <span style="font-size:12.5px; color:var(--emerald); font-family:ui-monospace, monospace;">${esc(pair.b_ipa)}</span>
                </div>
                <span style="font-size:12.5px; color:var(--text-secondary);">${esc(pair.b_uk)}</span>
              </button>
            </div>
          `).join('')}
        </div>
      </div>
    `;

    container.querySelector('#lab-back')?.addEventListener('click', () => { sfx.click(); renderHub(); });
    container.querySelector('#lab-ear')?.addEventListener('click', () => { sfx.click(); startEarDrill(g.id); });
    container.querySelector('#lab-speak')?.addEventListener('click', () => { sfx.click(); startSpeakDrill(g.id); });
    container.querySelectorAll('[data-say]').forEach((b) => {
      b.addEventListener('click', () => speakEnglish(b.dataset.say));
    });
    container.querySelectorAll('[data-pair-cmp]').forEach((b) => {
      b.addEventListener('click', () => {
        const [a, c] = (b.dataset.pairCmp || '').split('|');
        if (a && c) playPairBackToBack(a, c);
      });
    });
  }

  // ==================== 3. EAR TRAINING DRILL ====================
  function startEarDrill(groupId) {
    cleanupPronunciationListeners();
    const items = buildDrillItems(groups, groupId, 10);
    if (!items.length) { renderHub(); return; }
    const title = groupId === 'mixed'
      ? '👂 Мікс усіх звукових пасток'
      : `👂 ${groups.find((x) => x.id === groupId)?.title || 'На слух'}`;

    let idx = 0;
    let correct = 0;
    let answered = false;

    function renderStep() {
      stopPronSpeech();
      if (idx >= items.length) {
        finishSession(groupId, 'ear', correct, items.length, title);
        return;
      }
      answered = false;
      const item = items[idx];
      const pct = Math.round((idx / items.length) * 100);

      container.innerHTML = `
        <div class="game-stage">
          <div class="game-hud">
            <button class="btn btn-ghost btn-sm" id="mp-exit">← Вийти</button>
            <div class="game-progress-bar"><div class="game-progress-fill" style="width:${pct}%"></div></div>
            <span class="chip">${idx + 1} / ${items.length}</span>
            <span class="chip chip-emerald">✓ ${correct}</span>
          </div>

          <div class="game-card">
            <div class="mode-pill-header">
              <span class="chip chip-accent">${esc(title)}</span>
              <span class="chip">${esc(item.group.phonemes)}</span>
            </div>

            <div class="game-prompt-sub" style="margin-top:6px;">Прослухай слово та обери, яке саме з двох прозвучало</div>

            <div class="sonic-stage">
              <button class="sonic-play-btn" id="mp-play" title="Прослухати (Пробіл)">🔊</button>
              <div style="display:flex; gap:8px;">
                <button class="btn btn-secondary btn-sm" id="mp-play-norm">▶ Звичайно</button>
                <button class="btn btn-ghost btn-sm" id="mp-play-slow">🐢 Повільно</button>
              </div>
            </div>

            <div class="mp-choice-grid">
              <button class="mp-choice-card" data-side="a">
                <span class="option-key">1</span>
                <div class="mp-choice-word">${esc(item.pair.a)}</div>
                <div class="mp-choice-ipa">${esc(item.pair.a_ipa)}</div>
                <div class="mp-choice-uk">${esc(item.pair.a_uk)}</div>
              </button>
              <button class="mp-choice-card" data-side="b">
                <span class="option-key">2</span>
                <div class="mp-choice-word">${esc(item.pair.b)}</div>
                <div class="mp-choice-ipa">${esc(item.pair.b_ipa)}</div>
                <div class="mp-choice-uk">${esc(item.pair.b_uk)}</div>
              </button>
            </div>

            <div id="mp-feedback" style="margin-top:16px;"></div>
          </div>
        </div>
      `;

      const playBtn = container.querySelector('#mp-play');
      const playTarget = (slow = false) => {
        speakEnglish(item.target.word, {
          slow,
          onStart: () => playBtn?.classList.add('playing'),
          onEnd: () => playBtn?.classList.remove('playing'),
        });
      };

      container.querySelector('#mp-exit')?.addEventListener('click', () => { sfx.click(); renderHub(); });
      playBtn?.addEventListener('click', () => playTarget(false));
      container.querySelector('#mp-play-norm')?.addEventListener('click', () => playTarget(false));
      container.querySelector('#mp-play-slow')?.addEventListener('click', () => playTarget(true));
      setTimeout(() => playTarget(false), 180);

      function choose(side) {
        if (answered) return;
        answered = true;
        const ok = side === item.targetSide;
        if (ok) { correct += 1; sfx.correct(Math.min(6, correct)); }
        else { sfx.wrong(); }

        container.querySelectorAll('.mp-choice-card').forEach((c) => {
          c.disabled = true;
          const s = c.dataset.side;
          if (s === item.targetSide) c.classList.add('correct');
          else if (s === side && !ok) c.classList.add('wrong');
        });

        const fb = container.querySelector('#mp-feedback');
        fb.innerHTML = `
          <div class="feedback-banner ${ok ? 'ok' : 'err'}">
            <div>
              <strong>${ok ? '✅ Точно в ціль!' : `❌ Прозвучало «${esc(item.target.word)}» ${esc(item.target.ipa)}`}</strong>
              <div style="font-size:13px; color:var(--text-secondary); margin-top:4px;">${esc(item.group.tip_uk)}</div>
              <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
                <button class="btn btn-secondary btn-sm" id="mp-cmp-now">🔁 Порівняти: ${esc(item.pair.a)} → ${esc(item.pair.b)}</button>
              </div>
            </div>
            <button class="btn btn-primary" id="mp-next">Далі →</button>
          </div>
        `;
        fb.querySelector('#mp-cmp-now')?.addEventListener('click', () => playPairBackToBack(item.pair.a, item.pair.b));
        fb.querySelector('#mp-next')?.addEventListener('click', () => { idx += 1; renderStep(); });
      }

      container.querySelectorAll('.mp-choice-card').forEach((c) => {
        c.addEventListener('click', () => choose(c.dataset.side));
      });

      setPronKeyHandler((e) => {
        if (!answered) {
          if (e.key === '1') choose('a');
          else if (e.key === '2') choose('b');
          else if (e.code === 'Space') { e.preventDefault(); playTarget(false); }
        } else if (e.key === 'Enter') {
          e.preventDefault();
          idx += 1;
          renderStep();
        }
      });
    }

    renderStep();
  }

  // ==================== 4. SPEAK PRONUNCIATION DRILL ====================
  function startSpeakDrill(groupId) {
    cleanupPronunciationListeners();
    if (!micStatus.supported) {
      app.toast(micStatus.reason, 'info');
      startEarDrill(groupId);
      return;
    }

    const items = buildDrillItems(groups, groupId, 8);
    if (!items.length) { renderHub(); return; }
    const title = groupId === 'mixed'
      ? '🎙️ Мікс вимови голосом'
      : `🎙️ ${groups.find((x) => x.id === groupId)?.title || 'Скажи сам'}`;

    let idx = 0;
    let correct = 0;
    let answered = false;

    function renderStep() {
      stopPronSpeech();
      if (idx >= items.length) {
        finishSession(groupId, 'speak', correct, items.length, title);
        return;
      }
      answered = false;
      let retriesUsed = 0;
      let listening = false;
      const item = items[idx];
      const pct = Math.round((idx / items.length) * 100);

      container.innerHTML = `
        <div class="game-stage">
          <div class="game-hud">
            <button class="btn btn-ghost btn-sm" id="mp-exit">← Вийти</button>
            <div class="game-progress-bar"><div class="game-progress-fill" style="width:${pct}%"></div></div>
            <span class="chip">${idx + 1} / ${items.length}</span>
            <span class="chip chip-emerald">✓ ${correct}</span>
          </div>

          <div class="game-card">
            <div class="mode-pill-header">
              <span class="chip chip-emerald">${esc(title)}</span>
              <span class="chip">${esc(item.group.phonemes)}</span>
            </div>

            <div style="text-align:center; margin:14px 0 8px;">
              <div style="font-size:13px; color:var(--text-muted); margin-bottom:4px;">Вимов чітко в мікрофон:</div>
              <div class="game-prompt-big" style="font-size:38px; margin-bottom:2px;">${esc(item.target.word)}</div>
              <div style="font-size:16px; color:var(--accent); font-family:ui-monospace, monospace; font-weight:700;">${esc(item.target.ipa)}</div>
              <div style="font-size:14px; color:var(--text-secondary); margin-top:4px;">${esc(item.target.uk)}</div>
            </div>

            <div class="mp-twin-warn">
              <span>⚠️ Не сплутай із двійником: <strong>${esc(item.twin.word)}</strong> <code>${esc(item.twin.ipa)}</code> (${esc(item.twin.uk)})</span>
              <div style="display:flex; gap:6px; margin-top:6px; justify-content:center; flex-wrap:wrap;">
                <button class="btn btn-ghost btn-sm" id="mp-hear-target">🔊 Послухати «${esc(item.target.word)}»</button>
                <button class="btn btn-ghost btn-sm" id="mp-hear-cmp">🔁 Порівняти пару</button>
              </div>
            </div>

            <div class="voice-capture-stage" style="margin-top:14px;">
              <button type="button" class="voice-mic-btn" id="mp-mic-btn" title="Натисни або Пробіл, щоб сказати">
                <span class="voice-mic-icon">🎙️</span>
              </button>
              <div class="voice-status-line" id="mp-voice-status">Натисни мікрофон (або <code>Пробіл</code>) і скажи <strong>${esc(item.target.word)}</strong></div>
              <div class="voice-heard-pill" id="mp-voice-heard" hidden></div>
            </div>

            <div id="mp-feedback" style="margin-top:16px;"></div>
          </div>
        </div>
      `;

      const micBtn = container.querySelector('#mp-mic-btn');
      const statusEl = container.querySelector('#mp-voice-status');
      const heardEl = container.querySelector('#mp-voice-heard');

      function setListeningUi(on) {
        listening = on;
        micBtn?.classList.toggle('listening', on);
        if (on && statusEl) statusEl.innerHTML = `🔴 <strong>Слухаю...</strong> Вимов <strong>${esc(item.target.word)}</strong>`;
      }

      function conclude(ok, headline, detail) {
        if (answered) return;
        answered = true;
        stopPronSpeech();
        setListeningUi(false);
        if (ok) { correct += 1; sfx.correct(Math.min(6, correct)); }
        else { sfx.wrong(); }
        if (micBtn) micBtn.disabled = true;

        const fb = container.querySelector('#mp-feedback');
        fb.innerHTML = `
          <div class="feedback-banner ${ok ? 'ok' : 'err'}">
            <div>
              <strong>${headline}</strong>
              <div style="font-size:13px; color:var(--text-secondary); margin-top:4px;">${detail}</div>
            </div>
            <button class="btn btn-primary" id="mp-next">Далі →</button>
          </div>
        `;
        fb.querySelector('#mp-next')?.addEventListener('click', () => { idx += 1; renderStep(); });
      }

      function toggleMic() {
        if (answered) return;
        if (listening) {
          pronSpeechCtrl?.stop();
          setListeningUi(false);
          return;
        }
        stopSpeech();
        const lang = app.state.profile?.voice_accent || 'en-US';
        setListeningUi(true);
        if (heardEl) { heardEl.hidden = true; heardEl.textContent = ''; }
        pronSpeechCtrl = startSpeechCapture({
          lang,
          maxAlternatives: 4,
          onInterim: (txt) => {
            if (heardEl) { heardEl.hidden = false; heardEl.textContent = `… ${txt}`; }
          },
          onResult: (alts) => {
            setListeningUi(false);
            pronSpeechCtrl = null;
            if (answered) return;
            const res = matchMinimalPair(alts, item.target.word, item.twin.word);
            if (heardEl) {
              heardEl.hidden = false;
              heardEl.innerHTML = `Мікрофон почув: <strong>«${esc(alts[0] || res.heard)}»</strong>`;
            }
            if (res.outcome === 'correct') {
              conclude(true, `✅ Ідеально! Чітко вимовлено «${esc(item.target.word)}»`, esc(item.group.tip_uk));
              return;
            }
            if (retriesUsed < 1) {
              retriesUsed += 1;
              sfx.click();
              const warnMsg = res.outcome === 'confused_twin'
                ? `⚠️ Прозвучало як двійник «${esc(item.twin.word)}»! ${esc(item.group.tip_uk)} Спробуй ще раз!`
                : `👀 Почуто «${esc(alts[0] || '')}» — спробуй вимовити «${esc(item.target.word)}» ще раз чіткіше!`;
              if (statusEl) statusEl.innerHTML = `<span style="color:var(--amber);">${warnMsg}</span>`;
              return;
            }
            const failHead = res.outcome === 'confused_twin'
              ? `❌ Знову прозвучало як двійник «${esc(item.twin.word)}» замість «${esc(item.target.word)}»`
              : `❌ Почуто «${esc(alts[0] || '—')}» замість «${esc(item.target.word)}»`;
            conclude(false, failHead, esc(item.group.tip_uk));
          },
          onError: (msg) => {
            setListeningUi(false);
            pronSpeechCtrl = null;
            if (statusEl && !answered) statusEl.innerHTML = `<span style="color:var(--amber);">⚠️ ${esc(msg)}</span>`;
          },
          onEnd: () => {
            setListeningUi(false);
            pronSpeechCtrl = null;
          },
        });
      }

      container.querySelector('#mp-exit')?.addEventListener('click', () => { sfx.click(); renderHub(); });
      container.querySelector('#mp-hear-target')?.addEventListener('click', () => { stopPronSpeech(); setListeningUi(false); speakEnglish(item.target.word); });
      container.querySelector('#mp-hear-cmp')?.addEventListener('click', () => { setListeningUi(false); playPairBackToBack(item.target.word, item.twin.word); });
      micBtn?.addEventListener('click', toggleMic);

      setPronKeyHandler((e) => {
        if (!answered && e.code === 'Space') {
          e.preventDefault();
          toggleMic();
        } else if (answered && e.key === 'Enter') {
          e.preventDefault();
          idx += 1;
          renderStep();
        }
      });
    }

    renderStep();
  }

  // ==================== 5. SUMMARY SCREEN ====================
  async function finishSession(groupId, mode, correct, total, title) {
    cleanupPronunciationListeners();
    const acc = Math.round((correct / Math.max(1, total)) * 100);
    let xpEarned = 0;
    try {
      const res = await api.completePhoneticsSession({ group_id: groupId, mode, correct, total });
      xpEarned = res.xp_earned || 0;
      if (res.profile) app.updateProfileState(res.profile);
      await refreshData();
    } catch {}

    if (acc >= 80) {
      sfx.victory();
      launchConfetti(80);
    } else {
      sfx.correct(3);
    }

    container.innerHTML = `
      <div class="card" style="max-width:560px; margin:24px auto; text-align:center; padding:32px;">
        <div style="font-size:54px; margin-bottom:8px;">${acc >= 80 ? '🏆' : acc >= 60 ? '🎯' : '💪'}</div>
        <h2 style="font-size:24px; margin-bottom:6px;">Тренування завершено!</h2>
        <p style="color:var(--text-secondary); margin-bottom:20px;">${esc(title)}</p>

        <div class="grid-3" style="margin-bottom:22px;">
          <div class="kpi-card">
            <div class="kpi-label">Результат</div>
            <div class="kpi-value">${correct} / ${total}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Точність</div>
            <div class="kpi-value" style="color:${acc >= 80 ? 'var(--emerald)' : 'var(--accent)'};">${acc}%</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Нагорода</div>
            <div class="kpi-value" style="color:var(--amber);">+${xpEarned} XP</div>
          </div>
        </div>

        <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap;">
          <button class="btn btn-primary" id="mp-again">🔄 Пройти ще раз</button>
          <button class="btn btn-secondary" id="mp-back-hub">← До всіх груп</button>
        </div>
      </div>
    `;

    container.querySelector('#mp-again')?.addEventListener('click', () => {
      sfx.click();
      if (mode === 'speak') startSpeakDrill(groupId);
      else startEarDrill(groupId);
    });
    container.querySelector('#mp-back-hub')?.addEventListener('click', () => {
      sfx.click();
      renderHub();
    });
  }

  renderHub();
}
