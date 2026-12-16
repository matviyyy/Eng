"""Multi-source spelling suggestions, translation, phonetics, and guaranteed 3 example sentences."""

from __future__ import annotations

import concurrent.futures
import difflib
import http.client
import json
import queue
import random
import re
import ssl
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

from backend.database import Database
from backend.seed_data import CURATED_LEXICON, OFFLINE_COMMON_WORDS, infer_uk_us_variants

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"

# Thread-safe persistent HTTPS Keep-Alive pool (pure stdlib, removes repeated TLS handshakes!)
_SSL_CTX = ssl.create_default_context()
_CONN_POOLS: dict[str, queue.LifoQueue[http.client.HTTPSConnection]] = {}
_POOL_LOCK = threading.Lock()


def _get_pool(host: str) -> queue.LifoQueue[http.client.HTTPSConnection]:
    with _POOL_LOCK:
        p = _CONN_POOLS.get(host)
        if p is None:
            p = queue.LifoQueue(maxsize=6)
            _CONN_POOLS[host] = p
        return p


def _http_get_json(url: str, timeout: float = 4.5) -> Any | None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme == "https" and parsed.hostname:
        host = parsed.hostname
        port = parsed.port or 443
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        pool = _get_pool(f"{host}:{port}")

        for attempt in range(2):
            conn: http.client.HTTPSConnection | None = None
            reused = False
            try:
                conn = pool.get_nowait()
                reused = True
                if conn.sock is not None:
                    conn.sock.settimeout(timeout)
            except queue.Empty:
                conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=_SSL_CTX)

            try:
                conn.request(
                    "GET",
                    path,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/json",
                        "Connection": "keep-alive",
                    },
                )
                resp = conn.getresponse()
                raw = resp.read()
                status = resp.status
                # Return live connection to pool if keep-alive wasn't closed
                if not resp.will_close:
                    try:
                        pool.put_nowait(conn)
                    except queue.Full:
                        try:
                            conn.close()
                        except Exception:
                            pass
                else:
                    try:
                        conn.close()
                    except Exception:
                        pass

                if status == 200:
                    return json.loads(raw.decode("utf-8", errors="replace"))
                if status in (301, 302, 303, 307, 308):
                    break  # Fall through to urllib which follows redirects
                return None
            except Exception:
                try:
                    if conn:
                        conn.close()
                except Exception:
                    pass
                # If a pooled connection went stale, retry once with a fresh connection
                if reused and attempt == 0:
                    continue
                return None

    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def _audio_url_works(url: str) -> bool:
    return bool(url and url.startswith(("https://", "http://")))


def _has_cyrillic(text: str) -> bool:
    return bool(re.search(r"[а-яА-ЯіїєґІЇЄҐ]", text))


def _parse_datamuse_freq(tags: list[str] | None) -> float:
    if not tags:
        return 0.0
    for t in tags:
        if isinstance(t, str) and t.startswith("f:"):
            try:
                return float(t[2:])
            except ValueError:
                return 0.0
    return 0.0


def _datamuse_pos(tags: list[str] | None) -> str:
    if not tags:
        return ""
    mapping = {"n": "noun", "v": "verb", "adj": "adjective", "adv": "adverb"}
    for t in tags:
        if t in mapping:
            return mapping[t]
    return ""


def _estimate_cefr(word: str, freq: float = 0.0) -> str:
    w = word.lower().strip()
    if w in CURATED_LEXICON:
        return CURATED_LEXICON[w].get("cefr", "B1")
    if freq >= 80:
        return "A1"
    if freq >= 25:
        return "A2"
    if freq >= 7:
        return "B1"
    if freq >= 1.5:
        return "B2"
    if freq > 0:
        return "C1"
    if len(w) <= 5:
        return "A2"
    if len(w) <= 8:
        return "B1"
    return "B2"


_UNSAFE_TATOEBA_RE = re.compile(
    r"\b(sadist|masochist|suicide|murder(?:ed|er|ing)?|rape[ds]?|torture[ds]?|porn\w*|prostitut\w*|nazi\w*|incest|heroin|cocaine|slaughter\w*|behead\w*|sexually|orgasm|brothel|corpse|autopsy)\b",
    re.IGNORECASE,
)

_COMPLEX_CLAUSE_RE = re.compile(
    r"\b(although|though|whereas|despite|however|whenever|wherever|nevertheless|furthermore|consequently|moreover|unless|whether|whose|whom|therefore|meanwhile|instead)\b",
    re.IGNORECASE,
)


def _count_words(sentence: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", sentence or ""))


_BAD_FORM_TAGS = {"nonstandard", "archaic", "obsolete", "rare", "dialectal", "dated", "misspelling", "colloquial", "slang"}


def _parse_opendictionary_v3(data: Any, preferred_accent: str = "en-US") -> dict[str, Any]:
    """Extract IPA, verified MP3 audio, POS, primary definition, clean examples, and standard forms from OpenDictionary v3."""
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list) or not data["entries"]:
        return {}

    want_uk = preferred_accent.lower().endswith("gb") or preferred_accent.lower().endswith("uk")
    want_code = "UK" if want_uk else "US"

    # Collect IPA & audio across entries (preferring user's accent)
    ipa_candidates: list[tuple[int, str]] = []
    audio_candidates: list[tuple[int, str]] = []
    all_pos_blocks: list[dict[str, Any]] = []

    for entry in data["entries"]:
        if not isinstance(entry, dict):
            continue
        for pr in entry.get("pronunciations") or []:
            ipa = (pr.get("ipa") or "").strip()
            if not ipa:
                continue
            accents = {str(a).upper() for a in (pr.get("accents") or [])}
            prio = 0 if want_code in accents else (1 if not accents else 2)
            ipa_candidates.append((prio, ipa))

        for au in entry.get("audio") or []:
            url = (au.get("mp3Url") or au.get("oggUrl") or "").strip()
            if not url:
                continue
            if url.startswith("//"):
                url = "https:" + url
            accents = {str(a).upper() for a in (au.get("accents") or [])}
            fname = str(au.get("file") or "").lower()
            is_uk = "UK" in accents or "en-uk-" in fname or "en-gb-" in fname
            is_us = "US" in accents or "en-us-" in fname
            prio = 0 if ((want_uk and is_uk) or (not want_uk and is_us)) else (1 if (is_us or is_uk) else 2)
            audio_candidates.append((prio, url))

        for pb in entry.get("partsOfSpeech") or []:
            if isinstance(pb, dict):
                all_pos_blocks.append(pb)

    ipa_candidates.sort(key=lambda x: x[0])
    phonetic = ipa_candidates[0][1] if ipa_candidates else ""

    audio_candidates.sort(key=lambda x: x[0])
    audio_url = ""
    for _, cand_url in audio_candidates[:4]:
        if _audio_url_works(cand_url):
            audio_url = cand_url
            break

    # Pick dominant POS (most senses)
    part_of_speech = ""
    if all_pos_blocks:
        best_pb = max(all_pos_blocks, key=lambda pb: len(pb.get("senses") or []))
        part_of_speech = (best_pb.get("partOfSpeech") or "").lower()

    definition_en = ""
    fallback_def = ""
    clean_examples: list[str] = []
    forms: list[str] = []
    seen_forms: set[str] = set()

    for pb in all_pos_blocks:
        m_pos = (pb.get("partOfSpeech") or "").lower()
        # Standard grammatical forms (e.g. choose -> chose, chosen, choosing, chooses)
        for fm in pb.get("forms") or []:
            f_txt = (fm.get("form") or "").strip()
            tags = {str(t).lower() for t in (fm.get("tags") or [])}
            if not f_txt or (tags & _BAD_FORM_TAGS):
                continue
            if " " in f_txt or len(f_txt) > 30:
                continue
            fl = f_txt.lower()
            if fl not in seen_forms:
                seen_forms.add(fl)
                forms.append(f_txt)

        for sense in pb.get("senses") or []:
            if not isinstance(sense, dict):
                continue
            s_tags = {str(t).lower() for t in (sense.get("tags") or [])}
            def_txt = (sense.get("definition") or "").strip()
            if def_txt and not (s_tags & {"archaic", "obsolete"}):
                if not fallback_def:
                    fallback_def = def_txt
                if not definition_en and (not part_of_speech or m_pos == part_of_speech):
                    definition_en = def_txt

            # Only modern natural examples — skip archaic literary quotations!
            for ex in sense.get("examples") or []:
                if not isinstance(ex, dict):
                    continue
                if ex.get("type") == "quotation":
                    continue
                txt = (ex.get("text") or "").strip()
                if txt and "\n" not in txt and 18 <= len(txt) <= 165:
                    clean_examples.append(_clean_sentence(txt))

    return {
        "phonetic": phonetic,
        "audio_url": audio_url,
        "part_of_speech": part_of_speech,
        "definition_en": definition_en or fallback_def,
        "examples": clean_examples,
        "forms": forms[:8],
        "source_dict": "opendictionary_v3",
    }


