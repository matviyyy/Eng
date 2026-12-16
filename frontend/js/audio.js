/**
 * Procedural Web Audio SFX + Hybrid Natural Pronunciation Engine + Confetti.
 *
 * Pronunciation priority:
 *  1. Optional Gemini Studio Neural TTS (/api/tts/gemini, disk-cached WAV) when user selects 'gemini'.
 *  2. Cached human-spoken Dictionary MP3 (/api/tts/proxy?url=...) for normal-speed words (<= 2 words).
 *  3. Smart Browser Neural Voices (Web Speech API) ranked strictly:
 *       Tier 1: Microsoft Online (Natural) (Ava, Andrew, Emma, Brian, Sonia, Ryan, Libby...)
 *       Tier 2: Google US/UK English, Enhanced / Premium / Siri Neural voices
 *       Tier 3: Other en-* voices (explicitly demoting legacy robotic David/Zira/Mark to last resort!)
 */

let audioCtx = null;
let soundEnabled = true;
let voiceAccent = 'en-US';
let speechRate = 1.0;
let ttsEngine = 'auto'; // 'auto' | 'gemini' | 'browser'
let preferredVoiceName = '';
let geminiVoice = 'Aoede';
let geminiTtsAvailable = false;

let activeAudioEl = null;
let cachedVoices = [];
const voiceListeners = new Set();

function refreshVoicesList() {
  if (!('speechSynthesis' in window)) return [];
  const raw = window.speechSynthesis.getVoices() || [];
  if (raw.length) {
    cachedVoices = raw;
    voiceListeners.forEach((cb) => {
      try { cb(getAvailableEnglishVoices()); } catch {}
    });
  }
  return cachedVoices;
}

if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
  refreshVoicesList();
  try {
    window.speechSynthesis.addEventListener?.('voiceschanged', refreshVoicesList);
    if (!window.speechSynthesis.onvoiceschanged) {
      window.speechSynthesis.onvoiceschanged = refreshVoicesList;
    }
  } catch {}
}

function scoreVoice(v, targetAccent) {
  const lang = (v.lang || '').toLowerCase().replace('_', '-');
  const name = (v.name || '');
  const target = (targetAccent || 'en-US').toLowerCase();
  const isRobotic = /\b(david|zira|mark|hazel|george|susan|heera|ravi)\b/i.test(name) && !/natural|online/i.test(name);

  let score = 0;
  // Accent match
  if (lang === target) score += 100;
  else if (lang.startsWith(target.slice(0, 5))) score += 80;
  else if (lang.startsWith('en')) score += 30;
  else return -1;

  // Quality tier (Neural/Natural ALWAYS outranks legacy Windows SAPI)
  if (/online\s*\(natural\)|\bnatural\b/i.test(name)) score += 260;
  else if (/google\s+(us|uk)\s+english/i.test(name)) score += 210;
  else if (/neural|enhanced|premium|siri|wavenet/i.test(name)) score += 190;
  else if (/ava|andrew|emma|brian|sonia|ryan|libby|aria|jenny|guy|natasha/i.test(name)) score += 160;
  else if (/google/i.test(name)) score += 140;

  if (isRobotic) score -= 120;
  return score;
}

export function getAvailableEnglishVoices(accent = voiceAccent) {
  const all = cachedVoices.length ? cachedVoices : refreshVoicesList();
  const en = all.filter((v) => /^en[-_]/i.test(v.lang || '') || (v.lang || '').toLowerCase() === 'en');
  return en
    .map((v) => ({
      name: v.name,
      lang: (v.lang || '').replace('_', '-'),
      isNatural: /online\s*\(natural\)|\bnatural\b|google|neural|enhanced|premium|siri/i.test(v.name || ''),
      score: scoreVoice(v, accent),
      voice: v,
    }))
    .sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
}

export function onVoicesReady(cb) {
  voiceListeners.add(cb);
  const list = getAvailableEnglishVoices();
  if (list.length) cb(list);
  return () => voiceListeners.delete(cb);
}

