/**
 * Reusable Web Speech API (SpeechRecognition) helper & English spoken answer matcher.
 * Used by:
 *  - Game Arena ("🎙️ Скажи вголос" / voice_speak round)
 *  - Pronunciation Studio ("Minimal Pairs" speak mode)
 *  - Future Stage 4: AI Roleplay Studio voice input
 */

import { levenshtein } from './utils.js';

const CONTRACTION_MAP = {
  "ain't": 'am not',
  "aren't": 'are not',
  "can't": 'cannot',
  "couldn't": 'could not',
  "didn't": 'did not',
  "doesn't": 'does not',
  "don't": 'do not',
  "gonna": 'going to',
  "gotta": 'got to',
  "hadn't": 'had not',
  "hasn't": 'has not',
  "haven't": 'have not',
  "he'd": 'he would',
  "he'll": 'he will',
  "he's": 'he is',
  "i'd": 'i would',
  "i'll": 'i will',
  "i'm": 'i am',
  "i've": 'i have',
  "isn't": 'is not',
  "it's": 'it is',
  "let's": 'let us',
  "mightn't": 'might not',
  "mustn't": 'must not',
  "shan't": 'shall not',
  "she'd": 'she would',
  "she'll": 'she will',
  "she's": 'she is',
  "shouldn't": 'should not',
  "that's": 'that is',
  "there's": 'there is',
  "they'd": 'they would',
  "they'll": 'they will',
  "they're": 'they are',
  "they've": 'they have',
  "wanna": 'want to',
  "wasn't": 'was not',
  "we'd": 'we would',
  "we'll": 'we will',
  "we're": 'we are',
  "we've": 'we have',
  "weren't": 'were not',
  "what's": 'what is',
  "where's": 'where is',
  "who's": 'who is',
  "won't": 'will not',
  "wouldn't": 'would not',
  "you'd": 'you would',
  "you'll": 'you will',
  "you're": 'you are',
  "you've": 'you have',
};

export function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported() {
  const Ctor = getSpeechRecognitionCtor();
  if (!Ctor) {
    return {
      supported: false,
      reason: 'Твій браузер не підтримує розпізнавання мовлення. Рекомендуємо Microsoft Edge або Google Chrome.',
    };
  }
  const isLocalHost = /^(localhost|127\.0\.0\.1|\[::1\])$/i.test(window.location.hostname || '');
  if (!window.isSecureContext && !isLocalHost) {
    return {
      supported: false,
      reason: 'На телефоні через HTTP у Wi-Fi браузер блокує мікрофон. На ПК (127.0.0.1) голосові вправи працюють повністю!',
    };
  }
  return { supported: true, reason: '' };
}

