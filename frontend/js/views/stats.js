/**
 * Deep Analytics & Mastery Hub ("Статистика навчання") — Editorial Light & Dark Design.
 * - Segmented Period Selector (За тиждень / За місяць / Весь час)
 * - 5 Top KPI Cards (Серія днів, Точність, Сьогодні, Вивчено слів, Час на платформі)
 * - Smooth Curved SVG Spline & Area Chart (30-day / 7-day learning progress)
 * - Mastery Distribution Donut Chart with counts & percentages
 * - Day/Month-labeled Calendar Activity Heatmap (mint-emerald + indigo peaks)
 * - Game Formats Performance + Difficult Words Clinic + Recent Sessions + Achievements
 */

import { api } from '../api.js';
import { sfx } from '../audio.js';
import { esc, GAME_MODE_NAMES } from '../utils.js';

function formatUah(val) {
  const n = Number(val || 0);
  return `${n.toFixed(n % 1 === 0 ? 0 : 2)} ₴`;
}

function buildActivityStackedChartSvg(series, categories) {
  const W = 620;
  const H = 215;
  const padL = 46;
  const padR = 14;
  const padT = 16;
  const padB = 28;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const baseY = padT + plotH;

  const list = series && series.length ? series : [];
  const rawMax = Math.max(...list.map((d) => Number(d.total_uah || 0)), 16);
  const step = rawMax <= 16 ? 4 : rawMax <= 40 ? 10 : rawMax <= 80 ? 20 : rawMax <= 160 ? 40 : Math.ceil(rawMax / 4 / 10) * 10;
  const yMax = Math.max(step * 4, Math.ceil(rawMax / step) * step);

  const gridLines = [0, 1, 2, 3, 4].map((t) => {
    const val = Math.round((yMax / 4) * t);
    const y = baseY - (t / 4) * plotH;
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}"
        stroke="var(--border)" stroke-dasharray="${t === 0 ? 'none' : '4 4'}" stroke-width="1" />
      <text x="${padL - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="var(--text-muted)">${val} ₴</text>
    `;
  }).join('');

  const n = Math.max(1, list.length);
  const slotW = plotW / n;
  const barW = Math.max(6, Math.min(34, slotW * 0.62));

  const bars = list.map((d, idx) => {
    const cx = padL + slotW * idx + slotW / 2;
    const x = cx - barW / 2;
    let curY = baseY;
    const segs = [];
    const tipParts = [];

    for (const cat of categories) {
      const val = Number(d.by_type?.[cat.id] || 0);
      if (val <= 0) continue;
      const h = Math.max(2, (val / yMax) * plotH);
      curY -= h;
      segs.push(
        `<rect x="${x.toFixed(1)}" y="${curY.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="2.5" fill="${cat.color}" />`
      );
      tipParts.push(`${cat.icon} ${cat.label}: +${formatUah(val)}`);
    }

    const total = Number(d.total_uah || 0);
    if (!segs.length) {
      segs.push(
        `<rect x="${x.toFixed(1)}" y="${(baseY - 2).toFixed(1)}" width="${barW.toFixed(1)}" height="2" rx="1" fill="var(--border)" opacity="0.6" />`
      );
    }

    const tip = total > 0
      ? `${d.date} · Разом: +${formatUah(total)}\n${tipParts.join('\n')}`
      : `${d.date} · 0 ₴`;

    const showLabel = n <= 10 || idx % 4 === 0 || idx === n - 1;
    return `
      <g>
        <title>${esc(tip)}</title>
        ${segs.join('')}
        ${showLabel ? `<text x="${cx.toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="var(--text-muted)">${esc(d.label)}</text>` : ''}
      </g>
    `;
  }).join('');

  return `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%; height:auto; display:block; overflow:visible;">
      ${gridLines}
      ${bars}
    </svg>
  `;
}

const SESSION_TYPE_LABELS = {
  learn_new: 'Вивчення нових',
  review_due: 'Повторення слів',
  smart_mix: 'Розумний мікс',
  weak_words: 'Робота над помилками',
  mastered_refresh: 'Бліц засвоєних',
};

function pluralGamesUk(n) {
  const num = Number(n || 0);
  const mod10 = num % 10;
  const mod100 = num % 100;
  if (mod10 === 1 && mod100 !== 11) return `${num} гра зіграна`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${num} гри зіграно`;
  return `${num} ігор зіграно`;
}

