/**
 * Discovery Hub ("Відкриття"):
 * - Tab 1: 🧠 Open Trivia Quiz (English trivia by category & difficulty with XP + clickable words in every question!)
 * - Tab 2: 📜 English Proverbs & Quotes (PositiveQuotation API + Ukrainian translation + clickable words!)
 * - Tab 3: 💡 Fun Facts (Random Useless Facts API + Ukrainian translation + clickable words!)
 */

import { api } from '../api.js';
import { launchConfetti, sfx, speakEnglish } from '../audio.js';
import { attachInteractiveText, closeInteractivePopover, renderInteractiveText } from '../interactive_text.js';
import { esc } from '../utils.js';
import { openVideoPronunciationModal } from '../video_modal.js';

export async function renderDiscoverView(container, app, params = {}) {
  closeInteractivePopover();

  let activeTab = params.tab || 'trivia'; // 'trivia' | 'proverbs' | 'facts'
  let knownWords = {};

  // Trivia state
  let categories = [];
  let triviaCat = '';
  let triviaDiff = '';
  let triviaAmt = 8;
  let triviaQuestions = null;
  let triviaIdx = 0;
  let triviaCorrect = 0;
  let triviaAnswered = false;
  let triviaSelected = '';
  let triviaFinished = false;
  let triviaXpEarned = 0;

  // Proverbs & Facts state
  let proverbs = null;
  let facts = null;
  let revealedUk = new Set();
  let lastDiscoveryTrackAt = 0;

  function creditDiscoveryBatch(label) {
    const now = Date.now();
    // Anti-spam cooldown: credit at most once per 45 seconds when reading proverbs/facts
    if (now - lastDiscoveryTrackAt < 45000) return;
    lastDiscoveryTrackAt = now;
    api.trackActivity('discovery', 1.0, label).catch(() => {});
  }

  function renderShell() {
    closeInteractivePopover();
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Відкриття та Вікторина</h1>
          <p class="page-subtitle">Тренуй живу англійську через вікторини, прислів'я та цікаві факти — будь-яке слово або фразу можна одразу додати у словник!</p>
        </div>
        <div class="segmented">
          <button class="seg-btn ${activeTab === 'trivia' ? 'active' : ''}" data-dtab="trivia">🧠 Вікторина (Open Trivia)</button>
          <button class="seg-btn ${activeTab === 'proverbs' ? 'active' : ''}" data-dtab="proverbs">📜 Прислів'я</button>
          <button class="seg-btn ${activeTab === 'facts' ? 'active' : ''}" data-dtab="facts">💡 Цікаві факти</button>
        </div>
      </div>

      <div id="disc-slot"></div>
    `;

    container.querySelectorAll('[data-dtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        activeTab = btn.dataset.dtab;
        renderShell();
      });
    });

    const slot = container.querySelector('#disc-slot');
    if (activeTab === 'trivia') renderTriviaTab(slot);
    else if (activeTab === 'proverbs') renderProverbsTab(slot);
    else renderFactsTab(slot);
  }

  // ---------------- TAB 1: OPEN TRIVIA ----------------

  async function renderTriviaTab(slot) {
    if (!categories.length) {
      slot.innerHTML = `<div class="loading-splash" style="padding:40px;"><div class="spinner"></div><p>Завантажуємо категорії Open Trivia...</p></div>`;
      try {
        const res = await api.getTriviaCategories();
        categories = res.categories || [];
      } catch {
        categories = [];
      }
    }

    // Active quiz finished summary
    if (triviaFinished && triviaQuestions) {
      const total = triviaQuestions.length;
      const pct = Math.round((triviaCorrect / Math.max(1, total)) * 100);
      slot.innerHTML = `
        <div class="card" style="max-width:620px; margin:0 auto; text-align:center; padding:32px 24px;">
          <div style="font-size:52px; margin-bottom:10px;">${pct >= 80 ? '🏆' : pct >= 50 ? '🎯' : '🧠'}</div>
          <h2 style="font-size:23px; font-weight:800; margin-bottom:6px;">Вікторину завершено!</h2>
          <p style="font-size:14px; color:var(--text-secondary); margin-bottom:20px;">
            Ти правильно відповів на <strong>${triviaCorrect}</strong> із <strong>${total}</strong> англійських запитань (${pct}%)!
          </p>
          <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap; margin-bottom:22px;">
            <span class="chip chip-emerald" style="font-size:13px; padding:6px 14px;">✓ Точність: ${pct}%</span>
            <span class="chip chip-accent" style="font-size:13px; padding:6px 14px;">✨ +${triviaXpEarned} XP</span>
          </div>
          <div style="display:flex; gap:10px; justify-content:center; flex-wrap:wrap;">
            <button class="btn btn-primary" id="trv-play-again">🔄 Нова вікторина</button>
            <button class="btn btn-secondary" id="trv-change-cfg">⚙️ Змінити тему</button>
          </div>
        </div>
      `;
      slot.querySelector('#trv-play-again')?.addEventListener('click', () => startTrivia(slot));
      slot.querySelector('#trv-change-cfg')?.addEventListener('click', () => {
        triviaQuestions = null;
        triviaFinished = false;
        renderTriviaTab(slot);
      });
      return;
    }

    // Active quiz question screen
    if (triviaQuestions && triviaQuestions.length > 0) {
      const q = triviaQuestions[triviaIdx];
      const pct = Math.round(((triviaIdx + (triviaAnswered ? 1 : 0)) / triviaQuestions.length) * 100);
      const diffBadge = q.difficulty === 'easy'
        ? '<span class="chip chip-emerald">Easy</span>'
        : q.difficulty === 'hard'
          ? '<span class="chip chip-rose">Hard</span>'
          : '<span class="chip chip-amber">Medium</span>';

      slot.innerHTML = `
        <div class="card" style="max-width:760px; margin:0 auto;">
          <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:12px; flex-wrap:wrap;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <span class="chip chip-accent">Питання ${triviaIdx + 1} / ${triviaQuestions.length}</span>
              <span class="chip">${esc(q.category)}</span>
              ${diffBadge}
            </div>
            <div style="display:flex; align-items:center; gap:10px;">
              <span style="font-size:13px; font-weight:700; color:var(--emerald-text);">✓ ${triviaCorrect}</span>
              <button class="btn btn-ghost btn-sm" id="trv-quit">✕ Вийти</button>
            </div>
          </div>

          <div class="prog-track" style="margin-bottom:18px;">
            <div class="prog-fill" style="width:${pct}%;"></div>
          </div>

          <div style="font-size:11.5px; color:var(--text-muted); margin-bottom:8px;">
            💡 Клікни на будь-яке незнайоме слово в питанні або виділи фразу — переклади й додай у словник прямо під час гри!
          </div>

          <div id="trv-q-interactive" data-itxt-block="1" style="font-size:20px; font-weight:700; line-height:1.45; color:var(--text); margin-bottom:18px;">
            ${renderInteractiveText(q.question, knownWords, true)}
            <button class="icon-btn" id="trv-speak-q" style="display:inline-grid; width:28px; height:28px; margin-left:6px; vertical-align:middle;" title="Озвучити питання">🔊</button>
          </div>

          <div class="grid-2" style="gap:10px; margin-bottom:16px;">
            ${q.options.map((opt, idx) => {
              let cls = 'option-btn';
              if (triviaAnswered) {
                if (opt === q.correct_answer) cls += ' correct';
                else if (opt === triviaSelected) cls += ' wrong';
              }
              return `
                <button class="${cls}" data-trv-opt="${idx}" ${triviaAnswered ? 'disabled' : ''}>
                  <span class="option-key">${idx + 1}</span>
                  <span>${esc(opt)}</span>
                </button>
              `;
            }).join('')}
          </div>

          ${triviaAnswered ? `
            <div class="feedback-banner ${triviaSelected === q.correct_answer ? 'ok' : 'err'}">
              <div>
                <strong>${triviaSelected === q.correct_answer ? '✓ Правильно! +8 XP' : '✗ Неправильно'}</strong>
                <div style="font-size:13px; color:var(--text-secondary); margin-top:2px;">
                  Правильна відповідь: <strong>${esc(q.correct_answer)}</strong>
                </div>
              </div>
              <button class="btn btn-primary" id="trv-next">
                ${triviaIdx < triviaQuestions.length - 1 ? 'Далі →' : 'Завершити →'}
              </button>
            </div>
          ` : ''}
        </div>
      `;

      attachInteractiveText(slot.querySelector('#trv-q-interactive'), {
        app,
        category: 'Вікторина',
        onWordSaved: (_w, map) => { if (map) knownWords = map; },
      });

      slot.querySelector('#trv-speak-q')?.addEventListener('click', (e) => {
        e.stopPropagation();
        speakEnglish(q.question);
      });

      slot.querySelector('#trv-quit')?.addEventListener('click', () => {
        triviaQuestions = null;
        triviaFinished = false;
        renderTriviaTab(slot);
      });

      slot.querySelectorAll('[data-trv-opt]').forEach((btn) => {
        btn.addEventListener('click', () => {
          if (triviaAnswered) return;
          const picked = q.options[Number(btn.dataset.trvOpt)];
          triviaSelected = picked;
          triviaAnswered = true;
          if (picked === q.correct_answer) {
            triviaCorrect += 1;
            sfx.correct(2);
          } else {
            sfx.wrong();
          }
          renderTriviaTab(slot);
        });
      });

      slot.querySelector('#trv-next')?.addEventListener('click', async () => {
        sfx.click();
        if (triviaIdx < triviaQuestions.length - 1) {
          triviaIdx += 1;
          triviaAnswered = false;
          triviaSelected = '';
          renderTriviaTab(slot);
        } else {
          try {
            const res = await api.completeTrivia(triviaCorrect, triviaQuestions.length);
            triviaXpEarned = res.xp_earned || 0;
            if (res.profile) app.updateProfileState(res.profile);
          } catch {
            triviaXpEarned = triviaCorrect * 8;
          }
          triviaFinished = true;
          if (triviaCorrect / Math.max(1, triviaQuestions.length) >= 0.7) {
            launchConfetti();
            sfx.victory();
          }
          renderTriviaTab(slot);
        }
      });
      return;
    }

    // Trivia Setup Launcher
    slot.innerHTML = `
      <div class="card" style="max-width:740px; margin:0 auto;">
        <div class="card-title">
          <span>🧠 Англійська вікторина (Open Trivia DB)</span>
          <span class="chip chip-emerald">Без впливу на статистику слів · +XP</span>
        </div>
        <p style="font-size:13.5px; color:var(--text-secondary); margin-bottom:18px;">
          Прокачуй швидке розуміння англійських запитань у живій вікторині! Зустрів незнайоме слово у питанні — просто клікни на нього, щоб перекласти й зберегти у свій словник.
        </p>

        <div class="grid-3" style="margin-bottom:18px;">
          <div>
            <label class="label">Категорія</label>
            <select class="select" id="trv-cat">
              <option value="">🌍 Усі категорії</option>
              ${categories.map((c) => `<option value="${c.id}" ${String(triviaCat) === String(c.id) ? 'selected' : ''}>${esc(c.name_uk)}</option>`).join('')}
            </select>
          </div>
          <div>
            <label class="label">Складність</label>
            <select class="select" id="trv-diff">
              <option value="" ${!triviaDiff ? 'selected' : ''}>Будь-яка</option>
              <option value="easy" ${triviaDiff === 'easy' ? 'selected' : ''}>Easy (Легка)</option>
              <option value="medium" ${triviaDiff === 'medium' ? 'selected' : ''}>Medium (Середня)</option>
              <option value="hard" ${triviaDiff === 'hard' ? 'selected' : ''}>Hard (Складна)</option>
            </select>
          </div>
          <div>
            <label class="label">Кількість питань</label>
            <select class="select" id="trv-amt">
              <option value="5" ${triviaAmt === 5 ? 'selected' : ''}>5 питань (швидка)</option>
              <option value="8" ${triviaAmt === 8 ? 'selected' : ''}>8 питань (стандарт)</option>
              <option value="12" ${triviaAmt === 12 ? 'selected' : ''}>12 питань (марафон)</option>
            </select>
          </div>
        </div>

        <button class="btn btn-primary btn-lg btn-block" id="trv-start-btn">▶ Почати вікторину</button>
      </div>
    `;

    slot.querySelector('#trv-start-btn')?.addEventListener('click', () => {
      triviaCat = slot.querySelector('#trv-cat').value;
      triviaDiff = slot.querySelector('#trv-diff').value;
      triviaAmt = Number(slot.querySelector('#trv-amt').value || 8);
      startTrivia(slot);
    });
  }

  async function startTrivia(slot) {
    sfx.click();
    slot.innerHTML = `<div class="loading-splash" style="padding:40px;"><div class="spinner"></div><p>Підбираємо свіжі питання Open Trivia...</p></div>`;
    try {
      const res = await api.getTriviaQuestions({ amount: triviaAmt, category: triviaCat, difficulty: triviaDiff });
      triviaQuestions = res.questions || [];
      knownWords = res.known_words || knownWords;
      triviaIdx = 0;
      triviaCorrect = 0;
      triviaAnswered = false;
      triviaSelected = '';
      triviaFinished = false;
      triviaXpEarned = 0;
      renderTriviaTab(slot);
    } catch (err) {
      app.toast(err.message || 'Не вдалося завантажити питання', 'err');
      triviaQuestions = null;
      renderTriviaTab(slot);
    }
  }

  // ---------------- TAB 2: PROVERBS (PositiveQuotation) ----------------

  async function renderProverbsTab(slot, forceRefresh = false) {
    if (!proverbs || forceRefresh) {
      slot.innerHTML = `<div class="loading-splash" style="padding:40px;"><div class="spinner"></div><p>Завантажуємо англійські прислів'я та переклад...</p></div>`;
      try {
        const res = await api.getProverbs(6, forceRefresh);
        proverbs = res.items || [];
        knownWords = res.known_words || knownWords;
        revealedUk = new Set();
        creditDiscoveryBatch("Прислів'я англійською");
      } catch (err) {
        slot.innerHTML = `<div class="card"><p style="color:var(--rose-text);">${esc(err.message)}</p></div>`;
        return;
      }
    }

    slot.innerHTML = `
      <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:14px; flex-wrap:wrap;">
        <div style="font-size:13px; color:var(--text-secondary);">
          💡 Натисни на будь-яке слово або виділи фразу в прислів'ї, щоб перекласти й додати у словник!
        </div>
        <button class="btn btn-primary btn-sm" id="prv-refresh">🔄 Нові прислів'я</button>
      </div>

      <div class="grid-2" id="prv-grid">
        ${proverbs.map((it, idx) => {
          const isOpen = revealedUk.has(`p-${idx}`);
          return `
            <div class="card discover-card">
              <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:8px;">
                <span class="chip chip-accent">📜 ${esc(it.attribution || 'English Proverb')}</span>
                <div style="display:flex; gap:5px;">
                  <button class="icon-btn" data-prv-speak="${idx}" style="width:30px; height:30px;" title="Озвучити">🔊</button>
                  <button class="icon-btn" data-prv-video="${idx}" style="width:30px; height:30px;" title="Відео-вимова">🎬</button>
                </div>
              </div>
              <div class="discover-quote-text" data-itxt-block="1">
                «${renderInteractiveText(it.quote, knownWords, true)}»
              </div>
              ${it.uk ? `
                <div style="margin-top:10px;">
                  ${isOpen
                    ? `<div class="discover-uk-box">${esc(it.uk)}</div>`
                    : `<button class="btn btn-ghost btn-sm" data-rev-uk="p-${idx}">🇺🇦 Показати переклад</button>`}
                </div>
              ` : ''}
              <div style="margin-top:auto; padding-top:10px; font-size:11.5px; color:var(--text-muted);">
                Джерело: ${esc(it.source || 'PositiveQuotation')}
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    attachInteractiveText(slot.querySelector('#prv-grid'), {
      app,
      category: "Прислів'я",
      onWordSaved: (_w, map) => { if (map) knownWords = map; },
    });

    slot.querySelector('#prv-refresh')?.addEventListener('click', () => {
      sfx.click();
      renderProverbsTab(slot, true);
    });
    slot.querySelectorAll('[data-prv-speak]').forEach((b) => {
      b.addEventListener('click', () => speakEnglish(proverbs[Number(b.dataset.prvSpeak)]?.quote || ''));
    });
    slot.querySelectorAll('[data-prv-video]').forEach((b) => {
      b.addEventListener('click', () => {
        const q = proverbs[Number(b.dataset.prvVideo)]?.quote || '';
        const firstPhrase = q.replace(/[^A-Za-z\s']/g, '').trim().split(/\s+/).slice(0, 3).join(' ');
        if (firstPhrase) openVideoPronunciationModal(firstPhrase, app);
      });
    });
    slot.querySelectorAll('[data-rev-uk]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        revealedUk.add(b.dataset.revUk);
        renderProverbsTab(slot, false);
      });
    });
  }

  // ---------------- TAB 3: FUN FACTS (Random Useless Facts) ----------------

  async function renderFactsTab(slot, forceRefresh = false) {
    if (!facts || forceRefresh) {
      slot.innerHTML = `<div class="loading-splash" style="padding:40px;"><div class="spinner"></div><p>Шукаємо цікаві факти англійською...</p></div>`;
      try {
        const res = await api.getFunFacts(4);
        facts = res.items || [];
        knownWords = res.known_words || knownWords;
        revealedUk = new Set();
        creditDiscoveryBatch('Цікаві факти англійською');
      } catch (err) {
        slot.innerHTML = `<div class="card"><p style="color:var(--rose-text);">${esc(err.message)}</p></div>`;
        return;
      }
    }

    slot.innerHTML = `
      <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:14px; flex-wrap:wrap;">
        <div style="font-size:13px; color:var(--text-secondary);">
          💡 Клікни на незнайоме слово або виділи фразу у факті, щоб перекласти й додати у словник!
        </div>
        <button class="btn btn-primary btn-sm" id="fct-refresh" style="flex-shrink:0;">🔄 Нові факти</button>
      </div>

      <div class="grid-2" id="fct-grid">
        ${facts.map((it, idx) => {
          const isOpen = revealedUk.has(`f-${idx}`);
          return `
            <div class="card discover-card">
              <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:8px;">
                <span class="chip chip-emerald">💡 Факт #${idx + 1}</span>
                <button class="icon-btn" data-fct-speak="${idx}" style="width:30px; height:30px;" title="Озвучити факт">🔊</button>
              </div>
              <div class="discover-fact-text" data-itxt-block="1">
                ${renderInteractiveText(it.text, knownWords, true)}
              </div>
              ${it.uk ? `
                <div style="margin-top:12px;">
                  ${isOpen
                    ? `<div class="discover-uk-box">${esc(it.uk)}</div>`
                    : `<button class="btn btn-ghost btn-sm" data-rev-uk="f-${idx}">🇺🇦 Показати переклад</button>`}
                </div>
              ` : ''}
              <div style="margin-top:auto; padding-top:10px; font-size:11.5px; color:var(--text-muted);">
                Джерело: ${esc(it.source || 'Random Useless Facts')}
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;

    attachInteractiveText(slot.querySelector('#fct-grid'), {
      app,
      category: 'Цікаві факти',
      onWordSaved: (_w, map) => { if (map) knownWords = map; },
    });

    slot.querySelector('#fct-refresh')?.addEventListener('click', () => {
      sfx.click();
      renderFactsTab(slot, true);
    });
    slot.querySelectorAll('[data-fct-speak]').forEach((b) => {
      b.addEventListener('click', () => speakEnglish(facts[Number(b.dataset.fctSpeak)]?.text || ''));
    });
    slot.querySelectorAll('[data-rev-uk]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        revealedUk.add(b.dataset.revUk);
        renderFactsTab(slot, false);
      });
    });
  }

  renderShell();
}
