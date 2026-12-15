/**
 * Deep Analytics & Mastery Hub ("Статистика"):
 * - KPI overview + RPG Level progress
 * - 84-day GitHub-style Activity Heatmap
 * - 14-day SVG Progress Bar Chart with Daily Goal reference line
 * - Mastery Distribution Donut Chart & CEFR breakdown
 * - 7 Unified Game Modes Skill Performance breakdown
 * - Duo Leaderboard, Difficult Words Clinic, Session History & 16 Achievements!
 */

import { api } from '../api.js';
import { esc, GAME_MODE_NAMES } from '../utils.js';

function pluralRoundsUk(n) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} раунд`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} раунди`;
  return `${n} раундів`;
}

export async function renderStatsView(container, app) {
  const stats = await api.getStats();
  app.state.stats = stats;
  const p = stats.profile || {};
  const s = stats.summary || {};
  const lvl = p.level_info || { level: 1, rank: 'Новачок', progress_pct: 0, xp: 0 };

  // Build 14-day SVG chart
  const daily14 = stats.daily_14 || [];
  const goal = Number(p.daily_goal || 15);
  const maxVal = Math.max(goal + 4, ...daily14.map((d) => d.reviews), 10);
  const chartW = 540;
  const chartH = 180;
  const barW = 24;
  const gap = (chartW - 24) / Math.max(1, daily14.length);
  const goalY = chartH - 28 - (goal / maxVal) * (chartH - 42);

  const barsSvg = daily14.map((d, i) => {
    const h = Math.max(3, (d.reviews / maxVal) * (chartH - 42));
    const x = 14 + i * gap + (gap - barW) / 2;
    const y = chartH - 28 - h;
    const hitGoal = d.reviews >= goal;
    return `
      <g>
        <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW}" height="${h.toFixed(1)}" rx="6"
          fill="${hitGoal ? '#10b981' : 'var(--accent)'}" opacity="${d.reviews ? 0.92 : 0.2}">
          <title>${d.date}: ${d.reviews} відповідей · точність ${d.accuracy}% · +${d.xp} XP</title>
        </rect>
        <text x="${(x + barW / 2).toFixed(1)}" y="${chartH - 8}" text-anchor="middle" font-size="10" fill="var(--text-muted)">${d.label}</text>
      </g>
    `;
  }).join('');

  // Build Mastery Donut SVG
  const mDist = stats.mastery_distribution || [];
  const totalW = Math.max(1, s.total_words || 0);
  let cumPct = 0;
  const rDonut = 56;
  const circ = 2 * Math.PI * rDonut;
  const donutSegs = mDist.filter((m) => m.count > 0).map((m) => {
    const pct = m.count / totalW;
    const segLen = pct * circ;
    const offset = circ * (1 - cumPct);
    cumPct += pct;
    return `<circle cx="72" cy="72" r="${rDonut}" fill="none" stroke="${m.color}" stroke-width="18"
      stroke-dasharray="${segLen.toFixed(2)} ${(circ - segLen).toFixed(2)}" stroke-dashoffset="${offset.toFixed(2)}">
      <title>${m.label}: ${m.count}</title>
    </circle>`;
  }).join('');

  // Build 12-week (84 days) heatmap columns
  const heatmap = stats.heatmap || [];
  let heatColsHtml = '';
  for (let c = 0; c < 12; c++) {
    const slice = heatmap.slice(c * 7, c * 7 + 7);
    heatColsHtml += `<div class="heat-col">${slice.map((cell) => `
      <div class="heat-cell l${cell.level}" title="${cell.date}: ${cell.reviews} відповідей, +${cell.xp} XP"></div>
    `).join('')}</div>`;
  }

  const unlockedCount = (stats.achievements || []).filter((a) => a.unlocked).length;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">📊 Статистика та Аналітика</h1>
        <p class="page-subtitle">Профіль: ${esc(p.avatar)} <strong>${esc(p.name)}</strong> · Рівень ${lvl.level} (${esc(lvl.rank)}) · ${s.total_study_minutes} хв навчання</p>
      </div>
      ${(stats.weak_words || []).length > 0 ? `<button class="btn btn-primary" id="st-train-weak">🩺 Тренувати складні слова (${stats.weak_words.length})</button>` : ''}
    </div>

    <div class="grid-4" style="margin-bottom:20px;">
      <div class="kpi-card">
        <div class="kpi-top"><span>Серія днів</span><span>🔥</span></div>
        <div class="kpi-val" style="color:var(--amber);">${p.streak_days || 0} дн.</div>
        <div class="kpi-sub">Рекорд: ${p.best_streak || 0} дн.</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span>Загальний словник</span><span>📚</span></div>
        <div class="kpi-val">${s.total_words || 0}</div>
        <div class="kpi-sub">Засвоєно: ${s.mastered_words || 0} (${Math.round(((s.mastered_words || 0) / totalW) * 100)}%)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span>Середня точність</span><span>🎯</span></div>
        <div class="kpi-val" style="color:var(--emerald);">${s.accuracy_pct || 0}%</div>
        <div class="kpi-sub">Сер. швидкість: ${s.avg_response_ms ? `${(s.avg_response_ms / 1000).toFixed(1)} с` : '—'}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span>Загальний досвід</span><span>✨</span></div>
        <div class="kpi-val" style="color:var(--accent);">${(p.xp || 0).toLocaleString('uk-UA')} XP</div>
        <div class="kpi-sub">Досягнень: ${unlockedCount} / ${(stats.achievements || []).length}</div>
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:20px;">
      <!-- 14-Day Activity Chart -->
      <div class="card">
        <div class="card-title">
          <span>📈 Активність за останні 14 днів</span>
          <span class="chip chip-emerald">Ціль: ${goal}/день</span>
        </div>
        <svg viewBox="0 0 ${chartW} ${chartH}" style="width:100%; height:auto; display:block;">
          <line x1="10" y1="${goalY.toFixed(1)}" x2="${chartW - 10}" y2="${goalY.toFixed(1)}" stroke="#10b981" stroke-dasharray="5 5" stroke-width="1.3" opacity="0.7" />
          ${barsSvg}
        </svg>
      </div>

      <!-- Mastery Donut + CEFR -->
      <div class="card">
        <div class="card-title"><span>🧠 Розподіл рівня знання слів</span></div>
        <div style="display:flex; align-items:center; gap:24px; flex-wrap:wrap;">
          <div style="position:relative; width:144px; height:144px; flex-shrink:0;">
            <svg width="144" height="144" viewBox="0 0 144 144" style="transform:rotate(-90deg);">
              <circle cx="72" cy="72" r="${rDonut}" fill="none" stroke="var(--bg-input)" stroke-width="18" />
              ${donutSegs}
            </svg>
            <div style="position:absolute; inset:0; display:grid; place-items:center; text-align:center;">
              <div>
                <div style="font-size:22px; font-weight:800;">${s.learned_words || 0}</div>
                <div style="font-size:11px; color:var(--text-muted);">у процесі+</div>
              </div>
            </div>
          </div>
          <div style="flex:1; min-width:170px; display:flex; flex-direction:column; gap:7px;">
            ${mDist.map((m) => `
              <div style="display:flex; align-items:center; justify-content:space-between; font-size:13px;">
                <span style="display:flex; align-items:center; gap:8px;">
                  <span style="width:10px; height:10px; border-radius:50%; background:${m.color};"></span>
                  ${esc(m.label)}
                </span>
                <strong>${m.count}</strong>
              </div>
            `).join('')}
          </div>
        </div>
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:20px;">
      <!-- 84-day Heatmap -->
      <div class="card">
        <div class="card-title">
          <span>🗓️ Теплова карта навчання (12 тижнів)</span>
          <span style="font-size:11.5px; color:var(--text-muted); white-space:nowrap; flex-shrink:0;">Менше ▢ 🟩 Більше</span>
        </div>
        <div class="heatmap-grid">${heatColsHtml}</div>
      </div>

      <!-- Game Format Skill Breakdown -->
      <div class="card">
        <div class="card-title"><span>🎮 Результативність по ігрових форматах</span></div>
        ${(stats.game_modes || []).length === 0
          ? `<p style="color:var(--text-secondary); font-size:13.5px;">Зіграй першу сесію на Арені, щоб побачити свою точність у кожному ігровому форматі!</p>`
          : (stats.game_modes || []).map((gm) => {
              const meta = GAME_MODE_NAMES[gm.mode] || { icon: '🎮', title: gm.mode };
              return `
                <div class="skill-bar-row">
                  <div class="skill-bar-top">
                    <span>${meta.icon} <strong>${esc(meta.title)}</strong> (${pluralRoundsUk(gm.total)})</span>
                    <span style="color:var(--emerald); font-weight:700;">${gm.accuracy}% · ${(gm.avg_ms / 1000).toFixed(1)}с</span>
                  </div>
                  <div class="skill-track"><div class="skill-fill" style="width:${gm.accuracy}%"></div></div>
                </div>
              `;
            }).join('')}
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:20px;">
      <!-- Duo Comparison -->
      <div class="card">
        <div class="card-title"><span>💑 Порівняння профілів за тиждень</span></div>
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${(stats.duo_leaderboard || []).map((pl, idx) => `
            <div class="duo-row ${pl.is_current ? 'current' : ''}">
              <div class="duo-avatar" style="background:${esc(pl.accent_color)};">${esc(pl.avatar)}</div>
              <div class="duo-info">
                <div class="duo-name-line">
                  <span>${idx === 0 && pl.xp > 0 ? '👑 ' : ''}${esc(pl.name)}</span>
                  <span style="margin-left:auto; color:var(--amber); font-size:13px;">+${pl.weekly_xp} XP за 7 дн.</span>
                </div>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">
                  Рівень ${pl.level} · 🔥 ${pl.streak_days} дн. · 🏆 ${pl.mastered} засвоєно · ${pl.weekly_reviews} відповідей/тижд.
                </div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>

      <!-- Difficult Words Clinic -->
      <div class="card">
        <div class="card-title"><span>🩺 Складні слова (варто повторити)</span></div>
        ${(stats.weak_words || []).length === 0
          ? `<p style="color:var(--text-secondary); font-size:13.5px;">Поки що немає проблемних слів — чудова пам'ять! 🎉</p>`
          : `<div style="display:flex; flex-direction:column; gap:8px;">
              ${stats.weak_words.slice(0, 6).map((w) => `
                <div class="duo-row" style="padding:9px 12px;">
                  <div style="flex:1;">
                    <strong>${esc(w.word)}</strong> — <span style="color:var(--text-secondary);">${esc(w.translation)}</span>
                  </div>
                  <span class="chip chip-rose">${w.accuracy}% точності</span>
                  <button class="btn btn-primary btn-sm" data-train-weak-one="${w.id}">▶</button>
                </div>
              `).join('')}
            </div>`}
      </div>
    </div>

    <!-- Recent Sessions -->
    ${(stats.recent_sessions || []).length > 0 ? `
      <div class="card" style="margin-bottom:20px;">
        <div class="card-title"><span>🕒 Останні ігрові сесії</span></div>
        <div style="overflow-x:auto;">
          <table style="width:100%; border-collapse:collapse; font-size:13.5px;">
            <thead>
              <tr style="text-align:left; color:var(--text-muted); border-bottom:1px solid var(--border);">
                <th style="padding:8px;">Дата</th>
                <th style="padding:8px;">Режим</th>
                <th style="padding:8px;">Точність</th>
                <th style="padding:8px;">Макс. комбо</th>
                <th style="padding:8px;">Досвід</th>
                <th style="padding:8px;">Час</th>
              </tr>
            </thead>
            <tbody>
              ${stats.recent_sessions.map((ss) => {
                const a = ss.total_rounds ? Math.round((ss.correct_rounds / ss.total_rounds) * 100) : 100;
                return `
                  <tr style="border-bottom:1px solid var(--border);">
                    <td style="padding:9px 8px;">${esc((ss.created_at || '').slice(0, 16).replace('T', ' '))}</td>
                    <td style="padding:9px 8px;">${esc(ss.session_type)} ${ss.boss_cleared ? '⚔️' : ''}</td>
                    <td style="padding:9px 8px; color:var(--emerald); font-weight:700;">${a}% (${ss.correct_rounds}/${ss.total_rounds})</td>
                    <td style="padding:9px 8px;">🔥 x${ss.max_combo}</td>
                    <td style="padding:9px 8px; color:var(--amber); font-weight:700;">+${ss.xp_earned} XP</td>
                    <td style="padding:9px 8px;">${ss.duration_seconds} с</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    ` : ''}

    <!-- Achievements Gallery -->
    <div class="card">
      <div class="card-title">
        <span>🏅 Досягнення</span>
        <span class="chip chip-amber">Відкрито: ${unlockedCount} / ${(stats.achievements || []).length}</span>
      </div>
      <div class="achievements-grid">
        ${(stats.achievements || []).map((a) => `
          <div class="ach-card ${a.unlocked ? 'unlocked' : ''}">
            <div class="ach-icon">${a.icon}</div>
            <div>
              <div style="font-weight:700; font-size:14px;">${esc(a.title)}</div>
              <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">${esc(a.desc)}</div>
              <div style="font-size:11px; color:var(--amber); margin-top:4px; font-weight:600;">${a.unlocked ? '✓ Розблоковано!' : `Нагорода: +${a.xp} XP`}</div>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;

  container.querySelector('#st-train-weak')?.addEventListener('click', () => {
    app.navigate('game', { autoStart: true, session_type: 'weak_words', length: 'standard' });
  });
  container.querySelectorAll('[data-train-weak-one]').forEach((b) => {
    b.addEventListener('click', () => {
      app.navigate('game', { autoStart: true, word_ids: [Number(b.dataset.trainWeakOne)], length: 'quick' });
    });
  });
}