function getCtx() {
  if (!soundEnabled) return null;
  if (!audioCtx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (Ctx) audioCtx = new Ctx();
  }
  if (audioCtx && audioCtx.state === 'suspended') {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

export function configureAudio({
  enabled,
  accent,
  rate,
  engine,
  preferredVoice,
  gemVoice,
  geminiAvailable,
} = {}) {
  if (enabled !== undefined) soundEnabled = Boolean(enabled);
  if (accent) voiceAccent = accent;
  if (rate) speechRate = Number(rate) || 1.0;
  if (engine !== undefined) ttsEngine = engine || 'auto';
  if (preferredVoice !== undefined) preferredVoiceName = String(preferredVoice || '');
  if (gemVoice !== undefined) geminiVoice = String(gemVoice || 'Aoede');
  if (geminiAvailable !== undefined) geminiTtsAvailable = Boolean(geminiAvailable);
}

export function stopSpeech() {
  if (activeAudioEl) {
    try {
      activeAudioEl.pause();
      activeAudioEl.src = '';
    } catch {}
    activeAudioEl = null;
  }
  try {
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  } catch {}
}

function playTone(freq, duration = 0.14, type = 'sine', gainVal = 0.13, delay = 0) {
  const ctx = getCtx();
  if (!ctx) return;
  const t0 = ctx.currentTime + delay;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t0);
  gain.gain.setValueAtTime(0.001, t0);
  gain.gain.exponentialRampToValueAtTime(gainVal, t0 + 0.015);
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + duration);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start(t0);
  osc.stop(t0 + duration + 0.02);
}

export const sfx = {
  click() {
    playTone(520, 0.055, 'triangle', 0.07);
  },
  correct(combo = 1) {
    const scale = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5];
    const base = scale[Math.min(scale.length - 1, Math.max(0, combo - 1))];
    playTone(base, 0.15, 'sine', 0.14, 0);
    playTone(base * 1.25, 0.2, 'triangle', 0.12, 0.08);
  },
  wrong() {
    playTone(210, 0.14, 'sawtooth', 0.08, 0);
    playTone(165, 0.22, 'triangle', 0.09, 0.09);
  },
  fever() {
    [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => playTone(f, 0.2, 'triangle', 0.11, i * 0.065));
  },
  victory() {
    const notes = [523.25, 659.25, 783.99, 987.77, 1046.5];
    notes.forEach((f, i) => playTone(f, 0.28, 'sine', 0.13, i * 0.085));
  },
  powerup() {
    playTone(660, 0.11, 'sine', 0.1, 0);
    playTone(990, 0.16, 'sine', 0.1, 0.07);
  },
};

function playUrlAudio(url, { playbackRate = 1.0, onStart, onEnd, onFail } = {}) {
  try {
    stopSpeech();
    const a = new Audio(url);
    a.playbackRate = Math.max(0.55, Math.min(1.5, Number(playbackRate || 1.0)));
    activeAudioEl = a;
    let settled = false;
    const fail = () => {
      if (settled) return;
      settled = true;
      if (activeAudioEl === a) activeAudioEl = null;
      onFail?.();
    };
    a.onplaying = () => onStart?.();
    a.onended = () => {
      if (settled) return;
      settled = true;
      if (activeAudioEl === a) activeAudioEl = null;
      onEnd?.();
    };
    a.onerror = fail;
    const p = a.play();
    if (p && typeof p.catch === 'function') p.catch(fail);
  } catch {
    onFail?.();
  }
}

export function speakEnglish(text, { audioUrl = '', slow = false, forceGemini = false, onStart, onEnd } = {}) {
  const clean = (text || '').trim();
  if (!clean) return;

  const rateVal = slow ? Math.max(0.58, speechRate * 0.7) : speechRate;

  // 1. Optional Studio Gemini Neural TTS (when explicitly selected & Gemini API key is configured)
  if ((forceGemini || ttsEngine === 'gemini') && geminiTtsAvailable) {
    const q = new URLSearchParams({
      text: clean,
      voice: geminiVoice || 'Aoede',
      accent: voiceAccent || 'en-US',
      slow: slow ? '1' : '0',
    });
    playUrlAudio(`/api/tts/gemini?${q.toString()}`, {
      playbackRate: slow ? 1.0 : Math.max(0.75, Math.min(1.3, speechRate)),
      onStart,
      onEnd,
      onFail: () => speakViaDictionaryOrBrowser(clean, audioUrl, slow, rateVal, onStart, onEnd),
    });
    return;
  }

  speakViaDictionaryOrBrowser(clean, audioUrl, slow, rateVal, onStart, onEnd);
}

