"""Long Personalized Stories Generator ("Історія з твоїх слів", 2-5 min reading) using AIService."""

from __future__ import annotations

import random
import re
from typing import Any

from backend.ai_service import AIService
from backend.database import Database
from backend.text_analyzer import word_stem_forms


STORY_GENRES: list[dict[str, str]] = [
    {"id": "detective", "label": "🕵️ Детектив / Загадка", "prompt_en": "an engaging modern mystery/detective story with a clever twist"},
    {"id": "fantasy", "label": "🐉 Фентезі / Магія", "prompt_en": "a vivid, imaginative fantasy story with magic, memorable characters, and an intriguing quest"},
    {"id": "daily", "label": "☕ Повсякденне життя", "prompt_en": "a warm, relatable slice-of-life story with natural dialogue"},
    {"id": "adventure", "label": "🧭 Пригоди / Подорож", "prompt_en": "an exciting travel or adventure story with vivid scenes"},
    {"id": "scifi", "label": "🚀 Sci-Fi / Майбутнє", "prompt_en": "an imaginative near-future sci-fi story"},
    {"id": "comedy", "label": "😄 Легка комедія", "prompt_en": "a witty, light-hearted humorous story with funny misunderstandings"},
    {"id": "work_it", "label": "💻 Робота та IT", "prompt_en": "a realistic modern workplace / startup story with lively team conversations"},
]

STORY_GENRE_MAP = {g["id"]: g for g in STORY_GENRES}

STORY_LENGTHS: dict[str, dict[str, Any]] = {
    "medium": {
        "id": "medium",
        "label": "2–3 хв (~450–550 слів)",
        "min_words": 430,
        "max_words": 580,
        "paragraphs": "6–8",
        "default_word_count": 14,
        "max_tokens": 2600,
    },
    "long": {
        "id": "long",
        "label": "4–5 хв (~750–900 слів)",
        "min_words": 720,
        "max_words": 950,
        "paragraphs": "9–12",
        "default_word_count": 20,
        "max_tokens": 4000,
    },
}


