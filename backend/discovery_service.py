"""Discovery, Gutendex Catalog, Open Trivia, Proverbs/Facts, Inline Lookup & Video Pronunciation Service."""

from __future__ import annotations

import html as html_mod
import json
import random
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from backend.database import Database
from backend.dictionary_service import DictionaryService, _batch_translate_en_uk, _gtranslate, _http_get_json
from backend.reader_service import parse_plain_text


CURATED_GUTENDEX_CLASSICS: list[dict[str, Any]] = [
    {
        "gutenberg_id": 11,
        "title": "Alice's Adventures in Wonderland",
        "author": "Lewis Carroll",
        "cefr": "B1",
        "genre": "Казка / Фентезі",
        "cover_url": "https://gutenberg.pglaf.org/cache/epub/11/pg11.cover.medium.jpg",
        "summary": "Класична історія про Алісу, сповнена живої розмовної англійської та дотепних діалогів.",
    },
    {
        "gutenberg_id": 1661,
        "title": "The Adventures of Sherlock Holmes",
        "author": "Arthur Conan Doyle",
        "cefr": "B2",
        "genre": "Детектив",
        "cover_url": "https://gutenberg.pglaf.org/cache/epub/1661/pg1661.cover.medium.jpg",
        "summary": "12 захопливих детективних оповідань — ідеально читати по одній історії за вечір.",
    },
    {
        "gutenberg_id": 174,
        "title": "The Picture of Dorian Gray",
        "author": "Oscar Wilde",
        "cefr": "B2–C1",
        "genre": "Класика / Драма",
        "cover_url": "https://gutenberg.pglaf.org/cache/epub/174/pg174.cover.medium.jpg",
        "summary": "Елегантна британська проза Оскара Вайлда, багата на афоризми та виразну лексику.",
    },
    {
        "gutenberg_id": 120,
        "title": "Treasure Island",
        "author": "Robert Louis Stevenson",
        "cefr": "B1",
        "genre": "Пригоди",
        "cover_url": "https://gutenberg.pglaf.org/cache/epub/120/pg120.cover.medium.jpg",
        "summary": "Динамічний пригодницький роман про пошуки скарбів із короткими яскравими розділами.",
    },
    {
        "gutenberg_id": 1342,
        "title": "Pride and Prejudice",
        "author": "Jane Austen",
        "cefr": "B2–C1",
        "genre": "Романтика / Класика",
        "cover_url": "https://gutenberg.pglaf.org/cache/epub/1342/pg1342.cover.medium.jpg",
        "summary": "Безсмертний роман Джейн Остін із витонченою іронією та багатою літературною мовою.",
    },
    {
        "gutenberg_id": 84,
        "title": "Frankenstein",
        "author": "Mary Shelley",
        "cefr": "B2",
        "genre": "Готика / Sci-Fi",
        "cover_url": "https://gutenberg.pglaf.org/cache/epub/84/pg84.cover.medium.jpg",
        "summary": "Легендарний готичний роман про науку, амбіції та відповідальність творця.",
    },
]

TRIVIA_CATEGORY_UK: dict[int, str] = {
    9: "Загальні знання",
    10: "Книги та література",
    11: "Кіно",
    12: "Музика",
    14: "Серіали та ТВ",
    15: "Відеоігри",
    17: "Наука та природа",
    18: "Комп'ютери та IT",
    19: "Математика",
    20: "Міфологія",
    21: "Спорт",
    22: "Географія",
    23: "Історія",
    25: "Мистецтво",
    27: "Тварини",
    28: "Транспорт",
    31: "Аніме та манга",
}

FALLBACK_PROVERBS: list[dict[str, str]] = [
    {"quote": "Actions speak louder than words.", "uk": "Вчинки говорять голосніше за слова.", "attribution": "English Proverb", "source": "Traditional"},
    {"quote": "A journey of a thousand miles begins with a single step.", "uk": "Подорож у тисячу миль починається з одного кроку.", "attribution": "Proverb", "source": "Traditional"},
    {"quote": "Every cloud has a silver lining.", "uk": "Немає лиха без добра (у кожної хмари є срібна облямівка).", "attribution": "English Proverb", "source": "Traditional"},
    {"quote": "Practice makes perfect.", "uk": "Практика веде до досконалості.", "attribution": "English Proverb", "source": "Traditional"},
    {"quote": "Better late than never, but never late is better.", "uk": "Краще пізно, ніж ніколи, але ніколи не спізнюватись — ще краще.", "attribution": "English Proverb", "source": "Traditional"},
    {"quote": "Fortune favors the bold.", "uk": "Удача сприяє сміливим.", "attribution": "Proverb", "source": "Traditional"},
]

