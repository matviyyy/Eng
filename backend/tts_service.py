"""Pure-Python stdlib Audio & Neural TTS Service for LexiQuest.

Zero external pip dependencies:
1. Official Google Gemini Neural TTS (`gemini-2.5-flash-preview-tts`) when the user has a Gemini API key
   configured in Settings — synthesizes studio-quality WAV audio and caches it locally in `data/tts_cache/`.
2. Trusted Dictionary Human-Audio Proxy & Local Cache — caches real human pronunciations from dictionary
   APIs (US/UK MP3) locally for instant 0ms & offline playback across PC and home Wi-Fi devices.
3. Automatic LRU disk cache pruning + cache stats/clear API.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Any

from backend.database import Database


GEMINI_TTS_MODEL = "gemini-2.5-flash-preview-tts"

GEMINI_VOICES: list[dict[str, str]] = [
    {"id": "Aoede", "name": "Aoede (Studio Female)", "accent": "en-US", "gender": "female", "style": "Природний, теплий, чіткий"},
    {"id": "Puck", "name": "Puck (Studio Male)", "accent": "en-US", "gender": "male", "style": "Живий, сучасний, дружній"},
    {"id": "Kore", "name": "Kore (Studio Female)", "accent": "en-US", "gender": "female", "style": "Впевнений, дикторський"},
    {"id": "Charon", "name": "Charon (Studio Male)", "accent": "en-US", "gender": "male", "style": "Глибокий, спокійний"},
    {"id": "Zephyr", "name": "Zephyr (Studio Female)", "accent": "en-GB", "gender": "female", "style": "Легкий, виразний"},
    {"id": "Fenrir", "name": "Fenrir (Studio Male)", "accent": "en-GB", "gender": "male", "style": "Енергійний, чіткий"},
    {"id": "Leda", "name": "Leda (Studio Female)", "accent": "en-US", "gender": "female", "style": "М'який, академічний"},
    {"id": "Orus", "name": "Orus (Studio Male)", "accent": "en-US", "gender": "male", "style": "Стриманий, діловий"},
]

GEMINI_VOICE_IDS: set[str] = {v["id"] for v in GEMINI_VOICES}

ALLOWED_AUDIO_PROXY_HOSTS: set[str] = {
    "api.dictionaryapi.dev",
    "media.merriam-webster.com",
    "ssl.gstatic.com",
    "lex-audio.useremarkable.com",
    "audio.oxforddictionaries.com",
    "dictionary.cambridge.org",
}


def pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1, sample_width: int = 2) -> bytes:
    """Wraps raw linear PCM (L16) bytes into a standard WAV container using stdlib wave."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _parse_pcm_sample_rate(mime_type: str) -> int:
    m = re.search(r"rate=(\d+)", mime_type or "", flags=re.IGNORECASE)
    if m:
        sr = int(m.group(1))
        if 8000 <= sr <= 48000:
            return sr
    return 24000


