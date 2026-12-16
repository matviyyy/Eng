/**
 * Home Dashboard View ("Головна") — Editorial SaaS Light & Dark Design.
 * - Clean greeting header (+ instant Resume Game button if a session is paused)
 * - 4 equal KPI cards: Щоденна ціль, Інтервальне повторення, Точність відповідей, Слово дня
 * - 2-column split:
 *     Left:  План на сьогодні (4 structured daily tasks with progress bars & actions)
 *     Right: Прогрес на різних профілях (Duo switcher) + Ваш статус та досягнення
 */

import { api } from '../api.js';
import { sfx, speakEnglish } from '../audio.js';
import { esc, highlightWord, masteryDotsHtml } from '../utils.js';
import { openVideoPronunciationModal } from '../video_modal.js';

function pluralDaysUk(n) {
  const num = Number(n || 0);
  const mod10 = num % 10;
  const mod100 = num % 100;
  if (mod10 === 1 && mod100 !== 11) return `${num} день`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${num} дні`;
  return `${num} днів`;
}

function pluralWordsUk(n) {
  const num = Number(n || 0);
  const mod10 = num % 10;
  const mod100 = num % 100;
  if (mod10 === 1 && mod100 !== 11) return `${num} слово`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${num} слова`;
  return `${num} слів`;
}