FALLBACK_FACTS: list[dict[str, str]] = [
    {"text": "Honey never spoils; archaeologists have found 3,000-year-old pots of honey in ancient Egyptian tombs that are still completely edible.", "uk": "Мед ніколи не псується: археологи знаходили в давньоєгипетських гробницях глечики з медом віком 3000 років, який досі повністю їстівний.", "source": "LexiQuest Archive"},
    {"text": "Octopuses have three hearts, nine brains, and blue copper-based blood that helps them survive in deep, cold ocean waters.", "uk": "Восьминоги мають три серця, дев'ять мозків і блакитну кров на основі міді, яка допомагає їм виживати в глибоких холодних водах океану.", "source": "LexiQuest Archive"},
    {"text": "A day on Venus is longer than a year on Venus because the planet rotates on its axis more slowly than it orbits the Sun.", "uk": "Доба на Венері довша за рік на Венері, бо планета обертається навколо своєї осі повільніше, ніж навколо Сонця.", "source": "LexiQuest Archive"},
    {"text": "Bananas are botanically classified as berries, whereas strawberries are not actually true berries at all.", "uk": "З ботанічної точки зору банани вважаються ягодами, тоді як полуниця взагалі не є справжньою ягодою.", "source": "LexiQuest Archive"},
]

FALLBACK_TRIVIA: list[dict[str, Any]] = [
    {
        "category": "Science & Nature",
        "difficulty": "easy",
        "question": "Which planet in our solar system is known for having the most prominent ring system?",
        "correct_answer": "Saturn",
        "options": ["Saturn", "Jupiter", "Neptune", "Mars"],
    },
    {
        "category": "General Knowledge",
        "difficulty": "medium",
        "question": "What is the only country in the world that spans across all four hemispheres?",
        "correct_answer": "Kiribati",
        "options": ["Kiribati", "Indonesia", "Brazil", "Australia"],
    },
    {
        "category": "Entertainment: Books",
        "difficulty": "easy",
        "question": "Who created the fictional detective Sherlock Holmes?",
        "correct_answer": "Arthur Conan Doyle",
        "options": ["Arthur Conan Doyle", "Agatha Christie", "Charles Dickens", "Edgar Allan Poe"],
    },
    {
        "category": "Science: Computers",
        "difficulty": "easy",
        "question": "What does the acronym HTTP stand for on the World Wide Web?",
        "correct_answer": "HyperText Transfer Protocol",
        "options": [
            "HyperText Transfer Protocol",
            "High Transmission Text Program",
            "Hyperlink Tracking Transport Path",
            "Host Terminal Transfer Protocol",
        ],
    },
]


