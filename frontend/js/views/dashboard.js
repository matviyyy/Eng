/**
 * Home Dashboard View — Hero Quest Launcher, Daily Goal Ring, Duo Challenge, Word of the Day.
 */

import { api } from '../api.js';
import { sfx, speakEnglish } from '../audio.js';
import { esc, highlightWord, masteryDotsHtml } from '../utils.js';

export async function renderDashboardView(container, app) {
  const stats = app.state.stats || (await api.getStats());
  const p = stats.profile || app.state.profile || {};
  const s = stats.summary || {};
  const today = p.today || {};
  const dailyGoal = Number(p.daily_goal || 15);
  const doneToday = Number(today.reviews_count || 0);
  const goalPct = Math.min(100, Math.round((doneToday / Math.max(1, dailyGoal)) * 100));
  const ringR = 52;
  const ringCirc = 2 * Math.PI * ringR;
  const ringOffset = ringCirc * (1 - goalPct / 100);
  const lvl = p.level_info || { level: 1, rank: 'Новачок', progress_pct: 0, current_level_xp: 0, next_level_xp: 120 };
  const wotd = stats.word_of_the_day;
  const duo = stats.duo_leaderboard || [];

  const greeting = (() => {
    const h = new Date().getHours();
    if (h < 6) return 'Доброї ночі';
    if (h < 12) return 'Доброго ранку';
    if (h < 18) return 'Доброго дня';
    return 'Доброго вечора';
  })();

  container.innerHTML = `
    <div class="hero-banner">
      <div>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-bottom:10px;">
          <span class="chip" style="background:rgba(255,255,255,0.16); color:#fff; border-color:rgba(255,255,255,0.24);">
            ${esc(p.avatar || '🦁')} ${esc(p.name || 'Гравець')} · Рівень ${lvl.level} (${esc(lvl.rank)})
          </span>
          <span class="chip" style="background:rgba(255,255,255,0.16); color:#fff; border-color:rgba(255,255,255,0.24);">
            🔥 Серія: ${p.streak_days || 0} дн.
          </span>
        </div>
        <h1>${greeting}, ${esc(p.name || 'друже')}!</h1>
        <p>
          ${s.due_count > 0
            ? `У тебе є <strong>${s.due_count}</strong> слів на повторення та <strong>${s.new_words}</strong> нових слів. Запускай єдину ігрову сесію, щоб прокачати пам'ять у всіх форматах!`
            : `Словник готовий до пригод! У базі <strong>${s.total_words}</strong> слів (засвоєно ${s.mastered_words}). Почни ігровий мікс або додай нові слова з 3 прикладами!`}
        </p>
        <div class="hero-actions">
          <button class="btn btn-hero-white" id="dash-play-smart">🎮 Почати ігрову сесію</button>
          ${s.due_count > 0 ? `<button class="btn btn-hero-glass" id="dash-play-due">🔄 Повторити (${s.due_count})</button>` : ''}
          <button class="btn btn-hero-glass" id="dash-add-word">✨ Додати слово</button>
        </div>
      </div>

      <div class="goal-ring-wrap" title="Денна ціль: ${doneToday} із ${dailyGoal} відповідей">
        <svg width="126" height="126" viewBox="0 0 126 126">
          <circle cx="63" cy="63" r="${ringR}" fill="none" stroke="rgba(255,255,255,0.2)" stroke-width="10" />
          <circle cx="63" cy="63" r="${ringR}" fill="none" stroke="${goalPct >= 100 ? '#34d399' : '#fbbf24'}" stroke-width="10"
            stroke-linecap="round" stroke-dasharray="${ringCirc.toFixed(1)}" stroke-dashoffset="${ringOffset.toFixed(1)}" />
        </svg>
        <div class="goal-ring-center">
          <div class="goal-ring-num">${doneToday}/${dailyGoal}</div>
          <div class="goal-ring-lbl">${goalPct >= 100 ? 'Ціль виконано! 🎉' : 'Денна ціль'}</div>
        </div>
      </div>
    </div>

    <div class="grid-4" style="margin-bottom:20px;">
      <div class="kpi-card">
        <div class="kpi-top"><span>До повторення</span><span>🔄</span></div>
        <div class="kpi-val" style="color:${s.due_count > 0 ? 'var(--rose)' : 'var(--emerald)'};">${s.due_count ?? 0}</div>
        <div class="kpi-sub">Інтервальний розклад SRS</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span>Засвоєно слів</span><span>🏆</span></div>
        <div class="kpi-val" style="color:var(--emerald);">${s.mastered_words ?? 0} <span style="font-size:15px; color:var(--text-muted);">/ ${s.total_words ?? 0}</span></div>
        <div class="kpi-sub">У процесі: ${(s.learning_words || 0) + (s.practiced_words || 0)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span>Точність відповідей</span><span>🎯</span></div>
        <div class="kpi-val" style="color:var(--sky);">${s.accuracy_pct ?? 0}%</div>
        <div class="kpi-sub">Всього відповідей: ${s.total_reviews ?? 0}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span>Прогрес рівня</span><span>✨</span></div>
        <div class="kpi-val" style="color:var(--amber);">Lvl ${lvl.level}</div>
        <div class="duo-bar-track" style="margin-top:4px;">
          <div class="duo-bar-fill" style="width:${lvl.progress_pct}%; background:linear-gradient(90deg, var(--amber), var(--accent));"></div>
        </div>
        <div class="kpi-sub">${lvl.current_level_xp} / ${lvl.next_level_xp} XP</div>
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:20px;">
      <!-- Word of the Day -->
      <div class="card">
        <div class="card-title">
          <span>🌅 Слово дня</span>
          ${wotd ? `<div style="display:flex; gap:6px; align-items:center;">${masteryDotsHtml(wotd.mastery_level)} <span class="chip">${esc(wotd.cefr)}</span></div>` : ''}
        </div>
        ${wotd ? `
          <div style="display:flex; align-items:center; justify-content:space-between; gap:12px;">
            <div>
              <div class="wotd-word">${esc(wotd.word)}</div>
              <div class="wotd-phonetic">${esc(wotd.phonetic || '')} ${wotd.part_of_speech ? `· ${esc(wotd.part_of_speech)}` : ''}</div>
              <div class="wotd-translation">${esc(wotd.translation)}</div>
            </div>
            <div style="display:flex; gap:6px;">
              <button class="btn btn-secondary btn-sm" id="wotd-speak">🔊</button>
              <button class="btn btn-primary btn-sm" id="wotd-practice">▶ Вчити</button>
            </div>
          </div>
          <div style="margin-top:12px;">
            ${(wotd.examples || []).slice(0, 3).map((ex, i) => `
              <div class="example-mini" style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                <div>
                  <div class="example-mini-en">${i + 1}. ${highlightWord(ex.en, wotd.word)}</div>
                  <div class="example-mini-uk">${esc(ex.uk)}</div>
                </div>
                <button class="icon-btn" data-wotd-ex="${i}" style="width:32px; height:32px; flex-shrink:0;" title="Озвучити приклад">🔊</button>
              </div>
            `).join('')}
          </div>
        ` : `<p style="color:var(--text-secondary);">Додай своє перше слово, щоб тут з'явилося Слово дня!</p>`}
      </div>

      <!-- Right Column: Quick Add + Duo Challenge -->
      <div style="display:flex; flex-direction:column; gap:18px;">
        <div class="card">
          <div class="card-title">
            <span>💑 Парний прогрес (Ти і твоя дівчина)</span>
            <button class="btn btn-ghost btn-sm" id="dash-switch-profile">⇄ Змінити гравця</button>
          </div>
          <div style="display:flex; flex-direction:column; gap:10px;">
            ${duo.map((pl, idx) => {
              const pct = Math.min(100, Math.round((pl.today_reviews / Math.max(1, pl.daily_goal)) * 100));
              return `
                <div class="duo-row ${pl.is_current ? 'current' : ''}">
                  <div class="duo-avatar" style="background:${esc(pl.accent_color)};">${esc(pl.avatar)}</div>
                  <div class="duo-info">
                    <div class="duo-name-line">
                      <span>${idx === 0 && pl.xp > 0 ? '👑 ' : ''}${esc(pl.name)}</span>
                      ${pl.is_current ? `<span class="chip chip-accent" style="padding:2px 7px; font-size:10.5px;">Зараз грає</span>` : ''}
                      <span style="margin-left:auto; font-size:12.5px; color:var(--amber);">✨ ${pl.xp} XP</span>
                    </div>
                    <div style="display:flex; gap:10px; font-size:12px; color:var(--text-secondary); margin-top:2px;">
                      <span>🔥 ${pl.streak_days} дн.</span>
                      <span>🏆 ${pl.mastered} засвоєно</span>
                      <span>Сьогодні: ${pl.today_reviews}/${pl.daily_goal}</span>
                    </div>
                    <div class="duo-bar-track">
                      <div class="duo-bar-fill" style="width:${pct}%; background:${esc(pl.accent_color)};"></div>
                    </div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <div class="card">
          <div class="card-title"><span>⚡ Швидко додати нове слово</span></div>
          <form id="dash-quick-add-form" style="display:flex; gap:10px;">
            <input class="input" id="dash-quick-input" placeholder="Слово (EN або UA)..." />
            <button class="btn btn-primary" type="submit">Підібрати →</button>
          </form>
          <p style="font-size:12.5px; color:var(--text-muted); margin-top:8px;">
            Автоматично запропонує варіанти написання, переклад, вимову та 3 речення-приклади.
          </p>
        </div>
      </div>
    </div>
  `;

  container.querySelector('#dash-play-smart')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('game', { autoStart: true, session_type: 'smart_mix', length: 'standard' });
  });
  container.querySelector('#dash-play-due')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('game', { autoStart: true, session_type: 'review_due', length: 'standard' });
  });
  container.querySelector('#dash-add-word')?.addEventListener('click', () => {
    sfx.click();
    app.navigate('add');
  });
  container.querySelector('#dash-switch-profile')?.addEventListener('click', () => app.openProfileModal());

  if (wotd) {
    container.querySelector('#wotd-speak')?.addEventListener('click', () => speakEnglish(wotd.word, { audioUrl: wotd.audio_url }));
    container.querySelector('#wotd-practice')?.addEventListener('click', () => {
      app.navigate('game', { autoStart: true, word_ids: [wotd.id], length: 'quick' });
    });
    container.querySelectorAll('[data-wotd-ex]').forEach((b) => {
      b.addEventListener('click', () => speakEnglish(wotd.examples[Number(b.dataset.wotdEx)]?.en));
    });
  }

  container.querySelector('#dash-quick-add-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const q = container.querySelector('#dash-quick-input').value.trim();
    app.navigate('add', { initialQuery: q });
  });
}