export function normalizeSpokenText(raw) {
  let s = String(raw || '')
    .toLowerCase()
    .replace(/[’‘`]/g, "'")
    .replace(/[^a-z0-9'\s-]/g, ' ')
    .replace(/-/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (!s) return '';
  const tokens = s.split(' ').map((tok) => CONTRACTION_MAP[tok] || tok);
  return tokens.join(' ').replace(/'/g, '').replace(/\s+/g, ' ').trim();
}

/**
 * Matches an array of ASR alternative transcripts against accepted English answers.
 * Used for Game Arena "voice_speak" rounds.
 */
export function matchSpokenEnglish(transcripts, acceptedList) {
  const alts = (Array.isArray(transcripts) ? transcripts : [transcripts])
    .map((t) => normalizeSpokenText(t))
    .filter(Boolean);
  const targets = (acceptedList || [])
    .map((t) => normalizeSpokenText(t))
    .filter(Boolean);

  if (!alts.length || !targets.length) {
    return { matched: false, heard: alts[0] || '', exact: false };
  }

  // 1. Exact or substring word-boundary match in any ASR alternative
  for (const alt of alts) {
    for (const tgt of targets) {
      if (alt === tgt) return { matched: true, heard: alt, exact: true };
      const rx = new RegExp(`(?:^|\\s)${tgt.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:$|\\s)`, 'i');
      if (rx.test(alt)) return { matched: true, heard: alt, exact: true };
    }
  }

  // 2. Gentle phonetic/typo tolerance for longer words (>= 6 chars, Levenshtein <= 1)
  for (const alt of alts) {
    const wordsInAlt = alt.split(' ');
    for (const tgt of targets) {
      if (tgt.length >= 6 && !tgt.includes(' ')) {
        for (const w of wordsInAlt) {
          if (Math.abs(w.length - tgt.length) <= 1 && levenshtein(w, tgt) <= 1) {
            return { matched: true, heard: alt, exact: false };
          }
        }
      } else if (tgt.includes(' ') && tgt.length >= 10 && levenshtein(alt, tgt) <= 2) {
        return { matched: true, heard: alt, exact: false };
      }
    }
  }

  return { matched: false, heard: alts[0] || '', exact: false };
}

/**
 * Strict matcher for Minimal Pairs pronunciation practice:
 * Checks top ASR transcript first so saying the confusing twin (e.g., "ship" instead of "sheep")
 * is accurately flagged instead of generously forgiven.
 */
export function matchMinimalPair(transcripts, targetWord, twinWord) {
  const alts = (Array.isArray(transcripts) ? transcripts : [transcripts])
    .map((t) => normalizeSpokenText(t))
    .filter(Boolean);
  const tgt = normalizeSpokenText(targetWord);
  const twin = normalizeSpokenText(twinWord);
  const primary = alts[0] || '';
  if (!primary) return { outcome: 'empty', heard: '' };

  const hasWord = (text, word) => {
    if (!word) return false;
    if (text === word) return true;
    const rx = new RegExp(`(?:^|\\s)${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:$|\\s)`, 'i');
    return rx.test(text);
  };

  if (hasWord(primary, tgt)) {
    return { outcome: 'correct', heard: primary };
  }
  if (hasWord(primary, twin)) {
    return { outcome: 'confused_twin', heard: primary };
  }
  // Check top-2 alternative ONLY if twin was NOT in primary
  if (alts[1] && hasWord(alts[1], tgt) && !hasWord(primary, twin)) {
    return { outcome: 'correct', heard: alts[1] };
  }
  if (alts.some((a) => hasWord(a, twin))) {
    return { outcome: 'confused_twin', heard: primary };
  }
  return { outcome: 'other', heard: primary };
}

/**
 * Starts a single-utterance Web Speech Recognition session.
 * Returns a controller `{ stop(), abort() }`.
 */
export function startSpeechCapture({
  lang = 'en-US',
  maxAlternatives = 5,
  onStart,
  onInterim,
  onResult,
  onError,
  onEnd,
} = {}) {
  const check = isSpeechRecognitionSupported();
  if (!check.supported) {
    onError?.(check.reason, 'unsupported');
    onEnd?.();
    return { stop() {}, abort() {} };
  }

  const Ctor = getSpeechRecognitionCtor();
  const rec = new Ctor();
  rec.lang = lang || 'en-US';
  rec.interimResults = true;
  rec.continuous = false;
  rec.maxAlternatives = Math.max(1, Math.min(6, Number(maxAlternatives) || 5));

  let finished = false;
  let gotFinal = false;

  rec.onstart = () => {
    onStart?.();
  };

  rec.onresult = (event) => {
    let interim = '';
    const finalAlts = [];
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const res = event.results[i];
      if (res.isFinal) {
        gotFinal = true;
        for (let j = 0; j < res.length; j++) {
          const t = String(res[j]?.transcript || '').trim();
          if (t && !finalAlts.includes(t)) finalAlts.push(t);
        }
      } else {
        interim += String(res[0]?.transcript || '');
      }
    }
    if (interim.trim()) onInterim?.(interim.trim());
    if (finalAlts.length) {
      finished = true;
      onResult?.(finalAlts);
    }
  };

  rec.onerror = (event) => {
    const code = event?.error || 'unknown';
    if (code === 'aborted') return;
    let msg = 'Не вдалося розпізнати мовлення. Спробуй ще раз.';
    if (code === 'not-allowed' || code === 'service-not-allowed') {
      msg = 'Доступ до мікрофона заборонено. Дозволь мікрофон у налаштуваннях браузера.';
    } else if (code === 'audio-capture') {
      msg = 'Мікрофон не знайдено. Перевір підключення гарнітури або мікрофона.';
    } else if (code === 'no-speech') {
      msg = 'Нічого не почуто. Натисни кнопку і скажи чіткіше біля мікрофона.';
    } else if (code === 'network') {
      msg = 'Для розпізнавання мовлення в браузері потрібен інтернет.';
    }
    finished = true;
    onError?.(msg, code);
  };

  rec.onend = () => {
    if (!finished && !gotFinal) {
      onError?.('Нічого не почуто. Спробуй ще раз.', 'no-speech');
    }
    finished = true;
    onEnd?.();
  };

  try {
    rec.start();
  } catch (err) {
    finished = true;
    onError?.(`Помилка запуску мікрофона: ${err?.message || err}`, 'start-failed');
    onEnd?.();
  }

  return {
    stop() {
      try { rec.stop(); } catch {}
    },
    abort() {
      finished = true;
      try { rec.abort(); } catch {}
    },
  };
}
