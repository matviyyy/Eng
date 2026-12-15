/**
 * Procedural Web Audio SFX + Dual Voice Pronunciation (Dictionary MP3 + Web Speech API) + Confetti.
 */

let audioCtx = null;
let soundEnabled = true;
let voiceAccent = 'en-US';
let speechRate = 1.0;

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

export function configureAudio({ enabled, accent, rate }) {
  if (enabled !== undefined) soundEnabled = Boolean(enabled);
  if (accent) voiceAccent = accent;
  if (rate) speechRate = Number(rate) || 1.0;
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

export function speakEnglish(text, { audioUrl = '', slow = false, onStart, onEnd } = {}) {
  const clean = (text || '').trim();
  if (!clean) return;

  // Use real Dictionary MP3 for normal-speed single word if available
  if (audioUrl && !slow && clean.split(' ').length <= 2) {
    try {
      const a = new Audio(audioUrl);
      onStart?.();
      a.onended = () => onEnd?.();
      a.onerror = () => speakTTS(clean, slow, onStart, onEnd);
      a.play().catch(() => speakTTS(clean, slow, onStart, onEnd));
      return;
    } catch {
      // Fallback to SpeechSynthesis
    }
  }
  speakTTS(clean, slow, onStart, onEnd);
}

function speakTTS(text, slow, onStart, onEnd) {
  if (!('speechSynthesis' in window)) {
    onEnd?.();
    return;
  }
  try {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = voiceAccent;
    u.rate = slow ? Math.max(0.55, speechRate * 0.68) : speechRate;
    const voices = window.speechSynthesis.getVoices();
    const preferred =
      voices.find((v) => v.lang.toLowerCase() === voiceAccent.toLowerCase() && /natural|google|zira|david|aria|jenny|sonia|ryan/i.test(v.name)) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(voiceAccent.toLowerCase())) ||
      voices.find((v) => v.lang.toLowerCase().startsWith('en'));
    if (preferred) u.voice = preferred;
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