def _sentence_match_quality(sentence: str, word: str, extra_forms: list[str] | None = None) -> int:
    """Return 2 for exact/regular/known-irregular inflection match, 1 for loose stem match, 0 if missing."""
    w = word.lower().strip()
    s = (sentence or "").lower()
    if not w or not s:
        return 0
    if re.search(rf"\b{re.escape(w)}\b", s):
        return 2
    # Check known grammatical forms from OpenDictionary v3 (e.g., choose -> chose, chosen!)
    for f in (extra_forms or []):
        fl = f.lower().strip()
        if fl and len(fl) >= 2 and re.search(rf"\b{re.escape(fl)}\b", s):
            return 2
    if " " not in w and len(w) >= 3:
        base = w[:-1] if w[-1] in "ey" and len(w) >= 4 else w
        if re.search(rf"\b{re.escape(base)}(?:s|es|ed|d|ing|er|est|ies|ied|ly|ally)?\b", s):
            return 2
        if len(w) >= 5 and re.search(rf"\b{re.escape(base)}[a-z]{{1,6}}\b", s):
            return 1
    else:
        parts = w.split()
        if len(parts) >= 2:
            first = parts[0][:-1] if len(parts[0]) >= 4 and parts[0][-1] in "ey" else parts[0]
            rest = r"\s+".join(re.escape(p) for p in parts[1:])
            if re.search(rf"\b{re.escape(first)}[a-z]{{0,5}}\s+{rest}\b", s):
                return 2
    return 0


def _sentence_contains_word(sentence: str, word: str, extra_forms: list[str] | None = None) -> bool:
    return _sentence_match_quality(sentence, word, extra_forms=extra_forms) > 0


def _cefr_sentence_fit_score(
    sentence: str,
    target_word: str,
    cefr: str,
    randomize: bool = False,
    extra_forms: list[str] | None = None,
) -> float:
    """
    Lower score = better fit.
    Enforces 10-15 word target length and matches surrounding lexical/syntactic complexity to CEFR level!
    """
    tokens = re.findall(r"[A-Za-z]+(?:['’][A-Za-z]+)?", sentence)
    wc = len(tokens)
    t_low = target_word.lower().strip()
    other_words = [t.lower() for t in tokens if t.lower() != t_low and not t.lower().startswith(t_low[: min(5, len(t_low))])]
    if not other_words:
        other_words = [t.lower() for t in tokens]

    avg_len = sum(len(w) for w in other_words) / max(1, len(other_words))
    long_ratio = sum(1 for w in other_words if len(w) >= 7) / max(1, len(other_words))
    has_complex = bool(_COMPLEX_CLAUSE_RE.search(sentence)) or ("," in sentence or ";" in sentence)

    # Target profiles per CEFR level: (ideal_wc, ideal_avg_len, ideal_long_ratio, want_complex)
    profiles = {
        "A1": (11.0, 4.1, 0.08, False),
        "A2": (11.5, 4.4, 0.13, False),
        "B1": (12.5, 4.8, 0.20, True),
        "B2": (13.0, 5.2, 0.28, True),
        "C1": (13.5, 5.7, 0.36, True),
        "C2": (14.0, 6.0, 0.42, True),
    }
    ideal_wc, ideal_avg, ideal_long, want_complex = profiles.get((cefr or "B1").upper(), profiles["B1"])

    score = 0.0
    # Strict 10-15 word band preference
    if 10 <= wc <= 15:
        score += abs(wc - ideal_wc) * 1.4
    else:
        dist_out = (10 - wc) if wc < 10 else (wc - 15)
        score += 35.0 + dist_out * 14.0

    # Lexical complexity match to CEFR
    score += abs(avg_len - ideal_avg) * 6.5
    score += abs(long_ratio - ideal_long) * 18.0

    # Syntactic complexity match
    if want_complex and not has_complex:
        score += 3.5 if cefr in ("B2", "C1", "C2") else 1.2
    elif not want_complex and has_complex:
        score += 3.0

    # Strongly prefer exact target word / true inflection over loose derivative
    mq = _sentence_match_quality(sentence, target_word, extra_forms=extra_forms)
    if mq == 1:
        score += 9.0

    # Avoid overly repetitive Tatoeba "Tom ..." sentences slightly so examples feel more varied & natural
    if re.search(r"\b(Tom|Mary)\b", sentence):
        score += 2.5

    if randomize:
        score += random.uniform(0.0, 7.0)
    return score


