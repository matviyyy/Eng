/**
 * AI Roleplay Studio ("💬 AI Діалоги"):
 * - 12 real-world scenarios + Custom Scenario builder
 * - Right sidebar with N (default 10) English-only mission cards from learner's dictionary:
 *     * Translation is HIDDEN until the user clicks a card!
 *     * Using a word (or its inflected form) automatically checks it off & awards BONUS XP ONLY (zero FSRS impact!).
 * - Mandatory per-turn tutor review under EVERY user message:
 *     * Error breakdown in Ukrainian + corrected version + "How a native speaker would say it" + tip.
 * - Supports both typing and voice input (SpeechRecognition) + auto-speaking AI partner replies.
 */

import { api } from '../api.js';
import { floatXp, launchConfetti, sfx, speakEnglish, stopSpeech } from '../audio.js';
import { isSpeechRecognitionSupported, startSpeechCapture } from '../speech.js';
import { esc } from '../utils.js';

let rpSpeechCtrl = null;

function stopRpSpeech() {
  if (rpSpeechCtrl) {
    try { rpSpeechCtrl.abort(); } catch {}
    rpSpeechCtrl = null;
  }
}

export function cleanupRoleplayListeners() {
  stopRpSpeech();
  stopSpeech();
}

export async function renderRoleplayView(container, app) {
  cleanupRoleplayListeners();
  container.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Завантажуємо студію живих діалогів...</p></div>`;

  let hub;
  try {
    hub = await api.getRoleplayHub();
  } catch (err) {
    container.innerHTML = `<div class="card"><p style="color:var(--rose);">Помилка: ${esc(err.message)}</p></div>`;
    return;
  }

  let scenarios = hub.scenarios || [];
  let sessions = hub.sessions || [];
  let aiConfig = hub.ai_config || { configured: false, provider: 'gemini' };
  const micStatus = isSpeechRecognitionSupported();

  // Launcher preferences
  let cfgCefr = 'B1';
  let cfgCardCount = 10;
  let cfgSelectionMode = 'thematic'; // 'thematic' | 'random'
  let autoSpeakAi = true;

  async function refreshHub() {
    try {
      const fresh = await api.getRoleplayHub();
      scenarios = fresh.scenarios || scenarios;
      sessions = fresh.sessions || [];
      aiConfig = fresh.ai_config || aiConfig;
    } catch {}
  }

  // ==================== 1. SCENARIO HUB ====================
  function renderHub() {
    cleanupRoleplayListeners();
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">💬 AI Діалоги (Roleplay Studio)</h1>
          <p class="page-subtitle">Живі розмови в реальних ситуаціях із картками-місіями зі свого словника та розбором кожної репліки · лише +XP (без впливу на FSRS)</p>
        </div>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <span class="chip ${aiConfig.configured ? 'chip-emerald' : 'chip-amber'}">
            ${aiConfig.configured ? `✓ AI: ${esc((aiConfig.provider || 'gemini').toUpperCase())}` : '⚠️ Потрібен AI-ключ'}
          </span>
          <button class="btn btn-primary btn-sm" id="rp-custom-btn">✨ Свій сценарій</button>
        </div>
      </div>

      ${!aiConfig.configured ? `
        <div class="card" style="margin-bottom:18px; border-left:4px solid var(--amber); background:linear-gradient(135deg, rgba(245,158,11,0.08), var(--bg-card));">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap;">
            <div>
              <strong>🤖 Підключи безкоштовний API-ключ Gemini або Groq</strong>
              <p style="font-size:13px; color:var(--text-secondary); margin-top:4px;">
                Щоб вести живі діалоги та отримувати розбір кожної репліки від носія, збережи безкоштовний ключ у розділі <em>Профілі та оновлення → AI-репетитор</em>.
              </p>
            </div>
            <button class="btn btn-primary btn-sm" id="rp-go-settings">⚙️ Налаштувати ключ →</button>
          </div>
        </div>
      ` : ''}

      <!-- Session Settings Bar -->
      <div class="card" style="margin-bottom:18px; padding:14px 18px;">
        <div style="display:flex; align-items:center; gap:18px; flex-wrap:wrap;">
          <div>
            <label class="label" style="margin-bottom:5px;">Рівень діалогу (CEFR)</label>
            <div class="segmented">
              ${['A2', 'B1', 'B2', 'C1'].map((lv) => `
                <button type="button" class="seg-btn ${cfgCefr === lv ? 'active' : ''}" data-rp-cefr="${lv}">${lv}</button>
              `).join('')}
            </div>
          </div>

          <div>
            <label class="label" style="margin-bottom:5px;">Карток-місій справа</label>
            <div class="segmented">
              ${[5, 8, 10].map((cnt) => `
                <button type="button" class="seg-btn ${cfgCardCount === cnt ? 'active' : ''}" data-rp-cnt="${cnt}">${cnt} слів</button>
              `).join('')}
            </div>
          </div>

          <div>
            <label class="label" style="margin-bottom:5px;">Підбір карток зі словника</label>
            <div class="segmented">
              <button type="button" class="seg-btn ${cfgSelectionMode === 'thematic' ? 'active' : ''}" data-rp-sel="thematic">🎯 Під тему</button>
              <button type="button" class="seg-btn ${cfgSelectionMode === 'random' ? 'active' : ''}" data-rp-sel="random">🎲 Випадкові</button>
            </div>
          </div>
        </div>
      </div>

      ${sessions.length ? `
        <div style="margin-bottom:20px;">
          <h2 style="font-size:15px; font-weight:700; margin-bottom:10px;">🕒 Твої діалоги</h2>
          <div class="grid-3">
            ${sessions.slice(0, 6).map((s) => {
              const usedCnt = (s.used_word_ids || []).length;
              const totCnt = (s.mission_words || []).length;
              const turns = Math.floor((s.messages || []).filter((m) => m.role === 'user').length);
              return `
                <div class="card card-hover" style="padding:14px; display:flex; flex-direction:column; gap:8px;">
                  <div style="display:flex; justify-content:space-between; gap:8px; align-items:flex-start;">
                    <strong style="font-size:14.5px; line-height:1.3;">${esc(s.scenario_title)}</strong>
                    <span class="chip ${s.status === 'completed' ? 'chip-emerald' : 'chip-accent'}" style="font-size:10.5px; padding:2px 7px;">
                      ${s.status === 'completed' ? 'Завершено' : 'Активний'}
                    </span>
                  </div>
                  <div style="font-size:12px; color:var(--text-secondary);">
                    ${esc(s.cefr)} · Реплік: ${turns} · Карток: <strong>${usedCnt}/${totCnt}</strong> · ✨ +${s.xp_earned || 0} XP
                  </div>
                  <div style="display:flex; gap:6px; margin-top:auto;">
                    <button class="btn btn-primary btn-sm" style="flex:1;" data-resume-rp="${s.id}">
                      ${s.status === 'completed' ? '👁️ Переглянути' : '▶ Продовжити'}
                    </button>
                    <button class="btn btn-ghost btn-sm" data-del-rp="${s.id}" title="Видалити">🗑️</button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      ` : ''}

      <h2 style="font-size:15px; font-weight:700; margin-bottom:10px;">🎭 Обери життєву ситуацію (${scenarios.length} сценаріїв)</h2>
      <div class="grid-3">
        ${scenarios.map((sc) => `
          <div class="card card-hover rp-scenario-card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <span style="font-size:30px;">${esc(sc.icon)}</span>
              <span class="chip">${esc(sc.cefr)}</span>
            </div>
            <div style="font-weight:700; font-size:15.5px; margin-bottom:5px;">${esc(sc.title)}</div>
            <p style="font-size:12.5px; color:var(--text-secondary); line-height:1.45; margin-bottom:14px; flex:1;">${esc(sc.desc)}</p>
            <button class="btn btn-primary btn-sm" data-start-sc="${esc(sc.id)}" style="width:100%;">Почати діалог →</button>
          </div>
        `).join('')}
      </div>
    `;

    container.querySelector('#rp-go-settings')?.addEventListener('click', () => app.navigate('settings'));
    container.querySelectorAll('[data-rp-cefr]').forEach((b) => {
      b.addEventListener('click', () => { sfx.click(); cfgCefr = b.dataset.rpCefr; renderHub(); });
    });
    container.querySelectorAll('[data-rp-cnt]').forEach((b) => {
      b.addEventListener('click', () => { sfx.click(); cfgCardCount = Number(b.dataset.rpCnt); renderHub(); });
    });
    container.querySelectorAll('[data-rp-sel]').forEach((b) => {
      b.addEventListener('click', () => { sfx.click(); cfgSelectionMode = b.dataset.rpSel; renderHub(); });
    });

    container.querySelectorAll('[data-start-sc]').forEach((b) => {
      b.addEventListener('click', async () => {
        sfx.click();
        b.disabled = true;
        b.textContent = '⏳ Запускаємо...';
        try {
          const res = await api.startRoleplay({
            scenario_id: b.dataset.startSc,
            cefr: cfgCefr,
            card_count: cfgCardCount,
            selection_mode: cfgSelectionMode,
          });
          if (res.session) openActiveSession(res.session);
        } catch (err) {
          app.toast(err.message, 'err');
          b.disabled = false;
          b.textContent = 'Почати діалог →';
        }
      });
    });

    container.querySelectorAll('[data-resume-rp]').forEach((b) => {
      b.addEventListener('click', async () => {
        sfx.click();
        try {
          const res = await api.getRoleplaySession(Number(b.dataset.resumeRp));
          if (res.session) openActiveSession(res.session);
        } catch (err) {
          app.toast(err.message, 'err');
        }
      });
    });

    container.querySelectorAll('[data-del-rp]').forEach((b) => {
      b.addEventListener('click', async () => {
        if (!confirm('Видалити цей діалог з історії?')) return;
        await api.deleteRoleplay(Number(b.dataset.delRp));
        await refreshHub();
        renderHub();
      });
    });

    container.querySelector('#rp-custom-btn')?.addEventListener('click', openCustomScenarioModal);
  }

  function openCustomScenarioModal() {
    app.openModal(`
      <div class="modal-header">
        <h2>✨ Свій сценарій діалогу</h2>
        <button class="icon-btn" id="rc-close" style="width:34px;">✕</button>
      </div>
      <form id="rc-form" style="display:flex; flex-direction:column; gap:12px;">
        <div>
          <label class="label">Назва теми</label>
          <input class="input" id="rc-title" placeholder="Наприклад: Обговорення переїзду або Переговори про зарплату" required />
        </div>
        <div>
          <label class="label">Хто твій співрозмовник (роль AI)?</label>
          <input class="input" id="rc-role" placeholder="Наприклад: Досвідчений HR-менеджер / Друг із Канади / Власник автосервісу" required />
        </div>
        <div>
          <label class="label">Короткий опис ситуації</label>
          <textarea class="input" id="rc-sit" rows="3" placeholder="Наприклад: Я хочу домовитись про гнучкий графік роботи та віддалений формат..."></textarea>
        </div>
        <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:4px;">
          <button type="button" class="btn btn-ghost" id="rc-cancel">Скасувати</button>
          <button type="submit" class="btn btn-primary" id="rc-go">🚀 Почати діалог</button>
        </div>
      </form>
    `, (m) => {
      m.querySelector('#rc-close')?.addEventListener('click', () => app.closeModal());
      m.querySelector('#rc-cancel')?.addEventListener('click', () => app.closeModal());
      m.querySelector('#rc-form')?.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const btn = m.querySelector('#rc-go');
        btn.disabled = true;
        btn.textContent = '⏳ Готуємо...';
        try {
          const res = await api.startRoleplay({
            scenario_id: 'custom',
            cefr: cfgCefr,
            card_count: cfgCardCount,
            selection_mode: cfgSelectionMode,
            custom_title: m.querySelector('#rc-title').value.trim(),
            custom_ai_role: m.querySelector('#rc-role').value.trim(),
            custom_situation: m.querySelector('#rc-sit').value.trim(),
          });
          app.closeModal();
          if (res.session) openActiveSession(res.session);
        } catch (err) {
          btn.disabled = false;
          btn.textContent = '🚀 Почати діалог';
          app.toast(err.message, 'err');
        }
      });
    });
  }

  // ==================== 2. ACTIVE DIALOGUE STUDIO ====================
  function openActiveSession(initialSession) {
    cleanupRoleplayListeners();
    let sess = initialSession;
    const revealedCardIds = new Set(); // Cards where user clicked to peek Ukrainian translation
    const revealedReplyUk = new Set(); // AI message indices where user clicked 🇺🇦 translation
    let sending = false;
    let micListening = false;

    // Speak opening message automatically if active & fresh
    if (sess.status === 'active' && (sess.messages || []).length === 1 && autoSpeakAi) {
      setTimeout(() => speakEnglish(sess.messages[0].text), 220);
    }

    function renderStudio(scrollToBottom = true) {
      const missions = sess.mission_words || [];
      const usedSet = new Set((sess.used_word_ids || []).map(Number));
      const usedCount = usedSet.size;
      const totCount = missions.length;
      const missionPct = totCount > 0 ? Math.round((usedCount / totCount) * 100) : 0;
      const msgs = sess.messages || [];
      const isCompleted = sess.status === 'completed';

      container.innerHTML = `
        <div class="rp-studio-wrap">
          <!-- Top Bar -->
          <div class="card rp-topbar">
            <div style="display:flex; align-items:center; gap:10px; min-width:0; flex:1;">
              <button class="btn btn-secondary btn-sm" id="rp-back-hub">← Сценарії</button>
              <div style="min-width:0;">
                <div style="font-weight:700; font-size:15.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                  💬 ${esc(sess.scenario_title)}
                </div>
                <div style="font-size:12px; color:var(--text-secondary);">
                  CEFR ${esc(sess.cefr)} · Місія: <strong>${usedCount} / ${totCount}</strong> слів · ✨ +${sess.xp_earned || 0} XP
                </div>
              </div>
            </div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <label style="display:flex; align-items:center; gap:5px; font-size:12.5px; color:var(--text-secondary); cursor:pointer;">
                <input type="checkbox" id="rp-autospeak" ${autoSpeakAi ? 'checked' : ''} style="accent-color:var(--accent);" />
                <span>🔊 Озвучка AI</span>
              </label>
              ${!isCompleted
                ? `<button class="btn btn-emerald btn-sm" id="rp-finish-btn">🏁 Підсумок діалогу</button>`
                : `<span class="chip chip-emerald">✓ Завершено</span>`}
            </div>
          </div>

          <!-- 2-Column Studio Grid: Left Chat + Right Hidden-Translation Mission Cards -->
          <div class="rp-studio-grid">
            <!-- Left: Chat + Mandatory Per-Turn Reviews -->
            <div class="card rp-chat-col">
              <div class="rp-messages" id="rp-messages">
                ${msgs.map((m, idx) => {
                  if (m.role === 'assistant') {
                    const showUk = revealedReplyUk.has(idx);
                    return `
                      <div class="rp-msg-row ai">
                        <div class="rp-bubble ai">
                          <div class="rp-bubble-head">
                            <span style="font-weight:700; font-size:12px; color:var(--accent);">🤖 Співрозмовник</span>
                            <div style="display:flex; gap:4px;">
                              <button type="button" class="btn btn-ghost btn-sm" data-rp-say="${idx}" style="padding:2px 7px; font-size:12px;" title="Озвучити">🔊</button>
                              ${m.uk ? `<button type="button" class="btn btn-ghost btn-sm" data-rp-uk="${idx}" style="padding:2px 7px; font-size:11.5px;">🇺🇦 ${showUk ? 'Сховати' : 'Переклад'}</button>` : ''}
                            </div>
                          </div>
                          <div class="rp-bubble-text">${esc(m.text)}</div>
                          ${m.uk && showUk ? `<div class="rp-bubble-uk">🇺🇦 ${esc(m.uk)}</div>` : ''}
                        </div>
                      </div>
                    `;
                  }

                  // User turn + MANDATORY review block underneath!
                  const rev = m.review || null;
                  const newlyIds = m.newly_used_ids || [];
                  const newlyWords = newlyIds
                    .map((id) => missions.find((mw) => Number(mw.id) === Number(id))?.word)
                    .filter(Boolean);
                  const stMap = {
                    perfect: { cls: 'chip-emerald', lbl: '✅ Чисто та природно!' },
                    minor: { cls: 'chip-amber', lbl: '💡 Є дрібні нюанси' },
                    needs_fix: { cls: 'chip-rose', lbl: '🛠️ Варто поправити' },
                  };
                  const stMeta = stMap[rev?.status] || stMap.minor;
                  const showCorrected = rev?.corrected && rev.corrected.trim().toLowerCase() !== (m.text || '').trim().toLowerCase();

                  return `
                    <div class="rp-msg-row user">
                      <div class="rp-bubble user">
                        <div class="rp-bubble-text">${esc(m.text)}</div>
                        <div style="display:flex; gap:5px; flex-wrap:wrap; margin-top:6px; justify-content:flex-end;">
                          ${m.xp_gained ? `<span class="chip chip-amber" style="font-size:10.5px; padding:1px 7px;">+${m.xp_gained} XP</span>` : ''}
                          ${newlyWords.map((nw) => `<span class="chip chip-emerald" style="font-size:10.5px; padding:1px 7px;">✓ ${esc(nw)}</span>`).join('')}
                        </div>
                      </div>

                      ${rev ? `
                        <div class="rp-review-card status-${esc(rev.status || 'minor')}">
                          <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:6px;">
                            <span class="chip ${stMeta.cls}" style="font-size:11px; padding:2px 8px;">${stMeta.lbl}</span>
                            <span style="font-size:11.5px; color:var(--text-muted);">Розбір твоєї репліки</span>
                          </div>

                          ${showCorrected ? `
                            <div class="rp-rev-line">
                              <span class="rp-rev-lbl">✏️ Виправлено:</span>
                              <strong>${esc(rev.corrected)}</strong>
                            </div>
                          ` : ''}

                          ${(rev.errors_uk || []).length ? `
                            <ul class="rp-rev-errors">
                              ${rev.errors_uk.map((er) => `<li>${esc(er)}</li>`).join('')}
                            </ul>
                          ` : ''}

                          ${rev.natural_native ? `
                            <div class="rp-rev-native">
                              <div style="flex:1;">
                                <div style="font-size:11px; font-weight:700; color:var(--emerald-text); margin-bottom:2px;">🗣️ Як природніше сказав би носій:</div>
                                <div style="font-size:13.5px; font-weight:600; color:var(--text);">${esc(rev.natural_native)}</div>
                              </div>
                              <button type="button" class="btn btn-ghost btn-sm" data-say-native="${esc(rev.natural_native)}" title="Прослухати варіант носія">🔊</button>
                            </div>
                          ` : ''}

                          ${rev.tip_uk ? `<div style="font-size:12px; color:var(--text-secondary); margin-top:6px;">💡 ${esc(rev.tip_uk)}</div>` : ''}
                        </div>
                      ` : ''}
                    </div>
                  `;
                }).join('')}

                ${sending ? `
                  <div class="rp-msg-row ai">
                    <div class="rp-bubble ai" style="display:flex; align-items:center; gap:10px;">
                      <div class="spinner" style="width:16px; height:16px; border-width:2px;"></div>
                      <span style="font-size:13px; color:var(--text-secondary);">Співрозмовник аналізує твою репліку та відповідає...</span>
                    </div>
                  </div>
                ` : ''}
              </div>

              ${!isCompleted ? `
                <form class="rp-composer" id="rp-composer">
                  <textarea
                    class="input rp-input"
                    id="rp-input"
                    rows="2"
                    placeholder="Напиши відповідь англійською (постарайся вжити слова з карток справа!)..."
                    ${sending ? 'disabled' : ''}
                  ></textarea>
                  <div style="display:flex; flex-direction:column; gap:6px;">
                    <button type="submit" class="btn btn-primary btn-sm" id="rp-send-btn" ${sending ? 'disabled' : ''}>Надіслати →</button>
                    ${micStatus.supported ? `
                      <button type="button" class="btn ${micListening ? 'btn-danger' : 'btn-secondary'} btn-sm" id="rp-mic-btn" ${sending ? 'disabled' : ''} title="Надиктувати відповідь голосом">
                        ${micListening ? '⏹ Стоп' : '🎙️ Голос'}
                      </button>
                    ` : ''}
                  </div>
                </form>
              ` : `
                <div style="padding:12px; text-align:center; border-top:1px solid var(--border);">
                  <button class="btn btn-primary btn-sm" id="rp-view-summary">🏆 Показати підсумок та фрази носія</button>
                </div>
              `}
            </div>

            <!-- Right: Mission Word Cards (English ONLY; click to reveal translation!) -->
            <aside class="card rp-missions-col">
              <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:6px;">
                <strong style="font-size:14.5px;">🎯 Картки-місії (${usedCount}/${totCount})</strong>
                <span class="chip chip-amber" style="font-size:10.5px; padding:2px 7px;" title="Слова дають лише додатковий XP і не змінюють графік FSRS">Лише +XP</span>
              </div>
              <div class="prog-track" style="margin-bottom:8px;">
                <div class="prog-fill" style="width:${missionPct}%; background:var(--emerald);"></div>
              </div>
              <div style="font-size:11.5px; color:var(--text-muted); margin-bottom:10px; line-height:1.4;">
                Використай ці слова у діалозі (+15 XP кожне). <strong>Натисни на картку</strong>, щоб підглянути переклад!
              </div>

              ${totCount === 0 ? `
                <div class="example-mini">Додай слова у словник, щоб отримувати картки-місії!</div>
              ` : `
                <div class="rp-mission-list">
                  ${missions.map((mw) => {
                    const wid = Number(mw.id);
                    const done = usedSet.has(wid);
                    const revealed = revealedCardIds.has(wid);
                    return `
                      <div class="rp-mission-card ${done ? 'done' : ''} ${revealed ? 'revealed' : ''}" data-card-id="${wid}" role="button" tabindex="0">
                        <div class="rp-mission-top">
                          <span class="rp-mission-word">${done ? '✅ ' : ''}${esc(mw.word)}</span>
                          <button type="button" class="icon-btn rp-card-say" data-card-say="${esc(mw.word)}" data-card-aud="${esc(mw.audio_url || '')}" title="Озвучити" style="width:26px; height:26px; font-size:12px;">🔊</button>
                        </div>
                        ${revealed ? `
                          <div class="rp-mission-tr">
                            <span>${esc(mw.translation)}</span>
                            ${mw.phonetic ? `<span style="font-size:11px; color:var(--text-muted); margin-left:6px;">${esc(mw.phonetic)}</span>` : ''}
                          </div>
                        ` : `
                          <div class="rp-mission-hint">${done ? 'Використано (+15 XP)' : 'Натисни, щоб побачити переклад'}</div>
                        `}
                      </div>
                    `;
                  }).join('')}
                </div>
              `}
            </aside>
          </div>
        </div>
      `;

      const msgBox = container.querySelector('#rp-messages');
      if (scrollToBottom && msgBox) {
        msgBox.scrollTop = msgBox.scrollHeight;
      }

      // Bind top bar
      container.querySelector('#rp-back-hub')?.addEventListener('click', async () => {
        sfx.click();
        cleanupRoleplayListeners();
        await refreshHub();
        renderHub();
      });
      container.querySelector('#rp-autospeak')?.addEventListener('change', (e) => {
        autoSpeakAi = e.target.checked;
      });
      container.querySelector('#rp-finish-btn')?.addEventListener('click', async () => {
        sfx.click();
        try {
          const res = await api.finishRoleplay(sess.id);
          if (res.session) sess = res.session;
          renderStudio(false);
          openSummaryModal();
        } catch (err) {
          app.toast(err.message, 'err');
        }
      });
      container.querySelector('#rp-view-summary')?.addEventListener('click', openSummaryModal);

      // Bind AI audio & UK translation toggles
      container.querySelectorAll('[data-rp-say]').forEach((b) => {
        b.addEventListener('click', () => {
          const m = msgs[Number(b.dataset.rpSay)];
          if (m?.text) speakEnglish(m.text);
        });
      });
      container.querySelectorAll('[data-rp-uk]').forEach((b) => {
        b.addEventListener('click', () => {
          const i = Number(b.dataset.rpUk);
          if (revealedReplyUk.has(i)) revealedReplyUk.delete(i);
          else revealedReplyUk.add(i);
          renderStudio(false);
        });
      });
      container.querySelectorAll('[data-say-native]').forEach((b) => {
        b.addEventListener('click', () => speakEnglish(b.dataset.sayNative));
      });

      // Bind Right Mission Cards: click card -> toggle translation!
      container.querySelectorAll('.rp-card-say').forEach((b) => {
        b.addEventListener('click', (ev) => {
          ev.stopPropagation();
          speakEnglish(b.dataset.cardSay, { audioUrl: b.dataset.cardAud || '' });
        });
      });
      container.querySelectorAll('.rp-mission-card').forEach((card) => {
        const toggleReveal = () => {
          const wid = Number(card.dataset.cardId);
          sfx.click();
          if (revealedCardIds.has(wid)) revealedCardIds.delete(wid);
          else revealedCardIds.add(wid);
          renderStudio(false);
        };
        card.addEventListener('click', toggleReveal);
        card.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            toggleReveal();
          }
        });
      });

      // Bind Composer & Voice Input
      const inp = container.querySelector('#rp-input');
      const form = container.querySelector('#rp-composer');
      inp?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          form?.requestSubmit();
        }
      });

      form?.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        if (sending) return;
        const txt = (inp?.value || '').trim();
        if (!txt) return;
        stopRpSpeech();
        micListening = false;
        sending = true;
        renderStudio(true);

        try {
          const res = await api.sendRoleplayMessage(sess.id, txt);
          sending = false;
          if (res.session) sess = res.session;
          if (res.profile) app.updateProfileState(res.profile);

          if (res.all_missions_completed) {
            sfx.victory();
            launchConfetti(90);
            app.toast('🏆 Усі картки-місії виконано! Супер-бонус +50 XP!', 'ok');
          } else if (res.newly_used_ids?.length) {
            sfx.correct(3);
            floatXp(`+${res.xp_gained} XP`, window.innerWidth / 2, 130);
            app.toast(`✅ Використано картку-місію! +${res.xp_gained} XP`, 'ok');
          } else if (res.xp_gained) {
            sfx.click();
          }

          renderStudio(true);
          if (autoSpeakAi && res.reply) {
            setTimeout(() => speakEnglish(res.reply), 220);
          }
          container.querySelector('#rp-input')?.focus();
        } catch (err) {
          sending = false;
          renderStudio(false);
          const restored = container.querySelector('#rp-input');
          if (restored) {
            restored.value = txt;
            restored.focus();
          }
          app.toast(err.message || 'Помилка AI', 'err');
        }
      });

      container.querySelector('#rp-mic-btn')?.addEventListener('click', () => {
        if (sending) return;
        if (micListening) {
          stopRpSpeech();
          micListening = false;
          renderStudio(false);
          return;
        }
        stopSpeech();
        micListening = true;
        const btn = container.querySelector('#rp-mic-btn');
        if (btn) { btn.className = 'btn btn-danger btn-sm'; btn.textContent = '⏹ Стоп'; }
        rpSpeechCtrl = startSpeechCapture({
          lang: app.state.profile?.voice_accent || 'en-US',
          maxAlternatives: 2,
          onInterim: (interimTxt) => {
            if (inp) inp.placeholder = `🎙️ ${interimTxt}`;
          },
          onResult: (alts) => {
            micListening = false;
            rpSpeechCtrl = null;
            if (inp && alts[0]) {
              inp.value = inp.value ? `${inp.value.trim()} ${alts[0]}` : alts[0];
              inp.focus();
            }
            if (btn) { btn.className = 'btn btn-secondary btn-sm'; btn.textContent = '🎙️ Голос'; }
          },
          onError: (msg) => {
            micListening = false;
            rpSpeechCtrl = null;
            app.toast(msg, 'info');
            if (btn) { btn.className = 'btn btn-secondary btn-sm'; btn.textContent = '🎙️ Голос'; }
          },
          onEnd: () => {
            micListening = false;
            rpSpeechCtrl = null;
            if (btn) { btn.className = 'btn btn-secondary btn-sm'; btn.textContent = '🎙️ Голос'; }
          },
        });
      });
    }

    function openSummaryModal() {
      const missions = sess.mission_words || [];
      const usedSet = new Set((sess.used_word_ids || []).map(Number));
      const userTurns = (sess.messages || []).filter((m) => m.role === 'user');
      const nativeGems = userTurns
        .filter((m) => m.review?.natural_native)
        .map((m) => ({ yours: m.text, native: m.review.natural_native }));

      app.openModal(`
        <div class="modal-header">
          <h2>🏆 Підсумок діалогу: ${esc(sess.scenario_title)}</h2>
          <button class="icon-btn" id="rs-close" style="width:34px;">✕</button>
        </div>
        <div class="grid-3" style="margin-bottom:16px;">
          <div class="kpi-card">
            <div class="kpi-label">Твоїх реплік</div>
            <div class="kpi-value">${userTurns.length}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Карток-місій</div>
            <div class="kpi-value" style="color:var(--emerald);">${usedSet.size} / ${missions.length}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Отримано XP</div>
            <div class="kpi-value" style="color:var(--amber);">+${sess.xp_earned || 0}</div>
          </div>
        </div>
        ${nativeGems.length ? `
          <div style="margin-bottom:14px;">
            <div class="label">🗣️ Корисні фрази носія з цього діалогу:</div>
            <div style="display:flex; flex-direction:column; gap:8px; max-height:240px; overflow-y:auto;">
              ${nativeGems.map((g) => `
                <div class="example-mini" style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                  <div>
                    <div style="font-size:12px; color:var(--text-muted);">Ти: ${esc(g.yours)}</div>
                    <div style="font-size:13.5px; font-weight:600; color:var(--text); margin-top:2px;">Носій: ${esc(g.native)}</div>
                  </div>
                  <button type="button" class="btn btn-ghost btn-sm" data-sum-say="${esc(g.native)}">🔊</button>
                </div>
              `).join('')}
            </div>
          </div>
        ` : ''}
        <div style="display:flex; justify-content:flex-end; gap:8px;">
          <button class="btn btn-secondary" id="rs-to-hub">← До сценаріїв</button>
          <button class="btn btn-primary" id="rs-ok">Закрити</button>
        </div>
      `, (m) => {
        m.querySelector('#rs-close')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#rs-ok')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#rs-to-hub')?.addEventListener('click', async () => {
          app.closeModal();
          await refreshHub();
          renderHub();
        });
        m.querySelectorAll('[data-sum-say]').forEach((b) => {
          b.addEventListener('click', () => speakEnglish(b.dataset.sumSay));
        });
      });
    }

    renderStudio(true);
  }

  renderHub();
}
