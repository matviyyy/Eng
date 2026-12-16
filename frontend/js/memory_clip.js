/**
 * Sentence Mining 2.0 — YouTube Memory Clip Player Modal.
 * Plays the exact timestamped YouTube snippet where the learner originally encountered & saved a word.
 */

import { sfx, stopSpeech } from './audio.js';
import { esc, highlightWord } from './utils.js';

function formatSec(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${String(r).padStart(2, '0')}`;
}

export function openMemoryClipModal(
  { videoId, startSec = 0, endSec = 0, sentenceEn = '', sentenceUk = '', word = '', sourceTitle = '' },
  app
) {
  const vid = String(videoId || '').trim();
  if (!vid || !app) return;
  stopSpeech();

  const startInt = Math.max(0, Math.floor(Number(startSec) || 0));
  const rawEnd = Number(endSec) || 0;
  const endInt = rawEnd > startInt ? Math.ceil(rawEnd) + 1 : startInt + 8;

  const buildSrc = () =>
    `https://www.youtube.com/embed/${encodeURIComponent(vid)}?start=${startInt}&end=${endInt}&autoplay=1&rel=0&modestbranding=1&_r=${Date.now()}`;

  app.openModal(
    `
      <div class="modal-header">
        <div>
          <h2 style="font-size:19px;">🎬 Кліп пам'яті: ${esc(word || 'Контекст')}</h2>
          <div style="font-size:12px; color:var(--text-secondary);">
            ${esc(sourceTitle || 'Збережено з YouTube-Кіно')} · ${formatSec(startInt)} – ${formatSec(endInt)}
          </div>
        </div>
        <button class="icon-btn" id="mc-close" style="width:34px;">✕</button>
      </div>

      <div class="memory-clip-frame">
        <iframe
          id="mc-iframe"
          src="${buildSrc()}"
          title="YouTube Memory Clip"
          frameborder="0"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
          allowfullscreen
        ></iframe>
      </div>

      ${sentenceEn ? `
        <div class="example-mini" style="margin-top:14px;">
          <div style="font-size:15px; line-height:1.5;">${highlightWord(sentenceEn, word)}</div>
          ${sentenceUk ? `<div style="font-size:13px; color:var(--text-secondary); margin-top:4px;">🇺🇦 ${esc(sentenceUk)}</div>` : ''}
        </div>
      ` : ''}

      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:14px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" id="mc-replay">🔁 Повторити кліп (${formatSec(startInt)})</button>
        <button class="btn btn-primary btn-sm" id="mc-done">Закрити</button>
      </div>
    `,
    (m) => {
      m.querySelector('#mc-close')?.addEventListener('click', () => app.closeModal());
      m.querySelector('#mc-done')?.addEventListener('click', () => app.closeModal());
      m.querySelector('#mc-replay')?.addEventListener('click', () => {
        sfx.click();
        const iframe = m.querySelector('#mc-iframe');
        if (iframe) iframe.src = buildSrc();
      });
    }
  );
}
