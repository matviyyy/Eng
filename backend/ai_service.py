"""Shared Pure-Python stdlib AI Service (Google Gemini & Groq) with Live Model Auto-Discovery & SQLite Caching.

Used across LexiQuest modules:
- Grammar Academy (sentence review & personalized exercises)
- Stage 4: Long Personalized Stories & AI Roleplay Studio (multi-turn chat)
- Stage 5: Word Families & Synonym Nuances (cached permanently in SQLite)

Auto-discovers active models from Google Gemini (/v1beta/models) and Groq (/openai/v1/models)
and automatically falls back across candidates whenever a model returns HTTP 404/400/429,
so model deprecations never break the app.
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


# Fallback model lists (used only if live /models discovery is temporarily unreachable)
GEMINI_FALLBACK_MODELS: list[str] = [
    "gemini-flash-latest",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]
GROQ_FALLBACK_MODELS: list[str] = [
    "llama-3.3-70b-versatile",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "llama-3.1-8b-instant",
]

GEMINI_TEXT_MODEL = GEMINI_FALLBACK_MODELS[0]
GROQ_TEXT_MODEL = GROQ_FALLBACK_MODELS[0]

_GEMINI_SKIP_RE = re.compile(
    r"(?:embedding|embed|tts|audio|imagen|image|veo|aqa|bison|gecko|robotics|computer-use|live|native-audio|thinking-exp|vision-only)",
    re.IGNORECASE,
)
_GROQ_SKIP_RE = re.compile(
    r"(?:whisper|guard|prompt-guard|safeguard|playai|tts|orpheus|allam|embed|audio|speech|moderation|distil-whisper|compound-mini)",
    re.IGNORECASE,
)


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


def _extract_http_error_detail(he: urllib.error.HTTPError) -> str:
    try:
        raw = he.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return ""
        data = json.loads(raw)
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"]).strip()[:220]
            if isinstance(err, str):
                return err.strip()[:220]
            if data.get("message"):
                return str(data["message"]).strip()[:220]
        return raw[:220]
    except Exception:
        return ""


def _parse_version_num(model_id: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", model_id.lower())
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return 0.0


def _rank_gemini_model(model_id: str) -> tuple[int, float, int, int, int]:
    """Higher tuple = better default text/JSON chat model for LexiQuest."""
    low = model_id.lower()
    is_flash = 1 if "flash" in low else 0
    is_latest = 1 if low == "gemini-flash-latest" else 0
    ver = _parse_version_num(low)
    not_lite = 0 if "lite" in low else 1
    not_preview = 0 if ("preview" in low or "exp" in low or "001" in low) else 1
    return (is_flash, ver + (0.05 if is_latest else 0.0), not_lite, not_preview, -len(low))


def _rank_groq_model(model_id: str) -> tuple[int, int, int, int]:
    """Higher tuple = better general chat/JSON model on Groq."""
    low = model_id.lower()
    family_score = 0
    if "llama-4" in low or "llama4" in low:
        family_score = 50
    elif "llama-3.3" in low:
        family_score = 45
    elif "qwen" in low:
        family_score = 42
    elif "gpt-oss" in low:
        family_score = 40
    elif "llama-3.1" in low or "llama3" in low:
        family_score = 35
    elif "gemma" in low or "mistral" in low or "kimi" in low or "deepseek" in low:
        family_score = 30
    else:
        family_score = 10

    # Extract parameter size hint (e.g. 70b, 120b, 32b, 17b, 8b)
    size_m = re.search(r"(\d+)b\b", low)
    size_val = int(size_m.group(1)) if size_m else 16
    # Prefer versatile/instruct 17B-120B models over tiny models
    size_score = min(120, size_val)
    is_instruct = 1 if any(k in low for k in ("versatile", "instruct", "instant", "chat")) else 0
    not_preview = 0 if "preview" in low else 1
    return (family_score, is_instruct, size_score, not_preview)


class AIService:
    """Unified Gemini / Groq JSON & multi-turn LLM client with live model auto-discovery & SQLite cache."""

    def __init__(self, db: Database):
        self.db = db
        self._active_model_mem: dict[str, str] = {}

    def _key_tag(self, provider: str, api_key: str) -> str:
        return f"{provider}:{hashlib.sha256(api_key.encode('utf-8')).hexdigest()[:12]}"

    def _get_cached_model(self, provider: str, api_key: str) -> str:
        tag = self._key_tag(provider, api_key)
        if tag in self._active_model_mem:
            return self._active_model_mem[tag]
        cached = self.db.get_ai_cache(f"active_model_v2:{tag}", max_age_days=3)
        if isinstance(cached, dict) and cached.get("model"):
            m = str(cached["model"])
            self._active_model_mem[tag] = m
            return m
        return ""

    def _set_cached_model(self, provider: str, api_key: str, model_id: str) -> None:
        tag = self._key_tag(provider, api_key)
        self._active_model_mem[tag] = model_id
        self.db.set_ai_cache(f"active_model_v2:{tag}", "ai_model", {"model": model_id})

    def _clear_cached_model(self, provider: str, api_key: str) -> None:
        tag = self._key_tag(provider, api_key)
        self._active_model_mem.pop(tag, None)

    def get_config(self) -> dict[str, Any]:
        s = self.db.get_app_settings()
        provider = (s.get("ai_provider") or "gemini").strip().lower()
        if provider not in ("gemini", "groq"):
            provider = "gemini"
        key = (s.get("ai_api_key") or "").strip()
        model = self._get_cached_model(provider, key) if key else ""
        if not model:
            model = GROQ_TEXT_MODEL if provider == "groq" else GEMINI_TEXT_MODEL
        return {
            "provider": provider,
            "configured": bool(key),
            "model": model,
        }

    def _get_credentials(self) -> tuple[str, str]:
        s = self.db.get_app_settings()
        provider = (s.get("ai_provider") or "gemini").strip().lower()
        if provider not in ("gemini", "groq"):
            provider = "gemini"
        key = (s.get("ai_api_key") or "").strip()
        return provider, key

    def discover_models(self, provider: str, api_key: str, timeout: float = 8.0) -> list[str]:
        """Queries the live provider /models endpoint and returns ranked active chat model IDs."""
        if not api_key:
            return []
        try:
            if provider == "groq":
                req = urllib.request.Request(
                    "https://api.groq.com/openai/v1/models",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "User-Agent": "LexiQuest/2.0",
                    },
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                cands: list[str] = []
                for item in data.get("data") or []:
                    mid = str(item.get("id") or "").strip()
                    if not mid or _GROQ_SKIP_RE.search(mid):
                        continue
                    if item.get("active") is False:
                        continue
                    cands.append(mid)
                cands.sort(key=_rank_groq_model, reverse=True)
                return cands[:12]

            # Google Gemini
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models"
                f"?pageSize=100&key={urllib.parse.quote(api_key)}"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "LexiQuest/2.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            cands = []
            for item in data.get("models") or []:
                methods = item.get("supportedGenerationMethods") or []
                if "generateContent" not in methods:
                    continue
                raw_name = str(item.get("name") or "").strip()
                mid = raw_name.removeprefix("models/")
                if not mid.lower().startswith("gemini-"):
                    continue
                if _GEMINI_SKIP_RE.search(mid):
                    continue
                cands.append(mid)
            cands.sort(key=_rank_gemini_model, reverse=True)
            return cands[:12]
        except Exception:
            return []

    def _build_candidate_models(self, provider: str, api_key: str, force_discover: bool = False) -> list[str]:
        seen: set[str] = set()
        ordered: list[str] = []

        def add_all(items: list[str]) -> None:
            for m in items:
                if m and m not in seen:
                    seen.add(m)
                    ordered.append(m)

        cached = "" if force_discover else self._get_cached_model(provider, api_key)
        if cached:
            add_all([cached])

        # If no working model cached yet (or forced after 404), query live /models FIRST!
        if not cached or force_discover:
            discovered = self.discover_models(provider, api_key)
            add_all(discovered)

        add_all(GROQ_FALLBACK_MODELS if provider == "groq" else GEMINI_FALLBACK_MODELS)
        return ordered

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
        """Multi-turn LLM chat expecting a JSON object response (with automatic live model fallback on 404/400/429)."""
        provider, api_key = self._get_credentials()
        if not api_key:
            return None, "AI API-ключ (Gemini або Groq) не налаштований у Налаштуваннях."

        candidates = self._build_candidate_models(provider, api_key, force_discover=False)
        discovered_extra = False
        tried: set[str] = set()
        last_err = ""

        idx = 0
        while idx < len(candidates) and len(tried) < 5:
            model_id = candidates[idx]
            idx += 1
            if model_id in tried:
                continue
            tried.add(model_id)

            for attempt in range(2):
                try:
                    if provider == "groq":
                        raw_text = self._request_groq(
                            api_key, model_id, messages, system_prompt, temperature, max_tokens, timeout
                        )
                    else:
                        raw_text = self._request_gemini(
                            api_key, model_id, messages, system_prompt, temperature, max_tokens, timeout
                        )
                    parsed = _extract_json_object(raw_text)
                    if parsed is not None:
                        self._set_cached_model(provider, api_key, model_id)
                        return parsed, ""
                    last_err = f"AI ({model_id}) повернув некоректний формат JSON. Спробуй ще раз."
                    if attempt == 0:
                        continue
                    # Try next model candidate if this one failed JSON twice
                    break
                except urllib.error.HTTPError as he:
                    code = he.code
                    detail = _extract_http_error_detail(he)
                    low_detail = detail.lower()

                    if code in (401, 403):
                        hint = f" ({detail})" if detail else ""
                        return None, f"Недійсний API-ключ AI або немає доступу{hint}. Перевір провайдера й ключ у Налаштуваннях."

                    if code == 400 and ("api key not valid" in low_detail or "invalid api key" in low_detail):
                        return None, "Недійсний API-ключ AI. Перевір, чи обрано правильного провайдера (Gemini vs Groq) і ключ."

                    # Model deprecated / not found / unsupported / per-model quota -> discover & try next candidate!
                    if code == 404 or (
                        code == 400 and any(w in low_detail for w in ("model", "not found", "decommissioned", "deprecated", "unsupported", "json"))
                    ):
                        self._clear_cached_model(provider, api_key)
                        last_err = f"Модель {model_id} недоступна (HTTP {code}{f': {detail}' if detail else ''})."
                        if not discovered_extra:
                            discovered_extra = True
                            for dm in self.discover_models(provider, api_key):
                                if dm not in candidates:
                                    candidates.insert(idx, dm)
                        break  # immediately move to next candidate model

                    if code == 429:
                        last_err = f"Перевищено безкоштовний ліміт запитів AI (HTTP 429{f': {detail}' if detail else ''})."
                        if not discovered_extra:
                            discovered_extra = True
                            for dm in self.discover_models(provider, api_key):
                                if dm not in candidates:
                                    candidates.append(dm)
                        if attempt == 0:
                            time.sleep(0.8)
                            continue
                        break  # try another model with separate free-tier bucket!

                    if code >= 500:
                        last_err = f"Сервер AI тимчасово перевантажений (HTTP {code})."
                        if attempt == 0:
                            time.sleep(0.8)
                            continue
                        break

                    last_err = f"Помилка AI-запиту (HTTP {code}{f': {detail}' if detail else ''})."
                    break
                except Exception as exc:
                    last_err = f"Не вдалося з'єднатися з AI: {exc}"
                    if attempt == 0:
                        time.sleep(0.6)
                        continue
                    break

        return None, last_err or "Не вдалося отримати відповідь від AI."

    def _request_groq(
        self,
        api_key: str,
        model_id: str,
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
                "model": model_id,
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
                "User-Agent": "LexiQuest/2.0",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return str((data.get("choices") or [{}])[0].get("message", {}).get("content") or "")

    def _request_gemini(
        self,
        api_key: str,
        model_id: str,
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
                "maxOutputTokens": max(256, int(max_tokens)),
                "responseMimeType": "application/json",
            },
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model_id, safe='')}:generateContent"
            f"?key={urllib.parse.quote(api_key)}"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "LexiQuest/2.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))

        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = (candidates[0].get("content") or {}).get("parts") or []
        # Skip internal thinking parts (Gemini 2.5/3.x) and collect the actual JSON output text
        non_thought = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought") and p.get("text")]
        if non_thought:
            return "\n".join(non_thought)
        all_txt = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text")]
        return "\n".join(all_txt)

    def test_connection(self) -> dict[str, Any]:
        cfg = self.get_config()
        if not cfg["configured"]:
            return {"ok": False, "provider": cfg["provider"], "message": "API-ключ не збережено."}
        provider, api_key = self._get_credentials()
        # Force fresh model discovery on explicit Test Connection so a newly pasted key always picks its best live model
        self._clear_cached_model(provider, api_key)
        t0 = time.monotonic()
        res, err = self.call_json_detailed(
            'Return JSON: {"ok": true, "greeting": "Hello from LexiQuest AI!"}',
            temperature=0.0,
            max_tokens=512,
            timeout=15.0,
        )
        ms = int((time.monotonic() - t0) * 1000)
        fresh_cfg = self.get_config()
        if res and res.get("ok"):
            return {
                "ok": True,
                "provider": fresh_cfg["provider"],
                "model": fresh_cfg["model"],
                "latency_ms": ms,
                "message": f"Підключення успішне ({fresh_cfg['provider'].upper()} · {fresh_cfg['model']} · {ms} мс)!",
            }
        return {
            "ok": False,
            "provider": fresh_cfg["provider"],
            "model": fresh_cfg["model"],
            "message": err or "AI не відповів коректно.",
        }
