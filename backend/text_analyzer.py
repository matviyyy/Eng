"""Pure-Python English Lemmatizer & i+1 Comprehension Coverage Analyzer (Zero external deps).

Calculates realistic comprehension coverage (%) for book chapters and YouTube video scripts
against the learner's vocabulary + known lemmas + A1 functional core, and extracts the top
high-frequency unknown words with exact context sentences for 1-click Pre-teach.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from backend.cefr_baseline import A1_B1_BASELINE


# Irregular verb / noun / adjective forms -> canonical lemma
IRREGULAR_LEMMAS: dict[str, str] = {
    "am": "be", "is": "be", "are": "be", "was": "be", "were": "be", "been": "be", "being": "be",
    "has": "have", "had": "have", "having": "have",
    "does": "do", "did": "do", "done": "do", "doing": "do",
    "goes": "go", "going": "go", "doing": "do", "being": "be", "seeing": "see", "saying": "say",
    "getting": "get", "making": "make", "taking": "take", "coming": "come", "giving": "give",
    "using": "use", "trying": "try", "looking": "look", "working": "work", "thinking": "think",
    "went": "go", "gone": "go",
    "saw": "see", "seen": "see",
    "came": "come", "became": "become",
    "took": "take", "taken": "take",
    "gave": "give", "given": "give",
    "got": "get", "gotten": "get",
    "made": "make", "said": "say", "told": "tell", "spoke": "speak", "spoken": "speak",
    "knew": "know", "known": "know", "thought": "think", "brought": "bring", "bought": "buy",
    "caught": "catch", "taught": "teach", "fought": "fight", "sought": "seek",
    "found": "find", "left": "leave", "felt": "feel", "kept": "keep", "slept": "sleep",
    "met": "meet", "sat": "sit", "stood": "stand", "understood": "understand",
    "began": "begin", "begun": "begin", "ran": "run", "drank": "drink", "drunk": "drink",
    "sang": "sing", "sung": "sing", "swam": "swim", "swum": "swim", "rang": "ring", "rung": "ring",
    "wrote": "write", "written": "write", "rode": "ride", "ridden": "ride", "drove": "drive", "driven": "drive",
    "rose": "rise", "risen": "rise", "chose": "choose", "chosen": "choose", "broke": "break", "broken": "break",
    "froze": "freeze", "frozen": "freeze", "stole": "steal", "stolen": "steal", "woke": "wake", "woken": "wake",
    "ate": "eat", "eaten": "eat", "fell": "fall", "fallen": "fall", "forgave": "forgive", "forgiven": "forgive",
    "forgot": "forget", "forgotten": "forget", "hid": "hide", "hidden": "hide", "bit": "bite", "bitten": "bite",
    "flew": "fly", "flown": "fly", "grew": "grow", "grown": "grow", "threw": "throw", "thrown": "throw",
    "blew": "blow", "blown": "blow", "drew": "draw", "drawn": "draw", "shown": "show",
    "wore": "wear", "worn": "wear", "tore": "tear", "torn": "tear", "swore": "swear", "sworn": "swear",
    "held": "hold", "heard": "hear", "meant": "mean", "sent": "send", "spent": "spend", "lent": "lend",
    "built": "build", "burnt": "burn", "learnt": "learn", "dealt": "deal", "dreamt": "dream",
    "lost": "lose", "won": "win", "paid": "pay", "laid": "lay", "led": "lead", "fed": "feed", "bred": "breed",
    "fled": "flee", "sold": "sell", "shot": "shoot", "shut": "shut", "cut": "cut", "put": "put",
    "set": "set", "hit": "hit", "hurt": "hurt", "let": "let", "cost": "cost", "read": "read",
    "hung": "hang", "dug": "dig", "stuck": "stick", "struck": "strike", "spun": "spin", "swung": "swing",
    "shook": "shake", "shaken": "shake", "mistook": "mistake", "mistaken": "mistake",
    "proven": "prove", "sank": "sink", "sunk": "sink", "shrank": "shrink", "shrunk": "shrink",
    "sprang": "spring", "sprung": "spring", "stank": "stink", "stunk": "stink",
    "children": "child", "men": "man", "women": "woman", "people": "person",
    "feet": "foot", "teeth": "tooth", "mice": "mouse", "geese": "goose", "lives": "life",
    "knives": "knife", "wives": "wife", "leaves": "leaf", "wolves": "wolf", "halves": "half",
    "better": "good", "best": "good", "worse": "bad", "worst": "bad", "further": "far", "farther": "far",
}

# Core A1 function & high-frequency foundation words assumed known by elementary learners
A1_CORE_WORDS: set[str] = {
    "a", "an", "the", "and", "or", "but", "if", "so", "as", "at", "by", "for", "in", "of", "on", "to", "up",
    "out", "off", "over", "under", "into", "onto", "from", "with", "without", "about", "after", "before",
    "between", "through", "during", "around", "near", "down", "away", "back", "here", "there", "where",
    "when", "why", "how", "what", "who", "whom", "whose", "which", "that", "this", "these", "those",
    "i", "me", "my", "mine", "myself", "you", "your", "yours", "yourself", "he", "him", "his", "himself",
    "she", "her", "hers", "herself", "it", "its", "itself", "we", "us", "our", "ours", "ourselves",
    "they", "them", "their", "theirs", "themselves", "one", "ones", "two", "three", "four", "five", "six",
    "seven", "eight", "nine", "ten", "hundred", "thousand", "million", "first", "second", "third", "last",
    "be", "have", "do", "will", "would", "can", "could", "shall", "should", "may", "might", "must",
    "not", "no", "yes", "ok", "okay", "oh", "ah", "um", "uh", "well", "hi", "hello", "hey", "bye", "please",
    "thanks", "thank", "sorry", "all", "some", "any", "every", "each", "many", "much", "more", "most",
    "few", "little", "less", "least", "other", "another", "such", "own", "same", "both", "either", "neither",
    "very", "too", "also", "just", "only", "even", "still", "already", "yet", "ever", "never", "always",
    "often", "sometimes", "usually", "now", "then", "today", "tomorrow", "yesterday", "again", "soon",
    "early", "late", "long", "short", "big", "small", "large", "great", "good", "bad", "new", "old", "young",
    "high", "low", "right", "left", "wrong", "true", "false", "real", "easy", "hard", "fast", "slow",
    "hot", "cold", "warm", "cool", "dark", "light", "open", "close", "full", "empty", "happy", "sad", "nice",
    "fine", "best", "next", "free", "ready", "sure", "clear", "able", "different", "important", "possible",
    "go", "come", "get", "make", "take", "give", "see", "look", "watch", "hear", "listen", "say", "tell",
    "speak", "talk", "ask", "answer", "know", "think", "feel", "want", "need", "like", "love", "hate",
    "work", "play", "live", "stay", "leave", "move", "walk", "run", "sit", "stand", "eat", "drink", "sleep",
    "read", "write", "learn", "study", "teach", "help", "try", "use", "find", "keep", "put", "set", "let",
    "begin", "start", "stop", "end", "finish", "turn", "show", "call", "meet", "wait", "bring", "buy", "pay",
    "sell", "send", "hold", "fall", "cut", "break", "build", "change", "follow", "remember", "forget",
    "believe", "understand", "mean", "seem", "become", "happen", "win", "lose", "hope", "wish",
    "time", "year", "month", "week", "day", "hour", "minute", "second", "morning", "afternoon", "evening",
    "night", "moment", "life", "world", "country", "city", "town", "street", "road", "house", "home", "room",
    "door", "window", "table", "chair", "bed", "car", "bus", "train", "plane", "water", "food", "coffee",
    "tea", "book", "page", "word", "name", "number", "letter", "story", "question", "problem", "idea", "way",
    "place", "thing", "part", "side", "kind", "fact", "point", "case", "group", "family", "friend", "person",
    "man", "woman", "boy", "girl", "child", "kid", "mother", "mom", "father", "dad", "brother", "sister",
    "hand", "head", "eye", "face", "heart", "body", "mind", "voice", "money", "job", "school", "class",
    "student", "teacher", "music", "movie", "game", "phone", "computer", "internet", "sun", "air", "fire",
    "because", "while", "since", "until", "though", "although", "however", "actually", "really", "maybe",
    "probably", "almost", "enough", "quite", "rather", "together", "alone", "everyone", "everybody",
    "everything", "someone", "somebody", "something", "anyone", "anybody", "anything", "nobody", "nothing",
    "none", "myself", "mr", "mrs", "ms", "dr", "st", "etc", "don", "doesn", "didn", "won", "wouldn",
    "couldn", "shouldn", "isn", "aren", "wasn", "weren", "haven", "hasn", "hadn", "ve", "ll", "re", "d", "s", "t", "m",
}

_TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")

# Combined A1 + A2 + B1 baseline vocabulary (~3,700 lemmas) so i+1 Radar & Pre-teach
# focus strictly on B2-C2 vocabulary rather than elementary/intermediate words.
BASELINE_A1_B1: frozenset[str] = A1_B1_BASELINE | frozenset(A1_CORE_WORDS)


def _is_inflected_in_set(word: str, known_set: set[str] | frozenset[str]) -> bool:
    """Checks whether `word` is a regular inflection/derivation (-ed/-ing/-er/-est/-ly/-ness/-ful/-less) of a known root."""
    w = (word or "").lower()
    if not w:
        return False
    if w in known_set:
        return True
    # Regular -s / -es / -ies
    if len(w) > 4 and w.endswith("ies") and (w[:-3] + "y") in known_set:
        return True
    if len(w) > 4 and w.endswith("es") and (w[:-2] in known_set or w[:-1] in known_set):
        return True
    if len(w) > 3 and w.endswith("s") and w[:-1] in known_set:
        return True
    # Regular -ed / -ied / doubled consonant / silent-e
    if len(w) > 4 and w.endswith("ied") and (w[:-3] + "y") in known_set:
        return True
    if len(w) > 4 and w.endswith("ed"):
        stem = w[:-2]
        if stem in known_set or (stem + "e") in known_set:
            return True
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[:-1] in known_set:
            return True
    # Regular -ing / doubled consonant / silent-e
    if len(w) > 5 and w.endswith("ing"):
        stem = w[:-3]
        if stem in known_set or (stem + "e") in known_set:
            return True
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[:-1] in known_set:
            return True
    # Comparatives & superlatives (-er, -ier, -est, -iest)
    if len(w) > 4 and w.endswith("ier") and (w[:-3] + "y") in known_set:
        return True
    if len(w) > 5 and w.endswith("iest") and (w[:-4] + "y") in known_set:
        return True
    if len(w) > 4 and w.endswith("er"):
        stem = w[:-2]
        if stem in known_set or (stem + "e") in known_set:
            return True
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[:-1] in known_set:
            return True
    if len(w) > 5 and w.endswith("est"):
        stem = w[:-3]
        if stem in known_set or (stem + "e") in known_set:
            return True
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[:-1] in known_set:
            return True
    # Common productive A1-B1 adverb/noun/adjective suffixes (-ly, -ily, -ness, -ful, -less, -ment, -able, -ible)
    if len(w) > 5 and w.endswith("ily") and (w[:-3] + "y") in known_set:
        return True
    if len(w) > 4 and w.endswith("ly"):
        stem = w[:-2]
        if stem in known_set or (stem + "e") in known_set or (stem + "le") in known_set:
            return True
        if stem.endswith("al") and stem[:-2] in known_set:
            return True
    if len(w) > 6 and w.endswith("iness") and (w[:-5] + "y") in known_set:
        return True
    if len(w) > 5 and w.endswith("ness") and w[:-4] in known_set:
        return True
    if len(w) > 5 and w.endswith(("ful", "less")):
        stem = w[:-3] if w.endswith("ful") else w[:-4]
        if stem in known_set or (stem.endswith("i") and (stem[:-1] + "y") in known_set):
            return True
    return False


def lemmatize_en(word: str) -> str:
    """Fast pure-Python rule + irregular lemmatizer for English tokens."""
    w = (word or "").strip().lower()
    if not w:
        return ""
    if "'" in w:
        # Strip possessive 's or contraction tails ('re, 've, 'll, 'd, n't, 'm)
        if w.endswith("n't"):
            base = w[:-3]
            if base == "wo":
                return "will"
            if base == "ca":
                return "can"
            if base == "sha":
                return "shall"
            return IRREGULAR_LEMMAS.get(base, base)
        w = w.split("'", 1)[0]
    if not w:
        return ""
    if w in IRREGULAR_LEMMAS:
        return IRREGULAR_LEMMAS[w]
    if w in A1_CORE_WORDS:
        return w
    if len(w) <= 2:
        return w

    # Regular plural / 3rd-person -s/-es/-ies
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("ches", "shes", "sses", "xes", "zes")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "as")):
        cand = w[:-1]
        if cand in IRREGULAR_LEMMAS:
            return IRREGULAR_LEMMAS[cand]
        return cand

    # -ing forms
    if len(w) > 5 and w.endswith("ing"):
        stem = w[:-3]
        if (stem + "e") in BASELINE_A1_B1:
            return stem + "e"
        if stem in BASELINE_A1_B1:
            return stem
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
            return stem[:-1]
        if stem.endswith(("at", "iv", "ak", "ic", "iz", "ag", "ov", "us", "av", "id", "in", "it", "op")):
            return stem + "e" if len(stem) >= 3 and not stem.endswith(("it", "op", "in")) else stem
        return stem

    # -ed forms
    if len(w) > 4 and w.endswith("ied"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("ed"):
        stem = w[:-2]
        if (stem + "e") in BASELINE_A1_B1:
            return stem + "e"
        if stem in BASELINE_A1_B1:
            return stem
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
            return stem[:-1]
        return stem

    return w


def word_stem_forms(word: str) -> set[str]:
    """Returns canonical lemma + e-dropped stem for accurate verb/noun form matching (negotiate <-> negotiated)."""
    w = (word or "").strip().lower()
    if not w:
        return set()
    lem = lemmatize_en(w)
    forms = {w, lem}
    if len(lem) >= 4 and lem.endswith("e"):
        forms.add(lem[:-1])
    if len(w) >= 4 and w.endswith("e"):
        forms.add(w[:-1])
    return forms


def _classify_zone(pct: float) -> dict[str, str]:
    if pct >= 95.0:
        return {
            "id": "easy",
            "label": "Легке занурення",
            "color": "emerald",
            "desc": "Дуже комфортний рівень — читається/дивиться майже без зупинок.",
        }
    if pct >= 85.0:
        return {
            "id": "optimal",
            "label": "Ідеальний i+1",
            "color": "accent",
            "desc": "Золота зона росту! Контекст зрозумілий, а нові слова засвоюються природно.",
        }
    if pct >= 72.0:
        return {
            "id": "challenge",
            "label": "Помірний виклик",
            "color": "amber",
            "desc": "Варто пробігти 10 ключових слів (Pre-teach) перед початком.",
        }
    return {
        "id": "hard",
        "label": "Інтенсивний рівень",
        "color": "rose",
        "desc": "Багато нової лексики — зроби Pre-teach, щоб не зупинятись кожне речення.",
    }


def analyze_text_coverage(
    text_blocks: list[str],
    known_vocab_map: dict[str, Any],
    user_known_lemmas: set[str] | None = None,
    top_n: int = 15,
) -> dict[str, Any]:
    """Analyzes English text blocks against user's known vocabulary + dismissed lemmas + A1 core.

    `known_vocab_map` is `db.get_known_words_map(profile_id)` (`word_lower -> {id, mastery_level, ...}`).
    """
    extra_known = {lemmatize_en(x) for x in (user_known_lemmas or set()) if x}
    vocab_lemmas: set[str] = set()
    vocab_exact: set[str] = set()
    for w_low in (known_vocab_map or {}).keys():
        wl = str(w_low).strip().lower()
        if not wl:
            continue
        vocab_exact.add(wl)
        if " " not in wl:
            vocab_lemmas.add(lemmatize_en(wl))

    known_set = set(BASELINE_A1_B1) | vocab_exact | vocab_lemmas | extra_known

    total_tokens = 0
    known_tokens = 0
    unique_all: set[str] = set()
    unique_known: set[str] = set()
    unknown_counts: Counter[str] = Counter()
    unknown_surface: dict[str, str] = {}
    unknown_context: dict[str, str] = {}

    for block in text_blocks:
        raw_blk = (block or "").strip()
        if not raw_blk:
            continue
        sentences = _SENTENCE_SPLIT_RE.split(raw_blk)
        for sent in sentences:
            s_clean = re.sub(r"\s+", " ", sent).strip()
            if not s_clean:
                continue
            tokens = _TOKEN_RE.findall(s_clean)
            for idx, tok in enumerate(tokens):
                low = tok.lower()
                if len(low) <= 2:
                    continue
                # Skip obvious proper names (capitalized mid-sentence, not in vocab)
                is_mid_proper = idx > 0 and tok[0].isupper() and not tok.isupper() and low not in BASELINE_A1_B1 and low not in vocab_exact
                lemma = lemmatize_en(low)
                if not lemma or len(lemma) <= 2:
                    continue

                total_tokens += 1
                unique_all.add(lemma)

                if (
                    low in known_set
                    or lemma in known_set
                    or is_mid_proper
                    or _is_inflected_in_set(low, known_set)
                    or _is_inflected_in_set(lemma, known_set)
                ):
                    known_tokens += 1
                    unique_known.add(lemma)
                else:
                    unknown_counts[lemma] += 1
                    if lemma not in unknown_surface:
                        unknown_surface[lemma] = low
                    if lemma not in unknown_context and 12 <= len(s_clean) <= 240:
                        unknown_context[lemma] = s_clean

    coverage_pct = round((known_tokens / total_tokens) * 100.0, 1) if total_tokens > 0 else 100.0
    unique_unknown = max(0, len(unique_all) - len(unique_known))

    # Strictly sorted from most repeated to least repeated (B2-C2 unknown words only)
    ranked_unknown = sorted(unknown_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    limit = max(1, min(40, int(top_n or 20)))
    top_unknown: list[dict[str, Any]] = []
    for lemma, cnt in ranked_unknown[:limit]:
        surf = unknown_surface.get(lemma, lemma)
        # Prefer lemma when surface is a simple plural/past form of >=4 chars
        display_word = lemma if (len(lemma) >= 3 and lemma != surf and surf.startswith(lemma[:3])) else surf
        top_unknown.append(
            {
                "word": display_word,
                "surface": surf,
                "lemma": lemma,
                "count": cnt,
                "context_sentence": unknown_context.get(lemma, ""),
                "in_vocabulary": display_word.lower() in vocab_exact or lemma in vocab_exact,
                "cefr_band": "B2–C2",
            }
        )

    return {
        "total_tokens": total_tokens,
        "known_tokens": known_tokens,
        "coverage_pct": coverage_pct,
        "unique_total": len(unique_all),
        "unique_known": len(unique_known),
        "unique_unknown": unique_unknown,
        "zone": _classify_zone(coverage_pct),
        "top_unknown": top_unknown,
    }