class TTSService:
    """Thread-safe Neural TTS + Human Audio Cache service."""

    def __init__(self, db: Database, cache_dir: Path, max_cache_mb: int = 150):
        self.db = db
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_cache_bytes = max(10, int(max_cache_mb)) * 1024 * 1024
        self._lock = threading.RLock()
        self._prune_counter = 0

    def list_voices(self) -> list[dict[str, str]]:
        return list(GEMINI_VOICES)

    def get_tts_status(self) -> dict[str, Any]:
        cfg = self.db.get_app_settings()
        provider = (cfg.get("ai_provider") or "gemini").strip().lower()
        key = (cfg.get("ai_api_key") or "").strip()
        gemini_ready = provider == "gemini" and bool(key)
        return {
            "gemini_tts_available": gemini_ready,
            "voices": self.list_voices(),
            "cache": self.get_cache_stats(),
        }

    def normalize_text(self, text: str) -> str:
        clean = re.sub(r"\s+", " ", (text or "")).strip()
        if len(clean) > 1200:
            clean = clean[:1200].rsplit(" ", 1)[0].strip()
        return clean

    def resolve_gemini_voice(self, voice: str = "", accent: str = "en-US") -> str:
        v = (voice or "").strip()
        if v in GEMINI_VOICE_IDS:
            return v
        return "Zephyr" if (accent or "").lower().startswith("en-gb") else "Aoede"

    def _cache_path(self, key: str, ext: str = "wav") -> Path:
        return self.cache_dir / f"{key}.{ext}"

    def _write_atomic(self, path: Path, data: bytes) -> None:
        with self._lock:
            tmp = path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
            try:
                tmp.write_bytes(data)
                tmp.replace(path)
            except OSError:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
        self._prune_if_needed()

    def get_cache_stats(self) -> dict[str, Any]:
        files = [f for f in self.cache_dir.iterdir() if f.is_file() and f.suffix in (".wav", ".mp3")]
        total_bytes = sum(f.stat().st_size for f in files)
        return {
            "files": len(files),
            "size_mb": round(total_bytes / (1024 * 1024), 2),
            "max_mb": round(self.max_cache_bytes / (1024 * 1024), 1),
        }

    def clear_cache(self) -> int:
        removed = 0
        with self._lock:
            for f in self.cache_dir.iterdir():
                if f.is_file() and f.suffix in (".wav", ".mp3", ".tmp"):
                    try:
                        f.unlink()
                        removed += 1
                    except OSError:
                        pass
        return removed

    def _prune_if_needed(self) -> None:
        self._prune_counter += 1
        if self._prune_counter % 20 != 0:
            return
        with self._lock:
            entries: list[tuple[float, int, Path]] = []
            total = 0
            for f in self.cache_dir.iterdir():
                if not f.is_file() or f.suffix not in (".wav", ".mp3"):
                    continue
                try:
                    st = f.stat()
                    total += st.st_size
                    entries.append((st.st_mtime, st.st_size, f))
                except OSError:
                    continue
            if total <= self.max_cache_bytes:
                return
            target = int(self.max_cache_bytes * 0.8)
            entries.sort(key=lambda x: x[0])
            for _, sz, f in entries:
                if total <= target:
                    break
                try:
                    f.unlink()
                    total -= sz
                except OSError:
                    pass

    def synthesize_gemini(
        self,
        text: str,
        voice: str = "",
        accent: str = "en-US",
        slow: bool = False,
    ) -> tuple[bytes, str, str]:
        """Synthesizes studio WAV audio via official Gemini TTS API (cached on disk).
        Returns (audio_bytes, content_type, source_tag).
        """
        clean = self.normalize_text(text)
        if not clean:
            raise ValueError("Порожній текст для озвучення")

        resolved_voice = self.resolve_gemini_voice(voice, accent)
        accent_label = "British English" if (accent or "").lower().startswith("en-gb") else "American English"
        pace_key = "slow" if slow else "normal"

        cache_raw = f"gemini-v1|{resolved_voice}|{accent_label}|{pace_key}|{clean}".encode("utf-8")
        key = hashlib.sha256(cache_raw).hexdigest()
        cpath = self._cache_path(key, "wav")

        if cpath.is_file() and cpath.stat().st_size >= 256:
            try:
                os.utime(cpath, None)
            except OSError:
                pass
            return cpath.read_bytes(), "audio/wav", "cache"

        cfg = self.db.get_app_settings()
        provider = (cfg.get("ai_provider") or "gemini").strip().lower()
        api_key = (cfg.get("ai_api_key") or "").strip()
        if provider != "gemini" or not api_key:
            raise PermissionError("Gemini API-ключ не налаштований")

        style_prefix = (
            f"Read clearly and slowly in natural {accent_label} for an English learner: "
            if slow
            else f"Read naturally and clearly in {accent_label}: "
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TTS_MODEL}:generateContent"
            f"?key={urllib.parse.quote(api_key)}"
        )
        payload = {
            "contents": [{"parts": [{"text": f"{style_prefix}{clean}"}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": resolved_voice}
                    }
                },
            },
        }
        body_bytes = json.dumps(payload).encode("utf-8")

        def _call_tts_model(model_name: str) -> dict[str, Any]:
            m_url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model_name, safe='')}:generateContent"
                f"?key={urllib.parse.quote(api_key)}"
            )
            m_req = urllib.request.Request(
                m_url,
                data=body_bytes,
                method="POST",
                headers={"Content-Type": "application/json", "User-Agent": "LexiQuest/2.0"},
            )
            with urllib.request.urlopen(m_req, timeout=16.0) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))

        try:
            data = _call_tts_model(GEMINI_TTS_MODEL)
        except urllib.error.HTTPError as he:
            if he.code == 404:
                # Auto-discover any active Gemini *-tts model for this key
                discovered_tts = ""
                try:
                    l_req = urllib.request.Request(
                        f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=100&key={urllib.parse.quote(api_key)}",
                        headers={"User-Agent": "LexiQuest/2.0"},
                    )
                    with urllib.request.urlopen(l_req, timeout=8.0) as lr:
                        ldata = json.loads(lr.read().decode("utf-8", errors="replace"))
                    tts_cands = [
                        str(m.get("name") or "").removeprefix("models/")
                        for m in (ldata.get("models") or [])
                        if "tts" in str(m.get("name") or "").lower()
                        and "generateContent" in (m.get("supportedGenerationMethods") or [])
                    ]
                    if tts_cands:
                        tts_cands.sort(reverse=True)
                        discovered_tts = tts_cands[0]
                except Exception:
                    pass
                if discovered_tts and discovered_tts != GEMINI_TTS_MODEL:
                    try:
                        data = _call_tts_model(discovered_tts)
                    except Exception as exc2:
                        raise RuntimeError(f"Gemini TTS ({discovered_tts}): {exc2}") from exc2
                else:
                    raise RuntimeError(f"Gemini TTS HTTP {he.code}") from he
            else:
                raise RuntimeError(f"Gemini TTS HTTP {he.code}") from he
        except Exception as exc:
            raise RuntimeError(f"Gemini TTS недоступний: {exc}") from exc

        parts = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [])
        )
        inline = None
        for part in parts:
            if isinstance(part, dict) and isinstance(part.get("inlineData"), dict):
                inline = part["inlineData"]
                break
        if not inline or not inline.get("data"):
            raise RuntimeError("Gemini TTS не повернув аудіо")

        raw_audio = base64.b64decode(inline["data"])
        mime = str(inline.get("mimeType") or "audio/L16;rate=24000")
        if "mpeg" in mime or "mp3" in mime:
            wav_bytes = raw_audio
            ctype = "audio/mpeg"
            cpath = self._cache_path(key, "mp3")
        elif "wav" in mime:
            wav_bytes = raw_audio
            ctype = "audio/wav"
        else:
            sr = _parse_pcm_sample_rate(mime)
            wav_bytes = pcm_to_wav_bytes(raw_audio, sample_rate=sr)
            ctype = "audio/wav"

        if len(wav_bytes) < 256:
            raise RuntimeError("Отримано порожній аудіофайл")

        self._write_atomic(cpath, wav_bytes)
        return wav_bytes, ctype, "gemini_neural"

    def fetch_cached_dictionary_audio(self, url: str) -> tuple[bytes, str, str]:
        """Caches trusted dictionary human-spoken MP3 audio locally for 0ms & offline replay."""
        parsed = urllib.parse.urlsplit((url or "").strip())
        if parsed.scheme not in ("http", "https") or parsed.hostname not in ALLOWED_AUDIO_PROXY_HOSTS:
            raise ValueError("Непідтримуване джерело аудіо")

        key = hashlib.sha256(f"dict-mp3|{url}".encode("utf-8")).hexdigest()
        cpath = self._cache_path(key, "mp3")
        if cpath.is_file() and cpath.stat().st_size >= 256:
            try:
                os.utime(cpath, None)
            except OSError:
                pass
            return cpath.read_bytes(), "audio/mpeg", "cache"

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "LexiQuest/1.5 (Personal English Learner)"},
        )
        with urllib.request.urlopen(req, timeout=7.0) as resp:
            audio_bytes = resp.read(2 * 1024 * 1024)
            ctype = resp.headers.get("Content-Type") or "audio/mpeg"
        if len(audio_bytes) < 256:
            raise RuntimeError("Порожнє словникове аудіо")

        self._write_atomic(cpath, audio_bytes)
        return audio_bytes, ctype.split(";")[0].strip() or "audio/mpeg", "dictionary_mp3"
