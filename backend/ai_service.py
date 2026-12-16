"""Shared Pure-Python stdlib AI Service (Google Gemini & Groq Llama) with SQLite Caching.

Used across LexiQuest modules:
- Grammar Academy (sentence review & personalized exercises)
- Stage 4: Long Personalized Stories & AI Roleplay Studio (multi-turn chat)
- Stage 5: Word Families & Synonym Nuances (cached permanently in SQLite)
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from backend.database import Database


GEMINI_TEXT_MODEL = "gemini-2.5-flash"
GROQ_TEXT_MODEL = "llama-3.3-70b-versatile"


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Robustly extracts a JSON object from an LLM response (handles code fences & extra prose)."""
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    # Fallback: locate outermost {...}
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return None


class AIService:
    """Unified Gemini / Groq JSON & multi-turn LLM client with SQLite cache and transient retry."""

    def __init__(self, db: Database):
        self.db = db

    def get_config(self) -> dict[str, Any]:
        s = self.db.get_app_settings()
        provider = (s.get("ai_provider") or "gemini").strip().lower()
        if provider not in ("gemini", "groq"):
            provider = "gemini"
        key = (s.get("ai_api_key") or "").strip()
        return {
            "provider": provider,
            "configured": bool(key),
            "model": GROQ_TEXT_MODEL if provider == "groq" else GEMINI_TEXT_MODEL,
        }

    def _get_credentials(self) -> tuple[str, str]:
        s = self.db.get_app_settings()
        provider = (s.get("ai_provider") or "gemini").strip().lower()
        if provider not in ("gemini", "groq"):
            provider = "gemini"
        key = (s.get("ai_api_key") or "").strip()
        return provider, key

    def call_json(
        self,
        prompt: str,
        *,
        system_prompt: str = "You are an expert English language tutor for Ukrainian learners. Always respond with valid JSON only.",
        temperature: float = 0.4,
        max_tokens: int = 2048,
        timeout: float = 20.0,
        cache_namespace: str = "",
        cache_key: str = "",
        cache_ttl_days: int = 0,
    ) -> dict[str, Any] | None:
        """Calls configured LLM expecting a JSON object. Returns parsed dict or None on failure."""
        data, _err = self.call_json_detailed(
            prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            cache_namespace=cache_namespace,
            cache_key=cache_key,
            cache_ttl_days=cache_ttl_days,
        )
        return data

    def call_json_detailed(
        self,
        prompt: str,
        *,
        system_prompt: str = "You are an expert English language tutor for Ukrainian learners. Always respond with valid JSON only.",
        temperature: float = 0.4,
        max_tokens: int = 2048,
        timeout: float = 20.0,
        cache_namespace: str = "",
        cache_key: str = "",
        cache_ttl_days: int = 0,
    ) -> tuple[dict[str, Any] | None, str]:
        """Same as call_json, returning `(parsed_dict, error_message)` for clean UI error reporting."""
        full_cache_key = ""
        if cache_namespace and cache_key:
            norm_k = hashlib.sha256(f"{cache_namespace}|{cache_key}".encode("utf-8")).hexdigest()
            full_cache_key = f"{cache_namespace}:{norm_k[:32]}"
            cached = self.db.get_ai_cache(full_cache_key, max_age_days=cache_ttl_days)
            if isinstance(cached, dict):
                return cached, ""

        messages = [{"role": "user", "content": prompt}]
        parsed, err = self.call_chat_json(
            messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )
        if parsed and full_cache_key:
            self.db.set_ai_cache(full_cache_key, cache_namespace, parsed)
        return parsed, err

    def call_chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        system_prompt: str = "You are an expert English language tutor for Ukrainian learners. Always respond with valid JSON only.",
        temperature: float = 0.5,
        max_tokens: int = 2048,
        timeout: float = 22.0,
    ) -> tuple[dict[str, Any] | None, str]:
        """Multi-turn LLM chat expecting a JSON object response (for Roleplay, Stories, Tutor)."""
        provider, api_key = self._get_credentials()
        if not api_key:
            return None, "AI API-ключ (Gemini або Groq) не налаштований у Налаштуваннях."

        last_err = ""
        for attempt in range(2):
            try:
                if provider == "groq":
                    raw_text = self._request_groq(
                        api_key, messages, system_prompt, temperature, max_tokens, timeout
                    )
                else:
                    raw_text = self._request_gemini(
                        api_key, messages, system_prompt, temperature, max_tokens, timeout
                    )
                parsed = _extract_json_object(raw_text)
                if parsed is not None:
                    return parsed, ""
                last_err = "AI повернув некоректний формат JSON. Спробуй ще раз."
            except urllib.error.HTTPError as he:
                code = he.code
                if code in (401, 403):
                    return None, "Недійсний API-ключ AI. Перевір ключ у Налаштуваннях."
                if code == 429:
                    last_err = "Перевищено безкоштовний ліміт запитів AI. Спробуй через кілька секунд."
                    if attempt == 0:
                        time.sleep(1.0)
                        continue
                elif code >= 500:
                    last_err = f"Сервер AI тимчасово перевантажений (HTTP {code})."
                    if attempt == 0:
                        time.sleep(0.8)
                        continue
                else:
                    last_err = f"Помилка AI-запиту (HTTP {code})."
            except Exception as exc:
                last_err = f"Не вдалося з'єднатися з AI: {exc}"
                if attempt == 0:
                    time.sleep(0.6)
                    continue
            break
        return None, last_err

    def _request_groq(
        self,
        api_key: str,
        messages: list[dict[str, str]],
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> str:
        chat_msgs: list[dict[str, str]] = []
        if system_prompt:
            chat_msgs.append({"role": "system", "content": system_prompt})
        for m in messages:
            role = "assistant" if m.get("role") == "assistant" else "user"
            chat_msgs.append({"role": role, "content": str(m.get("content") or "")})

        body = json.dumps(
            {
                "model": GROQ_TEXT_MODEL,
                "messages": chat_msgs,
                "temperature": float(temperature),
                "max_tokens": int(max_tokens),
                "response_format": {"type": "json_object"},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "LexiQuest/1.5",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return str(data["choices"][0]["message"]["content"] or "")

    def _request_gemini(
        self,
        api_key: str,
        messages: list[dict[str, str]],
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> str:
        contents = []
        for m in messages:
            role = "model" if m.get("role") == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": str(m.get("content") or "")}]})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": float(temperature),
                "maxOutputTokens": int(max_tokens),
                "responseMimeType": "application/json",
            },
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TEXT_MODEL}:generateContent"
            f"?key={urllib.parse.quote(api_key)}"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "LexiQuest/1.5"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return str(data["candidates"][0]["content"]["parts"][0]["text"] or "")

    def test_connection(self) -> dict[str, Any]:
        cfg = self.get_config()
        if not cfg["configured"]:
            return {"ok": False, "provider": cfg["provider"], "message": "API-ключ не збережено."}
        t0 = time.monotonic()
        res, err = self.call_json_detailed(
            'Return JSON: {"ok": true, "greeting": "Hello from LexiQuest AI!"}',
            temperature=0.0,
            max_tokens=120,
            timeout=12.0,
        )
        ms = int((time.monotonic() - t0) * 1000)
        if res and res.get("ok"):
            return {
                "ok": True,
                "provider": cfg["provider"],
                "model": cfg["model"],
                "latency_ms": ms,
                "message": f"Підключення успішне ({cfg['provider'].upper()} · {ms} мс)!",
            }
        return {
            "ok": False,
            "provider": cfg["provider"],
            "model": cfg["model"],
            "message": err or "AI не відповів коректно.",
        }