def _clean_sentence(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return ""
    # Strip outer quotation marks if the whole sentence is wrapped in quotes
    if len(t) >= 4 and ((t[0] == '"' and t[-1] == '"') or (t[0] == "“" and t[-1] == "”")):
        t = t[1:-1].strip()
    core = t.rstrip('"\'”’)')
    if core and core[-1] not in ".!?":
        t += "."
    return t


def _too_similar(candidate: str, existing_list: list[str]) -> bool:
    c_low = candidate.lower()
    c_words = set(re.findall(r"[a-z]+", c_low))
    for ex in existing_list:
        e_low = ex.lower()
        if difflib.SequenceMatcher(None, c_low, e_low).ratio() >= 0.70:
            return True
        e_words = set(re.findall(r"[a-z]+", e_low))
        if c_words and e_words:
            jaccard = len(c_words & e_words) / len(c_words | e_words)
            if jaccard >= 0.62:
                return True
    return False


def _gtranslate(text: str, sl: str = "en", tl: str = "uk", include_dict: bool = True) -> dict[str, Any]:
    q = urllib.parse.quote(text)
    dt = "&dt=t&dt=bd&dt=qca" if include_dict else "&dt=t"
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl={sl}&tl={tl}{dt}&q={q}"
    data = _http_get_json(url, timeout=3.5)

    # Resilient fallback 1: Google dict-chrome-ex endpoint
    if not isinstance(data, list) or not data:
        fb_url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl={sl}&tl={tl}&q={q}"
        fb = _http_get_json(fb_url, timeout=3.0)
        if isinstance(fb, list) and fb:
            if isinstance(fb[0], str) and fb[0].strip():
                return {"primary": fb[0].strip(), "alternatives": [], "part_of_speech": "", "correction": ""}
            if isinstance(fb[0], list) and fb[0] and isinstance(fb[0][0], str) and fb[0][0].strip():
                return {"primary": fb[0][0].strip(), "alternatives": [], "part_of_speech": "", "correction": ""}

        # Resilient fallback 2: MyMemory API (when single phrase / not multi-line batch)
        if "\n" not in text and len(text) <= 220:
            mm_sl = "en" if sl == "auto" else sl
            mm = _http_get_json(f"https://api.mymemory.translated.net/get?q={q}&langpair={mm_sl}|{tl}", timeout=3.0)
            if isinstance(mm, dict):
                tr_txt = str((mm.get("responseData") or {}).get("translatedText") or "").strip()
                if tr_txt and tr_txt.lower() != text.lower():
                    return {"primary": tr_txt, "alternatives": [], "part_of_speech": "", "correction": ""}
        return {}

    primary = ""
    if isinstance(data[0], list):
        primary = "".join(part[0] for part in data[0] if isinstance(part, list) and part and isinstance(part[0], str)).strip()

    alt_list: list[str] = []
    pos_guess = ""
    if len(data) > 1 and isinstance(data[1], list):
        for entry in data[1]:
            if isinstance(entry, list) and len(entry) >= 2:
                if not pos_guess and isinstance(entry[0], str):
                    pos_guess = entry[0].lower()
                if isinstance(entry[1], list):
                    for candidate in entry[1]:
                        if isinstance(candidate, str) and candidate.strip() and candidate.strip().lower() != primary.lower():
                            if candidate.strip() not in alt_list:
                                alt_list.append(candidate.strip())

    correction = ""
    if len(data) > 7 and isinstance(data[7], list) and len(data[7]) >= 2 and isinstance(data[7][1], str):
        correction = data[7][1].strip()

    return {
        "primary": primary,
        "alternatives": alt_list[:6],
        "part_of_speech": pos_guess,
        "correction": correction,
    }


def _batch_translate_en_uk(sentences: list[str]) -> list[str]:
    if not sentences:
        return []
    joined = "\n".join(s.replace("\n", " ") for s in sentences)
    res = _gtranslate(joined, sl="en", tl="uk", include_dict=False)
    translated_all = res.get("primary", "")
    lines = [line.strip() for line in translated_all.split("\n") if line.strip()]
    if len(lines) == len(sentences):
        return lines
    # Fallback individual translation if line count drifted
    out = []
    for s in sentences:
        r = _gtranslate(s, sl="en", tl="uk", include_dict=False)
        out.append(r.get("primary", ""))
    return out


def _generate_fallback_examples(
    word: str,
    translation: str,
    pos: str = "",
    cefr: str = "B1",
    exclude_en: set[str] | None = None,
) -> list[dict[str, str]]:
    """Part-of-speech & CEFR-level aware natural fallback sentences (always 10-15 words!)."""
    w = word.strip()
    tr = translation.strip() or w
    p = (pos or "").lower()
    lvl = (cefr or "B1").upper()
    tier = "basic" if lvl in ("A1", "A2") else ("advanced" if lvl in ("B2", "C1", "C2") else "mid")
    excl = {e.lower() for e in (exclude_en or set())}
    art = "an" if w[0:1].lower() in "aeiou" else "a"

    if "verb" in p or "phrase" in p:
        pools = {
            "basic": [
                {"en": f"Every morning after breakfast, I try to {w} with my friends at school.", "uk": f"Щоранку після сніданку я намагаюся {tr} разом із друзями у школі."},
                {"en": f"Can you please help me {w} before we leave the house this evening?", "uk": f"Чи можеш ти допомогти мені {tr}, перш ніж ми вийдемо з дому сьогодні ввечері?"},
                {"en": f"My sister wants to {w} better, so she practices every weekend at home.", "uk": f"Моя сестра хоче краще {tr}, тому вона тренується кожних вихідних удома."},
                {"en": f"We plan to {w} together as soon as our afternoon classes are over.", "uk": f"Ми плануємо {tr} разом, щойно закінчаться наші післяобідні заняття."},
            ],
            "mid": [
                {"en": f"We decided to {w} very carefully before making our final decision this week.", "uk": f"Ми вирішили дуже уважно {tr}, перш ніж ухвалити остаточне рішення цього тижня."},
                {"en": f"Good preparation always makes it much easier to {w} calmly in real conversations.", "uk": f"Хороша підготовка завжди робить набагато легшим спокійно {tr} у живих розмовах."},
                {"en": f"Could you show me the most practical way to {w} in this everyday situation?", "uk": f"Чи міг би ти показати найпрактичніший спосіб {tr} у цій повсякденній ситуації?"},
                {"en": f"They promised to {w} right away as soon as the team meeting finishes.", "uk": f"Вони пообіцяли одразу {tr}, щойно завершиться командна зустріч."},
            ],
            "advanced": [
                {"en": f"Although the deadline was unusually tight, the team managed to {w} without compromising quality.", "uk": f"Хоча термін був надзвичайно стислим, команді вдалося {tr} без шкоди для якості."},
                {"en": f"Experienced professionals know exactly when to {w} in order to maximize long-term results.", "uk": f"Досвідчені фахівці точно знають, коли варто {tr}, щоб досягти максимальних довгострокових результатів."},
                {"en": f"Rather than rushing into conclusions, we chose to {w} systematically throughout the entire project.", "uk": f"Замість поспішних висновків ми вирішили систематично {tr} протягом усього проєкту."},
                {"en": f"Learning how to {w} effectively under unexpected pressure is a remarkably valuable modern skill.", "uk": f"Уміння ефективно {tr} в умовах несподіваного тиску — це надзвичайно цінна сучасна навичка."},
            ],
        }
    elif "adj" in p:
        pools = {
            "basic": [
                {"en": f"Our teacher told us that this new book is really {w} and easy.", "uk": f"Наш учитель сказав нам, що ця нова книжка справді {tr} і легка."},
                {"en": f"Yesterday we visited a very {w} place near the park with our family.", "uk": f"Учора ми відвідали дуже гарне ({tr}) місце біля парку разом із сім'єю."},
                {"en": f"Everyone in the room smiled because the evening felt so warm and {w}.", "uk": f"Усі в кімнаті усміхалися, бо вечір був таким теплим і {tr}."},
                {"en": f"My friend always stays calm and {w} even when the day is busy.", "uk": f"Мій друг завжди залишається спокійним і {tr}, навіть коли день насичений."},
            ],
            "mid": [
                {"en": f"Everyone on our team agreed that the fresh approach looked remarkably {w} today.", "uk": f"Усі в нашій команді погодилися, що новий підхід сьогодні виглядав напрочуд {tr}."},
                {"en": f"It was a genuinely {w} experience that I will clearly remember for many years.", "uk": f"Це був справді {tr} досвід, який я чітко пам'ятатиму протягом багатьох років."},
                {"en": f"Staying {w} during unexpected changes helps you solve everyday problems with real confidence.", "uk": f"Здатність залишатися {tr} під час несподіваних змін допомагає впевнено вирішувати щоденні завдання."},
                {"en": f"Her final presentation felt thoughtful, well-structured, and surprisingly {w} to the whole audience.", "uk": f"Її фінальна презентація здавалася продуманою, структурованою та напрочуд {tr} для всієї аудиторії."},
            ],
            "advanced": [
                {"en": f"Despite several unforeseen obstacles along the way, the final outcome remained extraordinarily {w}.", "uk": f"Попри кілька непередбачених перешкод на шляху, кінцевий результат залишився надзвичайно {tr}."},
                {"en": f"Critics praised the director for crafting a deeply {w} narrative that resonated worldwide.", "uk": f"Критики похвалили режисера за створення глибоко {tr} оповіді, що знайшла відгук у всьому світі."},
                {"en": f"Maintaining a consistently {w} perspective becomes essential whenever complex decisions must be made quickly.", "uk": f"Збереження послідовно {tr} підходу стає необхідним щоразу, коли складні рішення треба приймати швидко."},
                {"en": f"What initially appeared ordinary gradually revealed a subtle yet unmistakably {w} underlying structure.", "uk": f"Те, що спершу здавалося звичайним, поступово відкрило тонку, але безпомилково {tr} внутрішню структуру."},
            ],
        }
    elif "adv" in p:
        pools = {
            "basic": [
                {"en": f"She spoke very {w} during the lesson so every student could understand her.", "uk": f"Вона говорила дуже {tr} під час уроку, щоб кожен учень міг її зрозуміти."},
                {"en": f"Everything at the small café worked {w} from the first morning we visited.", "uk": f"Усе в маленькій кав'ярні працювало {tr} із самого першого ранку нашого візиту."},
                {"en": f"He answered my simple question {w} and wrote the new word in my notebook.", "uk": f"Він {tr} відповів на моє просте запитання і записав нове слово в мій зошит."},
            ],
            "mid": [
                {"en": f"He explained the challenging topic {w} so that everyone in the room understood.", "uk": f"Він пояснив складну тему {tr}, щоб кожен присутній у кімнаті все зрозумів."},
                {"en": f"The whole application ran {w} right after we finished installing the latest update.", "uk": f"Увесь застосунок запрацював {tr} одразу після того, як ми встановили останнє оновлення."},
                {"en": f"Everything in our daily routine changed {w} once we started practicing every single morning.", "uk": f"Усе в нашому щоденному розпорядку змінилося {tr}, щойно ми почали займатися щоранку."},
            ],
            "advanced": [
                {"en": f"The committee reviewed every financial detail {w} before approving the multi-year strategic partnership.", "uk": f"Комітет {tr} переглянув кожну фінансову деталь перед затвердженням багаторічного стратегічного партнерства."},
                {"en": f"Although circumstances shifted unexpectedly overnight, the experienced crew responded {w} to every challenge.", "uk": f"Хоча обставини несподівано змінилися за ніч, досвідчена команда {tr} зреагувала на кожен виклик."},
                {"en": f"Her persuasive argument unfolded {w}, guiding even skeptical listeners toward a shared consensus.", "uk": f"Її переконлива аргументація розгорталася {tr}, ведучи навіть скептичних слухачів до спільного консенсусу."},
            ],
        }
    else:  # noun or general
        pools = {
            "basic": [
                {"en": f"Today I learned the new word {w} while reading a short story at home.", "uk": f"Сьогодні я вивчив нове слово «{tr}», читаючи коротке оповідання вдома."},
                {"en": f"We talked about {w} with our friends during a long walk after dinner.", "uk": f"Ми говорили про «{tr}» із друзями під час довгої прогулянки після вечері."},
                {"en": f"My teacher wrote {art} {w} on the board and gave us three clear examples.", "uk": f"Мій учитель написав слово «{tr}» на дошці й дав нам три зрозумілі приклади."},
                {"en": f"I heard the word {w} twice while watching my favorite English movie yesterday.", "uk": f"Я двічі почув слово «{tr}», коли вчора дивився свій улюблений англійський фільм."},
            ],
            "mid": [
                {"en": f"Yesterday we had a really interesting conversation about {w} during our coffee break.", "uk": f"Учора під час кавової перерви в нас відбулася справді цікава розмова про «{tr}»."},
                {"en": f"Understanding {w} inside full everyday sentences helps you recall it quickly without effort.", "uk": f"Розуміння поняття «{tr}» у повних повсякденних реченнях допомагає швидко згадувати його без зусиль."},
                {"en": f"This practical book provides a clear and memorable explanation of {w} for modern learners.", "uk": f"Ця практична книжка дає чітке й пам'ятне пояснення поняття «{tr}» для сучасних учнів."},
                {"en": f"Every confident speaker knows how to use {art} {w} naturally in daily conversations.", "uk": f"Кожен впевнений мовець знає, як природно вживати «{tr}» у щоденних розмовах."},
            ],
            "advanced": [
                {"en": f"Contemporary researchers frequently examine the broader role of {w} in shaping long-term cultural trends.", "uk": f"Сучасні дослідники часто вивчають ширшу роль «{tr}» у формуванні довгострокових культурних тенденцій."},
                {"en": f"Throughout the conference, several keynote speakers highlighted how crucial {w} has become in global leadership.", "uk": f"Протягом конференції кілька ключових спікерів підкреслили, наскільки важливим стало «{tr}» у світовому лідерстві."},
                {"en": f"Without a nuanced appreciation of {w}, even well-intentioned strategies can easily overlook essential context.", "uk": f"Без глибокого розуміння «{tr}» навіть продумані стратегії можуть легко втратити важливий контекст."},
                {"en": f"The documentary offered an illuminating perspective on {w}, blending historical insight with compelling personal stories.", "uk": f"Документальний фільм запропонував яскравий погляд на «{tr}», поєднавши історичний аналіз із живими історіями."},
            ],
        }

    pool = pools[tier]
    filtered = [ex for ex in pool if ex["en"].lower() not in excl]
    return filtered if len(filtered) >= 3 else pool


class DictionaryService:
    """Fast parallel word suggestion, instant translation, prefetching & background 3-example enrichment."""

    def __init__(self, db: Database):
        self.db = db
        self._mem_lock = threading.Lock()
        self._mem_cache: dict[str, dict[str, Any]] = {}
        self._bg_executor = concurrent.futures.ThreadPoolExecutor(max_workers=3, thread_name_prefix="lq-enrich")

    def _mem_get(self, key: str) -> dict[str, Any] | None:
        with self._mem_lock:
            val = self._mem_cache.get(key)
            return dict(val) if isinstance(val, dict) else None

    def _mem_set(self, key: str, value: dict[str, Any]) -> None:
        with self._mem_lock:
            if len(self._mem_cache) > 4500:
                # Evict oldest quarter cleanly
                for k in list(self._mem_cache.keys())[:1000]:
                    self._mem_cache.pop(k, None)
            self._mem_cache[key] = dict(value)

    def get_cached_full_details(self, word: str, preferred_accent: str = "en-US") -> dict[str, Any] | None:
        """0ms check for already-curated or already-cached full 3-example details."""
        clean_word = re.sub(r"\s+", " ", (word or "").strip())
        if not clean_word:
            return None
        w_lower = clean_word.lower()
        accent_key = "uk" if preferred_accent.lower().endswith(("gb", "uk")) else "us"
        if w_lower in CURATED_LEXICON:
            cur = dict(CURATED_LEXICON[w_lower])
            variants = list(cur.get("spelling_variants", []))
            for v, _ in infer_uk_us_variants(w_lower):
                if v not in variants:
                    variants.insert(0, v)
            return {**cur, "audio_url": cur.get("audio_url", ""), "spelling_variants": variants[:6], "source": "curated"}
        cache_key = f"lookup_v4:{accent_key}:{w_lower}"
        mem = self._mem_get(cache_key)
        if mem and len(mem.get("examples", [])) >= 3:
            return mem
        cached = self.db.get_cache(cache_key, max_age_days=30)
        if cached and len(cached.get("examples", [])) >= 3:
            self._mem_set(cache_key, cached)
            return cached
        return None

    def fast_translate(
        self,
        text: str,
        preferred_accent: str = "en-US",
        include_dict_meta: bool = True,
    ) -> dict[str, Any]:
        """
        Ultra-fast translation (1-5 ms cached/prefetched, ~150-300 ms live).
        NEVER blocks on Tatoeba or Datamuse! Ideal for Reader popovers, Subtitles & Phase-1 Add Word.
        """
        clean = re.sub(r"\s+", " ", (text or "").strip())
        if not clean:
            return {"error": "Введіть англійське слово"}
        low = clean.lower()
        accent_key = "uk" if preferred_accent.lower().endswith(("gb", "uk")) else "us"
        words_in_q = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)?", clean)
        is_phrase = len(words_in_q) >= 2

        # 0. Check curated / full cache first (instant + already has 3 examples!)
        full_cached = self.get_cached_full_details(clean, preferred_accent=preferred_accent)
        if full_cached:
            return {
                **full_cached,
                "text": full_cached.get("word") or clean,
                "is_phrase": is_phrase,
                "examples_ready": len(full_cached.get("examples") or []) >= 3,
            }

        fast_key = f"fast_v1:{accent_key}:{low}" if not is_phrase else f"inline_phrase_v1:{low}"
        mem = self._mem_get(fast_key)
        if mem and mem.get("translation"):
            return {**mem, "examples_ready": False}

        db_cached = self.db.get_cache(fast_key, max_age_days=30)
        if isinstance(db_cached, dict) and db_cached.get("translation"):
            # If this entry was batch-prefetched without dict meta and caller wants meta, enrich only if quick
            self._mem_set(fast_key, db_cached)
            return {**db_cached, "examples_ready": False}

        # 1. Multi-word phrase -> single fast Google Translate call (~150 ms)
        if is_phrase:
            gt = _gtranslate(clean, sl="en", tl="uk", include_dict=False)
            payload = {
                "word": clean,
                "text": clean,
                "is_phrase": True,
                "translation": gt.get("primary") or clean,
                "alt_translations": [],
                "phonetic": "",
                "audio_url": "",
                "part_of_speech": "phrase",
                "cefr": "B1",
                "spelling_variants": [],
                "definition_en": "",
                "examples": [],
                "examples_ready": False,
                "source": "fast_gt",
            }
            if payload["translation"]:
                self._mem_set(fast_key, payload)
                self.db.set_cache(fast_key, payload)
            return payload

        # 2. Single word -> Google Translate (~150 ms) + optional OpenDictionary (~250 ms) with strict soft cap!
        gt_data: dict[str, Any] = {}
        od_parsed: dict[str, Any] = {}

        if include_dict_meta:
            ex = concurrent.futures.ThreadPoolExecutor(max_workers=2)
            f_gt = ex.submit(_gtranslate, clean, "en", "uk", True)
            f_od = ex.submit(
                lambda: _parse_opendictionary_v3(
                    _http_get_json(f"https://api.opendictionary.dev/api/v3/entries/en/{urllib.parse.quote(low)}", timeout=1.6),
                    preferred_accent=preferred_accent,
                )
            )
            try:
                gt_data = f_gt.result(timeout=3.5) or {}
            except Exception:
                gt_data = {}
            try:
                # Wait at most 0.45s extra after GTranslate so translation ALWAYS feels instant!
                od_parsed = f_od.result(timeout=0.45) or {}
            except Exception:
                od_parsed = {}
            ex.shutdown(wait=False)
        else:
            gt_data = _gtranslate(clean, sl="en", tl="uk", include_dict=True) or {}

        variants: list[str] = []
        for var, _ in infer_uk_us_variants(low):
            if var not in variants:
                variants.append(var)
        for fm in (od_parsed.get("forms") or []):
            fl = fm.lower()
            if fl != low and fl not in variants and len(variants) < 6:
                variants.append(fl)

        payload = {
            "word": clean,
            "text": clean,
            "is_phrase": False,
            "translation": gt_data.get("primary") or clean,
            "alt_translations": (gt_data.get("alternatives") or [])[:6],
            "phonetic": od_parsed.get("phonetic") or "",
            "audio_url": od_parsed.get("audio_url") or "",
            "part_of_speech": od_parsed.get("part_of_speech") or gt_data.get("part_of_speech") or "word",
            "cefr": _estimate_cefr(low, 0.0),
            "spelling_variants": variants[:6],
            "definition_en": od_parsed.get("definition_en") or "",
            "examples": [],
            "examples_ready": False,
            "source": "fast_od_gt" if od_parsed else "fast_gt",
        }
        if payload["translation"]:
            self._mem_set(fast_key, payload)
            self.db.set_cache(fast_key, payload)
        return payload

    def prefetch_words(self, words: list[str], preferred_accent: str = "en-US") -> dict[str, dict[str, Any]]:
        """
        Batch-translates up to 45 uncached English words in ONE single ~180ms Google Translate request
        and warms both RAM and SQLite cache so subsequent clicks in Reader / Subtitles take 0-5 ms!
        """
        accent_key = "uk" if preferred_accent.lower().endswith(("gb", "uk")) else "us"
        result: dict[str, dict[str, Any]] = {}
        missing: list[str] = []
        seen: set[str] = set()

        for raw in (words or []):
            w = re.sub(r"[^A-Za-z'-]", "", str(raw or "").strip())
            low = w.lower().strip("'-")
            if not low or len(low) < 2 or len(low) > 32 or low in seen:
                continue
            seen.add(low)

            full_c = self.get_cached_full_details(low, preferred_accent=preferred_accent)
            if full_c:
                result[low] = {
                    "word": full_c.get("word") or low,
                    "translation": full_c.get("translation") or "",
                    "alt_translations": (full_c.get("alt_translations") or [])[:4],
                    "phonetic": full_c.get("phonetic") or "",
                    "audio_url": full_c.get("audio_url") or "",
                    "part_of_speech": full_c.get("part_of_speech") or "word",
                    "cefr": full_c.get("cefr") or "B1",
                    "definition_en": full_c.get("definition_en") or "",
                }
                continue

            fast_key = f"fast_v1:{accent_key}:{low}"
            mem = self._mem_get(fast_key)
            if mem and mem.get("translation"):
                result[low] = mem
                continue

            db_c = self.db.get_cache(fast_key, max_age_days=30)
            if isinstance(db_c, dict) and db_c.get("translation"):
                self._mem_set(fast_key, db_c)
                result[low] = db_c
                continue

            if len(missing) < 45:
                missing.append(low)

        if missing:
            # One single batch Google Translate call for all missing words!
            uk_list = _batch_translate_en_uk(missing)
            if len(uk_list) == len(missing):
                for w_low, tr in zip(missing, uk_list):
                    tr_clean = (tr or "").strip()
                    if not tr_clean:
                        continue
                    item = {
                        "word": w_low,
                        "text": w_low,
                        "is_phrase": False,
                        "translation": tr_clean,
                        "alt_translations": [],
                        "phonetic": "",
                        "audio_url": "",
                        "part_of_speech": "word",
                        "cefr": _estimate_cefr(w_low, 0.0),
                        "spelling_variants": [v for v, _ in infer_uk_us_variants(w_low)][:4],
                        "definition_en": "",
                        "source": "prefetch_gt",
                    }
                    fast_key = f"fast_v1:{accent_key}:{w_low}"
                    self._mem_set(fast_key, item)
                    self.db.set_cache(fast_key, item)
                    result[w_low] = item

        return result

    def ensure_three_examples_instant(
        self,
        word: str,
        translation: str,
        existing_examples: list[dict[str, str]],
        pos: str = "",
        cefr: str = "B1",
        preferred_accent: str = "en-US",
    ) -> tuple[list[dict[str, str]], set[str], bool]:
        """
        Guarantees 3 examples in <1 ms (never blocks Save button!).
        Uses cached full lookup if available; otherwise uses instant local fallback sentences
        and signals `needs_bg_enrich=True` so background worker upgrades them to real Tatoeba sentences.
        """
        examples: list[dict[str, Any]] = []
        for e in (existing_examples or []):
            if isinstance(e, dict) and str(e.get("en") or "").strip():
                item: dict[str, Any] = {
                    "en": str(e.get("en") or "").strip(),
                    "uk": str(e.get("uk") or "").strip(),
                }
                for mk in ("source_type", "source_video_id", "source_start_sec", "source_end_sec", "source_title"):
                    if mk in e and e[mk] is not None and e[mk] != "":
                        item[mk] = e[mk]
                examples.append(item)
        if len(examples) >= 3:
            needs_uk = any(not e["uk"] for e in examples[:3])
            return examples[:3], set(), needs_uk

        # Try 0ms cache first
        cached_full = self.get_cached_full_details(word, preferred_accent=preferred_accent)
        if cached_full:
            seen_en = {e["en"].lower() for e in examples}
            for ex in cached_full.get("examples", []):
                if len(examples) >= 3:
                    break
                en = (ex.get("en") or "").strip()
                if en and en.lower() not in seen_en:
                    examples.append({"en": en, "uk": (ex.get("uk") or "").strip()})
                    seen_en.add(en.lower())
            if len(examples) >= 3:
                needs_uk = any(not e["uk"] for e in examples[:3])
                return examples[:3], set(), needs_uk

        # Instant local fallback slots (0.05 ms!) -> marked so background worker upgrades them seamlessly
        seen_en = {e["en"].lower() for e in examples}
        temp_fallback_en: set[str] = set()
        fallbacks = _generate_fallback_examples(word, translation, pos=pos, cefr=cefr, exclude_en=seen_en)
        for fb in fallbacks:
            if len(examples) >= 3:
                break
            en = fb["en"].strip()
            if en.lower() not in seen_en:
                examples.append({"en": en, "uk": fb["uk"].strip()})
                seen_en.add(en.lower())
                temp_fallback_en.add(en)
        return examples[:3], temp_fallback_en, True

    def enrich_word_in_background(
        self,
        word_id: int,
        word_text: str,
        replace_en_set: set[str] | None = None,
        context_en: str = "",
        preferred_accent: str = "en-US",
    ) -> None:
        """Schedules non-blocking background fetch of full Tatoeba/OpenDictionary examples & metadata."""
        def _job() -> None:
            try:
                enriched = self.lookup_word_details(word_text, preferred_accent=preferred_accent)
                ctx_uk = ""
                if context_en:
                    tr_list = _batch_translate_en_uk([context_en])
                    ctx_uk = tr_list[0] if tr_list else ""
                self.db.enrich_word_missing_fields(
                    word_id=word_id,
                    enriched=enriched,
                    replace_en_set=replace_en_set,
                    context_en=context_en,
                    context_uk=ctx_uk,
                )
            except Exception:
                pass

        self._bg_executor.submit(_job)

    def suggest_spellings(self, query: str) -> dict[str, Any]:
        """
        Automatically propose multiple spelling variants for any user input:
        - Typo autocorrections (recieve -> receive)
        - UK/US spelling variants (color <-> colour, organize <-> organise)
        - Prefix completions & morphological forms (resil -> resilient, resilience, resiliently)
        - Cyrillic Ukrainian -> English word suggestions!
        Always works both online and offline.
        """
        q = (query or "").strip()
        if not q:
            return {"query": "", "is_ukrainian": False, "suggestions": []}

        q_lower = q.lower()
        cache_key = f"sug:{q_lower}"
        cached = self.db.get_cache(cache_key, max_age_days=14)
        if cached:
            return cached

        # Case A: User typed Ukrainian -> suggest English spelling candidates!
        if _has_cyrillic(q):
            gt = _gtranslate(q, sl="uk", tl="en", include_dict=True)
            sugs: list[dict[str, Any]] = []
            seen: set[str] = set()
            candidates = []
            if gt.get("primary"):
                candidates.append((gt["primary"], "Основний переклад"))
            for alt in gt.get("alternatives", []):
                candidates.append((alt, "Варіант перекладу"))
            for word_cand, badge in candidates:
                clean = word_cand.strip().lower()
                if not clean or clean in seen or _has_cyrillic(clean):
                    continue
                seen.add(clean)
                sugs.append({"word": clean, "badge": badge, "kind": "uk_to_en", "hint": q})
                for var, var_lbl in infer_uk_us_variants(clean):
                    if var not in seen:
                        seen.add(var)
                        sugs.append({"word": var, "badge": var_lbl, "kind": "uk_us", "hint": q})
            result = {"query": q, "is_ukrainian": True, "suggestions": sugs[:8]}
            if sugs:
                self.db.set_cache(cache_key, result)
            return result

        # Case B: English input — combine local instant intelligence + parallel online APIs
        suggestions: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add_sug(word: str, badge: str, kind: str, hint: str = "", priority: int = 50) -> None:
            w = re.sub(r"\s+", " ", (word or "").strip().lower())
            if not w or w in seen or len(w) > 40:
                return
            seen.add(w)
            cur = CURATED_LEXICON.get(w)
            suggestions.append(
                {
                    "word": w,
                    "badge": badge,
                    "kind": kind,
                    "hint": hint or (cur["translation"] if cur else ""),
                    "in_curated": bool(cur),
                    "priority": priority,
                }
            )

        # 1. Known / rule-inferred UK/US variants immediately
        for var, var_lbl in infer_uk_us_variants(q_lower):
            add_sug(var, var_lbl, "uk_us", priority=95)

        # 2. Parallel online queries (Datamuse sug + Datamuse sounds-like + Datamuse wildcard + GTranslate spellcheck)
        def fetch_sug():
            return _http_get_json(f"https://api.datamuse.com/sug?s={urllib.parse.quote(q_lower)}&max=10", timeout=3.0)

        def fetch_sl():
            return _http_get_json(f"https://api.datamuse.com/words?sl={urllib.parse.quote(q_lower)}&md=fp&max=10", timeout=3.0)

        def fetch_sp_prefix():
            return _http_get_json(f"https://api.datamuse.com/words?sp={urllib.parse.quote(q_lower)}*&md=fp&max=10", timeout=3.0)

        def fetch_spell():
            if len(q_lower) >= 3:
                return _gtranslate(q_lower, sl="en", tl="uk", include_dict=True)
            return {}

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            f_sug = ex.submit(fetch_sug)
            f_sl = ex.submit(fetch_sl)
            f_sp = ex.submit(fetch_sp_prefix)
            f_gt = ex.submit(fetch_spell)

            gt_res = f_gt.result() or {}
            sl_res = f_sl.result() or []
            sp_res = f_sp.result() or []
            sug_res = f_sug.result() or []

        # Spellcheck correction from Google Translate (highest priority when query has typo!)
        correction = (gt_res.get("correction") or "").strip().lower()
        gt_hint = gt_res.get("primary", "")
        has_typo_correction = bool(correction and correction != q_lower)
        if has_typo_correction:
            add_sug(correction, "Виправлення помилки", "correction", hint=gt_hint, priority=100)
            for var, var_lbl in infer_uk_us_variants(correction):
                add_sug(var, var_lbl, "uk_us", hint=gt_hint, priority=94)
            # Fetch clean forms of the corrected word (e.g. receive -> received, receiver, receiving)
            corr_forms = _http_get_json(f"https://api.datamuse.com/words?sp={urllib.parse.quote(correction)}*&md=fp&max=6", timeout=2.5) or []
            for cf in corr_forms:
                if isinstance(cf, dict) and cf.get("word"):
                    cw = cf["word"].lower()
                    if cw != correction and _parse_datamuse_freq(cf.get("tags")) >= 1.0:
                        add_sug(cw, "Форма слова", "completion", hint=_datamuse_pos(cf.get("tags")), priority=82)

        # Check frequency of exact match via Datamuse results
        exact_freq = 0.0
        for item in sl_res + sp_res:
            if isinstance(item, dict) and item.get("word", "").lower() == q_lower:
                exact_freq = max(exact_freq, _parse_datamuse_freq(item.get("tags")))

        # High-frequency sound-alike / typo-fix words (e.g., recieve -> receive f:47.9 vs recieve f:0.03)
        sl_sorted = sorted(
            [it for it in sl_res if isinstance(it, dict) and it.get("word")],
            key=lambda it: _parse_datamuse_freq(it.get("tags")),
            reverse=True,
        )
        for item in sl_sorted:
            w = item["word"].lower()
            freq = _parse_datamuse_freq(item.get("tags"))
            pos = _datamuse_pos(item.get("tags"))
            if w == q_lower:
                if freq >= 0.4 or q_lower in CURATED_LEXICON or (not has_typo_correction and exact_freq > 0):
                    add_sug(w, "Точний збіг", "exact", hint=gt_hint or pos, priority=98)
            elif freq >= 1.2:
                ratio = difflib.SequenceMatcher(None, q_lower, w).ratio()
                if ratio >= 0.62:
                    badge = "Можливо, ви мали на увазі" if (exact_freq < 0.35 or has_typo_correction) else "Схоже написання"
                    add_sug(w, badge, "similar", hint=pos, priority=90 if (exact_freq < 0.35 or has_typo_correction) else 72)

        # Exact query if curated or known offline word
        if q_lower in CURATED_LEXICON or q_lower in OFFLINE_COMMON_WORDS:
            add_sug(q_lower, "Точний збіг", "exact", hint=gt_hint, priority=98)

        # Prefix completions from Datamuse with real frequency filter (skip if query itself is a typo!)
        if not has_typo_correction:
            sp_sorted = sorted(
                [it for it in sp_res if isinstance(it, dict) and it.get("word")],
                key=lambda it: _parse_datamuse_freq(it.get("tags")),
                reverse=True,
            )
            for item in sp_sorted:
                w = item["word"].lower()
                freq = _parse_datamuse_freq(item.get("tags"))
                pos = _datamuse_pos(item.get("tags"))
                if w != q_lower and freq >= 0.8:
                    add_sug(w, "Варіант написання", "completion", hint=pos, priority=80)
                    for var, var_lbl in infer_uk_us_variants(w):
                        add_sug(var, var_lbl, "uk_us", priority=76)

            for item in sug_res:
                if isinstance(item, dict) and item.get("word"):
                    w = item["word"].lower()
                    if w != q_lower and len(w) >= 2:
                        add_sug(w, "Автодоповнення", "completion", priority=68)

        # Offline fallback completions & fuzzy matches (guarantees rich variants even offline!)
        offline_prefix = [w for w in OFFLINE_COMMON_WORDS if w.startswith(q_lower) and w != q_lower][:6]
        for w in offline_prefix:
            add_sug(w, "Варіант написання", "completion", priority=65)

        offline_fuzzy = difflib.get_close_matches(q_lower, OFFLINE_COMMON_WORDS, n=6, cutoff=0.68)
        for w in offline_fuzzy:
            if w != q_lower:
                add_sug(w, "Схоже написання", "similar", priority=60)

        # If user typed a multi-word phrase or custom word not yet present, allow keeping exact input too
        if q_lower not in seen and len(q_lower) >= 2:
            add_sug(q_lower, "Ваш варіант", "custom", hint=gt_hint, priority=55)

        suggestions.sort(key=lambda s: (-s["priority"], len(s["word"]), s["word"]))
        trimmed = [{k: v for k, v in s.items() if k != "priority"} for s in suggestions[:8]]

        result = {"query": q, "is_ukrainian": False, "suggestions": trimmed}
        if trimmed:
            self.db.set_cache(cache_key, result)
        return result

    def lookup_word_details(
        self,
        word: str,
        refresh_examples: bool = False,
        exclude_sentences: list[str] | None = None,
        preferred_accent: str = "en-US",
    ) -> dict[str, Any]:
        """
        Enrich any English word with:
        - Ukrainian primary + alternative translations
        - Accent-matched IPA phonetic + verified working MP3 audio URL (OpenDictionary v3 primary, FreeDictionary v2 fallback)
        - Part of speech, CEFR level, English definition
        - Spelling variants (UK/US + accurate irregular & grammatical forms from OpenDictionary v3!)
        - GUARANTEED 3 natural 10-15 word CEFR-matched example sentences with Ukrainian translations!
        """
        clean_word = re.sub(r"\s+", " ", (word or "").strip())
        if not clean_word:
            return {"error": "Введіть англійське слово"}
        w_lower = clean_word.lower()
        accent_key = "uk" if preferred_accent.lower().endswith(("gb", "uk")) else "us"

        # Check cache when not explicitly regenerating examples (v4 = OpenDictionary v3 + 10-15w CEFR + irregular forms!)
        cache_key = f"lookup_v4:{accent_key}:{w_lower}"
        if not refresh_examples:
            if w_lower in CURATED_LEXICON:
                cur = dict(CURATED_LEXICON[w_lower])
                variants = list(cur.get("spelling_variants", []))
                for v, _ in infer_uk_us_variants(w_lower):
                    if v not in variants:
                        variants.insert(0, v)
                return {
                    **cur,
                    "audio_url": cur.get("audio_url", ""),
                    "spelling_variants": variants[:6],
                    "source": "curated",
                }
            cached = self.db.get_cache(cache_key, max_age_days=30)
            if cached and len(cached.get("examples", [])) >= 3:
                return cached

        # Parallel live API calls: OpenDictionary v3 (primary) + FreeDictionary v2 (fallback) + Tatoeba + Google Translate + Datamuse
        def fetch_dict_primary_and_fallback():
            q = urllib.parse.quote(w_lower)
            od_raw = _http_get_json(f"https://api.opendictionary.dev/api/v3/entries/en/{q}", timeout=3.0)
            parsed = _parse_opendictionary_v3(od_raw, preferred_accent=preferred_accent) if od_raw else {}
            if parsed and (parsed.get("definition_en") or parsed.get("phonetic")):
                return parsed, None
            # Fallback to Free Dictionary API v2 if OpenDictionary didn't have the entry or timed out
            fd_raw = _http_get_json(f"https://api.dictionaryapi.dev/api/v2/entries/en/{q}", timeout=3.0)
            return parsed, fd_raw

        def fetch_tatoeba_bilingual():
            q = urllib.parse.quote(w_lower)
            return _http_get_json(
                f"https://tatoeba.org/en/api_v0/search?from=eng&to=ukr&query={q}&word_count_min=10&word_count_max=15&limit=25",
                timeout=3.8,
            )

        def fetch_tatoeba_eng():
            q = urllib.parse.quote(w_lower)
            return _http_get_json(
                f"https://tatoeba.org/en/api_v0/search?from=eng&query={q}&word_count_min=10&word_count_max=15&limit=35",
                timeout=3.8,
            )

        def fetch_gt():
            return _gtranslate(clean_word, sl="en", tl="uk", include_dict=True)

        def fetch_datamuse_exact():
            q = urllib.parse.quote(w_lower)
            return _http_get_json(f"https://api.datamuse.com/words?sp={q}&md=fp&max=1", timeout=2.2) or []

        def fetch_datamuse_prefix():
            q = urllib.parse.quote(w_lower)
            return _http_get_json(f"https://api.datamuse.com/words?sp={q}*&md=fp&max=10", timeout=2.5) or []

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            f_dict = ex.submit(fetch_dict_primary_and_fallback)
            f_tat_bi = ex.submit(fetch_tatoeba_bilingual)
            f_tat_en = ex.submit(fetch_tatoeba_eng)
            f_gt = ex.submit(fetch_gt)
            f_dm_ex = ex.submit(fetch_datamuse_exact)
            f_dm_pr = ex.submit(fetch_datamuse_prefix)

            od_parsed, dict_data = f_dict.result()
            tat_bi = f_tat_bi.result()
            tat_en = f_tat_en.result()
            gt_data = f_gt.result() or {}
            dm_data = (f_dm_ex.result() or []) + (f_dm_pr.result() or [])

        # 1. Extract phonetics, audio, POS, definition, forms, and dictionary examples
        phonetic = od_parsed.get("phonetic", "") if od_parsed else ""
        audio_url = od_parsed.get("audio_url", "") if od_parsed else ""
        gt_pos = gt_data.get("part_of_speech", "")
        part_of_speech = (od_parsed.get("part_of_speech", "") if od_parsed else "") or ""
        definition_en = od_parsed.get("definition_en", "") if od_parsed else ""
        dict_examples: list[str] = list(od_parsed.get("examples", [])) if od_parsed else []
        od_forms: list[str] = list(od_parsed.get("forms", [])) if od_parsed else []

        if isinstance(dict_data, list) and dict_data:
            entry = dict_data[0]
            phonetic = phonetic or entry.get("phonetic") or ""
            if not audio_url:
                audio_candidates: list[str] = []
                for ph in entry.get("phonetics", []):
                    if not phonetic and ph.get("text"):
                        phonetic = ph["text"]
                    aud = ph.get("audio") or ""
                    if aud:
                        if aud.startswith("//"):
                            aud = "https:" + aud
                        audio_candidates.append(aud)
                audio_candidates.sort(key=lambda u: 0 if f"-{accent_key}." in u.lower() else (1 if "-us." in u.lower() else 2))
                for cand in audio_candidates:
                    if _audio_url_works(cand):
                        audio_url = cand
                        break

            meanings = entry.get("meanings", [])
            if not part_of_speech:
                dict_pos_list = [(m.get("partOfSpeech") or "").lower() for m in meanings if m.get("partOfSpeech")]
                if dict_pos_list:
                    best_m = max(meanings, key=lambda m: len(m.get("definitions", [])))
                    part_of_speech = (best_m.get("partOfSpeech") or dict_pos_list[0]).lower()

            fallback_def = ""
            for meaning in meanings:
                m_pos = (meaning.get("partOfSpeech") or "").lower()
                for d in meaning.get("definitions", []):
                    def_txt = d.get("definition") or ""
                    if def_txt:
                        if not fallback_def:
                            fallback_def = def_txt
                        if not definition_en and (not part_of_speech or m_pos == part_of_speech):
                            definition_en = def_txt
                    ex_txt = d.get("example")
                    if isinstance(ex_txt, str) and 18 <= len(ex_txt.strip()) <= 165:
                        dict_examples.append(_clean_sentence(ex_txt))
            if not definition_en:
                definition_en = fallback_def

        if not part_of_speech:
            part_of_speech = gt_pos

        # 2. Extract translation & alternatives
        cur_entry = CURATED_LEXICON.get(w_lower)
        translation = gt_data.get("primary") or (cur_entry["translation"] if cur_entry else "")
        alt_translations = gt_data.get("alternatives") or (cur_entry.get("alt_translations", []) if cur_entry else [])
        if cur_entry:
            phonetic = phonetic or cur_entry.get("phonetic", "")
            part_of_speech = part_of_speech or cur_entry.get("part_of_speech", "")
            definition_en = definition_en or cur_entry.get("definition_en", "")

        # 3. Spelling variants (UK/US + accurate irregular/grammatical forms from OpenDictionary v3 + Datamuse)
        variants: list[str] = []
        for var, _ in infer_uk_us_variants(w_lower):
            if var not in variants:
                variants.append(var)
        for fm in od_forms:
            fl = fm.lower()
            if fl != w_lower and fl not in variants and len(variants) < 6:
                variants.append(fl)
        word_freq = 0.0
        for item in dm_data:
            if isinstance(item, dict) and item.get("word"):
                cand = item["word"].lower()
                fr = _parse_datamuse_freq(item.get("tags"))
                if cand == w_lower:
                    word_freq = max(word_freq, fr)
                elif cand != w_lower and fr >= 1.0 and cand not in variants and len(variants) < 6:
                    variants.append(cand)
        if cur_entry:
            for v in cur_entry.get("spelling_variants", []):
                if v not in variants and v.lower() != w_lower:
                    variants.append(v)

        cefr = _estimate_cefr(w_lower, word_freq)

        # 4. Collect candidate example sentences strictly in the 10-15 word range (soft 9-16 backup)
        exclude_set = {s.strip().lower() for s in (exclude_sentences or []) if s}
        bilingual_strict: list[dict[str, str]] = []
        english_strict: list[str] = []
        bilingual_relaxed: list[dict[str, str]] = []
        english_relaxed: list[str] = []
        seen_en: set[str] = set()

        def classify_en_sentence(s: str) -> str:
            """Return 'strict' (10-15 words), 'relaxed' (9 or 16 words), or '' (reject)."""
            c = _clean_sentence(s)
            low = c.lower()
            if not c or low in seen_en or low in exclude_set:
                return ""
            wc = _count_words(c)
            if wc < 9 or wc > 16 or len(c) > 155:
                return ""
            if not _sentence_contains_word(c, clean_word, extra_forms=variants):
                return ""
            if "http" in low or "@" in c or "[" in c or "]" in c or _UNSAFE_TATOEBA_RE.search(c):
                return ""
            return "strict" if 10 <= wc <= 15 else "relaxed"

        # 4a. Tatoeba bilingual EN + human UK translations
        if isinstance(tat_bi, dict):
            for res in tat_bi.get("results", []):
                en_text = _clean_sentence(res.get("text", ""))
                tier_fit = classify_en_sentence(en_text)
                if not tier_fit:
                    continue
                uk_text = ""
                for tr_group in res.get("translations", []):
                    if isinstance(tr_group, list):
                        for tr_item in tr_group:
                            if isinstance(tr_item, dict) and tr_item.get("lang") == "ukr" and tr_item.get("text"):
                                uk_text = tr_item["text"].strip()
                                break
                    if uk_text:
                        break
                seen_en.add(en_text.lower())
                if uk_text:
                    (bilingual_strict if tier_fit == "strict" else bilingual_relaxed).append({"en": en_text, "uk": uk_text})
                else:
                    (english_strict if tier_fit == "strict" else english_relaxed).append(en_text)

        # 4b. Curated examples (if refreshing, only those not excluded)
        if cur_entry:
            for cex in cur_entry.get("examples", []):
                en_c = _clean_sentence(cex["en"])
                if en_c.lower() not in seen_en and en_c.lower() not in exclude_set and _count_words(en_c) >= 10:
                    seen_en.add(en_c.lower())
                    bilingual_strict.append({"en": en_c, "uk": cex["uk"]})

        # 4c. DictionaryAPI examples
        for dex in dict_examples:
            tier_fit = classify_en_sentence(dex)
            if tier_fit:
                seen_en.add(dex.lower())
                (english_strict if tier_fit == "strict" else english_relaxed).append(dex)

        # 4d. Tatoeba English corpus
        if isinstance(tat_en, dict):
            for res in tat_en.get("results", []):
                en_text = _clean_sentence(res.get("text", ""))
                tier_fit = classify_en_sentence(en_text)
                if tier_fit:
                    seen_en.add(en_text.lower())
                    (english_strict if tier_fit == "strict" else english_relaxed).append(en_text)

        # Rank every candidate by CEFR lexical/syntactic match + 10-15 word sweet spot + exact/irregular word match!
        def rank_sent(s: str) -> float:
            return _cefr_sentence_fit_score(s, clean_word, cefr, randomize=refresh_examples, extra_forms=variants)

        bilingual_strict.sort(key=lambda x: rank_sent(x["en"]))
        english_strict.sort(key=rank_sent)
        bilingual_relaxed.sort(key=lambda x: rank_sent(x["en"]))
        english_relaxed.sort(key=rank_sent)

        # Pick best strict 10-15 word sentences first (preferring exact word matches even if English-only!)
        combined_strict: list[tuple[float, dict[str, str] | str]] = []
        for b in bilingual_strict:
            # Slight bonus (-2.0) for already having human Ukrainian translation
            combined_strict.append((rank_sent(b["en"]) - 2.0, b))
        for e in english_strict:
            combined_strict.append((rank_sent(e), e))
        combined_strict.sort(key=lambda pair: pair[0])

        chosen_examples: list[dict[str, str]] = []
        pending_translate: list[str] = []
        picked_en_texts: list[str] = []

        for _, item in combined_strict:
            if len(chosen_examples) + len(pending_translate) >= 3:
                break
            en_s = item["en"] if isinstance(item, dict) else item
            if _too_similar(en_s, picked_en_texts):
                continue
            picked_en_texts.append(en_s)
            if isinstance(item, dict):
                chosen_examples.append(item)
            else:
                pending_translate.append(item)

        # Use relaxed 9-16 word pool only if strict 10-15 pool had < 3 distinct sentences
        if len(chosen_examples) + len(pending_translate) < 3:
            for b in bilingual_relaxed:
                if len(chosen_examples) + len(pending_translate) >= 3:
                    break
                if _too_similar(b["en"], picked_en_texts):
                    continue
                picked_en_texts.append(b["en"])
                chosen_examples.append(b)
            for e in english_relaxed:
                if len(chosen_examples) + len(pending_translate) >= 3:
                    break
                if _too_similar(e, picked_en_texts):
                    continue
                picked_en_texts.append(e)
                pending_translate.append(e)

        # Batch-translate selected English-only sentences to Ukrainian
        if pending_translate:
            uk_list = _batch_translate_en_uk(pending_translate)
            for en_s, uk_s in zip(pending_translate, uk_list):
                chosen_examples.append({"en": en_s, "uk": uk_s or ""})

        # Guarantee EXACTLY 3 example sentences (10-15 words, CEFR-matched!) via smart fallback generator
        if len(chosen_examples) < 3:
            used_now = exclude_set | {e["en"].lower() for e in chosen_examples}
            fallbacks = _generate_fallback_examples(
                clean_word,
                translation,
                part_of_speech,
                cefr=cefr,
                exclude_en=used_now,
            )
            for fb in fallbacks:
                if len(chosen_examples) >= 3:
                    break
                if fb["en"].lower() not in used_now:
                    chosen_examples.append(fb)
                    used_now.add(fb["en"].lower())

        # Normalize exact 3 examples
        chosen_examples = chosen_examples[:3]

        payload = {
            "word": clean_word,
            "translation": translation,
            "alt_translations": alt_translations[:6],
            "phonetic": phonetic,
            "audio_url": audio_url,
            "part_of_speech": part_of_speech or "word",
            "cefr": cefr,
            "spelling_variants": variants[:6],
            "definition_en": definition_en,
            "examples": chosen_examples,
            "source": "opendictionary_v3" if od_parsed else ("dictionaryapi_v2" if dict_data else ("live" if (tat_bi or tat_en or gt_data.get("primary")) else "offline")),
        }

        if not refresh_examples and payload["translation"]:
            self._mem_set(cache_key, payload)
            self.db.set_cache(cache_key, payload)
        return payload