class DiscoveryService:
    def __init__(self, db: Database, dictionary: DictionaryService):
        self.db = db
        self.dictionary = dictionary

    # ------------------------------------------------------------------
    # 1. Gutendex Books Catalog & Safe Download (via PGLAF mirror + fallback)
    # ------------------------------------------------------------------

    def get_curated_classics(self) -> list[dict[str, Any]]:
        return CURATED_GUTENDEX_CLASSICS

    def search_gutendex(self, query: str = "", topic: str = "", page: int = 1) -> dict[str, Any]:
        q = query.strip()
        tp = topic.strip()
        pg = max(1, int(page or 1))
        cache_key = f"gutendex_v1:{q.lower()}:{tp.lower()}:{pg}"
        cached = self.db.get_cache(cache_key, max_age_days=1)
        if cached:
            return cached

        params: dict[str, str] = {"languages": "en", "page": str(pg)}
        if q:
            params["search"] = q
        if tp:
            params["topic"] = tp

        url = "https://gutendex.com/books/?" + urllib.parse.urlencode(params)
        data = _http_get_json(url, timeout=14.0)
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            return {
                "count": len(CURATED_GUTENDEX_CLASSICS),
                "page": 1,
                "has_next": False,
                "books": CURATED_GUTENDEX_CLASSICS,
                "offline_fallback": True,
            }

        books: list[dict[str, Any]] = []
        for item in data["results"][:18]:
            gid = item.get("id")
            if not gid:
                continue
            authors = [a.get("name", "") for a in (item.get("authors") or []) if a.get("name")]
            author_str = ", ".join(authors) if authors else "Unknown Author"
            formats = item.get("formats") or {}
            cover = f"https://gutenberg.pglaf.org/cache/epub/{gid}/pg{gid}.cover.medium.jpg"
            summaries = item.get("summaries") or []
            summary = summaries[0] if summaries and isinstance(summaries[0], str) else ""
            if len(summary) > 210:
                summary = summary[:207].rstrip() + "..."
            subjects = [s for s in (item.get("subjects") or [])[:3] if isinstance(s, str)]
            books.append(
                {
                    "gutenberg_id": int(gid),
                    "title": item.get("title") or f"Book #{gid}",
                    "author": author_str,
                    "download_count": int(item.get("download_count") or 0),
                    "cover_url": cover,
                    "summary": summary,
                    "subjects": subjects,
                    "formats": formats,
                }
            )

        res = {
            "count": int(data.get("count") or len(books)),
            "page": pg,
            "has_next": bool(data.get("next")),
            "books": books,
            "offline_fallback": False,
        }
        self.db.set_cache(cache_key, res)
        return res

    def download_gutendex_book(
        self,
        profile_id: int,
        gutenberg_id: int,
        title: str = "",
        author: str = "",
        cover_url: str = "",
        formats: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        gid = int(gutenberg_id)
        # Check if already downloaded
        existing_books = self.db.list_books(profile_id)
        for b in existing_books:
            if b.get("source_type") == "gutendex" and str(b.get("source_id")) == str(gid):
                full = self.db.get_book(int(b["id"]), profile_id)
                if full:
                    return {"book": full, "created": False}

        candidate_urls = [
            f"https://gutenberg.pglaf.org/cache/epub/{gid}/pg{gid}.txt",
            f"https://gutenberg.pglaf.org/cache/epub/{gid}/pg{gid}.txt.utf8",
        ]
        if isinstance(formats, dict):
            for k in ("text/plain; charset=utf-8", "text/plain; charset=us-ascii", "text/plain"):
                u = formats.get(k)
                if u and u not in candidate_urls:
                    candidate_urls.append(u)
        candidate_urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt")

        raw_text = ""
        last_err = ""
        for url in candidate_urls:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "LexiQuest/1.2 (Personal English Reader)"})
                try:
                    with urllib.request.urlopen(req, timeout=22) as resp:
                        raw_bytes = resp.read(14 * 1024 * 1024)
                except urllib.error.URLError as ue:
                    # Fallback for strict Windows SSL chains on gutenberg.org mirrors only
                    if "CERTIFICATE_VERIFY_FAILED" in str(ue) and "gutenberg.org" in url:
                        ctx = ssl._create_unverified_context()
                        with urllib.request.urlopen(req, timeout=22, context=ctx) as resp:
                            raw_bytes = resp.read(14 * 1024 * 1024)
                    else:
                        raise
                raw_text = raw_bytes.decode("utf-8", errors="replace")
                if len(raw_text) > 200:
                    break
            except Exception as exc:
                last_err = str(exc)
                continue

        if len(raw_text) <= 200:
            raise RuntimeError(f"Не вдалося завантажити книгу #{gid} із Project Gutenberg ({last_err or 'timeout'})")

        parsed = parse_plain_text(raw_text, title=title or f"Book #{gid}", author=author)
        payload = {
            "title": parsed["title"],
            "author": parsed["author"],
            "source_type": "gutendex",
            "source_id": str(gid),
            "format": "txt",
            "cover_url": cover_url or f"https://gutenberg.pglaf.org/cache/epub/{gid}/pg{gid}.cover.medium.jpg",
            "language": "en",
            "chapters": parsed["chapters"],
            "total_words": parsed["total_words"],
            "is_shared": True,
        }
        book, created = self.db.create_book(profile_id, payload)
        return {"book": book, "created": created}

    # ------------------------------------------------------------------
    # 2. Proverbs & Quotes (PositiveQuotation + AdviceSlip + UK translation)
    # ------------------------------------------------------------------

    def get_proverbs(self, count: int = 6, force_refresh: bool = False) -> dict[str, Any]:
        pool_key = "posq_pool_v1"
        pool = None if force_refresh else self.db.get_cache(pool_key, max_age_days=3)
        items: list[dict[str, str]] = []

        if isinstance(pool, list) and len(pool) >= 6:
            items = list(pool)
        else:
            raw_list = _http_get_json("https://positivequotation.com/api/v1/quotes?limit=30", timeout=7.0)
            if isinstance(raw_list, dict) and isinstance(raw_list.get("data"), list) and raw_list["data"]:
                for entry in raw_list["data"]:
                    q = (entry.get("quote") or "").strip()
                    if not q:
                        continue
                    src = entry.get("source") if isinstance(entry.get("source"), dict) else {}
                    items.append(
                        {
                            "quote": q,
                            "attribution": (entry.get("attribution") or "English Proverb").strip(),
                            "source": (src.get("title") or "PositiveQuotation").strip(),
                        }
                    )
                if items:
                    self.db.set_cache(pool_key, items)

        # Also fetch 1 fresh random proverb directly if refreshing
        if force_refresh:
            rnd = _http_get_json("https://positivequotation.com/api/v1/quotes/random", timeout=5.0)
            if isinstance(rnd, dict) and isinstance(rnd.get("data"), dict):
                q = (rnd["data"].get("quote") or "").strip()
                if q and not any(it["quote"].lower() == q.lower() for it in items):
                    src = rnd["data"].get("source") if isinstance(rnd["data"].get("source"), dict) else {}
                    items.insert(
                        0,
                        {
                            "quote": q,
                            "attribution": (rnd["data"].get("attribution") or "English Proverb").strip(),
                            "source": (src.get("title") or "PositiveQuotation").strip(),
                        },
                    )

        if not items:
            picked = random.sample(FALLBACK_PROVERBS, min(count, len(FALLBACK_PROVERBS)))
            return {"items": picked, "source": "offline"}

        random.shuffle(items)
        chosen = items[: max(1, min(12, count))]

        # Translate chosen proverbs to Ukrainian (cached per quote)
        to_translate_idx: list[int] = []
        to_translate_txt: list[str] = []
        out: list[dict[str, str]] = []
        for idx, it in enumerate(chosen):
            tr_key = f"tr_en_uk_v1:{it['quote'].lower()}"
            tr_cached = self.db.get_cache(tr_key, max_age_days=30)
            uk = tr_cached.get("uk", "") if isinstance(tr_cached, dict) else ""
            item_copy = dict(it)
            item_copy["uk"] = uk
            out.append(item_copy)
            if not uk:
                to_translate_idx.append(idx)
                to_translate_txt.append(it["quote"])

        if to_translate_txt:
            uk_list = _batch_translate_en_uk(to_translate_txt)
            for idx, uk_txt in zip(to_translate_idx, uk_list):
                if uk_txt:
                    out[idx]["uk"] = uk_txt
                    self.db.set_cache(f"tr_en_uk_v1:{out[idx]['quote'].lower()}", {"uk": uk_txt})

        return {"items": out, "source": "positivequotation"}

    # ------------------------------------------------------------------
    # 3. Fun Facts (Random Useless Facts + AdviceSlip + UK translation)
    # ------------------------------------------------------------------

    def get_fun_facts(self, count: int = 4) -> dict[str, Any]:
        n = max(1, min(6, int(count or 4)))
        fetched: list[dict[str, str]] = []
        seen: set[str] = set()

        for _ in range(n + 2):
            if len(fetched) >= n:
                break
            data = _http_get_json("https://uselessfacts.jsph.pl/api/v2/facts/random?language=en", timeout=5.5)
            if isinstance(data, dict) and data.get("text"):
                txt = re.sub(r"\s+", " ", str(data["text"])).strip()
                if txt and txt.lower() not in seen:
                    seen.add(txt.lower())
                    fetched.append(
                        {
                            "text": txt,
                            "source": (data.get("source") or "UselessFacts").strip(),
                        }
                    )

        if not fetched:
            return {"items": random.sample(FALLBACK_FACTS, min(n, len(FALLBACK_FACTS))), "source": "offline"}

        uk_list = _batch_translate_en_uk([f["text"] for f in fetched])
        for f_item, uk_txt in zip(fetched, uk_list):
            f_item["uk"] = uk_txt or ""

        return {"items": fetched, "source": "uselessfacts"}

    # ------------------------------------------------------------------
    # 4. Open Trivia Quiz (opentdb.com)
    # ------------------------------------------------------------------

    def get_trivia_categories(self) -> list[dict[str, Any]]:
        cache_key = "opentdb_cats_v1"
        cached = self.db.get_cache(cache_key, max_age_days=7)
        if isinstance(cached, list) and cached:
            return cached

        data = _http_get_json("https://opentdb.com/api_category.php", timeout=6.0)
        cats: list[dict[str, Any]] = []
        if isinstance(data, dict) and isinstance(data.get("trivia_categories"), list):
            for c in data["trivia_categories"]:
                cid = int(c.get("id") or 0)
                if not cid:
                    continue
                en_name = str(c.get("name") or "")
                uk_name = TRIVIA_CATEGORY_UK.get(cid, en_name)
                cats.append({"id": cid, "name_en": en_name, "name_uk": uk_name})
            if cats:
                self.db.set_cache(cache_key, cats)
                return cats

        return [{"id": k, "name_en": v, "name_uk": v} for k, v in TRIVIA_CATEGORY_UK.items()]

    def get_trivia_questions(self, amount: int = 8, category: int | None = None, difficulty: str = "") -> dict[str, Any]:
        amt = max(3, min(15, int(amount or 8)))
        params: dict[str, str] = {"amount": str(amt), "type": "multiple"}
        if category and int(category) > 0:
            params["category"] = str(int(category))
        if difficulty in ("easy", "medium", "hard"):
            params["difficulty"] = difficulty

        url = "https://opentdb.com/api.php?" + urllib.parse.urlencode(params)
        data = _http_get_json(url, timeout=8.0)

        if not isinstance(data, dict) or int(data.get("response_code", 1)) != 0 or not data.get("results"):
            # Retry without strict difficulty/category if OpenTDB had too few questions
            if category or difficulty:
                fallback_url = f"https://opentdb.com/api.php?amount={amt}&type=multiple"
                data = _http_get_json(fallback_url, timeout=8.0)

        if not isinstance(data, dict) or not data.get("results"):
            items = []
            for fb in FALLBACK_TRIVIA[:amt]:
                opts = list(fb["options"])
                random.shuffle(opts)
                items.append({**fb, "options": opts})
            return {"questions": items, "source": "offline"}

        questions: list[dict[str, Any]] = []
        for q in data["results"]:
            q_text = html_mod.unescape(str(q.get("question") or "")).strip()
            correct = html_mod.unescape(str(q.get("correct_answer") or "")).strip()
            incorrect = [html_mod.unescape(str(x)).strip() for x in (q.get("incorrect_answers") or [])]
            options = [correct] + incorrect
            random.shuffle(options)
            questions.append(
                {
                    "category": html_mod.unescape(str(q.get("category") or "General")),
                    "difficulty": str(q.get("difficulty") or "medium"),
                    "question": q_text,
                    "correct_answer": correct,
                    "options": options,
                }
            )
        return {"questions": questions, "source": "opentdb"}

    # ------------------------------------------------------------------
    # 5. Fast Inline Word & Multi-Word Phrase Lookup + Context-Aware Save
    # ------------------------------------------------------------------

    def inline_lookup(self, text: str, profile_id: int, context_sentence: str = "") -> dict[str, Any]:
        clean = re.sub(r"\s+", " ", (text or "")).strip(" .,!?;:\"'()[]{}«»—–-")
        if not clean:
            return {"error": "Порожній запит"}
        if len(clean) > 120:
            clean = clean[:120].strip()

        low = clean.lower()
        known_map = self.db.get_known_words_map(profile_id)
        existing = known_map.get(low)
        prof = self.db.get_profile(profile_id) or {}
        accent = prof.get("voice_accent", "en-US")

        # Ultra-fast lookup (1-5 ms cached/prefetched, ~150-300 ms live — NEVER waits on Tatoeba!)
        fast = self.dictionary.fast_translate(clean, preferred_accent=accent, include_dict_meta=True)
        payload = {
            "text": fast.get("word") or clean,
            "is_phrase": bool(fast.get("is_phrase")),
            "translation": fast.get("translation") or clean,
            "alt_translations": (fast.get("alt_translations") or [])[:4],
            "phonetic": fast.get("phonetic") or "",
            "audio_url": fast.get("audio_url") or "",
            "part_of_speech": fast.get("part_of_speech") or ("phrase" if fast.get("is_phrase") else "word"),
            "cefr": fast.get("cefr") or "B1",
            "definition_en": fast.get("definition_en") or "",
            "in_vocabulary": bool(existing),
            "existing_word": existing,
            "context_sentence": (context_sentence or "").strip(),
        }
        return payload

    def quick_save_from_context(
        self,
        profile_id: int,
        text: str,
        translation: str = "",
        context_sentence: str = "",
        category: str = "Читалка",
        source_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean = re.sub(r"\s+", " ", (text or "")).strip(" .,!?;:\"'()[]{}«»—–-")
        if not clean:
            raise ValueError("Слово або фраза не може бути порожнім")

        prof = self.db.get_profile(profile_id) or {}
        accent = prof.get("voice_accent", "en-US")

        # Instant lookup from cache/fast_translate (NEVER stalls the Save button on Tatoeba!)
        fast = self.dictionary.fast_translate(clean, preferred_accent=accent, include_dict_meta=False)
        final_tr = (translation or "").strip() or fast.get("translation") or clean
        pos = fast.get("part_of_speech") or ("phrase" if " " in clean else "word")
        cefr = fast.get("cefr") or "B1"

        # If a real context sentence from the book/video/fact was captured, place it as Example #1!
        initial_examples: list[dict[str, Any]] = []
        ctx_clean = re.sub(r"\s+", " ", (context_sentence or "")).strip()
        saved_ctx_en = ""
        if ctx_clean and 6 <= len(ctx_clean) <= 320 and (clean.lower() in ctx_clean.lower() or (source_meta and source_meta.get("source_video_id"))):
            ctx_uk_now = ""
            if isinstance(source_meta, dict) and source_meta.get("context_uk"):
                ctx_uk_now = str(source_meta.get("context_uk") or "").strip()
            if not ctx_uk_now:
                try:
                    tr_res = _batch_translate_en_uk([ctx_clean])
                    ctx_uk_now = (tr_res[0] or "").strip() if tr_res else ""
                except Exception:
                    ctx_uk_now = ""
            ex_entry: dict[str, Any] = {"en": ctx_clean, "uk": ctx_uk_now}
            if isinstance(source_meta, dict):
                if source_meta.get("source_type"):
                    ex_entry["source_type"] = str(source_meta["source_type"]).strip()
                if source_meta.get("source_video_id"):
                    ex_entry["source_video_id"] = str(source_meta["source_video_id"]).strip()
                if source_meta.get("source_start_sec") is not None:
                    ex_entry["source_start_sec"] = round(max(0.0, float(source_meta["source_start_sec"])), 2)
                if source_meta.get("source_end_sec") is not None:
                    ex_entry["source_end_sec"] = round(max(0.0, float(source_meta["source_end_sec"])), 2)
                if source_meta.get("source_title"):
                    ex_entry["source_title"] = str(source_meta["source_title"]).strip()[:140]
            initial_examples.append(ex_entry)
            saved_ctx_en = "" if ctx_uk_now else ctx_clean

        examples_3, temp_fb_en, needs_bg = self.dictionary.ensure_three_examples_instant(
            word=fast.get("word") or clean,
            translation=final_tr,
            existing_examples=initial_examples,
            pos=pos,
            cefr=cefr,
            preferred_accent=accent,
        )

        word_payload = {
            "word": fast.get("word") or clean,
            "translation": final_tr,
            "alt_translations": fast.get("alt_translations") or [],
            "phonetic": fast.get("phonetic") or "",
            "audio_url": fast.get("audio_url") or "",
            "part_of_speech": pos,
            "cefr": cefr,
            "category": (category or "Читалка").strip(),
            "spelling_variants": fast.get("spelling_variants") or [],
            "definition_en": fast.get("definition_en") or "",
            "is_shared": True,
            "examples": examples_3,
        }
        word, created = self.db.add_word(profile_id, word_payload)

        # Silently upgrade fallback examples + translate context sentence + fill IPA/audio in background!
        if created and (needs_bg or saved_ctx_en or not word.get("phonetic")):
            self.dictionary.enrich_word_in_background(
                word_id=word["id"],
                word_text=word["word"],
                replace_en_set=temp_fb_en,
                context_en=saved_ctx_en,
                preferred_accent=accent,
            )

        return {"word": word, "created": created, "enriching_in_background": bool(created and (needs_bg or saved_ctx_en))}

    # ------------------------------------------------------------------
    # 6. Native Video Pronunciation (YouGlish Widget + Optional VocaFlare Cached!)
    # ------------------------------------------------------------------

    def get_video_clips(self, word: str) -> dict[str, Any]:
        clean = re.sub(r"\s+", " ", (word or "")).strip(" .,!?;:\"'()[]{}«»—–-")
        if not clean:
            return {"word": "", "clips": [], "source": "none"}

        low = clean.lower()
        encoded = urllib.parse.quote(clean)
        youglish_urls = {
            "all": f"https://youglish.com/pronounce/{encoded}/english",
            "us": f"https://youglish.com/pronounce/{encoded}/english/us",
            "uk": f"https://youglish.com/pronounce/{encoded}/english/uk",
            "aus": f"https://youglish.com/pronounce/{encoded}/english/aus",
        }
        sayitvid_url = f"https://sayitvid.com/search?q={encoded}"

        # 1. Check permanent SQLite cache for VocaFlare clips first (saves quota forever!)
        cache_key = f"video_clips_v1:{low}"
        cached = self.db.get_cache(cache_key, max_age_days=365)
        if isinstance(cached, dict) and cached.get("clips"):
            return {
                **cached,
                "cached": True,
                "youglish_urls": youglish_urls,
                "sayitvid_url": sayitvid_url,
            }

        # 2. If user configured a free VocaFlare API key in Settings, call VocaFlare Clips API!
        settings = self.db.get_app_settings()
        vf_key = (settings.get("vocaflare_api_key") or "").strip()
        clips: list[dict[str, Any]] = []
        vf_error = ""

        if vf_key:
            try:
                api_url = f"https://clips.vocaflare.com/v1/words/{urllib.parse.quote(low)}/clips?lang=en&limit=8"
                req = urllib.request.Request(
                    api_url,
                    headers={
                        "Authorization": f"Bearer {vf_key}",
                        "User-Agent": "LexiQuest/1.2",
                        "Accept": "application/json",
                    },
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                raw_clips = data.get("clips") if isinstance(data, dict) else (data if isinstance(data, list) else [])
                for c in (raw_clips or [])[:8]:
                    if not isinstance(c, dict):
                        continue
                    vid = c.get("videoId") or c.get("video_id") or c.get("youtubeId") or ""
                    if not vid:
                        continue
                    start_sec = float(c.get("start") or c.get("startTime") or c.get("start_sec") or 0)
                    end_sec = float(c.get("end") or c.get("endTime") or c.get("end_sec") or (start_sec + 12))
                    clips.append(
                        {
                            "video_id": str(vid),
                            "start": max(0, int(start_sec)),
                            "end": max(int(start_sec) + 5, int(end_sec)),
                            "text": str(c.get("text") or c.get("transcript") or c.get("caption") or "").strip(),
                            "channel": str(c.get("channel") or c.get("channelName") or "YouTube").strip(),
                            "cefr": str(c.get("cefr") or "").upper(),
                            "accent": str(c.get("accent") or "EN").upper(),
                        }
                    )
                if clips:
                    self.db.set_cache(cache_key, {"word": clean, "clips": clips, "source": "vocaflare"})
            except urllib.error.HTTPError as he:
                vf_error = f"VocaFlare HTTP {he.code}"
            except Exception as exc:
                vf_error = str(exc)

        return {
            "word": clean,
            "clips": clips,
            "source": "vocaflare" if clips else "youglish_widget",
            "vocaflare_configured": bool(vf_key),
            "vocaflare_error": vf_error,
            "cached": False,
            "youglish_urls": youglish_urls,
            "sayitvid_url": sayitvid_url,
        }