def _find_used_target_words(paragraphs: list[str], target_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    full_text = " ".join(paragraphs)
    full_low = full_text.lower()
    text_stems: set[str] = set()
    for tok in re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", full_low):
        text_stems.update(word_stem_forms(tok))

    out = []
    for tw in target_words:
        w = str(tw.get("word") or "").strip()
        wl = w.lower()
        used = False
        if wl and re.search(rf"\b{re.escape(wl)}\b", full_low):
            used = True
        elif " " not in wl and (word_stem_forms(wl) & text_stems):
            used = True
        else:
            for var in (tw.get("spelling_variants") or []):
                vl = str(var or "").strip().lower()
                if vl and re.search(rf"\b{re.escape(vl)}\b", full_low):
                    used = True
                    break
        out.append({**tw, "used_in_story": used})
    return out


class StoryService:
    def __init__(self, db: Database, ai: AIService):
        self.db = db
        self.ai = ai

    def get_options(self, profile_id: int) -> dict[str, Any]:
        return {
            "genres": STORY_GENRES,
            "lengths": list(STORY_LENGTHS.values()),
            "cefr_levels": ["A2", "B1", "B2", "C1"],
            "ai_config": self.ai.get_config(),
            "stories": self.db.list_generated_stories(profile_id, limit=20),
            "categories": self.db.get_categories(profile_id),
        }

    def select_words_for_story(
        self,
        profile_id: int,
        pool: str = "smart",
        category: str = "",
        word_count: int = 14,
    ) -> list[dict[str, Any]]:
        all_words = self.db.list_words(profile_id, category=category)
        if not all_words:
            all_words = self.db.list_words(profile_id)
        if not all_words:
            return []

        cnt = max(6, min(25, int(word_count or 14)))
        if pool == "weak":
            picked = [w for w in all_words if int(w.get("lapses") or 0) > 0 or int(w.get("total_wrong") or 0) > 0]
            rest = [w for w in all_words if w not in picked]
            random.shuffle(picked)
            random.shuffle(rest)
            chosen = (picked + rest)[:cnt]
        elif pool == "recent":
            chosen = all_words[:cnt]
        elif pool == "random":
            shuffled = list(all_words)
            random.shuffle(shuffled)
            chosen = shuffled[:cnt]
        else:
            # "smart": prioritize due -> learning -> new -> rest
            due = [w for w in all_words if w.get("is_due")]
            learning = [w for w in all_words if not w.get("is_due") and 1 <= int(w.get("mastery_level") or 0) <= 3]
            new_w = [w for w in all_words if int(w.get("mastery_level") or 0) == 0]
            rest = [w for w in all_words if w not in due and w not in learning and w not in new_w]
            random.shuffle(due)
            random.shuffle(learning)
            random.shuffle(new_w)
            random.shuffle(rest)
            chosen = (due + learning + new_w + rest)[:cnt]

        return [
            {
                "id": w["id"],
                "word": w["word"],
                "translation": w["translation"],
                "phonetic": w.get("phonetic") or "",
                "audio_url": w.get("audio_url") or "",
                "spelling_variants": w.get("spelling_variants") or [],
            }
            for w in chosen
        ]

    def generate_story(
        self,
        profile_id: int,
        *,
        genre: str = "detective",
        length_mode: str = "medium",
        cefr: str = "B1",
        word_pool: str = "smart",
        category: str = "",
        word_count: int | None = None,
        custom_topic: str = "",
    ) -> dict[str, Any]:
        if not self.ai.get_config()["configured"]:
            return {"error": "Для генерації історій потрібен безкоштовний API-ключ Gemini або Groq (Налаштування → AI-репетитор)."}

        len_spec = STORY_LENGTHS.get(length_mode, STORY_LENGTHS["medium"])
        g_spec = STORY_GENRE_MAP.get(genre, STORY_GENRES[0])
        level = cefr if cefr in ("A2", "B1", "B2", "C1") else "B1"
        target_cnt = int(word_count or len_spec["default_word_count"])

        selected = self.select_words_for_story(profile_id, pool=word_pool, category=category, word_count=target_cnt)
        if not selected:
            return {"error": "У словнику ще немає слів для створення історії."}

        words_lines = "\n".join(f"- {w['word']} ({w['translation']})" for w in selected)
        topic_line = f"Extra user plot preference: {custom_topic.strip()[:160]}\n" if custom_topic.strip() else ""

        prompt = (
            f"Write {g_spec['prompt_en']} in natural, engaging English at CEFR {level} level.\n"
            f"Target length: {len_spec['min_words']} to {len_spec['max_words']} words, split into {len_spec['paragraphs']} vivid paragraphs (include natural dialogue so it reads like a real short story).\n"
            f"{topic_line}"
            f"IMPORTANT: Naturally weave ALL (or as many as possible) of these vocabulary words/phrases from the learner's personal dictionary into the story (you may use natural inflected forms like past tense/plural):\n"
            f"{words_lines}\n\n"
            "Return STRICT JSON with exact keys:\n"
            "{\n"
            '  "title": "Catchy English story title",\n'
            '  "summary_uk": "2-sentence teaser summary in Ukrainian without spoiling the ending",\n'
            '  "paragraphs": ["Paragraph 1...", "Paragraph 2...", "..."]\n'
            "}"
        )

        parsed, err = self.ai.call_json_detailed(
            prompt,
            system_prompt="You are an acclaimed English graded-reader author writing immersive, natural short stories for Ukrainian learners. Return valid JSON only.",
            temperature=0.75,
            max_tokens=int(len_spec["max_tokens"]),
            timeout=36.0,
        )
        if not parsed:
            return {"error": err or "Не вдалося згенерувати історію. Спробуй ще раз."}

        raw_paras = parsed.get("paragraphs")
        if isinstance(raw_paras, str):
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", raw_paras) if p.strip()]
        elif isinstance(raw_paras, list):
            paragraphs = [str(p).strip() for p in raw_paras if str(p).strip()]
        else:
            paragraphs = []

        if not paragraphs:
            return {"error": "AI повернув порожній текст історії. Спробуй ще раз."}

        title = str(parsed.get("title") or "My LexiQuest Story").strip()[:140]
        summary_uk = str(parsed.get("summary_uk") or "").strip()
        wc = sum(len(re.findall(r"[A-Za-z0-9']+", p)) for p in paragraphs)
        checked_words = _find_used_target_words(paragraphs, selected)

        story = self.db.save_generated_story(
            profile_id,
            {
                "title": title,
                "genre": g_spec["id"],
                "cefr": level,
                "length_mode": len_spec["id"],
                "word_count": wc,
                "target_words": checked_words,
                "paragraphs": paragraphs,
                "summary_uk": summary_uk,
            },
        )
        return {"story": story}

    def save_story_to_library(self, story_id: int, profile_id: int) -> dict[str, Any]:
        story = self.db.get_generated_story(story_id, profile_id)
        if not story:
            return {"error": "Історію не знайдено"}
        if story.get("saved_book_id"):
            existing = self.db.get_book(int(story["saved_book_id"]), profile_id)
            if existing:
                return {"book": existing, "already_saved": True}

        chapters = [{"title": story["title"], "paragraphs": story["paragraphs"]}]
        book, _created = self.db.create_book(
            profile_id,
            {
                "title": f"✨ {story['title']}",
                "author": f"LexiQuest AI Story ({story['cefr']})",
                "format": "story",
                "chapters": chapters,
                "total_words": int(story.get("word_count") or 0),
                "source_type": "ai_story",
                "source_id": f"story_{story_id}",
            },
        )
        self.db.mark_story_saved_as_book(story_id, profile_id, int(book["id"]))
        return {"book": book, "already_saved": False}