function speakViaDictionaryOrBrowser(clean, audioUrl, slow, rateVal, onStart, onEnd) {
  // 2. Real Human Dictionary MP3 (cached locally via /api/tts/proxy) for normal-speed single words
  if (audioUrl && !slow && clean.split(/\s+/).length <= 2) {
    const proxied = `/api/tts/proxy?url=${encodeURIComponent(audioUrl)}`;
    playUrlAudio(proxied, {
      playbackRate: 1.0,
      onStart,
      onEnd,
      onFail: () => {
        // Fallback to direct URL if host is outside proxy allowlist, then browser neural TTS
        playUrlAudio(audioUrl, {
          playbackRate: 1.0,
          onStart,
          onEnd,
          onFail: () => speakTTS(clean, rateVal, onStart, onEnd),
        });
      },
    });
    return;
  }

  // 3. Smart Browser Neural Voice (Web Speech API)
  speakTTS(clean, rateVal, onStart, onEnd);
}

function pickBestBrowserVoice() {
  const ranked = getAvailableEnglishVoices(voiceAccent);
  if (!ranked.length) return null;
  if (preferredVoiceName) {
    const exact = ranked.find((x) => x.name === preferredVoiceName);
    if (exact) return exact.voice;
  }
  return ranked[0].voice;
}

function speakTTS(text, rateVal, onStart, onEnd) {
  if (!('speechSynthesis' in window)) {
    onEnd?.();
    return;
  }
  try {
    stopSpeech();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = voiceAccent || 'en-US';
    u.rate = Math.max(0.55, Math.min(1.5, Number(rateVal || 1.0)));
    const chosen = pickBestBrowserVoice();
    if (chosen) {
      u.voice = chosen;
      if (chosen.lang) u.lang = chosen.lang;
    }
    u.onstart = () => onStart?.();
    u.onend = () => onEnd?.();
    u.onerror = () => onEnd?.();
    window.speechSynthesis.speak(u);
  } catch {
    onEnd?.();
  }
}

export function launchConfetti(count = 75) {
  const canvas = document.getElementById('confetti-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
  const colors = ['#7c5cff', '#10b981', '#f59e0b', '#ec4899', '#38bdf8', '#f43f5e'];
  const pieces = Array.from({ length: count }, () => ({
    x: canvas.width * (0.2 + Math.random() * 0.6),
    y: canvas.height * 0.35 + (Math.random() - 0.5) * 80,
    vx: (Math.random() - 0.5) * 14,
    vy: -6 - Math.random() * 11,
    size: 6 + Math.random() * 6,
    rot: Math.random() * Math.PI * 2,
    vrot: (Math.random() - 0.5) * 0.25,
    color: colors[Math.floor(Math.random() * colors.length)],
    life: 1,
  }));

  function frame() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    let alive = false;
    for (const p of pieces) {
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.34;
      p.rot += p.vrot;
      p.life -= 0.013;
      if (p.life > 0 && p.y < canvas.height + 20) {
        alive = true;
        ctx.save();
        ctx.globalAlpha = Math.max(0, p.life);
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.color;
        ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 0.6);
        ctx.restore();
      }
    }
    if (alive) requestAnimationFrame(frame);
    else ctx.clearRect(0, 0, canvas.width, canvas.height);
  }
  requestAnimationFrame(frame);
}

export function floatXp(text, x, y) {
  const el = document.createElement('div');
  el.className = 'xp-float';
  el.textContent = text;
  el.style.left = `${x ?? window.innerWidth / 2}px`;
  el.style.top = `${y ?? 140}px`;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 920);
}