export async function renderDashboardView(container, app) {
  const stats = app.state.stats || (await api.getStats());
  const p = stats.profile || app.state.profile || {};
  const s = stats.summary || {};
  const today = p.today || {};
  const dailyGoal = Number(p.daily_goal || 15);
  const dailyNewLimit = Number(p.daily_new_limit || 10);
  const doneToday = Number(today.reviews_count || 0);
  const newToday = Number(today.new_words_learned || 0);
  const sessionsToday = Number(today.sessions_completed || 0);
  const goalPct = Math.min(100, Math.round((doneToday / Math.max(1, dailyGoal)) * 100));

  const dueCount = Number(s.due_count || 0);
  const learnedWords = Number(s.learned_words || 0);
  const totalWords = Number(s.total_words || 0);
  const weeklyAcc = Number(s.weekly_accuracy_pct || 0);
  const overallAcc = Number(s.accuracy_pct || 0);
  const displayAcc = weeklyAcc > 0 ? weeklyAcc : overallAcc;
  const accSubtitle = weeklyAcc > 0 ? 'Середній показник за останні 7 днів' : 'Загальний середній показник';

  const lvl = p.level_info || { level: 1, rank: 'Новачок', progress_pct: 0, current_level_xp: 0, next_level_xp: 120 };
  const wotd = stats.word_of_the_day;
  const duo = stats.duo_leaderboard || [];
  const achievements = stats.achievements || [];
  const unlockedAch = achievements.filter((a) => a.unlocked);
  const hasPausedGame = Boolean(app.state.activeGame?.rounds?.length && app.state.activeGame.index < app.state.activeGame.rounds.length);
  const hasPausedGrammar = Boolean(
    app.state.activeGrammar?.drillItems?.length
    && Number(app.state.activeGrammar.drillIdx || 0) < app.state.activeGrammar.drillItems.length
  );

  // Today's plan progress calculations
  const reviewTotalToday = doneToday + dueCount;
  const reviewTaskPct = dueCount === 0
    ? (doneToday > 0 || learnedWords === 0 ? 100 : 0)
    : Math.min(100, Math.round((doneToday / Math.max(1, reviewTotalToday)) * 100));
  const reviewDone = dueCount === 0 && doneToday > 0;

  const newTaskPct = Math.min(100, Math.round((newToday / Math.max(1, dailyNewLimit)) * 100));
  const newDone = newToday >= dailyNewLimit;

  const arenaTarget = 2;
  const arenaTaskPct = Math.min(100, Math.round((sessionsToday / arenaTarget) * 100));
  const arenaDone = sessionsToday >= arenaTarget;

  const audioDone = sessionsToday >= 1 && doneToday >= dailyGoal;
  const audioTaskPct = audioDone ? 100 : Math.min(100, Math.round((sessionsToday / 2) * 50));

  const overallPlanPct = Math.round((reviewTaskPct + newTaskPct + arenaTaskPct) / 3);

  // Accuracy badge styling
  let accBadgeClass = 'chip';
  let accBadgeText = 'Почни гру';
  if (displayAcc >= 85) {
    accBadgeClass = 'chip-emerald';
    accBadgeText = 'Висока точність';
  } else if (displayAcc >= 65) {
    accBadgeClass = 'chip-sky';
    accBadgeText = 'Хороший темп';
  } else if (displayAcc > 0) {
    accBadgeClass = 'chip-amber';
    accBadgeText = 'Є куди рости';
  }

  // First example snippet for Word of the Day
  const wotdFirstEx = wotd?.examples?.[0]?.en || '';

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Вітаємо, ${esc(p.name || 'друже')}!</h1>
        <p class="page-subtitle">Ваш навчальний план, щоденні завдання та швидкі тренування</p>
      </div>
      <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
        ${hasPausedGame ? `
          <button class="btn btn-primary" id="dash-resume-game">
            ▶ Продовжити гру (${app.state.activeGame.index + 1}/${app.state.activeGame.rounds.length})
          </button>
        ` : ''}
        ${hasPausedGrammar ? `
          <button class="btn btn-emerald" id="dash-resume-grammar">
            ▶ Продовжити граматику (${Number(app.state.activeGrammar.drillIdx || 0) + 1}/${app.state.activeGrammar.drillItems.length})
          </button>
        ` : ''}
      </div>
    </div>

    <!-- Top 4 KPI Cards -->
    <div class="grid-4" style="margin-bottom:20px;">
      <!-- 1. Daily Goal -->
      <div class="kpi-card">
        <div class="kpi-top">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5" fill="var(--accent)"/></svg>
          <span>Щоденна ціль</span>
        </div>
        <div class="kpi-val-row">
          <div class="kpi-val">${doneToday} <span class="kpi-val-unit">/ ${dailyGoal} відп.</span></div>
          <span class="chip ${goalPct >= 80 ? 'chip-emerald' : goalPct > 0 ? 'chip-accent' : ''}">${goalPct}% виконано</span>
        </div>
        <div class="prog-track" style="margin:4px 0 6px;">
          <div class="prog-fill" style="width:${goalPct}%;"></div>
        </div>
        <div class="kpi-sub" style="margin-top:auto; padding-top:6px; border-top:1px solid var(--border);">
          Сьогоднішній стрік: <span style="white-space:nowrap;"><strong style="color:var(--text);">${pluralDaysUk(p.streak_days || 0)}</strong> 🔥</span>
        </div>
      </div>

      <!-- 2. Spaced Repetition -->
      <div class="kpi-card">
        <div class="kpi-top">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--text-secondary)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg>
          <span>Інтервальне повторення</span>
        </div>
        <div class="kpi-val-row">
          <div class="kpi-val">${dueCount} <span class="kpi-val-unit">${dueCount === 1 ? 'слово' : (dueCount >= 2 && dueCount <= 4 ? 'слова' : 'слів')}</span></div>
          <span class="chip ${dueCount > 0 ? 'chip-amber' : 'chip-emerald'}">${dueCount > 0 ? 'Потребують повторення' : 'Все повторено'}</span>
        </div>
        <div class="kpi-sub">${dueCount > 0 ? 'Рекомендовано повторити сьогодні' : (learnedWords > 0 ? 'Графік повторень виконано' : 'Вивчи перші слова на Арені')}</div>
        <button class="btn btn-secondary btn-block btn-sm" id="dash-kpi-review" style="margin-top:auto; padding:8px 12px;">
          ${dueCount > 0 ? 'Повторити зараз' : (learnedWords > 0 ? 'Перейти до повторення' : 'Вивчити перші слова')}
        </button>
      </div>

      <!-- 3. Accuracy -->
      <div class="kpi-card">
        <div class="kpi-top">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="m9 12 2 2 4-4"/></svg>
          <span>Точність відповідей</span>
        </div>
        <div class="kpi-val-row">
          <div class="kpi-val">${displayAcc}% <span class="kpi-val-unit">точність</span></div>
          <span class="chip ${accBadgeClass}">${accBadgeText}</span>
        </div>
        <div class="kpi-sub">${accSubtitle}</div>
        <button class="btn btn-primary btn-block btn-sm" id="dash-kpi-stats" style="margin-top:auto; padding:8px 12px;">
          Дивитись аналітику →
        </button>
      </div>

      <!-- 4. Word of the Day -->
      <div class="kpi-card">
        <div class="kpi-top">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
          <span>Слово дня</span>
        </div>
        ${wotd ? `
          <div style="display:flex; align-items:center; justify-content:space-between; gap:6px;">
            <div style="display:flex; align-items:center; gap:4px; min-width:0;">
              <span style="font-size:17.5px; font-weight:800; color:var(--text); letter-spacing:-0.02em; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${esc(wotd.word)}</span>
              <button class="icon-btn" id="wotd-speak" style="width:24px; height:24px; font-size:12px; border:none; background:transparent; flex-shrink:0;" title="Озвучити">🔊</button>
            </div>
            <span class="chip chip-accent" style="padding:2px 7px; font-size:10.5px;">${esc(wotd.cefr || 'B1')}</span>
          </div>
          <div style="font-size:13px; color:var(--text-secondary); font-weight:500;">${esc(wotd.translation)}</div>
          ${wotdFirstEx ? `
            <div style="font-size:12px; color:var(--text-muted); line-height:1.4; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;">
              ${esc(wotdFirstEx)}
            </div>
          ` : ''}
          <div style="margin-top:auto; display:flex; align-items:center; justify-content:space-between; gap:8px; padding-top:4px;">
            <button id="wotd-examples-btn" style="font-size:12.5px; font-weight:600; color:var(--accent);">+ Приклади (${(wotd.examples || []).length})</button>
            <button id="wotd-practice" style="font-size:12.5px; font-weight:600; color:var(--text-secondary);">Вчити →</button>
          </div>
        ` : `
          <div class="kpi-sub" style="margin-top:6px;">Додай своє перше слово, щоб тут з'явилося Слово дня!</div>
          <button class="btn btn-secondary btn-block btn-sm" id="wotd-add-first" style="margin-top:auto;">+ Додати у словник</button>
        `}
      </div>
    </div>

    <!-- Main Split: Today's Plan (Left) + Profiles & Achievements (Right) -->
    <div class="grid-split">
      <!-- Left: Plan for Today -->
      <div class="card">
        <div style="margin-bottom:4px;">
          <h2 style="font-size:17px; font-weight:700; color:var(--text);">План на сьогодні</h2>
          <p style="font-size:12.5px; color:var(--text-muted); margin-top:2px;">Сьогоднішні завдання</p>
        </div>

        <!-- Task 1: Review Due Words -->
        <div class="plan-task-row">
          <div class="plan-task-top">
            <div class="plan-task-left">
              <div class="plan-check ${reviewDone ? 'done' : ''}">${reviewDone ? '✓' : '✓'}</div>
              <div>
                <div class="plan-task-title">Повторення слів</div>
                <div class="plan-task-sub">
                  ${dueCount > 0 ? `${doneToday} / ${reviewTotalToday} слів (залишилось ${dueCount})` : (learnedWords > 0 ? 'Усі заплановані повторення виконано' : 'Спершу вивчи кілька нових слів')}
                </div>
              </div>
            </div>
            <div class="plan-task-actions">
              <span class="chip ${reviewDone ? 'chip-emerald' : dueCount > 0 ? 'chip-amber' : ''}">
                ${reviewDone ? 'Виконано' : dueCount > 0 ? 'Потрібно зробити' : 'Актуально'}
              </span>
              <button class="btn ${dueCount > 0 ? 'btn-primary' : 'btn-secondary'} btn-sm" id="plan-review-btn">
                ${dueCount > 0 ? 'Почати' : 'Повторити'}
              </button>
            </div>
          </div>
          <div class="prog-track" style="margin-left:30px; width:calc(100% - 30px);">
            <div class="prog-fill" style="width:${reviewTaskPct}%;"></div>
          </div>
        </div>

        <!-- Task 2: Learn New Words -->
        <div class="plan-task-row">
          <div class="plan-task-top">
            <div class="plan-task-left">
              <div class="plan-check ${newDone ? 'done' : ''}">✓</div>
              <div>
                <div class="plan-task-title">Вивчити нові слова</div>
                <div class="plan-task-sub">${newToday} / ${dailyNewLimit} слів · у черзі ще ${s.new_words ?? 0}</div>
              </div>
            </div>
            <div class="plan-task-actions">
              <span class="chip ${newDone ? 'chip-emerald' : newToday > 0 ? 'chip-sky' : ''}">
                ${newDone ? 'Виконано' : newToday > 0 ? 'Продовжити' : 'Заплановано'}
              </span>
              <button class="btn btn-secondary btn-sm" id="plan-new-btn">Вчити</button>
            </div>
          </div>
          <div class="prog-track" style="margin-left:30px; width:calc(100% - 30px);">
            <div class="prog-fill" style="width:${newTaskPct}%;"></div>
          </div>
        </div>

        <!-- Task 3: Play on Arena -->
        <div class="plan-task-row">
          <div class="plan-task-top">
            <div class="plan-task-left">
              <div class="plan-check ${arenaDone ? 'done' : ''}">✓</div>
              <div>
                <div class="plan-task-title">Зіграти на Ігровій арені</div>
                <div class="plan-task-sub">Зіграти ${arenaTarget} ігрові сесії у різних форматах</div>
              </div>
            </div>
            <div class="plan-task-actions">
              <span style="font-size:12px; color:var(--text-muted); font-weight:500;">${sessionsToday} / ${arenaTarget} зіграно</span>
              <button class="btn ${hasPausedGame ? 'btn-primary' : 'btn-secondary'} btn-sm" id="plan-arena-btn">
                ${hasPausedGame ? 'Продовжити' : 'Грати'}
              </button>
            </div>
          </div>
          <div class="prog-track" style="margin-left:30px; width:calc(100% - 30px);">
            <div class="prog-fill" style="width:${arenaTaskPct}%;"></div>
          </div>
        </div>

        <!-- Task 4: Audio Training -->
        <div class="plan-task-row">
          <div class="plan-task-top">
            <div class="plan-task-left">
              <div class="plan-check ${audioDone ? 'done' : ''}">✓</div>
              <div>
                <div class="plan-task-title">Аудіо-тренування</div>
                <div class="plan-task-sub">Сприйняття слів на слух · вільна практика</div>
              </div>
            </div>
            <div class="plan-task-actions">
              <span class="chip">${audioDone ? 'Виконано' : 'Вільна практика'}</span>
              <button class="btn btn-secondary btn-sm" id="plan-audio-btn">Слухати</button>
            </div>
          </div>
          <div class="prog-track" style="margin-left:30px; width:calc(100% - 30px);">
            <div class="prog-fill" style="width:${audioTaskPct}%;"></div>
          </div>
        </div>

        <div style="margin-top:14px; padding-top:12px; border-top:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; font-size:12.5px; color:var(--text-muted);">
          <span>Загальний прогрес за сьогодні: <strong style="color:var(--text);">${overallPlanPct}%</strong></span>
          <button id="plan-quick-add" style="font-size:12.5px; font-weight:600; color:var(--accent);">+ Додати нове слово</button>
        </div>
      </div>

      <!-- Right Column: Profiles + Status & Achievements -->
      <div style="display:flex; flex-direction:column; gap:16px;">
        <!-- Multi-Profile Progress Card -->
        <div class="card">
          <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:10px; margin-bottom:10px;">
            <div>
              <h2 style="font-size:16px; font-weight:700; color:var(--text);">Прогрес на різних профілях</h2>
              <p style="font-size:12.5px; color:var(--text-muted); margin-top:2px;">Активність на ${duo.length} ${duo.length === 1 ? 'профілі' : 'профілях'}</p>
            </div>
            <button class="btn btn-ghost btn-sm" id="dash-manage-profiles" style="padding:4px 9px; font-size:12px;">Керувати</button>
          </div>

          <div>
            ${duo.map((pl) => {
              const pTotal = Math.max(1, pl.total_words || totalWords || 1);
              const pLearned = Number(pl.learned_words || 0);
              const pPct = Math.min(100, Math.round((pLearned / pTotal) * 100));
              const accent = pl.accent_color || '#5b4ee6';
              return `
                <div class="profile-progress-row">
                  <div class="duo-avatar" style="background:${esc(accent)}22; color:var(--text); border:1.5px solid ${esc(accent)}55;">${esc(pl.avatar || '🦁')}</div>
                  <div style="flex:1; min-width:0;">
                    <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
                      <div style="min-width:0;">
                        <div style="font-weight:700; font-size:14px; color:var(--text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${esc(pl.name)}</div>
                        <div style="display:flex; align-items:center; gap:6px; margin-top:3px;">
                          <span style="background:var(--accent); color:#fff; font-size:10px; font-weight:700; padding:1px 6px; border-radius:5px;">Lvl ${pl.level || 1}</span>
                          <span style="font-size:12px; color:var(--text-secondary);">${esc(pl.rank || 'Новачок')}</span>
                        </div>
                      </div>
                      ${pl.is_current
                        ? `<span class="chip chip-accent" style="font-size:11px; padding:3px 9px;">Активний</span>`
                        : `<button class="btn btn-secondary btn-sm" data-switch-prof="${pl.id}">Перейти</button>`}
                    </div>
                    <div style="display:flex; align-items:center; gap:8px; margin-top:8px;">
                      <div class="prog-track" style="flex:1;">
                        <div class="prog-fill" style="width:${pPct}%;"></div>
                      </div>
                      <span style="font-size:11.5px; font-weight:600; color:var(--text-secondary); min-width:30px; text-align:right;">${pPct}%</span>
                    </div>
                    <div style="font-size:11.5px; color:var(--text-muted); margin-top:5px;">
                      ${pluralWordsUk(pLearned)} · Рівень ${pl.level || 1} · ${pl.streak_days || 0}-й день
                    </div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- Status & Achievements Card -->
        <div class="card">
          <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px;">
            <div>
              <h2 style="font-size:16px; font-weight:700; color:var(--text);">Ваш статус та досягнення</h2>
              <p style="font-size:12.5px; color:var(--text-muted); margin-top:2px;">Ваші досягнення (${unlockedAch.length} / ${achievements.length})</p>
            </div>
            <button id="dash-all-ach" style="font-size:12.5px; font-weight:600; color:var(--accent);">Усі →</button>
          </div>

          <div style="display:flex; align-items:center; justify-content:space-between; font-size:13px; margin-bottom:6px;">
            <span style="font-weight:600; color:var(--text);">Рівень ${lvl.level} · ${esc(lvl.rank)}</span>
            <span style="font-size:12px; color:var(--text-muted);">${lvl.current_level_xp} / ${lvl.next_level_xp} XP · ⚡ ${p.sparks ?? 0}</span>
          </div>
          <div class="prog-track" style="margin-bottom:14px;">
            <div class="prog-fill" style="width:${lvl.progress_pct}%;"></div>
          </div>

          <div style="display:flex; flex-wrap:wrap; gap:7px;">
            ${(unlockedAch.length > 0 ? unlockedAch.slice(0, 4) : achievements.slice(0, 3)).map((a) => `
              <span class="chip ${a.unlocked ? 'chip-amber' : ''}" title="${esc(a.desc)}">
                ${a.icon} ${esc(a.title)}
              </span>
            `).join('')}
          </div>
        </div>
      </div>
    </div>

    <!-- Weak-Spot Radar & CEFR Level Profile -->
    ${(() => {
      const radar = app.state.radar || { latest_cefr: null, spots: [] };
      const lc = radar.latest_cefr;
      const spots = radar.spots || [];
      return `
        <div class="card" style="margin-top:20px;">
          <div style="display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:14px;">
            <div>
              <h2 style="font-size:16.5px; font-weight:700; color:var(--text);">🎯 Радар слабких місць та твій рівень CEFR</h2>
              <p style="font-size:12.5px; color:var(--text-secondary); margin-top:2px;">
                ${lc
                  ? `Останній тест: <strong>${esc(lc.overall_cefr)}</strong> (~${Number(lc.estimated_vocab_size || 0).toLocaleString('uk-UA')} слів · Словник ${esc(lc.vocab_cefr)} · Граматика ${esc(lc.grammar_cefr)} · Аудіювання ${esc(lc.listening_cefr)})`
                  : 'Пройди 5-хвилинний діагностичний тест рівня, щоб побачити свій профіль по Словнику, Граматиці й Аудіюванню!'}
              </p>
            </div>
            <button class="btn btn-primary btn-sm" id="dash-open-cefr">
              ${lc ? `📊 Рівень ${esc(lc.overall_cefr)} · Перескласти` : '📊 Тест рівня CEFR (5 хв)'}
            </button>
          </div>

          <div class="grid-3">
            ${spots.map((sp, i) => `
              <div class="radar-spot-card" style="border-left:3px solid var(--${esc(sp.color || 'accent')});">
                <div style="font-weight:700; font-size:14px; margin-bottom:4px;">${esc(sp.icon)} ${esc(sp.title)}</div>
                <div style="font-size:12.5px; color:var(--text-secondary); line-height:1.45; margin-bottom:10px; flex:1;">${esc(sp.detail)}</div>
                <button class="btn btn-secondary btn-sm" data-radar-idx="${i}" style="align-self:flex-start;">${esc(sp.cta)}</button>
              </div>
            `).join('')}
          </div>
        </div>
      `;
    })()}
  `;

  // Event bindings
  container.querySelector('#dash-resume-game')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('game');
  });

  container.querySelector('#dash-resume-grammar')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('grammar');
  });

  container.querySelector('#dash-kpi-review')?.addEventListener('click', () => {
    sfx.click();
    if (learnedWords > 0) {
      app.navigate('game', { autoStart: true, session_type: 'review_due', length: 'standard' });
    } else {
      app.navigate('game', { showMenu: true });
    }
  });

  container.querySelector('#dash-kpi-stats')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('stats');
  });

  container.querySelector('#plan-review-btn')?.addEventListener('click', () => {
    sfx.click();
    if (learnedWords > 0) {
      app.navigate('game', { autoStart: true, session_type: 'review_due', length: 'standard' });
    } else {
      app.navigate('game', { showMenu: true });
    }
  });

  container.querySelector('#plan-new-btn')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('game', { showMenu: true });
  });

  container.querySelector('#plan-arena-btn')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('game');
  });

  container.querySelector('#plan-audio-btn')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('game', {
      autoStart: true,
      session_type: 'weak_words',
      affects_progress: false,
      enabled_modes: ['audio_radar'],
      length: 'quick',
    });
  });

  container.querySelector('#plan-quick-add')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('add');
  });

  container.querySelector('#dash-manage-profiles')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('settings');
  });

  container.querySelector('#dash-all-ach')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('stats');
  });

  container.querySelector('#dash-open-cefr')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('depth', { tab: 'placement' });
  });

  const radarSpots = app.state.radar?.spots || [];
  container.querySelectorAll('[data-radar-idx]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const sp = radarSpots[Number(btn.dataset.radarIdx)];
      if (!sp) return;
      sfx.click();
      app.navigate(sp.route || 'depth', sp.params || {});
    });
  });

  container.querySelectorAll('[data-switch-prof]').forEach((btn) => {
    btn.addEventListener('click', () => {
      sfx.click();
      app.switchProfile(Number(btn.dataset.switchProf));
    });
  });

  if (wotd) {
    container.querySelector('#wotd-speak')?.addEventListener('click', () => {
      speakEnglish(wotd.word, { audioUrl: wotd.audio_url });
    });
    container.querySelector('#wotd-practice')?.addEventListener('click', () => {
      sfx.click();
      app.navigate('game', { autoStart: true, word_ids: [wotd.id], length: 'quick' });
    });
    container.querySelector('#wotd-examples-btn')?.addEventListener('click', () => {
      sfx.click();
      app.openModal(`
        <div class="modal-header">
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
            <h2>${esc(wotd.word)}</h2>
            <span class="chip chip-accent">${esc(wotd.cefr || 'B1')}</span>
            ${masteryDotsHtml(wotd.mastery_level)}
          </div>
          <button class="icon-btn" id="wotd-m-close">✕</button>
        </div>
        <div style="margin-bottom:14px;">
          <div style="font-size:13px; color:var(--text-muted);">${esc(wotd.phonetic || '')} ${wotd.part_of_speech ? `· ${esc(wotd.part_of_speech)}` : ''}</div>
          <div style="font-size:17px; font-weight:700; color:var(--text); margin-top:4px;">${esc(wotd.translation)}</div>
        </div>
        <div style="display:flex; flex-direction:column; gap:8px; margin-bottom:18px;">
          ${(wotd.examples || []).map((ex, i) => `
            <div class="example-mini" style="display:flex; justify-content:space-between; align-items:center; gap:10px;">
              <div>
                <div class="example-mini-en">${i + 1}. ${highlightWord(ex.en, wotd.word)}</div>
                <div class="example-mini-uk">${esc(ex.uk)}</div>
              </div>
              <button class="icon-btn" data-m-speak="${i}" style="flex-shrink:0;" title="Озвучити приклад">🔊</button>
            </div>
          `).join('')}
        </div>
        <div style="display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap;">
          <div style="display:flex; gap:8px;">
            <button class="btn btn-secondary" id="wotd-m-speak">🔊 Озвучити</button>
            <button class="btn btn-secondary" id="wotd-m-video">🎬 Відео з носієм</button>
          </div>
          <button class="btn btn-primary" id="wotd-m-play">▶ Тренувати це слово</button>
        </div>
      `, (m) => {
        m.querySelector('#wotd-m-close')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#wotd-m-speak')?.addEventListener('click', () => speakEnglish(wotd.word, { audioUrl: wotd.audio_url }));
        m.querySelector('#wotd-m-video')?.addEventListener('click', () => openVideoPronunciationModal(wotd.word, app));
        m.querySelector('#wotd-m-play')?.addEventListener('click', () => {
          app.closeModal();
          app.navigate('game', { autoStart: true, word_ids: [wotd.id], length: 'quick' });
        });
        m.querySelectorAll('[data-m-speak]').forEach((b) => {
          b.addEventListener('click', () => speakEnglish(wotd.examples[Number(b.dataset.mSpeak)]?.en));
        });
      });
    });
  } else {
    container.querySelector('#wotd-add-first')?.addEventListener('click', () => app.navigate('add'));
  }
}
