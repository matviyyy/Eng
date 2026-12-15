"""Live Grammar Sentence Checker (Free Keyless LanguageTool API) & Optional Gemini/Groq AI Tutor."""

from __future__ import annotations

import json
import random
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from backend.database import Database
from backend.dictionary_service import _batch_translate_en_uk
from backend.grammar_data import GRAMMAR_TOPICS_BY_ID
from backend.grammar_engine import generate_exercises


# Light topic-usage heuristics to verify whether a user's free-written sentence actually practices the target rule
TOPIC_USAGE_HINTS: dict[str, tuple[str, str]] = {
    "to_be": (r"\b(am|is|are|isn't|aren't|'m|'s|'re)\b", "Використай форму am / is / are."),
    "present_continuous": (r"\b(am|is|are|'m|'s|'re|isn't|aren't)\s+(?:not\s+)?[a-z]+ing\b", "Потрібна конструкція am/is/are + V-ing."),
    "future_will_going_to": (r"\b(will|won't|'ll|going to)\b", "Використай will / won't або be going to."),
    "present_perfect": (r"\b(have|has|haven't|hasn't|'ve|'s)\s+(?:already\s+|just\s+|never\s+|ever\s+|not\s+)?[a-z]+\b", "Потрібна конструкція have / has + V3."),
    "past_continuous_vs_simple": (r"\b(was|were|wasn't|weren't)\s+[a-z]+ing\b", "Використай was/were + V-ing для фонової дії."),
    "conditionals_0_1": (r"\b(if|unless|when|as soon as)\b", "Додай умовний сполучник if / unless."),
    "conditionals_2_3": (r"\b(if)\b.*\b(would|wouldn't|'d|could|might)\b|\b(would|wouldn't|'d)\b.*\bif\b", "Поєднай if + Past Simple/Perfect та would (+ have + V3)."),
    "passive_voice": (r"\b(am|is|are|was|were|been|be)\s+(?:not\s+)?[a-z]+(?:ed|en|t|n|k|g)\b", "Використай пасив: be (is/was/were/will be) + V3."),
    "past_perfect": (r"\b(had|hadn't|'d)\s+(?:already\s+|just\s+|never\s+|not\s+)?[a-z]+\b", "Потрібен Past Perfect: had + V3."),
    "reported_speech": (r"\b(said|told|asked|explained|mentioned|promised)\b", "Використай дієслово переказу: said / told / asked."),
    "relative_clauses": (r"\b(who|which|that|whose|where|when)\b", "Використай сполучне слово who / which / that / whose / where."),
    "used_to": (r"\b(used to|use to)\b", "Використай used to / didn't use to або be/get used to."),
    "modals_basic": (r"\b(can|can't|could|must|mustn't|should|shouldn't|have to|has to|don't have to)\b", "Використай модальне дієслово can / should / must / have to."),
    "modals_deduction": (r"\b(must|might|may|could|can't)\s+(have\s+|be\s+)", "Використай must / might / can't + be або have + V3."),
    "inversion_wishes": (r"\b(wish|if only|never\s+(?:have|did|do|had)|not only\s+(?:did|do|does|have|had)|rarely\s+(?:do|does|did|have)|no sooner)\b", "Використай I wish / If only або інверсію (Never have I..., Not only did...)."),
    "articles_basic": (r"\b(a|an|the)\b", "Використай артикль a / an / the."),
    "prepositions_time_place": (r"\b(in|on|at)\b", "Використай прийменник in / on / at."),
    "countable_quantifiers": (r"\b(much|many|some|any|a lot of|a few|a little|few|little)\b", "Використай much / many / some / any / a few / a little."),
}


