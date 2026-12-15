/**
 * Unified Multi-Format Learning Game Arena ("Арена Знань").
 * Combines 7+ distinct game formats into ONE seamless progressive Quest Run
 * actively rotating all 3 example sentences per word!
 */

import { api } from '../api.js';
import { floatXp, launchConfetti, sfx, speakEnglish } from '../audio.js';
import { esc, formatNextReview, GAME_MODE_NAMES, highlightWord, levenshtein } from '../utils.js';

const ALL_MODES = ['choice', 'cloze', 'letter_forge', 'sentence_architect', 'audio_radar', 'spell_recall', 'speed_match'];

let activeKeyHandler = null;

export function cleanupGameListeners() {
  if (activeKeyHandler) {
    window.removeEventListener('keydown', activeKeyHandler);
    activeKeyHandler = null;
  }
}

export async function renderGameView(container, app, launchParams = {}) {
  cleanupGameListeners();

  // If invoked directly with a session request (e.g., from Dashboard CTA or Vocabulary single-word practice)
  if (launchParams.autoStart) {
    await startQuest(container, app, launchParams);
    return;
  }

  const stats = app.state.stats || (await api.getStats());
  const categories = app.state.categories || (await api.listCategories()).categories || [];
  const s = stats.summary || {};

  let selectedLength = 'standard';
  let selectedCategory = '';
  let enabledModes = new Set(ALL_MODES);

  function renderLauncher() {
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">🎮 Ігрова Арена</h1>
          <p class="page-subtitle">Усі 7 ігрових форматів об'єднані в одну динамічну пригоду з використанням 3 речень-прикладів кожного слова</p>
        </div>
        <div style="display:flex; gap:8px; align-items:center;">
          <span class="chip chip-amber">⚡ ${app.state.profile?.sparks ?? 0} Іскор</span>
          <span class="chip chip-rose">🔄 ${s.due_count ?? 0} до повторення</span>
        </div>
      </div>

      <div class="arena-launcher-grid">
        <button class="mode-launch-card featured" data-session="smart_mix">
          <div class="mode-launch-icon">🌟</div>
          <div class="mode-launch-title">Розумний Мікс</div>
          <div class="mode-launch-desc">Ідеальний баланс: повторення за розкладом + нові слова + речення + Бос-раунд наприкінці.</div>
          <div style="margin-top:6px;"><span class="chip chip-accent">Рекомендовано</span></div>
        </button>

        <button class="mode-launch-card" data-session="review_due">
          <div class="mode-launch-icon">🔄</div>
          <div class="mode-launch-title">Повторення вивчених</div>
          <div class="mode-launch-desc">Інтервальне повторення (SRS), щоб закріпити слова у довготривалій пам'яті назавжди.</div>
          <div style="margin-top:6px;"><span class="chip ${s.due_count ? 'chip-rose' : 'chip-emerald'}">${s.due_count ? `${s.due_count} чекають зараз` : 'Все повторено · вільний режим'}</span></div>
        </button>

        <button class="mode-launch-card" data-session="learn_new">
          <div class="mode-launch-icon">🌱</div>
          <div class="mode-launch-title">Вивчення нових слів</div>
          <div class="mode-launch-desc">Знайомство з новими словами, їхніми 3 прикладами та миттєве закріплення в іграх.</div>
          <div style="margin-top:6px;"><span class="chip chip-sky">${s.new_words ?? 0} нових у словнику</span></div>
        </button>

        <button class="mode-launch-card" data-session="weak_words">
          <div class="mode-launch-icon">🩺</div>
          <div class="mode-launch-title">Робота над помилками</div>
          <div class="mode-launch-desc">Прицільне тренування слів, де ти раніше помилявся, доки вони не стануть легкими.</div>
          <div style="margin-top:6px;"><span class="chip chip-amber">${(stats.weak_words || []).length} складних слів</span></div>
        </button>

        <button class="mode-launch-card" data-session="mastered_refresh">
          <div class="mode-launch-icon">🏆</div>
          <div class="mode-launch-title">Бліц засвоєних</div>
          <div class="mode-launch-desc">Освіжи пам'ять на вже засвоєних словах у підвищеній складності.</div>
          <div style="margin-top:6px;"><span class="chip chip-emerald">${s.mastered_words ?? 0} засвоєних</span></div>
        </button>
      </div>

      <div class="card">
        <div class="card-title">
          <span>⚙️ Налаштування єдиної ігрової сесії</span>
          <span class="chip">Активно форматів: ${enabledModes.size} / ${ALL_MODES.length}</span>
        </div>

        <div class="grid-2" style="margin-bottom:16px;">
          <div>
            <label class="label">Тривалість сесії</label>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              ${[
                ['quick', '⚡ Швидка (4 слова)'],
                ['standard', '🎯 Стандарт (6 слів)'],
                ['marathon', '🔥 Марафон (9 слів)'],
              ].map(([id, lbl]) => `
                <button class="chip chip-btn ${selectedLength === id ? 'chip-accent' : ''}" data-len="${id}">${lbl}</button>
              `).join('')}
            </div>
          </div>

          <div>
            <label class="label">Тема / Категорія</label>
            <select class="select" id="arena-cat-select">
              <option value="">Усі теми словника</option>
              ${categories.map((c) => `<option value="${esc(c.category)}" ${selectedCategory === c.category ? 'selected' : ''}>${esc(c.category)} (${c.total})</option>`).join('')}
            </select>
          </div>
        </div>

        <div>
          <label class="label">Ігрові формати, об'єднані в одній сесії (рекомендуємо залишити всі):</label>
          <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:4px;">
            ${ALL_MODES.map((m) => {
              const info = GAME_MODE_NAMES[m];
              const active = enabledModes.has(m);
              return `<button class="chip chip-btn ${active ? 'chip-accent' : ''}" data-toggle-mode="${m}">${info.icon} ${info.title} ${active ? '✓' : ''}</button>`;
            }).join('')}
          </div>
        </div>
      </div>
    `;

    container.querySelectorAll('[data-session]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        startQuest(container, app, {
          session_type: btn.dataset.session,
          length: selectedLength,
          category: selectedCategory,
          enabled_modes: Array.from(enabledModes),
        });
      });
    });

    container.querySelectorAll('[data-len]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        selectedLength = btn.dataset.len;
        renderLauncher();
      });
    });

    const catSel = container.querySelector('#arena-cat-select');
    catSel?.addEventListener('change', () => {
      selectedCategory = catSel.value;
    });

    container.querySelectorAll('[data-toggle-mode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        const m = btn.dataset.toggleMode;
        if (enabledModes.has(m) && enabledModes.size > 1) enabledModes.delete(m);
        else enabledModes.add(m);
        renderLauncher();
      });
    });
  }

  renderLauncher();
}

async function startQuest(container, app, opts) {
  container.innerHTML = `<div class="loading-splash"><div class="spinner"></div><p>Формуємо єдину ігрову пригоду...</p></div>`;

  let session;
  try {
    session = await api.startGameSession({
      session_type: opts.session_type || 'smart_mix',
      length: opts.length || 'standard',
      enabled_modes: opts.enabled_modes || ALL_MODES,
      category: opts.category || '',
      word_ids: opts.word_ids || undefined,
    });
  } catch (err) {
    app.toast(err.message, 'err');
    renderGameView(container, app, {});
    return;
  }

  if (!session.rounds || session.rounds.length === 0) {
    container.innerHTML = `
      <div class="card" style="text-align:center; padding:42px;">
        <div style="font-size:48px; margin-bottom:10px;">📚</div>
        <h2>Недостатньо слів для старту</h2>
        <p style="color:var(--text-secondary); margin:8px 0 20px;">Додай кілька слів або встанови тематичний набір у Словнику!</p>
        <button class="btn btn-primary" id="btn-go-add">✨ Додати слово</button>
      </div>
    `;
    container.querySelector('#btn-go-add')?.addEventListener('click', () => app.navigate('add'));
    return;
  }

  // Unified Session Runtime State
  const run = {
    session,
    rounds: [...session.rounds],
    index: 0,
    hearts: 5,
    shieldMode: false,
    combo: 0,
    maxCombo: 0,
    totalXp: 0,
    sparksEarned: 15,
    correctRounds: 0,
    gradedRounds: 0,
    wordsLeveledUp: new Set(),
    bossCleared: false,
    results: [], // 'ok' | 'err' | 'seen'
    startedAt: Date.now(),
    roundStartedAt: Date.now(),
    answered: false,
    hintUsed: false,
    requeuedWords: new Set(),
  };

  function renderCurrentRound() {
    cleanupGameListeners();
    if (run.index >= run.rounds.length) {
      finishRun();
      return;
    }

    const r = run.rounds[run.index];
    run.roundStartedAt = Date.now();
    run.answered = false;
    run.hintUsed = false;

    const pct = Math.round((run.index / run.rounds.length) * 100);
    const fever = run.combo >= 3;
    const heartsHtml = run.shieldMode
      ? `<span class="chip chip-sky">🛡️ Щит практики</span>`
      : `<div class="hearts-display" title="Енергія">${'❤️'.repeat(run.hearts)}${'🖤'.repeat(Math.max(0, 5 - run.hearts))}</div>`;

    const ribbonHtml = run.rounds
      .map((rd, i) => {
        let cls = '';
        if (i === run.index) cls = 'active';
        else if (i < run.index) cls = run.results[i] === 'err' ? 'done-err' : 'done-ok';
        return `<div class="ribbon-step ${cls}" title="Раунд ${i + 1}: ${esc(rd.mode_meta?.title || rd.mode)}">${rd.mode_meta?.icon || '•'}</div>`;
      })
      .join('');

    container.innerHTML = `
      <div class="game-stage">
        <div class="game-hud">
          <button class="btn btn-ghost btn-sm" id="btn-quit-game">✕ Вийти</button>
          <div class="game-progress-bar"><div class="game-progress-fill" style="width:${pct}%"></div></div>
          <span class="chip" style="font-variant-numeric:tabular-nums;">${run.index + 1} / ${run.rounds.length}</span>
          ${heartsHtml}
          <span class="combo-badge ${fever ? 'fever' : ''}">${fever ? '🔥 FEVER' : '⚡ Комбо'} x${Math.max(1, run.combo)}</span>
          <span class="chip chip-amber">✨ +${run.totalXp} XP</span>
        </div>

        <div class="round-ribbon">${ribbonHtml}</div>

        <div class="game-card ${fever ? 'fever-mode' : ''}" id="game-card">
          <div class="mode-pill-header">
            <span class="chip ${r.is_boss ? 'chip-rose' : 'chip-accent'}">${r.mode_meta?.icon || '🎮'} ${esc(r.mode_meta?.title || r.mode)}</span>
            <div style="display:flex; gap:6px; align-items:center;">
              ${r.cefr ? `<span class="chip">${esc(r.cefr)}</span>` : ''}
              ${r.part_of_speech ? `<span class="chip">${esc(r.part_of_speech)}</span>` : ''}
              <span class="chip chip-amber" id="hud-game-sparks">⚡ ${app.state.profile?.sparks ?? 0}</span>
            </div>
          </div>

          <div id="round-body"></div>
          <div id="round-feedback"></div>
        </div>
      </div>
    `;

    container.querySelector('#btn-quit-game')?.addEventListener('click', () => {
      cleanupGameListeners();
      renderGameView(container, app, {});
    });

    const bodyEl = container.querySelector('#round-body');
    if (r.mode === 'discovery') mountDiscovery(bodyEl, r);
    else if (r.mode === 'choice') mountChoice(bodyEl, r);
    else if (r.mode === 'cloze') mountCloze(bodyEl, r);
    else if (r.mode === 'letter_forge') mountLetterForge(bodyEl, r);
    else if (r.mode === 'sentence_architect') mountSentenceArchitect(bodyEl, r);
    else if (r.mode === 'audio_radar') mountAudioRadar(bodyEl, r);
    else if (r.mode === 'spell_recall') mountSpellRecall(bodyEl, r);
    else if (r.mode === 'speed_match') mountSpeedMatchBoss(bodyEl, r);
  }

  async function gradeRound(r, isCorrect, extraMsg = '') {
    if (run.answered) return;
    run.answered = true;
    const elapsed = Date.now() - run.roundStartedAt;
    run.gradedRounds += 1;

    if (isCorrect) {
      run.correctRounds += 1;
      run.combo += 1;
      run.maxCombo = Math.max(run.maxCombo, run.combo);
      run.results[run.index] = 'ok';
      if (run.combo === 3) sfx.fever();
      else sfx.correct(run.combo);
    } else {
      run.combo = 0;
      run.results[run.index] = 'err';
      sfx.wrong();
      container.querySelector('#game-card')?.classList.add('shake');
      if (!run.shieldMode) {
        run.hearts = Math.max(0, run.hearts - 1);
        if (run.hearts === 0) {
          run.shieldMode = true;
          app.toast('🛡️ Активовано Щит практики! Продовжуй вчитися без стресу.', 'info');
        }
      }
      // Queue one gentle reinforcement retry before Boss if this word wasn't retried yet
      if (r.word_id && !run.requeuedWords.has(r.word_id) && r.mode !== 'speed_match') {
        run.requeuedWords.add(r.word_id);
        const bossIdx = run.rounds.findIndex((x) => x.mode === 'speed_match');
        const retryCard = { ...r, round_id: `${r.round_id}_retry`, mode_meta: { ...r.mode_meta, title: `${r.mode_meta.title} (Закріплення)` } };
        if (bossIdx > run.index) run.rounds.splice(bossIdx, 0, retryCard);
        else run.rounds.push(retryCard);
      }
    }

    let xpEarned = isCorrect ? 12 : 2;
    let levelUpBadge = '';
    let nextRevBadge = '';
    if (r.word_id) {
      try {
        const res = await api.submitAnswer({
          word_id: r.word_id,
          game_mode: r.mode,
          is_correct: isCorrect,
          response_ms: elapsed,
          hint_used: run.hintUsed,
          combo: Math.max(1, run.combo),
          example_index: r.example_index,
        });
        xpEarned = res.xp_earned ?? xpEarned;
        if (res.leveled_up_word) {
          run.wordsLeveledUp.add(r.word);
          levelUpBadge = `<span class="chip chip-emerald">⬆️ Рівень слова: ${res.new_mastery}/5</span>`;
        }
        if (res.srs?.next_review_at) {
          const stIcon = res.srs.fsrs_state === 'learning' ? '🌙' : (res.srs.fsrs_state === 'relearning' ? '🔄' : '📅');
          nextRevBadge = `<span class="chip chip-sky">${stIcon} Повтор: ${formatNextReview(res.srs.next_review_at)}</span>`;
        }
        if (res.profile) app.updateProfileState(res.profile);
      } catch (e) {
        console.error(e);
      }
    }

    run.totalXp += xpEarned;
    if (isCorrect) floatXp(`+${xpEarned} XP`, window.innerWidth / 2, 130);

    // Speak full sentence or word for auditory memory reinforcement
    if (r.mode === 'cloze' || r.mode === 'sentence_architect') {
      speakEnglish(r.full_sentence || r.word);
    } else if (r.mode !== 'audio_radar') {
      speakEnglish(r.word, { audioUrl: r.audio_url });
    }

    const ex = r.example || (r.examples && r.examples[0]);
    const fbEl = container.querySelector('#round-feedback');
    fbEl.innerHTML = `
      <div class="feedback-banner ${isCorrect ? 'ok' : 'err'}">
        <div style="flex:1;">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:4px;">
            <strong>${isCorrect ? '🎉 Чудово! Правильно!' : '💡 Майже! Запам\'ятаймо:'}</strong>
            <span class="chip chip-amber">+${xpEarned} XP</span>
            ${levelUpBadge}
            ${nextRevBadge}
          </div>
          <div style="font-size:14.5px;">
            <strong>${esc(r.word)}</strong> ${r.phonetic ? `<span style="opacity:.75">${esc(r.phonetic)}</span>` : ''} — <span style="color:var(--emerald); font-weight:600;">${esc(r.translation)}</span>
          </div>
          ${extraMsg ? `<div style="font-size:13px; color:var(--text-secondary); margin-top:3px;">${extraMsg}</div>` : ''}
          ${ex ? `
            <div class="example-mini" style="margin-top:8px;">
              <div class="example-mini-en">${highlightWord(ex.en, r.word)}</div>
              ${ex.uk ? `<div class="example-mini-uk">${esc(ex.uk)}</div>` : ''}
            </div>
          ` : ''}
        </div>
        <div style="display:flex; flex-direction:column; gap:8px; flex-shrink:0;">
          <button class="btn btn-primary" id="btn-next-round">Далі →</button>
          <button class="btn btn-ghost btn-sm" id="btn-replay-fb">🔊 Вимова</button>
        </div>
      </div>
    `;

    fbEl.querySelector('#btn-next-round')?.addEventListener('click', advance);
    fbEl.querySelector('#btn-replay-fb')?.addEventListener('click', () => {
      speakEnglish(ex ? ex.en : r.word, { audioUrl: ex ? '' : r.audio_url });
    });

    activeKeyHandler = (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        advance();
      }
    };
    window.addEventListener('keydown', activeKeyHandler);
  }

  function advance() {
    sfx.click();
    run.index += 1;
    renderCurrentRound();
  }

  async function usePowerup(cost, callback) {
    const res = await api.spendPowerup(cost).catch(() => ({ ok: false }));
    if (!res.ok) {
      app.toast(`Недостатньо іскор (потрібно ⚡ ${cost})`, 'err');
      return;
    }
    sfx.powerup();
    run.hintUsed = true;
    if (app.state.profile) {
      app.state.profile.sparks = res.sparks;
      app.renderSidebarHud();
    }
    const spEl = container.querySelector('#hud-game-sparks');
    if (spEl) spEl.textContent = `⚡ ${res.sparks}`;
    callback();
  }

  // ================= 1. DISCOVERY CARD (Brand-New Word + 3 Examples) =================
  function mountDiscovery(el, r) {
    speakEnglish(r.word, { audioUrl: r.audio_url });
    const examples = (r.examples || []).slice(0, 3);
    el.innerHTML = `
      <div style="text-align:center; margin-bottom:18px;">
        <div class="chip chip-sky" style="margin-bottom:10px;">✨ Нове слово для вивчення</div>
        <div class="game-prompt-big">${esc(r.word)}</div>
        <div style="display:flex; justify-content:center; gap:10px; align-items:center; margin-top:6px;">
          ${r.phonetic ? `<span style="color:var(--text-secondary); font-size:15px;">${esc(r.phonetic)}</span>` : ''}
          <button class="btn btn-secondary btn-sm" id="disc-speak">🔊 Озвучити</button>
          <button class="btn btn-ghost btn-sm" id="disc-slow">🐢 Повільно</button>
        </div>
        <div style="font-size:22px; font-weight:700; color:var(--emerald); margin-top:12px;">${esc(r.translation)}</div>
        ${r.alt_translations?.length ? `<div style="font-size:13px; color:var(--text-secondary); margin-top:4px;">Також: ${esc(r.alt_translations.join(', '))}</div>` : ''}
        ${r.spelling_variants?.length ? `
          <div style="margin-top:8px; display:flex; justify-content:center; gap:6px; flex-wrap:wrap;">
            <span style="font-size:12px; color:var(--text-muted);">Форми / варіанти:</span>
            ${r.spelling_variants.slice(0, 4).map((v) => `<span class="chip">${esc(v)}</span>`).join('')}
          </div>
        ` : ''}
      </div>

      <div>
        <div class="label" style="margin-bottom:8px;">📖 3 речення-приклади (вони з'являться далі в іграх!):</div>
        ${examples.map((ex, idx) => `
          <div class="example-mini" style="display:flex; align-items:center; justify-content:space-between; gap:10px;">
            <div>
              <div class="example-mini-en"><strong>${idx + 1}.</strong> ${highlightWord(ex.en, r.word)}</div>
              <div class="example-mini-uk">${esc(ex.uk)}</div>
            </div>
            <button class="icon-btn" data-say-ex="${idx}" title="Прослухати речення" style="width:36px; flex-shrink:0;">🔊</button>
          </div>
        `).join('')}
      </div>

      <div style="display:flex; justify-content:center; margin-top:22px;">
        <button class="btn btn-primary btn-lg" id="btn-disc-go">Запам'ятав — у бій! →</button>
      </div>
    `;

    el.querySelector('#disc-speak')?.addEventListener('click', () => speakEnglish(r.word, { audioUrl: r.audio_url }));
    el.querySelector('#disc-slow')?.addEventListener('click', () => speakEnglish(r.word, { slow: true }));
    el.querySelectorAll('[data-say-ex]').forEach((btn) => {
      btn.addEventListener('click', () => speakEnglish(examples[Number(btn.dataset.sayEx)]?.en));
    });
    const goNext = () => {
      run.results[run.index] = 'seen';
      advance();
    };
    el.querySelector('#btn-disc-go')?.addEventListener('click', goNext);
    activeKeyHandler = (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        goNext();
      }
    };
    window.addEventListener('keydown', activeKeyHandler);
  }

  // ================= 2. BLITZ CHOICE =================
  function mountChoice(el, r) {
    if (r.direction === 'en_to_uk') speakEnglish(r.word, { audioUrl: r.audio_url });
    el.innerHTML = `
      <div class="game-prompt-big">${esc(r.prompt)}</div>
      <div class="game-prompt-sub">
        ${esc(r.prompt_hint || (r.direction === 'en_to_uk' ? 'Обери правильний український переклад' : 'Обери правильне англійське слово'))}
        ${r.direction === 'en_to_uk' ? `<button class="btn btn-ghost btn-sm" id="ch-say" style="margin-left:8px;">🔊</button>` : ''}
      </div>

      <div class="options-grid" id="choice-opts">
        ${r.options.map((opt, idx) => `
          <button class="option-btn" data-idx="${idx}">
            <span class="option-key">${idx + 1}</span>
            <div>
              <div class="option-label">${esc(opt.label)}</div>
              ${opt.sub ? `<div class="option-sub">${esc(opt.sub)}</div>` : ''}
            </div>
          </button>
        `).join('')}
      </div>

      <div class="powerup-bar">
        <button class="btn btn-ghost btn-sm" id="pw-5050">✂️ 50/50 (⚡ 15)</button>
        ${r.example ? `<button class="btn btn-ghost btn-sm" id="pw-ctx">📖 Підказка-контекст (⚡ 10)</button>` : ''}
      </div>
      <div id="choice-ctx-hint" style="margin-top:10px;"></div>
    `;

    el.querySelector('#ch-say')?.addEventListener('click', () => speakEnglish(r.word, { audioUrl: r.audio_url }));

    function pick(idx) {
      if (run.answered) return;
      const btns = el.querySelectorAll('.option-btn');
      const opt = r.options[idx];
      if (!opt || btns[idx].classList.contains('eliminated')) return;
      btns.forEach((b, i) => {
        b.disabled = true;
        if (r.options[i].is_correct) b.classList.add('correct');
        else if (i === idx && !opt.is_correct) b.classList.add('wrong');
      });
      gradeRound(r, Boolean(opt.is_correct));
    }

    el.querySelectorAll('.option-btn').forEach((b) => b.addEventListener('click', () => pick(Number(b.dataset.idx))));

    el.querySelector('#pw-5050')?.addEventListener('click', (e) => {
      if (run.answered) return;
      usePowerup(15, () => {
        e.target.disabled = true;
        const wrongIdxs = r.options.map((o, i) => (o.is_correct ? -1 : i)).filter((i) => i >= 0);
        wrongIdxs.slice(0, 2).forEach((i) => el.querySelectorAll('.option-btn')[i]?.classList.add('eliminated'));
      });
    });

    el.querySelector('#pw-ctx')?.addEventListener('click', (e) => {
      if (run.answered || !r.example) return;
      usePowerup(10, () => {
        e.target.disabled = true;
        const masked = r.example.en.replace(new RegExp(r.word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), '_____');
        el.querySelector('#choice-ctx-hint').innerHTML = `<div class="example-mini"><div class="example-mini-en">💡 ${esc(masked)}</div><div class="example-mini-uk">${esc(r.example.uk)}</div></div>`;
      });
    });

    activeKeyHandler = (e) => {
      if (run.answered) return;
      if (['1', '2', '3', '4'].includes(e.key)) pick(Number(e.key) - 1);
    };
    window.addEventListener('keydown', activeKeyHandler);
  }

  // ================= 3. CONTEXT CLOZE (Using the 3 Example Sentences!) =================
  function mountCloze(el, r) {
    const formattedSentence = esc(r.masked_sentence).replace('_____', '<span class="cloze-blank" id="cloze-blank-slot">_____</span>');
    const isTyping = r.input_style === 'type';

    el.innerHTML = `
      <div class="game-prompt-sub" style="margin-bottom:10px;">Заповни пропуск у реченні-прикладі (приклад #${(r.example_index ?? 0) + 1} з 3)</div>
      <div class="cloze-sentence-box">
        <div>${formattedSentence}</div>
        ${r.sentence_uk ? `<div style="font-size:14.5px; color:var(--text-secondary); margin-top:10px;">🇺🇦 ${esc(r.sentence_uk)}</div>` : ''}
      </div>

      ${isTyping ? `
        <form id="cloze-form" style="display:flex; gap:10px; max-width:480px; margin:0 auto;">
          <input class="input" id="cloze-input" placeholder="Введи пропущене слово..." autocomplete="off" autofocus />
          <button class="btn btn-primary" type="submit">Перевірити</button>
        </form>
        <div class="powerup-bar">
          <button class="btn btn-ghost btn-sm" id="pw-first-letter">💡 Перші літери (⚡ 10)</button>
          <button class="btn btn-ghost btn-sm" id="pw-switch-opts">🎛️ Показати варіанти (⚡ 15)</button>
        </div>
      ` : `
        <div class="options-grid">
          ${r.options.map((opt, idx) => `
            <button class="option-btn" data-idx="${idx}">
              <span class="option-key">${idx + 1}</span>
              <span class="option-label">${esc(opt.label)}</span>
            </button>
          `).join('')}
        </div>
        <div class="powerup-bar">
          <button class="btn btn-ghost btn-sm" id="pw-cloze-5050">✂️ 50/50 (⚡ 15)</button>
          <button class="btn btn-ghost btn-sm" id="pw-cloze-say">🔊 Підказка-вимова (⚡ 10)</button>
        </div>
      `}
    `;

    if (isTyping) {
      const inp = el.querySelector('#cloze-input');
      inp?.focus();
      el.querySelector('#cloze-form')?.addEventListener('submit', (e) => {
        e.preventDefault();
        if (run.answered) return;
        const val = (inp.value || '').trim().toLowerCase();
        if (!val) return;
        const ok = (r.accepted_answers || [r.word.toLowerCase()]).includes(val);
        const slot = el.querySelector('#cloze-blank-slot');
        if (slot) slot.textContent = r.expected_form || r.word;
        inp.disabled = true;
        gradeRound(r, ok, ok ? '' : `Твоя відповідь: «${esc(inp.value)}», очікувалось: <strong>${esc(r.expected_form || r.word)}</strong>`);
      });

      el.querySelector('#pw-first-letter')?.addEventListener('click', (e) => {
        usePowerup(10, () => {
          e.target.disabled = true;
          const ans = r.expected_form || r.word;
          inp.value = ans.slice(0, Math.min(3, Math.ceil(ans.length / 2)));
          inp.focus();
        });
      });

      el.querySelector('#pw-switch-opts')?.addEventListener('click', () => {
        usePowerup(15, () => {
          r.input_style = 'options';
          mountCloze(el, r);
        });
      });
    } else {
      function pick(idx) {
        if (run.answered) return;
        const btns = el.querySelectorAll('.option-btn');
        const opt = r.options[idx];
        if (!opt || btns[idx].classList.contains('eliminated')) return;
        const slot = el.querySelector('#cloze-blank-slot');
        if (slot) slot.textContent = r.expected_form || r.word;
        btns.forEach((b, i) => {
          b.disabled = true;
          if (r.options[i].is_correct) b.classList.add('correct');
          else if (i === idx && !opt.is_correct) b.classList.add('wrong');
        });
        gradeRound(r, Boolean(opt.is_correct));
      }
      el.querySelectorAll('.option-btn').forEach((b) => b.addEventListener('click', () => pick(Number(b.dataset.idx))));
      el.querySelector('#pw-cloze-5050')?.addEventListener('click', (e) => {
        usePowerup(15, () => {
          e.target.disabled = true;
          r.options.map((o, i) => (o.is_correct ? -1 : i)).filter((i) => i >= 0).slice(0, 2)
            .forEach((i) => el.querySelectorAll('.option-btn')[i]?.classList.add('eliminated'));
        });
      });
      el.querySelector('#pw-cloze-say')?.addEventListener('click', () => {
        usePowerup(10, () => speakEnglish(r.word, { audioUrl: r.audio_url }));
      });
      activeKeyHandler = (e) => {
        if (!run.answered && ['1', '2', '3', '4'].includes(e.key)) pick(Number(e.key) - 1);
      };
      window.addEventListener('keydown', activeKeyHandler);
    }
  }

  // ================= 4. LETTER FORGE (Interactive Tile Anagram) =================
  function mountLetterForge(el, r) {
    const targetLetters = r.target_no_spaces.split('');
    const placed = new Array(targetLetters.length).fill(null); // stores tile idx

    function renderForge() {
      let slotCursor = 0;
      const groupsHtml = r.word_lengths.map((len) => {
        let slots = '';
        for (let k = 0; k < len; k++) {
          const pos = slotCursor++;
          const tileIdx = placed[pos];
          const tile = tileIdx !== null ? r.tiles.find((t) => t.idx === tileIdx) : null;
          slots += `<button class="letter-slot ${tile ? 'filled' : ''}" data-slot="${pos}">${tile ? esc(tile.char) : ''}</button>`;
        }
        return `<div class="forge-word-group">${slots}</div>`;
      }).join('');

      const usedSet = new Set(placed.filter((x) => x !== null));
      el.innerHTML = `
        <div class="game-prompt-big" style="color:var(--emerald);">${esc(r.translation)}</div>
        <div class="game-prompt-sub">Збери точне англійське написання (клікай плитки або друкуй з клавіатури!)</div>
        ${r.context_clue ? `<div class="example-mini" style="text-align:center; margin-bottom:14px;"><div class="example-mini-en">${esc(r.context_clue)}</div></div>` : ''}

        <div class="forge-slots-wrap">${groupsHtml}</div>

        <div class="tiles-bank">
          ${r.tiles.map((t) => `
            <button class="letter-tile ${usedSet.has(t.idx) ? 'used' : ''}" data-tile="${t.idx}">${esc(t.char)}</button>
          `).join('')}
        </div>

        <div class="powerup-bar">
          <button class="btn btn-ghost btn-sm" id="forge-clear">↺ Очистити</button>
          <button class="btn btn-ghost btn-sm" id="forge-hint">💡 Відкрити літеру (⚡ 10)</button>
          <button class="btn btn-ghost btn-sm" id="forge-say">🔊 Вимова</button>
          <button class="btn btn-primary btn-sm" id="forge-check" ${placed.includes(null) ? 'disabled' : ''}>Перевірити ✓</button>
        </div>
      `;

      el.querySelectorAll('[data-tile]').forEach((btn) => {
        btn.addEventListener('click', () => placeTile(Number(btn.dataset.tile)));
      });
      el.querySelectorAll('[data-slot]').forEach((btn) => {
        btn.addEventListener('click', () => {
          if (run.answered) return;
          const pos = Number(btn.dataset.slot);
          if (placed[pos] !== null) {
            sfx.click();
            placed[pos] = null;
            renderForge();
          }
        });
      });
      el.querySelector('#forge-clear')?.addEventListener('click', () => {
        if (run.answered) return;
        placed.fill(null);
        renderForge();
      });
      el.querySelector('#forge-say')?.addEventListener('click', () => speakEnglish(r.word, { audioUrl: r.audio_url }));
      el.querySelector('#forge-check')?.addEventListener('click', checkForge);
      el.querySelector('#forge-hint')?.addEventListener('click', () => {
        if (run.answered) return;
        const emptyIdx = placed.findIndex((p, i) => p === null || r.tiles.find((t) => t.idx === p)?.char.toLowerCase() !== targetLetters[i].toLowerCase());
        if (emptyIdx < 0) return;
        usePowerup(10, () => {
          const wanted = targetLetters[emptyIdx].toLowerCase();
          const used = new Set(placed.filter((x) => x !== null));
          let matchTile = r.tiles.find((t) => !used.has(t.idx) && t.char.toLowerCase() === wanted);
          if (!matchTile) {
            // Free tile if placed in wrong slot
            const wrongPos = placed.findIndex((tid, pIdx) => tid !== null && pIdx !== emptyIdx && r.tiles.find((t) => t.idx === tid)?.char.toLowerCase() === wanted && targetLetters[pIdx].toLowerCase() !== wanted);
            if (wrongPos >= 0) {
              matchTile = r.tiles.find((t) => t.idx === placed[wrongPos]);
              placed[wrongPos] = null;
            }
          }
          if (matchTile) {
            placed[emptyIdx] = matchTile.idx;
            renderForge();
            if (!placed.includes(null)) checkForge();
          }
        });
      });
    }

    function placeTile(tileIdx) {
      if (run.answered) return;
      const nextSlot = placed.indexOf(null);
      if (nextSlot < 0) return;
      sfx.click();
      placed[nextSlot] = tileIdx;
      renderForge();
      if (!placed.includes(null)) checkForge();
    }

    function checkForge() {
      if (run.answered || placed.includes(null)) return;
      const built = placed.map((tid) => r.tiles.find((t) => t.idx === tid)?.char || '').join('');
      const ok = built.toLowerCase() === r.target_no_spaces.toLowerCase();
      el.querySelectorAll('.letter-slot').forEach((s) => s.classList.add(ok ? 'correct' : 'wrong'));
      gradeRound(r, ok, ok ? '' : `Зібрано: «${esc(built)}», правильно: <strong>${esc(r.word)}</strong>`);
    }

    activeKeyHandler = (e) => {
      if (run.answered) return;
      if (e.key === 'Backspace') {
        e.preventDefault();
        for (let i = placed.length - 1; i >= 0; i--) {
          if (placed[i] !== null) {
            placed[i] = null;
            sfx.click();
            renderForge();
            break;
          }
        }
      } else if (e.key === 'Enter' && !placed.includes(null)) {
        e.preventDefault();
        checkForge();
      } else if (e.key.length === 1 && /[a-zA-Z'-]/.test(e.key)) {
        const ch = e.key.toLowerCase();
        const used = new Set(placed.filter((x) => x !== null));
        const tile = r.tiles.find((t) => !used.has(t.idx) && t.char.toLowerCase() === ch);
        if (tile) placeTile(tile.idx);
      }
    };
    window.addEventListener('keydown', activeKeyHandler);
    renderForge();
  }

  // ================= 5. SENTENCE ARCHITECT (Using the 3 Example Sentences!) =================
  function mountSentenceArchitect(el, r) {
    const selected = []; // list of shuffled idx

    function renderBuilder() {
      const usedSet = new Set(selected);
      el.innerHTML = `
        <div class="game-prompt-sub" style="margin-bottom:8px;">Склади англійське речення-приклад за перекладом (приклад #${(r.example_index ?? 0) + 1} з 3)</div>
        <div class="cloze-sentence-box" style="font-size:18px; padding:16px 20px;">
          🇺🇦 ${esc(r.sentence_uk || `Використай слово «${r.word}» у реченні`)}
        </div>

        <div class="sentence-dropzone" id="sa-dropzone">
          ${selected.length === 0 ? `<span style="color:var(--text-muted); font-size:13.5px;">Натискай на слова нижче, щоб побудувати речення...</span>` : selected.map((idx, pos) => {
            const tok = r.shuffled_tokens.find((t) => t.idx === idx);
            const isTarget = tok.text.toLowerCase().includes(r.word.toLowerCase().slice(0, Math.min(4, r.word.length)));
            return `<button class="word-chip placed" style="${isTarget ? 'border-color:var(--amber); color:var(--amber);' : ''}" data-remove="${pos}">${esc(tok.text)}</button>`;
          }).join('')}
        </div>

        <div class="tiles-bank" style="margin-bottom:14px;">
          ${r.shuffled_tokens.map((tok) => `
            <button class="word-chip ${usedSet.has(tok.idx) ? 'used' : ''}" data-add="${tok.idx}">${esc(tok.text)}</button>
          `).join('')}
        </div>

        <div class="powerup-bar">
          <button class="btn btn-ghost btn-sm" id="sa-clear">↺ Скинути</button>
          <button class="btn btn-ghost btn-sm" id="sa-hint">💡 Наступне слово (⚡ 10)</button>
          <button class="btn btn-ghost btn-sm" id="sa-listen">🎧 Послухати речення (⚡ 15)</button>
          <button class="btn btn-primary btn-sm" id="sa-check" ${selected.length !== r.expected_tokens.length ? 'disabled' : ''}>Перевірити речення ✓</button>
        </div>
      `;

      el.querySelectorAll('[data-add]').forEach((b) => {
        b.addEventListener('click', () => {
          if (run.answered) return;
          sfx.click();
          selected.push(Number(b.dataset.add));
          renderBuilder();
        });
      });
      el.querySelectorAll('[data-remove]').forEach((b) => {
        b.addEventListener('click', () => {
          if (run.answered) return;
          sfx.click();
          selected.splice(Number(b.dataset.remove), 1);
          renderBuilder();
        });
      });
      el.querySelector('#sa-clear')?.addEventListener('click', () => {
        if (run.answered) return;
        selected.length = 0;
        renderBuilder();
      });
      el.querySelector('#sa-hint')?.addEventListener('click', () => {
        if (run.answered) return;
        usePowerup(10, () => {
          // Find first position that isn't right yet
          let fixPos = selected.length;
          for (let i = 0; i < selected.length; i++) {
            const tok = r.shuffled_tokens.find((t) => t.idx === selected[i]);
            if (tok.text !== r.expected_tokens[i]) {
              selected.splice(i);
              fixPos = i;
              break;
            }
          }
          if (fixPos < r.expected_tokens.length) {
            const wantText = r.expected_tokens[fixPos];
            const usedNow = new Set(selected);
            const match = r.shuffled_tokens.find((t) => !usedNow.has(t.idx) && t.text === wantText);
            if (match) selected.push(match.idx);
          }
          renderBuilder();
        });
      });
      el.querySelector('#sa-listen')?.addEventListener('click', () => {
        usePowerup(15, () => speakEnglish(r.full_sentence, { slow: true }));
      });
      el.querySelector('#sa-check')?.addEventListener('click', checkSentence);
    }

    function checkSentence() {
      if (run.answered) return;
      const built = selected.map((idx) => r.shuffled_tokens.find((t) => t.idx === idx)?.text).join(' ');
      const expected = r.expected_tokens.join(' ');
      const ok = built.trim().toLowerCase() === expected.trim().toLowerCase();
      gradeRound(r, ok, ok ? '' : `Правильне речення: <strong>${esc(r.full_sentence)}</strong>`);
    }

    activeKeyHandler = (e) => {
      if (run.answered) return;
      if (e.key === 'Backspace' && selected.length > 0) {
        e.preventDefault();
        selected.pop();
        renderBuilder();
      } else if (e.key === 'Enter' && selected.length === r.expected_tokens.length) {
        e.preventDefault();
        checkSentence();
      }
    };
    window.addEventListener('keydown', activeKeyHandler);
    renderBuilder();
  }

  // ================= 6. AUDIO RADAR (Word or Full Example Sentence Listening!) =================
  function mountAudioRadar(el, r) {
    el.innerHTML = `
      <div class="game-prompt-sub">${esc(r.prompt_sub)}</div>
      <div class="sonic-stage">
        <button class="sonic-play-btn" id="sonic-play" title="Прослухати (Пробіл)">🔊</button>
        <div style="display:flex; gap:8px;">
          <button class="btn btn-secondary btn-sm" id="sonic-normal">▶ Звичайно</button>
          <button class="btn btn-ghost btn-sm" id="sonic-slow">🐢 Повільно (0.7x)</button>
        </div>
      </div>

      <div class="options-grid">
        ${r.options.map((opt, idx) => `
          <button class="option-btn" data-idx="${idx}">
            <span class="option-key">${idx + 1}</span>
            <span class="option-label">${esc(opt.label)}</span>
          </button>
        `).join('')}
      </div>
    `;

    const playBtn = el.querySelector('#sonic-play');
    const playAudio = (slow = false) => {
      speakEnglish(r.speak_text, {
        audioUrl: r.listen_type === 'word' ? r.audio_url : '',
        slow,
        onStart: () => playBtn?.classList.add('playing'),
        onEnd: () => playBtn?.classList.remove('playing'),
      });
    };

    playBtn?.addEventListener('click', () => playAudio(false));
    el.querySelector('#sonic-normal')?.addEventListener('click', () => playAudio(false));
    el.querySelector('#sonic-slow')?.addEventListener('click', () => playAudio(true));
    setTimeout(() => playAudio(false), 180);

    function pick(idx) {
      if (run.answered) return;
      const opt = r.options[idx];
      if (!opt) return;
      el.querySelectorAll('.option-btn').forEach((b, i) => {
        b.disabled = true;
        if (r.options[i].is_correct) b.classList.add('correct');
        else if (i === idx && !opt.is_correct) b.classList.add('wrong');
      });
      gradeRound(r, Boolean(opt.is_correct));
    }

    el.querySelectorAll('.option-btn').forEach((b) => b.addEventListener('click', () => pick(Number(b.dataset.idx))));
    activeKeyHandler = (e) => {
      if (run.answered) return;
      if (['1', '2', '3', '4'].includes(e.key)) pick(Number(e.key) - 1);
      else if (e.code === 'Space') {
        e.preventDefault();
        playAudio(false);
      }
    };
    window.addEventListener('keydown', activeKeyHandler);
  }

  // ================= 7. SPELL RECALL (Pure Active Typing with Smart Typo Check) =================
  function mountSpellRecall(el, r) {
    let typoRetryUsed = false;
    el.innerHTML = `
      <div class="game-prompt-big" style="color:var(--emerald);">${esc(r.translation)}</div>
      <div class="game-prompt-sub">Напиши англійське слово з пам'яті</div>
      ${r.masked_sentence ? `
        <div class="cloze-sentence-box" style="font-size:18px;">
          <div>${esc(r.masked_sentence).replace('_____', '<span class="cloze-blank">_____</span>')}</div>
          ${r.sentence_uk ? `<div style="font-size:13.5px; color:var(--text-secondary); margin-top:8px;">🇺🇦 ${esc(r.sentence_uk)}</div>` : ''}
        </div>
      ` : ''}

      <form id="spell-form" style="display:flex; gap:10px; max-width:480px; margin:0 auto;">
        <input class="input" id="spell-input" placeholder="Введи слово англійською..." autocomplete="off" autofocus />
        <button class="btn btn-primary" type="submit">Перевірити</button>
      </form>
      <div id="spell-typo-warn" style="text-align:center; margin-top:10px;"></div>

      <div class="powerup-bar">
        <button class="btn btn-ghost btn-sm" id="sp-hint-len">💡 Перші літери (⚡ 10)</button>
        <button class="btn btn-ghost btn-sm" id="sp-say">🎧 Озвучити слово (⚡ 10)</button>
      </div>
    `;

    const inp = el.querySelector('#spell-input');
    inp?.focus();

    el.querySelector('#spell-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      if (run.answered) return;
      const val = (inp.value || '').trim().toLowerCase();
      if (!val) return;
      const accepted = r.accepted_answers || [r.expected.toLowerCase()];
      if (accepted.includes(val)) {
        inp.disabled = true;
        gradeRound(r, true);
        return;
      }
      // Smart 1-letter typo warning (allows 1 immediate retry!)
      const minDist = Math.min(...accepted.map((a) => levenshtein(val, a)));
      if (minDist === 1 && !typoRetryUsed && val.length >= 4) {
        typoRetryUsed = true;
        sfx.click();
        el.querySelector('#spell-typo-warn').innerHTML = `<span class="chip chip-amber">👀 Майже точно! Описка в 1 літері — перевір правопис і спробуй ще раз!</span>`;
        inp.select();
        return;
      }
      inp.disabled = true;
      gradeRound(r, false, `Ти написав «${esc(inp.value)}», правильне написання: <strong>${esc(r.expected)}</strong>`);
    });

    el.querySelector('#sp-hint-len')?.addEventListener('click', (e) => {
      usePowerup(10, () => {
        e.target.disabled = true;
        inp.value = r.expected.slice(0, Math.min(3, Math.ceil(r.expected.length / 2)));
        inp.focus();
      });
    });
    el.querySelector('#sp-say')?.addEventListener('click', () => {
      usePowerup(10, () => speakEnglish(r.word, { audioUrl: r.audio_url }));
    });
  }

  // ================= 8. BOSS FINALE: SPEED MATCH MATRIX =================
  function mountSpeedMatchBoss(el, r) {
    const leftItems = r.pairs.map((p, i) => ({ idx: i, word_id: p.word_id, text: p.left, sub: p.left_sub, exIdx: p.example_index }));
    const rightItems = r.pairs.map((p, i) => ({ idx: i, word_id: p.word_id, text: p.right, sub: p.right_sub }));
    // Shuffle right column independently
    for (let i = rightItems.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [rightItems[i], rightItems[j]] = [rightItems[j], rightItems[i]];
    }

    let selLeft = null;
    let selRight = null;
    const matchedIds = new Set();
    let mistakes = 0;

    function renderMatrix() {
      el.innerHTML = `
        <div style="text-align:center; margin-bottom:10px;">
          <div class="game-prompt-big" style="font-size:26px;">⚔️ ФІНАЛЬНИЙ БОС: Матриця пар</div>
          <div class="game-prompt-sub" style="margin-bottom:8px;">
            ${r.boss_variant === 'context'
              ? 'З\'єднай кожне англійське слово з його реченням-прикладом!'
              : 'З\'єднай усі англійські слова з правильним перекладом!'}
            &nbsp;·&nbsp; Знайдено: <strong>${matchedIds.size} / ${r.pairs.length}</strong>
          </div>
        </div>

        <div class="match-grid">
          <div class="match-col">
            ${leftItems.map((it) => `
              <button class="match-card ${matchedIds.has(it.word_id) ? 'matched' : ''} ${selLeft === it.word_id ? 'selected' : ''}" data-left="${it.word_id}">
                <strong style="font-size:16px;">${esc(it.text)}</strong>
                ${it.sub ? `<span style="font-size:12px; color:var(--text-muted);">${esc(it.sub)}</span>` : ''}
              </button>
            `).join('')}
          </div>
          <div class="match-col">
            ${rightItems.map((it) => `
              <button class="match-card ${matchedIds.has(it.word_id) ? 'matched' : ''} ${selRight === it.word_id ? 'selected' : ''}" data-right="${it.word_id}">
                <span style="font-size:14px; font-weight:600; line-height:1.35;">${esc(it.text)}</span>
                ${r.boss_variant !== 'context' && it.sub ? `<span style="font-size:11.5px; color:var(--text-muted);">${esc(it.sub)}</span>` : ''}
              </button>
            `).join('')}
          </div>
        </div>
      `;

      el.querySelectorAll('[data-left]').forEach((b) => {
        b.addEventListener('click', () => {
          const wid = Number(b.dataset.left);
          if (matchedIds.has(wid)) return;
          sfx.click();
          selLeft = selLeft === wid ? null : wid;
          checkPair();
        });
      });

      el.querySelectorAll('[data-right]').forEach((b) => {
        b.addEventListener('click', () => {
          const wid = Number(b.dataset.right);
          if (matchedIds.has(wid)) return;
          sfx.click();
          selRight = selRight === wid ? null : wid;
          checkPair();
        });
      });
    }

    async function checkPair() {
      if (selLeft === null || selRight === null) {
        renderMatrix();
        return;
      }
      if (selLeft === selRight) {
        const wid = selLeft;
        matchedIds.add(wid);
        const item = leftItems.find((x) => x.word_id === wid);
        selLeft = null;
        selRight = null;
        run.combo += 1;
        run.maxCombo = Math.max(run.maxCombo, run.combo);
        sfx.correct(run.combo);
        speakEnglish(item?.text || '');
        api.submitAnswer({
          word_id: wid,
          game_mode: 'speed_match',
          is_correct: true,
          response_ms: 2200,
          combo: run.combo,
          example_index: item?.exIdx,
        }).then((res) => {
          run.totalXp += res.xp_earned || 15;
          if (res.profile) app.updateProfileState(res.profile);
        }).catch(() => {});

        renderMatrix();

        if (matchedIds.size === r.pairs.length) {
          run.bossCleared = true;
          run.gradedRounds += 1;
          run.correctRounds += 1;
          run.results[run.index] = 'ok';
          run.totalXp += 60;
          run.sparksEarned += 25;
          sfx.victory();
          launchConfetti(90);
          const fbEl = container.querySelector('#round-feedback');
          fbEl.innerHTML = `
            <div class="feedback-banner ok">
              <div>
                <strong>⚔️ БОС ПЕРЕМОЖЕНИЙ! +60 XP · +25 Іскор!</strong>
                <div style="font-size:13.5px; color:var(--text-secondary); margin-top:4px;">Усі ${r.pairs.length} пар з'єднано ${mistakes === 0 ? 'без жодної помилки!' : `(помилок: ${mistakes})`}</div>
              </div>
              <button class="btn btn-emerald" id="btn-finish-boss">Завершити сесію 🏆</button>
            </div>
          `;
          fbEl.querySelector('#btn-finish-boss')?.addEventListener('click', advance);
        }
      } else {
        mistakes += 1;
        run.combo = 0;
        sfx.wrong();
        const lBtn = el.querySelector(`[data-left="${selLeft}"]`);
        const rBtn = el.querySelector(`[data-right="${selRight}"]`);
        lBtn?.classList.add('wrong-flash');
        rBtn?.classList.add('wrong-flash');
        selLeft = null;
        selRight = null;
        setTimeout(() => renderMatrix(), 340);
      }
    }

    renderMatrix();
  }

  // ================= SESSION VICTORY SUMMARY =================
  async function finishRun() {
    cleanupGameListeners();
    const durationSec = Math.max(5, Math.round((Date.now() - run.startedAt) / 1000));
    const acc = run.gradedRounds ? Math.round((run.correctRounds / run.gradedRounds) * 100) : 100;
    const bonusXp = acc === 100 && run.gradedRounds >= 5 ? 50 : 20;
    run.totalXp += bonusXp;

    sfx.victory();
    launchConfetti(110);

    let finishData = { newly_unlocked: [] };
    try {
      finishData = await api.finishGameSession({
        session_type: session.session_type,
        total_rounds: run.gradedRounds,
        correct_rounds: run.correctRounds,
        max_combo: run.maxCombo,
        total_xp: run.totalXp,
        bonus_xp: bonusXp,
        sparks_earned: run.sparksEarned,
        words_practiced: session.word_count,
        words_leveled_up: run.wordsLeveledUp.size,
        boss_cleared: run.bossCleared,
        duration_seconds: durationSec,
      });
      if (finishData.profile) app.updateProfileState(finishData.profile);
      await app.refreshBootstrap(true);
    } catch (e) {
      console.error(e);
    }

    const mins = Math.floor(durationSec / 60);
    const secs = durationSec % 60;
    const timeLabel = mins > 0 ? `${mins} хв ${secs} с` : `${secs} с`;

    container.innerHTML = `
      <div class="game-stage">
        <div class="card" style="text-align:center; padding:34px 28px;">
          <div style="font-size:56px; margin-bottom:8px;">${acc >= 90 ? '🏆' : acc >= 70 ? '🌟' : '💪'}</div>
          <h1 class="page-title">Сесію завершено!</h1>
          <p class="page-subtitle" style="margin-bottom:24px;">
            ${acc === 100 ? 'Бездоганна гра! 100% точності!' : 'Чудова робота! Кожна сесія робить твою англійську сильнішою.'}
          </p>

          <div class="grid-4" style="margin-bottom:22px;">
            <div class="kpi-card" style="text-align:center;">
              <div class="kpi-top" style="justify-content:center;">Досвід</div>
              <div class="kpi-val" style="color:var(--amber);">+${run.totalXp} XP</div>
              <div class="kpi-sub">Бонус: +${bonusXp} XP</div>
            </div>
            <div class="kpi-card" style="text-align:center;">
              <div class="kpi-top" style="justify-content:center;">Точність</div>
              <div class="kpi-val" style="color:var(--emerald);">${acc}%</div>
              <div class="kpi-sub">${run.correctRounds} з ${run.gradedRounds}</div>
            </div>
            <div class="kpi-card" style="text-align:center;">
              <div class="kpi-top" style="justify-content:center;">Макс. комбо</div>
              <div class="kpi-val" style="color:var(--accent);">🔥 x${run.maxCombo}</div>
              <div class="kpi-sub">${run.bossCleared ? 'Бос пройдений!' : 'Чудовий ритм'}</div>
            </div>
            <div class="kpi-card" style="text-align:center;">
              <div class="kpi-top" style="justify-content:center;">Час та Іскри</div>
              <div class="kpi-val">⚡ +${run.sparksEarned}</div>
              <div class="kpi-sub">⏱ ${timeLabel}</div>
            </div>
          </div>

          ${run.wordsLeveledUp.size > 0 ? `
            <div style="margin-bottom:18px;">
              <div class="label">⬆️ Слова, що підвищили рівень знання:</div>
              <div style="display:flex; justify-content:center; gap:8px; flex-wrap:wrap; margin-top:6px;">
                ${Array.from(run.wordsLeveledUp).map((w) => `<span class="chip chip-emerald">✨ ${esc(w)}</span>`).join('')}
              </div>
            </div>
          ` : ''}

          ${finishData.newly_unlocked?.length ? `
            <div style="margin-bottom:22px; padding:16px; border-radius:16px; background:var(--amber-soft); border:1px solid var(--amber);">
              <strong style="display:block; margin-bottom:10px;">🏅 Нові досягнення розблоковано!</strong>
              <div style="display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
                ${finishData.newly_unlocked.map((a) => `<span class="chip chip-amber">${a.icon} ${esc(a.title)} (+${a.xp} XP)</span>`).join('')}
              </div>
            </div>
          ` : ''}

          <div style="display:flex; justify-content:center; gap:12px; flex-wrap:wrap; margin-top:10px;">
            <button class="btn btn-primary btn-lg" id="btn-play-again">🎮 Зіграти ще раз</button>
            <button class="btn btn-secondary btn-lg" id="btn-go-stats">📊 Статистика</button>
            <button class="btn btn-ghost btn-lg" id="btn-go-home">🏠 На головну</button>
          </div>
        </div>
      </div>
    `;

    container.querySelector('#btn-play-again')?.addEventListener('click', () => startQuest(container, app, opts));
    container.querySelector('#btn-go-stats')?.addEventListener('click', () => app.navigate('stats'));
    container.querySelector('#btn-go-home')?.addEventListener('click', () => app.navigate('dashboard'));
  }

  renderCurrentRound();
}