function pluralDaysUk(n) {
  const num = Number(n || 0);
  const mod10 = num % 10;
  const mod100 = num % 100;
  if (mod10 === 1 && mod100 !== 11) return `${num} день`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${num} дні`;
  return `${num} днів`;
}

function pluralRoundsUk(n) {
  const num = Number(n || 0);
  const mod10 = num % 10;
  const mod100 = num % 100;
  if (mod10 === 1 && mod100 !== 11) return `${num} раунд`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${num} раунди`;
  return `${num} раундів`;
}

function pluralWordsLabelUk(n) {
  const num = Number(n || 0);
  const mod10 = num % 10;
  const mod100 = num % 100;
  if (mod10 === 1 && mod100 !== 11) return 'слово';
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 'слова';
  return 'слів';
}

function formatStudyTime(minutes) {
  const mins = Math.max(0, Math.round(Number(minutes || 0)));
  if (mins < 60) return `${mins} хв.`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m > 0 ? `${h} год. ${m} хв.` : `${h} год.`;
}

/**
 * Generates a smooth monotone-like cubic Bezier SVG path through points [{x, y}].
 */
function buildSmoothSplinePath(pts) {
  if (!pts.length) return '';
  if (pts.length === 1) return `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const tension = 0.22;
    let cp1x = p1.x + (p2.x - p0.x) * tension;
    let cp1y = p1.y + (p2.y - p0.y) * tension;
    let cp2x = p2.x - (p3.x - p1.x) * tension;
    let cp2y = p2.y - (p3.y - p1.y) * tension;
    // Clamp control point Y to avoid overshoot below baseline
    const minY = Math.min(p1.y, p2.y);
    const maxY = Math.max(p1.y, p2.y);
    cp1y = Math.max(minY - 8, Math.min(maxY + 8, cp1y));
    cp2y = Math.max(minY - 8, Math.min(maxY + 8, cp2y));
    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
  }
  return d;
}

function buildSplineChartSvg(series, goal) {
  const W = 620;
  const H = 220;
  const padL = 38;
  const padR = 16;
  const padT = 18;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const baseY = padT + plotH;

  // Group into ~15 readable points when 30 days, or keep all 7 when 7 days
  let pointsData = series;
  if (series.length > 16) {
    pointsData = [];
    for (let i = 0; i < series.length; i += 2) {
      const a = series[i];
      const b = series[i + 1];
      if (b) {
        pointsData.push({
          label: b.label,
          date: `${a.date} — ${b.date}`,
          reviews: (a.reviews || 0) + (b.reviews || 0),
          new_words: (a.new_words || 0) + (b.new_words || 0),
          xp: (a.xp || 0) + (b.xp || 0),
        });
      } else {
        pointsData.push(a);
      }
    }
  }

  const rawMax = Math.max(
    ...pointsData.map((d) => Math.max(d.reviews || 0, d.new_words || 0)),
    series.length <= 7 ? goal : 10,
    8
  );
  // Nice rounded upper tick
  const step = rawMax <= 12 ? 3 : rawMax <= 24 ? 6 : rawMax <= 60 ? 15 : rawMax <= 120 ? 30 : Math.ceil(rawMax / 4 / 10) * 10;
  const yMax = Math.max(step * 4, Math.ceil(rawMax / step) * step);

  const count = Math.max(1, pointsData.length);
  const revPts = pointsData.map((d, i) => {
    const x = padL + (count === 1 ? plotW / 2 : (i / (count - 1)) * plotW);
    const y = baseY - ((d.reviews || 0) / yMax) * plotH;
    return { x, y, data: d };
  });
  const newPts = pointsData.map((d, i) => {
    const x = padL + (count === 1 ? plotW / 2 : (i / (count - 1)) * plotW);
    const y = baseY - ((d.new_words || 0) / yMax) * plotH;
    return { x, y, data: d };
  });

  const revPath = buildSmoothSplinePath(revPts);
  const newPath = buildSmoothSplinePath(newPts);
  const areaPath = revPts.length
    ? `${revPath} L ${revPts[revPts.length - 1].x.toFixed(1)} ${baseY.toFixed(1)} L ${revPts[0].x.toFixed(1)} ${baseY.toFixed(1)} Z`
    : '';

  // 5 horizontal dashed gridlines (0, 25%, 50%, 75%, 100%)
  const gridLines = [0, 1, 2, 3, 4].map((t) => {
    const val = Math.round((yMax / 4) * t);
    const y = baseY - (t / 4) * plotH;
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}"
        stroke="var(--border)" stroke-dasharray="${t === 0 ? 'none' : '4 4'}" stroke-width="1" />
      <text x="${padL - 8}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="var(--text-muted)">${val}</text>
    `;
  }).join('');

  const xLabels = revPts.map((pt, i) => {
    const show = count <= 10 || i % 2 === 0 || i === count - 1;
    if (!show) return '';
    return `<text x="${pt.x.toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--text-muted)">${esc(pt.data.label)}</text>`;
  }).join('');

  const dots = revPts.map((pt) => `
    <g>
      <circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="4.2" fill="var(--accent)" stroke="var(--bg-card)" stroke-width="2">
        <title>${esc(pt.data.date)}: ${pt.data.reviews || 0} відповідей · ${pt.data.new_words || 0} нових слів · +${pt.data.xp || 0} XP</title>
      </circle>
    </g>
  `).join('');

  return `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%; height:auto; display:block; overflow:visible;">
      <defs>
        <linearGradient id="lqSplineArea" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.22" />
          <stop offset="100%" stop-color="var(--accent)" stop-opacity="0.01" />
        </linearGradient>
      </defs>
      ${gridLines}
      ${areaPath ? `<path d="${areaPath}" fill="url(#lqSplineArea)" />` : ''}
      ${newPath ? `<path d="${newPath}" fill="none" stroke="var(--text-muted)" stroke-width="1.6" stroke-dasharray="4 4" opacity="0.55" />` : ''}
      ${revPath ? `<path d="${revPath}" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round" />` : ''}
      ${dots}
      ${xLabels}
    </svg>
  `;
}

export async function renderStatsView(container, app) {
  const stats = await api.getStats();
  app.state.stats = stats;
  let period = 'month'; // 'week' | 'month' | 'all'

  function render() {
    const p = stats.profile || {};
    const s = stats.summary || {};
    const today = p.today || {};
    const dailyGoal = Number(p.daily_goal || 15);
    const doneToday = Number(today.reviews_count || 0);
    const goalPct = Math.round((doneToday / Math.max(1, dailyGoal)) * 100);
    const totalWords = Number(s.total_words || 0);
    const learnedWords = Number(s.learned_words || 0);
    const learnedPct = Math.min(100, Math.round((learnedWords / Math.max(1, totalWords)) * 100));

    const daily30 = stats.daily_30 || stats.daily_14 || [];
    const activeSeries = period === 'week' ? daily30.slice(-7) : daily30;
    const chartTitle = period === 'week'
      ? 'Прогрес вивчення слів за останні 7 днів'
      : 'Прогрес вивчення слів за останні 30 днів';

    // Period-aware accuracy & active days
    const periodReviews = activeSeries.reduce((acc, d) => acc + (d.reviews || 0), 0);
    const periodActiveDays = activeSeries.filter((d) => (d.reviews || 0) > 0).length;
    const periodDaysPct = Math.round((periodActiveDays / Math.max(1, activeSeries.length)) * 100);
    const displayAcc = period === 'week' && (s.weekly_accuracy_pct || 0) > 0
      ? s.weekly_accuracy_pct
      : (s.accuracy_pct || 0);

    // Build Mastery Donut SVG
    const mDist = stats.mastery_distribution || [];
    const denom = Math.max(1, totalWords);
    let cumPct = 0;
    const rDonut = 58;
    const circ = 2 * Math.PI * rDonut;
    const donutSegs = mDist.filter((m) => m.count > 0).map((m) => {
      const pct = m.count / denom;
      const segLen = pct * circ;
      const offset = circ * (1 - cumPct);
      cumPct += pct;
      return `<circle cx="78" cy="78" r="${rDonut}" fill="none" stroke="${m.color}" stroke-width="22"
        stroke-dasharray="${segLen.toFixed(2)} ${(circ - segLen).toFixed(2)}" stroke-dashoffset="${offset.toFixed(2)}">
        <title>${esc(m.label)}: ${m.count} (${(pct * 100).toFixed(1)}%)</title>
      </circle>`;
    }).join('');

    // Activity & Treats Balance data (replaces old Activity Calendar!)
    const ar = stats.activity_rewards || {
      balance_uah: 0,
      total_earned_uah: 0,
      total_redeemed_uah: 0,
      today_earned_uah: 0,
      daily_max_possible_uah: 142,
      categories: [],
      daily_30: [],
      recent_redeems: [],
    };
    const arDaily30 = ar.daily_30 || [];
    const arActiveSeries = period === 'week' ? arDaily30.slice(-7) : arDaily30;
    const arPeriodEarned = arActiveSeries.reduce((acc, d) => acc + Number(d.total_uah || 0), 0);
    const arChartLabel = period === 'week'
      ? 'Активність за останні 7 днів'
      : (period === 'month' ? 'Активність за останні 30 днів' : 'Активність у програмі (ост. 30 дн.)');

    const unlockedCount = (stats.achievements || []).filter((a) => a.unlocked).length;
    const weakWords = stats.weak_words || [];

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">Статистика навчання</h1>
          <p class="page-subtitle">Аналіз вашого прогресу у вивченні англійської мови</p>
        </div>
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <span style="font-size:12.5px; color:var(--text-muted); font-weight:500;">Статистика за:</span>
          <div class="segmented" role="tablist">
            <button class="seg-btn ${period === 'week' ? 'active' : ''}" data-period="week">За тиждень</button>
            <button class="seg-btn ${period === 'month' ? 'active' : ''}" data-period="month">За місяць</button>
            <button class="seg-btn ${period === 'all' ? 'active' : ''}" data-period="all">Весь час</button>
          </div>
        </div>
      </div>

      <!-- 5 Top KPI Cards -->
      <div class="grid-5" style="margin-bottom:20px;">
        <!-- 1. Streak -->
        <div class="kpi-card">
          <div class="kpi-top">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--text-secondary)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
            <span>Серія днів</span>
          </div>
          <div class="kpi-val">${pluralDaysUk(p.streak_days || 0)} 🔥</div>
          <div class="kpi-sub">
            Найкраща: ${pluralDaysUk(p.best_streak || 0)}<br/>
            ${periodDaysPct}% активних днів
          </div>
        </div>

        <!-- 2. Arena Accuracy -->
        <div class="kpi-card">
          <div class="kpi-top">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5" fill="var(--accent)"/></svg>
            <span>Точність на Арені</span>
          </div>
          <div class="kpi-val">${displayAcc}%</div>
          <div class="kpi-sub">
            Ігрова арена<br/>
            ${pluralGamesUk(s.total_sessions || 0)}
          </div>
        </div>

        <!-- 3. Today Progress -->
        <div class="kpi-card">
          <div class="kpi-top"><span>Відповідей за сьогодні</span></div>
          <div class="kpi-val-row">
            <div class="kpi-val">${doneToday} <span class="kpi-val-unit">/ ${dailyGoal}</span></div>
            <span class="chip ${goalPct >= 100 ? 'chip-emerald' : 'chip-accent'}">${goalPct >= 100 ? 'Ціль виконана' : `${goalPct}%`}</span>
          </div>
          <div class="kpi-sub">
            Денна ціль: ${dailyGoal} відп.<br/>
            <span style="color:${goalPct >= 100 ? 'var(--emerald-text)' : 'var(--text-muted)'}; font-weight:600;">${goalPct}% від цілі</span>
          </div>
        </div>

        <!-- 4. Learned Words -->
        <div class="kpi-card">
          <div class="kpi-top">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--text-secondary)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
            <span>Вивчено слів</span>
          </div>
          <div class="kpi-val">${learnedWords} <span class="kpi-val-unit">/ ${totalWords}</span></div>
          <div class="prog-track" style="margin:2px 0;">
            <div class="prog-fill" style="width:${learnedPct}%;"></div>
          </div>
          <div class="kpi-sub" style="color:var(--emerald-text); font-weight:600;">
            Засвоєно: ${s.mastered_words || 0} (${Math.round(((s.mastered_words || 0) / denom) * 100)}%)
          </div>
        </div>

        <!-- 5. Time on Platform -->
        <div class="kpi-card">
          <div class="kpi-top">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--text-secondary)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>
            <span>Час на платформі</span>
          </div>
          <div class="kpi-val">${formatStudyTime(s.total_study_minutes || 0)}</div>
          <div class="kpi-sub" style="color:var(--emerald-text); font-weight:600;">
            +${formatStudyTime(s.weekly_study_minutes || 0)} цього тижня
          </div>
        </div>
      </div>

      <!-- Middle Row: 30-Day Spline Chart + Mastery Donut -->
      <div class="grid-split" style="margin-bottom:20px;">
        <!-- Smooth Spline & Area Chart -->
        <div class="card">
          <div class="card-title" style="margin-bottom:10px; font-size:14.5px; flex-wrap:wrap;">
            <span>${chartTitle}</span>
            <div style="display:flex; align-items:center; gap:12px; font-size:12px; font-weight:500; color:var(--text-secondary); white-space:nowrap;">
              <span style="display:inline-flex; align-items:center; gap:5px; white-space:nowrap;">
                <span style="width:8px; height:8px; border-radius:50%; background:var(--accent); flex-shrink:0;"></span>
                Відповіді (${periodReviews})
              </span>
              <span style="display:inline-flex; align-items:center; gap:5px; white-space:nowrap;">
                <span style="width:8px; height:8px; border-radius:50%; background:var(--text-muted); opacity:0.65; flex-shrink:0;"></span>
                Нові слова
              </span>
            </div>
          </div>
          ${buildSplineChartSvg(activeSeries, dailyGoal)}
        </div>

        <!-- Mastery Distribution Donut -->
        <div class="card">
          <div class="card-title"><span>Розподіл рівня знання слів</span></div>
          <div style="display:flex; align-items:center; gap:20px; flex-wrap:wrap; padding-top:4px;">
            <div style="position:relative; width:156px; height:156px; flex-shrink:0;">
              <svg width="156" height="156" viewBox="0 0 156 156" style="transform:rotate(-90deg);">
                <circle cx="78" cy="78" r="${rDonut}" fill="none" stroke="var(--track-bg)" stroke-width="22" />
                ${donutSegs}
              </svg>
              <div style="position:absolute; inset:0; display:grid; place-items:center; text-align:center;">
                <div>
                  <div style="font-size:26px; font-weight:800; color:var(--text); line-height:1.1;">${totalWords}</div>
                  <div style="font-size:12px; color:var(--text-muted);">${pluralWordsLabelUk(totalWords)}</div>
                </div>
              </div>
            </div>
            <div style="flex:1; min-width:155px; display:flex; flex-direction:column; gap:8px;">
              ${mDist.map((m) => {
                const pct = totalWords > 0 ? ((m.count / totalWords) * 100).toFixed(1) : '0.0';
                return `
                  <div style="display:flex; align-items:center; justify-content:space-between; font-size:12.5px; gap:8px;">
                    <span style="display:flex; align-items:center; gap:7px; color:var(--text-secondary);">
                      <span style="width:8px; height:8px; border-radius:50%; background:${m.color}; flex-shrink:0;"></span>
                      <span>${esc(m.label)}</span>
                    </span>
                    <span style="white-space:nowrap;">
                      <strong style="color:var(--text);">${m.count}</strong>
                      ${m.count > 0 ? `<span style="color:var(--text-muted); font-size:11.5px;"> (${pct}%)</span>` : ''}
                    </span>
                  </div>
                `;
              }).join('')}
            </div>
          </div>
        </div>
      </div>

      <!-- Bottom Split: Program Activity & Treats Balance Chart + Game Formats & Difficult Words -->
      <div class="grid-split" style="margin-bottom:20px;">
        <!-- Program Activity Chart & Treats Balance -->
        <div class="card">
          <div class="card-title" style="flex-wrap:wrap; gap:10px; margin-bottom:10px;">
            <div>
              <span>🎁 ${arChartLabel}</span>
              <div style="font-size:12px; font-weight:500; color:var(--text-muted); margin-top:2px;">
                За період: <strong style="color:var(--text);">+${formatUah(arPeriodEarned)}</strong> · Сьогодні: <strong style="color:var(--emerald-text);">+${formatUah(ar.today_earned_uah)}</strong>
              </div>
            </div>
            <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
              <span class="balance-pill" title="Доступний баланс на смаколики">🍬 ${formatUah(ar.balance_uah)}</span>
              <button class="btn btn-ghost btn-sm" id="st-rates-btn" title="Як нараховується баланс">ℹ️ Тарифи</button>
              <button class="btn btn-secondary btn-sm" id="st-redeem-btn" title="Списати баланс при купівлі смаколиків">🛍️ Видати</button>
            </div>
          </div>

          ${buildActivityStackedChartSvg(arActiveSeries, ar.categories || [])}

          <!-- 6-Category Legend & Daily Cap Strip -->
          <div class="activity-cat-grid">
            ${(ar.categories || []).map((c) => {
              const pVal = period === 'week' ? c.week_uah : (period === 'month' ? c.month_uah : c.all_uah);
              const capPct = Math.min(100, Math.round((Number(c.today_uah || 0) / Math.max(1, Number(c.daily_cap_uah || 1))) * 100));
              return `
                <div class="activity-cat-item" title="${esc(c.rate_desc)} (ліміт ${c.daily_cap_uah} ₴/день)">
                  <div style="display:flex; align-items:center; justify-content:space-between; gap:6px; font-size:12px;">
                    <span style="display:flex; align-items:center; gap:6px; min-width:0; color:var(--text-secondary);">
                      <span style="width:9px; height:9px; border-radius:3px; background:${c.color}; flex-shrink:0;"></span>
                      <span style="white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${c.icon} ${esc(c.label)}</span>
                    </span>
                    <strong style="color:var(--text); white-space:nowrap;">+${formatUah(pVal)}</strong>
                  </div>
                  <div style="display:flex; align-items:center; gap:6px; margin-top:4px;">
                    <div class="prog-track" style="height:4px; flex:1;">
                      <div style="height:100%; border-radius:99px; background:${c.color}; width:${capPct}%;"></div>
                    </div>
                    <span style="font-size:10.5px; color:var(--text-muted); white-space:nowrap;">${formatUah(c.today_uah)} / ${c.daily_cap_uah}</span>
                  </div>
                </div>
              `;
            }).join('')}
          </div>

          <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-top:12px; padding-top:10px; border-top:1px solid var(--border); font-size:11.5px; color:var(--text-muted);">
            <span>Всього зароблено: <strong style="color:var(--text);">${formatUah(ar.total_earned_uah)}</strong></span>
            <span>Видано на смаколики: <strong style="color:var(--text);">${formatUah(ar.total_redeemed_uah)}</strong></span>
          </div>
        </div>

        <!-- Game Formats & Difficult Words -->
        <div class="card">
          <div class="card-title">
            <span>🎮 Результативність по ігрових форматах</span>
          </div>
          ${(stats.game_modes || []).length === 0
            ? `<p style="color:var(--text-secondary); font-size:13px; margin-bottom:14px;">Зіграй першу сесію на Арені, щоб побачити свою точність у кожному ігровому форматі!</p>`
            : `<div style="margin-bottom:16px;">
                ${(stats.game_modes || []).map((gm) => {
                  const meta = GAME_MODE_NAMES[gm.mode] || { icon: '🎮', title: gm.mode };
                  return `
                    <div class="skill-bar-row">
                      <div class="skill-bar-top" style="gap:8px; align-items:baseline;">
                        <span style="min-width:0;">${meta.icon} <strong>${esc(meta.title)}</strong> <span style="color:var(--text-muted); font-size:12px;">(${pluralRoundsUk(gm.total)})</span></span>
                        <span style="color:var(--text); font-weight:700; white-space:nowrap; flex-shrink:0;">${gm.accuracy}% <span style="color:var(--text-muted); font-weight:500;">· ${(gm.avg_ms / 1000).toFixed(1)}с</span></span>
                      </div>
                      <div class="skill-track"><div class="skill-fill" style="width:${gm.accuracy}%"></div></div>
                    </div>
                  `;
                }).join('')}
              </div>`}

          <div style="padding-top:14px; border-top:1px solid var(--border);">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px;">
              <strong style="font-size:14px; color:var(--text);">Складні слова (варто повторити)</strong>
              ${weakWords.length > 0 ? `<button id="st-train-weak" style="font-size:12.5px; font-weight:600; color:var(--accent);">Повторити</button>` : ''}
            </div>
            ${weakWords.length === 0
              ? `<p style="color:var(--text-muted); font-size:12.5px;">Поки що немає проблемних слів — чудова пам'ять! 🎉</p>`
              : `<div style="display:flex; flex-direction:column; gap:7px;">
                  ${weakWords.slice(0, 5).map((w) => `
                    <div style="display:flex; align-items:center; gap:8px; padding:7px 10px; border-radius:9px; background:var(--bg-input); border:1px solid var(--border); font-size:13px;">
                      <div style="flex:1; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                        <strong>${esc(w.word)}</strong> — <span style="color:var(--text-secondary);">${esc(w.translation)}</span>
                      </div>
                      <span class="chip chip-rose" style="padding:2px 8px; font-size:11px;">${w.accuracy}%</span>
                      <button class="btn btn-secondary btn-sm" data-train-weak-one="${w.id}" style="padding:3px 8px;">▶</button>
                    </div>
                  `).join('')}
                </div>`}
          </div>
        </div>
      </div>

      <!-- Recent Sessions -->
      ${(stats.recent_sessions || []).length > 0 ? `
        <div class="card" style="margin-bottom:20px;">
          <div class="card-title"><span>Останні ігрові сесії</span></div>
          <div style="overflow-x:auto;">
            <table style="width:100%; border-collapse:collapse; font-size:13px;">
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
                      <td style="padding:9px 8px; color:var(--text-secondary);">${esc((ss.created_at || '').slice(0, 16).replace('T', ' '))}</td>
                      <td style="padding:9px 8px; font-weight:600;">${esc(SESSION_TYPE_LABELS[ss.session_type] || ss.session_type)} ${ss.boss_cleared ? '⚔️' : ''}</td>
                      <td style="padding:9px 8px; color:var(--emerald-text); font-weight:700;">${a}% (${ss.correct_rounds}/${ss.total_rounds})</td>
                      <td style="padding:9px 8px;">🔥 x${ss.max_combo}</td>
                      <td style="padding:9px 8px; color:var(--accent); font-weight:700;">+${ss.xp_earned} XP</td>
                      <td style="padding:9px 8px; color:var(--text-secondary);">${ss.duration_seconds} с</td>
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
          <span>Досягнення</span>
          <span class="chip chip-amber">Відкрито: ${unlockedCount} / ${(stats.achievements || []).length}</span>
        </div>
        <div class="achievements-grid">
          ${(stats.achievements || []).map((a) => `
            <div class="ach-card ${a.unlocked ? 'unlocked' : ''}">
              <div class="ach-icon">${a.icon}</div>
              <div>
                <div style="font-weight:700; font-size:13.5px; color:var(--text);">${esc(a.title)}</div>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">${esc(a.desc)}</div>
                <div style="font-size:11px; color:var(--amber-text); margin-top:4px; font-weight:600;">${a.unlocked ? '✓ Розблоковано' : `Нагорода: +${a.xp} XP`}</div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;

    // Segmented Period Toggle
    container.querySelectorAll('[data-period]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        period = btn.dataset.period;
        render();
      });
    });

    // Rates Info Modal
    container.querySelector('#st-rates-btn')?.addEventListener('click', () => {
      sfx.click();
      app.openModal(`
        <div class="modal-header">
          <h2>ℹ️ Тестові тарифи балансу смаколиків</h2>
          <button class="icon-btn" id="rt-close" style="width:32px;">✕</button>
        </div>
        <p style="font-size:13px; color:var(--text-secondary); margin-bottom:12px; line-height:1.5;">
          Складніша активна робота з пам'яттю приносить найбільше, а легкі активності мають м'який денний ліміт, щоб баланс залишався справедливим і збалансованим.
        </p>
        <div style="display:flex; flex-direction:column; gap:8px; margin-bottom:14px;">
          ${(ar.categories || []).map((c) => `
            <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; padding:9px 11px; border-radius:10px; background:var(--bg-input); border:1px solid var(--border); font-size:13px;">
              <div>
                <div style="font-weight:700; color:var(--text);">${c.icon} ${esc(c.label)}</div>
                <div style="font-size:11.5px; color:var(--text-muted);">${esc(c.rate_desc)}</div>
              </div>
              <div style="text-align:right; flex-shrink:0;">
                <span class="chip" style="border-color:${c.color}; color:var(--text);">до ${c.daily_cap_uah} ₴/день</span>
              </div>
            </div>
          `).join('')}
        </div>
        <div style="font-size:12px; color:var(--text-muted); text-align:right;">
          Максимум за день (усі 6 категорій): <strong>${formatUah(ar.daily_max_possible_uah)}</strong>
        </div>
      `, (m) => {
        m.querySelector('#rt-close')?.addEventListener('click', () => app.closeModal());
      });
    });

    // Redeem Treats Balance Modal
    container.querySelector('#st-redeem-btn')?.addEventListener('click', () => {
      sfx.click();
      const redeems = ar.recent_redeems || [];
      app.openModal(`
        <div class="modal-header">
          <h2>🛍️ Видати смаколики (списати баланс)</h2>
          <button class="icon-btn" id="rdm-close" style="width:32px;">✕</button>
        </div>
        <div style="padding:10px 12px; border-radius:10px; background:var(--bg-input); border:1px solid var(--border); margin-bottom:14px; display:flex; justify-content:space-between; align-items:center;">
          <span style="font-size:13px; color:var(--text-secondary);">Доступно зараз:</span>
          <strong style="font-size:18px; color:var(--emerald-text);">🍬 ${formatUah(ar.balance_uah)}</strong>
        </div>
        <form id="rdm-form" style="display:flex; flex-direction:column; gap:10px; margin-bottom:14px;">
          <div>
            <label class="label">Сума списання (₴) *</label>
            <input class="input" id="rdm-amount" type="number" step="0.5" min="0.5" max="${Number(ar.balance_uah || 0)}" placeholder="Наприклад: 150" required />
          </div>
          <div>
            <label class="label">Що купили / коментар</label>
            <input class="input" id="rdm-note" placeholder="Наприклад: Морозиво, суші або кава 🍰" />
          </div>
          <button class="btn btn-primary" type="submit" ${Number(ar.balance_uah || 0) <= 0 ? 'disabled' : ''}>✅ Списати з балансу</button>
        </form>
        ${redeems.length ? `
          <div style="border-top:1px solid var(--border); padding-top:10px;">
            <div style="font-size:12px; font-weight:700; color:var(--text-muted); margin-bottom:6px;">Останні видачі смаколиків:</div>
            <div style="display:flex; flex-direction:column; gap:5px; max-height:150px; overflow-y:auto;">
              ${redeems.map((r) => `
                <div style="display:flex; justify-content:space-between; font-size:12px; padding:5px 8px; border-radius:7px; background:var(--bg-input);">
                  <span>${esc(r.study_date)} · ${esc(r.note || 'Смаколики')}</span>
                  <strong style="color:var(--rose-text);">−${formatUah(r.amount_uah)}</strong>
                </div>
              `).join('')}
            </div>
          </div>
        ` : ''}
      `, (m) => {
        m.querySelector('#rdm-close')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#rdm-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const amt = Number(m.querySelector('#rdm-amount').value);
          const note = m.querySelector('#rdm-note').value.trim();
          try {
            const res = await api.redeemRewards(amt, note);
            sfx.correct(3);
            app.closeModal();
            app.toast(`Списано ${formatUah(res.redeemed_uah)}! Залишок: ${formatUah(res.balance_uah)}`, 'ok');
            const fresh = await api.getStats();
            Object.assign(stats, fresh);
            app.state.stats = fresh;
            render();
          } catch (err) {
            app.toast(err.message || 'Помилка списання', 'err');
          }
        });
      });
    });

    container.querySelector('#st-train-weak')?.addEventListener('click', () => {
      sfx.click();
      app.navigate('game', { autoStart: true, session_type: 'weak_words', affects_progress: false, length: 'standard' });
    });

    container.querySelectorAll('[data-train-weak-one]').forEach((b) => {
      b.addEventListener('click', () => {
        sfx.click();
        app.navigate('game', {
          autoStart: true,
          session_type: 'weak_words',
          affects_progress: false,
          word_ids: [Number(b.dataset.trainWeakOne)],
          length: 'quick',
        });
      });
    });
  }

  render();
}