class GrammarService:
    def __init__(self, db: Database):
        self.db = db

    def get_ai_config(self) -> dict[str, Any]:
        s = self.db.get_app_settings()
        provider = (s.get("ai_provider") or "gemini").strip().lower()
        key = (s.get("ai_api_key") or "").strip()
        return {
            "provider": provider if provider in ("gemini", "groq") else "gemini",
            "configured": bool(key),
        }

    def check_sentence(self, sentence: str, topic_id: str = "", include_ai: bool = True) -> dict[str, Any]:
        text = re.sub(r"\s+", " ", (sentence or "")).strip()
        if not text:
            return {"error": "Введи англійське речення для перевірки."}
        if len(text) > 800:
            text = text[:800].strip()

        issues: list[dict[str, Any]] = []
        corrected = text
        source = "languagetool"

        # 1. Free Keyless LanguageTool Public API (POST https://api.languagetool.org/v2/check)
        try:
            form = urllib.parse.urlencode({"text": text, "language": "en-US", "enabledOnly": "false"}).encode("utf-8")
            req = urllib.request.Request(
                "https://api.languagetool.org/v2/check",
                data=form,
                method="POST",
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                    "User-Agent": "LexiQuest/1.3 (Personal English Learner)",
                },
            )
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                lt_data = json.loads(resp.read().decode("utf-8", errors="replace"))

            raw_matches = lt_data.get("matches") if isinstance(lt_data, dict) else []
            # Build corrected sentence applying non-overlapping top replacements right-to-left
            chars = list(text)
            applied_ranges: list[tuple[int, int]] = []
            en_messages: list[str] = []

            for m in (raw_matches or [])[:8]:
                off = int(m.get("offset", 0))
                length = int(m.get("length", 0))
                msg = str(m.get("message") or "").strip()
                repls = [str(r.get("value") or "") for r in (m.get("replacements") or [])[:4] if r.get("value")]
                rule = m.get("rule") if isinstance(m.get("rule"), dict) else {}
                cat = rule.get("category") if isinstance(rule.get("category"), dict) else {}
                issues.append(
                    {
                        "offset": off,
                        "length": length,
                        "bad_text": text[off : off + length],
                        "message_en": msg,
                        "message_uk": "",
                        "category": str(cat.get("name") or "Grammar"),
                        "replacements": repls,
                    }
                )
                en_messages.append(msg)

            # Translate LanguageTool messages to Ukrainian in one batch!
            if en_messages:
                uk_msgs = _batch_translate_en_uk(en_messages)
                for iss, uk_m in zip(issues, uk_msgs):
                    iss["message_uk"] = uk_m or iss["message_en"]

            # Apply top replacements right-to-left
            for iss in sorted(issues, key=lambda x: x["offset"], reverse=True):
                if not iss["replacements"]:
                    continue
                s0, s1 = iss["offset"], iss["offset"] + iss["length"]
                if any(not (s1 <= a0 or s0 >= a1) for a0, a1 in applied_ranges):
                    continue
                applied_ranges.append((s0, s1))
                chars[s0:s1] = list(iss["replacements"][0])
            corrected = "".join(chars)
        except Exception:
            source = "offline_basic"
            # Minimal offline sanity check if no internet
            if text and text[0].islower():
                corrected = text[0].upper() + text[1:]
                issues.append(
                    {
                        "offset": 0,
                        "length": 1,
                        "bad_text": text[0],
                        "message_en": "Start the sentence with a capital letter.",
                        "message_uk": "Речення варто починати з великої літери.",
                        "category": "Capitalization",
                        "replacements": [text[0].upper()],
                    }
                )

        # 2. Check target rule usage if practicing a specific grammar topic
        rule_used = True
        rule_tip = ""
        if topic_id and topic_id in TOPIC_USAGE_HINTS:
            pat, hint_txt = TOPIC_USAGE_HINTS[topic_id]
            if not re.search(pat, text, flags=re.IGNORECASE):
                rule_used = False
                rule_tip = hint_txt

        # 3. Optional AI Tutor review (if user saved free Gemini / Groq key in Settings)
        ai_feedback = None
        if include_ai and self.get_ai_config()["configured"]:
            ai_feedback = self._ai_review_sentence(text, topic_id)

        is_perfect = len(issues) == 0 and rule_used
        return {
            "original": text,
            "corrected": corrected,
            "is_perfect": is_perfect,
            "issues": issues,
            "rule_used": rule_used,
            "rule_tip": rule_tip,
            "source": source,
            "ai_feedback": ai_feedback,
        }

    # ------------------------------------------------------------------
    # Optional Free AI Tutor (Google Gemini / Groq)
    # ------------------------------------------------------------------

    def _call_llm_json(self, prompt_text: str) -> dict[str, Any] | None:
        s = self.db.get_app_settings()
        provider = (s.get("ai_provider") or "gemini").strip().lower()
        api_key = (s.get("ai_api_key") or "").strip()
        if not api_key:
            return None

        try:
            if provider == "groq":
                body = json.dumps(
                    {
                        "model": "llama-3.3-70b-versatile",
                        "messages": [
                            {"role": "system", "content": "You are an expert English grammar tutor for Ukrainian learners. Always respond with valid JSON only."},
                            {"role": "user", "content": prompt_text},
                        ],
                        "temperature": 0.4,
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
                        "User-Agent": "LexiQuest/1.3",
                    },
                )
                with urllib.request.urlopen(req, timeout=14.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                content = data["choices"][0]["message"]["content"]
            else:
                # Google Gemini 2.5 Flash (free tier)
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={urllib.parse.quote(api_key)}"
                body = json.dumps(
                    {
                        "contents": [{"parts": [{"text": prompt_text}]}],
                        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=body,
                    method="POST",
                    headers={"Content-Type": "application/json", "User-Agent": "LexiQuest/1.3"},
                )
                with urllib.request.urlopen(req, timeout=14.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                content = data["candidates"][0]["content"]["parts"][0]["text"]

            # Strip markdown code fences if any
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.IGNORECASE)
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _ai_review_sentence(self, sentence: str, topic_id: str = "") -> dict[str, Any] | None:
        topic = GRAMMAR_TOPICS_BY_ID.get(topic_id, {})
        topic_str = f"{topic.get('title', '')} ({topic.get('cefr', '')})" if topic else "General English Grammar"
        prompt = (
            f"Evaluate this English sentence written by a Ukrainian learner practicing '{topic_str}':\n"
            f"Sentence: \"{sentence}\"\n\n"
            "Return JSON with exact keys:\n"
            '{"verdict_uk": "short Ukrainian summary of correctness/mistakes", '
            '"natural_paraphrase": "how a native speaker would say it naturally", '
            '"tip_uk": "one helpful Ukrainian grammar tip"}'
        )
        res = self._call_llm_json(prompt)
        if not res:
            return None
        return {
            "verdict_uk": str(res.get("verdict_uk") or ""),
            "natural_paraphrase": str(res.get("natural_paraphrase") or ""),
            "tip_uk": str(res.get("tip_uk") or ""),
        }

    def generate_ai_exercises(self, topic_id: str, profile_id: int, count: int = 6) -> dict[str, Any]:
        topic = GRAMMAR_TOPICS_BY_ID.get(topic_id)
        if not topic:
            return {"exercises": generate_exercises(topic_id, count=count), "source": "procedural"}
        if not self.get_ai_config()["configured"]:
            return {"exercises": generate_exercises(topic_id, count=count), "source": "procedural"}

        # Pull up to 8 words from user's own LexiQuest dictionary for personalized drills!
        user_words = self.db.list_words(profile_id)[:40]
        picked_words = [w["word"] for w in random.sample(user_words, min(8, len(user_words)))] if user_words else []
        words_note = f"Naturally incorporate some of these vocabulary words: {', '.join(picked_words)}." if picked_words else ""

        n = max(4, min(10, int(count or 6)))
        prompt = (
            f"Generate {n} unique English grammar fill-in-the-blank exercises for Ukrainian learners on topic:\n"
            f"Topic: {topic['title']} ({topic['cefr']}) — {topic['title_uk']}.\n"
            f"{words_note}\n"
            "Return JSON with key 'exercises' containing a list of objects, each with:\n"
            '{"prompt": "Sentence with ___ blank", "answer": "exact correct fill", '
            '"options": ["correct", "distractor1", "distractor2", "distractor3"], '
            '"explanation_uk": "concise Ukrainian explanation why the answer is right"}'
        )
        res = self._call_llm_json(prompt)
        raw_list = res.get("exercises") if isinstance(res, dict) else None
        validated: list[dict[str, Any]] = []
        if isinstance(raw_list, list):
            for idx, item in enumerate(raw_list):
                if not isinstance(item, dict):
                    continue
                p_txt = str(item.get("prompt") or "").strip()
                ans = str(item.get("answer") or "").strip()
                opts = [str(o).strip() for o in (item.get("options") or []) if str(o).strip()]
                exp = str(item.get("explanation_uk") or "").strip()
                if p_txt and ans and len(opts) >= 3:
                    if ans not in opts:
                        opts[0] = ans
                    random.shuffle(opts)
                    validated.append(
                        {
                            "idx": idx,
                            "topic_id": topic_id,
                            "topic_title": topic["title"],
                            "cefr": topic["cefr"],
                            "format": "choice",
                            "prompt": p_txt,
                            "answer": ans,
                            "accepted_answers": [ans],
                            "options": opts[:4],
                            "explanation_uk": exp or topic["short_desc"],
                            "hint": "",
                            "ai_generated": True,
                        }
                    )

        if len(validated) >= 3:
            return {"exercises": validated, "source": self.get_ai_config()["provider"]}
        return {"exercises": generate_exercises(topic_id, count=count), "source": "procedural_fallback"}
