/**
 * Shared UI helpers: safe escaping, word highlighting in sentences, Levenshtein, formatting.
 */

export function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function highlightWord(sentence, word) {
  const safe = esc(sentence);
  const w = (word || '').trim();
  if (!w) return safe;
  const escapedW = w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  let rx = new RegExp(`\\b(${escapedW})\\b`, 'gi');
  if (rx.test(safe)) {
    return safe.replace(rx, '<span class="hl-word">$1</span>');
  }
  if (!w.includes(' ') && w.length >= 4) {
    const stem = /[ey]$/i.test(w) ? w.slice(0, -1) : w;
    const escStem = stem.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    rx = new RegExp(`\\b(${escStem}[a-z]{0,6})\\b`, 'gi');
    return safe.replace(rx, '<span class="hl-word">$1</span>');
  }
  return safe;
}

export function masteryDotsHtml(level = 0) {
  const lvl = Math.max(0, Math.min(5, Number(level) || 0));
  const labels = ['Нове', 'Початок', 'Знайоме', 'Закріплення', 'Впевнено', 'Засвоєно'];
  let dots = '';
  for (let i = 1; i <= 5; i++) {
    const cls = i <= lvl ? (lvl >= 5 ? 'filled' : 'learning') : '';
    dots += `<span class="mastery-dot ${cls}"></span>`;
  }
  return `<div class="mastery-dots" title="Рівень знання: ${labels[lvl]} (${lvl}/5)">${dots}</div>`;
}

export function masteryLabel(level = 0) {
  const map = [
    { label: 'Нове', cls: '' },
    { label: 'Початок', cls: 'chip-amber' },
    { label: 'Знайоме', cls: 'chip-sky' },
    { label: 'Закріплення', cls: 'chip-accent' },
    { label: 'Впевнено', cls: 'chip-accent' },
    { label: 'Засвоєно 🏆', cls: 'chip-emerald' },
  ];
  return map[Math.max(0, Math.min(5, Number(level) || 0))];
}

export function levenshtein(a, b) {
  const s = (a || '').toLowerCase().trim();
  const t = (b || '').toLowerCase().trim();
  const m = s.length;
  const n = t.length;
  const dp = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0));
  for (let i = 0; i <= m; i++) dp[i][0] = i;
  for (let j = 0; j <= n; j++) dp[0][j] = j;
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const cost = s[i - 1] === t[j - 1] ? 0 : 1;
      dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost);
    }
  }
  return dp[m][n];
}

export function formatNextReview(isoStr) {
  if (!isoStr) return 'Ще не вивчалось';
  const diffMs = new Date(isoStr).getTime() - Date.now();
  if (diffMs <= 0) return 'Пора повторити!';
  const mins = Math.round(diffMs / 60000);
  if (mins < 60) return `Через ${mins} хв`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `Через ${hrs} год`;
  const days = Math.round(hrs / 24);
  return `Через ${days} дн`;
}

export function retrievabilityBadgeHtml(w) {
  if (!w || w.retrievability === null || w.retrievability === undefined) return '';
  const r = Number(w.retrievability);
  let cls = 'chip-emerald';
  if (r < 70) cls = 'chip-rose';
  else if (r < 85) cls = 'chip-amber';
  else if (r < 92) cls = 'chip-sky';

  const stateTag =
    w.fsrs_state === 'learning'
      ? ' · 🌙 крок дня'
      : w.fsrs_state === 'relearning'
      ? ' · 🔄 рефреш'
      : '';
  return `<span class="chip ${cls}" style="font-size:10.5px; padding:2px 7px;" title="FSRS Сила пам'яті зараз (Стабільність: ${Number(w.fsrs_stability || 0).toFixed(1)} дн.)">🧠 ${r}%${stateTag}</span>`;
}

export const GAME_MODE_NAMES = {
  choice: { icon: '⚡', title: 'Бліц-вибір' },
  cloze: { icon: '🧩', title: 'Контекстний пропуск' },
  letter_forge: { icon: '🔤', title: 'Кузня літер' },
  sentence_architect: { icon: '🏗️', title: 'Архітектор речення' },
  audio_radar: { icon: '🎧', title: 'Аудіо-радар' },
  spell_recall: { icon: '✍️', title: 'Майстер правопису' },
  voice_speak: { icon: '🎙️', title: 'Скажи вголос' },
  speed_match: { icon: '⚔️', title: 'Матриця пар (Бос)' },
};
