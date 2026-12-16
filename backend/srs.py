"""FSRS (Free Spaced Repetition Scheduler — DSR model), 4h Same-Day Step, and Unified Quest Engine."""

from __future__ import annotations

import math
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Any

ALL_GAME_MODES = [
    "choice",
    "cloze",
    "letter_forge",
    "sentence_architect",
    "audio_radar",
    "spell_recall",
    "voice_speak",
    "speed_match",
]

MODE_LABELS: dict[str, dict[str, str]] = {
    "discovery": {"title": "Знайомство", "icon": "✨", "desc": "Нове слово та його 3 приклади"},
    "choice": {"title": "Бліц-вибір", "icon": "⚡", "desc": "Швидкий вибір правильного перекладу"},
    "cloze": {"title": "Контекстний пропуск", "icon": "🧩", "desc": "Встав слово у речення-приклад"},
    "letter_forge": {"title": "Кузня літер", "icon": "🔤", "desc": "Збери точне написання з літер"},
    "sentence_architect": {"title": "Архітектор речення", "icon": "🏗️", "desc": "Побудуй англійське речення-приклад"},
    "audio_radar": {"title": "Аудіо-радар", "icon": "🎧", "desc": "Розпізнай слово або речення на слух"},
    "spell_recall": {"title": "Майстер правопису", "icon": "✍️", "desc": "Введи слово з пам'яті за контекстом"},
    "voice_speak": {"title": "Скажи вголос", "icon": "🎙️", "desc": "Вимов англійське слово або фразу в мікрофон"},
    "speed_match": {"title": "Бос: Матриця пар", "icon": "⚔️", "desc": "З'єднай усі пари на швидкість!"},
}

FSRS_FACTOR = 19.0 / 81.0
FSRS_DECAY = -0.5


def fsrs_retrievability(elapsed_days: float, stability: float) -> float:
    """FSRS-4.5/5 power-law forgetting curve: R(t, S) = (1 + (19/81) * t / S)^(-0.5)."""
    s = max(0.05, float(stability))
    t = max(0.0, float(elapsed_days))
    return (1.0 + FSRS_FACTOR * (t / s)) ** FSRS_DECAY


def fsrs_interval_for_retention(stability: float, target_retention: float = 0.90) -> float:
    """Exact optimal interval (in days) where Retrievability hits target_retention."""
    r = max(0.80, min(0.97, float(target_retention or 0.90)))
    s = max(0.1, float(stability))
    # At r = 0.90, (1/r^2 - 1) / (19/81) == 1.0 exactly!
    return s * ((r ** (1.0 / FSRS_DECAY) - 1.0) / FSRS_FACTOR)


def compute_srs_update(
    current: dict[str, Any],
    is_correct: bool,
    response_ms: int = 3000,
    hint_used: bool = False,
    game_mode: str = "choice",
    target_retention: float = 0.90,
    same_day_hours: float = 4.0,
) -> dict[str, Any]:
    """
    FSRS DSR scheduler with scientific Same-Day Evening Consolidation Step & Soft Relearning:
      1. Day 0 Session 1 (new -> learning): schedules evening check-in after `same_day_hours` (default 4h).
         Additional correct answers inside the SAME session reinforce memory & XP without jumping ahead!
      2. Day 0 Evening Check-in (learning -> review): graduates to long-term FSRS -> tomorrow (+1 day, after sleep!).
      3. Long-term FSRS Review (review): computes DSR Stability/Difficulty/Retrievability -> ~3-4d -> ~8-10d -> ~21d -> ~48d -> 180d.
      4. Soft Relearning on mistake: refreshes in 15 minutes and preserves partial stability (~35-45% scaled) instead of wiping to 0!
    """
    mastery = int(current.get("mastery_level") or 0)
    ef = float(current.get("ease_factor") or 2.5)
    interval = float(current.get("interval_days") or 0.0)
    reps = int(current.get("repetitions") or 0)
    lapses = int(current.get("lapses") or 0)
    streak = int(current.get("streak_correct") or 0)
    tot_ok = int(current.get("total_correct") or 0)
    tot_wrong = int(current.get("total_wrong") or 0)
    avg_ms = int(current.get("avg_response_ms") or 0)

    stability = float(current.get("fsrs_stability") or 0.0)
    difficulty = float(current.get("fsrs_difficulty") or 5.0)
    state = str(current.get("fsrs_state") or ("new" if mastery == 0 else "review"))
    step = int(current.get("learning_step") or 0)

    # Migrate legacy pre-FSRS rows cleanly
    if state == "review" and stability <= 0.0:
        stability = max(1.0, interval if interval > 0 else 1.0)

    hard_mode = game_mode in ("spell_recall", "sentence_architect", "letter_forge", "cloze", "voice_speak")
    now = datetime.now(timezone.utc)
    same_day_h = max(1.0, min(12.0, float(same_day_hours or 4.0)))
    target_r = max(0.80, min(0.97, float(target_retention or 0.90)))

    # Parse existing timestamps
    existing_next_dt = None
    not_yet_due = False
    if current.get("next_review_at"):
        try:
            existing_next_dt = datetime.strptime(current["next_review_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            not_yet_due = (existing_next_dt - now) > timedelta(minutes=30)
        except ValueError:
            pass

    elapsed_days = 0.0
    if current.get("last_reviewed_at"):
        try:
            last_dt = datetime.strptime(current["last_reviewed_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            elapsed_days = max(0.0, (now - last_dt).total_seconds() / 86400.0)
        except ValueError:
            pass

    total_attempts = tot_ok + tot_wrong
    clamped_ms = max(300, min(60000, int(response_ms or 3000)))
    new_avg_ms = int(((avg_ms * total_attempts) + clamped_ms) / (total_attempts + 1))

    if is_correct:
        tot_ok += 1
        streak += 1
        # FSRS grade: 2 = Hard (hint/slow), 3 = Good, 4 = Easy (fast + active recall)
        if hint_used:
            grade = 2
        elif hard_mode and clamped_ms < 5500:
            grade = 4
        elif clamped_ms < 4000:
            grade = 4
        else:
            grade = 3

        # Case 1: Brand-new word -> Day 0 Learning Step (+4h evening consolidation!)
        if state == "new" or (mastery == 0 and reps == 0 and step == 0):
            state = "learning"
            step = 1
            difficulty = max(1.5, min(9.5, 5.2 - (grade - 3) * 0.7))
            stability = round(same_day_h / 24.0, 3)
            interval = stability
            mastery = 1
            next_dt = now + timedelta(hours=same_day_h)

        # Case 2: Word in Day 0 Learning Step
        elif state == "learning":
            if not_yet_due and existing_next_dt is not None:
                # STILL in same first session (Wave 2 / Boss) — keep the 4-hour evening schedule!
                next_dt = existing_next_dt
                difficulty = round(max(1.0, min(10.0, difficulty - (grade - 3) * 0.2)), 3)
                mastery = max(mastery, 1)
            else:
                # Evening check-in passed (or 15-min refresh passed)!
                if step == 0:
                    # Came from a mistake during Day 0 -> move to evening 4h step first
                    step = 1
                    stability = round(same_day_h / 24.0, 3)
                    interval = stability
                    next_dt = now + timedelta(hours=same_day_h)
                    mastery = max(mastery, 1)
                else:
                    # Evening check-in succeeded -> graduate to long-term FSRS (tomorrow, +1 day after sleep!)
                    state = "review"
                    step = 2
                    reps = max(1, reps + 1)
                    s0 = 0.85 if grade == 2 else (1.25 if grade == 4 else 1.05)
                    stability = round(s0, 3)
                    interval = round(max(0.75, fsrs_interval_for_retention(stability, target_r)), 2)
                    mastery = max(mastery, 2)
                    next_dt = now + timedelta(days=interval)

        # Case 3: Soft Relearning (recovering from a lapse without wiping history!)
        elif state == "relearning":
            if not_yet_due and existing_next_dt is not None:
                next_dt = existing_next_dt
            else:
                state = "review"
                reps = max(1, reps)
                # Use the preserved soft-forget stability (at least 1 day)
                stability = round(max(1.0, stability), 3)
                interval = round(max(1.0, fsrs_interval_for_retention(stability, target_r)), 2)
                next_dt = now + timedelta(days=interval)

        # Case 4: Long-term FSRS Review (Day 1 -> 3-4d -> 8-10d -> 21d -> 48d -> 180d)
        else:
            if not_yet_due and existing_next_dt is not None:
                # Early voluntary practice: keep long-term schedule intact (no same-day inflation!)
                next_dt = existing_next_dt
            else:
                # True spaced retrieval! Compute Retrievability & apply FSRS DSR update
                eff_elapsed = max(elapsed_days, interval * 0.5) if interval > 0 else max(elapsed_days, 1.0)
                r_now = fsrs_retrievability(eff_elapsed, max(0.5, stability))

                # Update Difficulty with mild mean reversion to 5.0
                raw_d = difficulty - 0.55 * (grade - 3)
                difficulty = round(max(1.0, min(10.0, 0.92 * raw_d + 0.08 * 5.0)), 3)

                # FSRS stability increase (harder retrieval at lower R gives bigger memory boost!)
                grade_mult = 0.72 if grade == 2 else (1.22 if grade == 4 else 1.0)
                s_base = max(1.0, stability)
                s_inc = math.exp(1.12) * (11.0 - difficulty) * (s_base ** -0.22) * (math.exp(0.88 * (1.0 - r_now)) - 1.0) * grade_mult
                # Guarantee healthy forward progression when recalled on schedule
                min_growth = 1.45 if grade == 2 else (2.4 if s_base < 2.0 else 1.85)
                new_s = max(s_base * min_growth, s_base * (1.0 + s_inc))
                stability = round(min(240.0, new_s), 3)

                interval = round(min(180.0, max(1.0, fsrs_interval_for_retention(stability, target_r))), 2)
                reps += 1
                next_dt = now + timedelta(days=interval)

                # Sync compatibility ease_factor (~1.3..3.0 inversely reflecting difficulty)
                ef = round(max(1.3, min(3.0, 3.1 - (difficulty * 0.17))), 3)

                # Mastery level (0..5) aligned with real FSRS stability & spaced reps
                if stability >= 18.0 and reps >= 4 and not hint_used:
                    mastery = 5
                elif stability >= 7.0 and reps >= 3:
                    mastery = max(mastery, 4 if not hint_used else 3)
                elif stability >= 2.4 and reps >= 2:
                    mastery = max(mastery, 3 if not hint_used else 2)
                else:
                    mastery = max(mastery, 2)
    else:
        # Mistake -> Soft FSRS Relearning!
        tot_wrong += 1
        streak = 0
        lapses += 1
        difficulty = round(min(10.0, difficulty + 0.95), 3)
        ef = round(max(1.3, ef - 0.18), 3)

        if state == "review" and stability >= 1.5:
            # Preserve partial long-term memory instead of resetting to 0!
            # e.g., 30d stability -> ~5.5d post-relearning; 8d -> ~2.1d; 3d -> ~1.1d
            stability = round(max(1.0, 0.43 * (stability ** 0.75)), 3)
            state = "relearning"
            if mastery > 2:
                mastery -= 1
        else:
            # Mistake during initial Day 0 learning -> quick 15m retry before evening step
            state = "learning"
            step = 0
            stability = round(same_day_h / 24.0, 3)
            if mastery == 0:
                mastery = 1

        interval = 0.01  # 15-minute refresh
        next_dt = now + timedelta(minutes=15)

    return {
        "mastery_level": mastery,
        "ease_factor": round(ef, 3),
        "interval_days": round(interval, 3),
        "repetitions": reps,
        "lapses": lapses,
        "streak_correct": streak,
        "total_correct": tot_ok,
        "total_wrong": tot_wrong,
        "avg_response_ms": new_avg_ms,
        "fsrs_stability": round(stability, 3),
        "fsrs_difficulty": round(difficulty, 3),
        "fsrs_state": state,
        "learning_step": step,
        "next_review_at": next_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def mask_word_in_sentence(sentence: str, target_word: str, variants: list[str] | None = None) -> tuple[str, str]:
    """
    Replace target_word (or its regular/irregular inflected form) in sentence with '_____'.
    Returns (masked_sentence, exact_matched_form).
    """
    clean_target = target_word.strip()
    if not clean_target or not sentence:
        return sentence, clean_target

    pat_exact = re.compile(rf"\b({re.escape(clean_target)})\b", re.IGNORECASE)
    m = pat_exact.search(sentence)
    if m:
        matched = m.group(1)
        return sentence[: m.start()] + "_____" + sentence[m.end() :], matched

    # Check known irregular/grammatical forms from OpenDictionary v3 (e.g., choose -> chose, chosen!)
    for var in (variants or []):
        v = (var or "").strip()
        if not v or len(v) < 2:
            continue
        pat_var = re.compile(rf"\b({re.escape(v)})\b", re.IGNORECASE)
        mv = pat_var.search(sentence)
        if mv:
            matched = mv.group(1)
            return sentence[: mv.start()] + "_____" + sentence[mv.end() :], matched

    if " " not in clean_target and len(clean_target) >= 3:
        stem = clean_target
        if stem.endswith("e") and len(stem) >= 4:
            stem = stem[:-1]
        elif stem.endswith("y") and len(stem) >= 4:
            stem = stem[:-1]
        stem_rx = re.escape(stem).replace("z", "[zs]").replace("s", "[zs]")
        pat_stem = re.compile(rf"\b({stem_rx}[a-z]{{0,6}})\b", re.IGNORECASE)
        m2 = pat_stem.search(sentence)
        if m2:
            matched = m2.group(1)
            return sentence[: m2.start()] + "_____" + sentence[m2.end() :], matched

    parts = clean_target.split()
    if len(parts) >= 2:
        first_stem = parts[0][:-1] if len(parts[0]) >= 4 and parts[0][-1] in "ey" else parts[0]
        rest = r"\s+".join(re.escape(p) for p in parts[1:])
        pat_phrasal = re.compile(rf"\b({re.escape(first_stem)}[a-z]{{0,5}}\s+{rest})\b", re.IGNORECASE)
        m3 = pat_phrasal.search(sentence)
        if m3:
            matched = m3.group(1)
            return sentence[: m3.start()] + "_____" + sentence[m3.end() :], matched

    return f"{sentence} (_____)", clean_target


def tokenize_sentence_for_builder(sentence: str) -> list[str]:
    """Split sentence cleanly into buildable word chunks."""
    raw_tokens = sentence.strip().split()
    return [t for t in raw_tokens if t]


def _pick_distractors(target: dict[str, Any], pool: list[dict[str, Any]], count: int = 3) -> list[dict[str, Any]]:
    candidates = [w for w in pool if w["id"] != target["id"]]
    same_pos = [w for w in candidates if w.get("part_of_speech") and w.get("part_of_speech") == target.get("part_of_speech")]
    other = [w for w in candidates if w not in same_pos]
    random.shuffle(same_pos)
    random.shuffle(other)
    return (same_pos + other)[:count]


def _select_session_words(
    all_words: list[dict[str, Any]],
    session_type: str,
    target_word_count: int,
    category: str = "",
    word_ids: list[int] | None = None,
    new_words_remaining: int | None = None,
) -> list[dict[str, Any]]:
    if not all_words:
        return []

    if word_ids:
        id_set = set(word_ids)
        chosen = [w for w in all_words if w["id"] in id_set]
        return chosen[: max(target_word_count, len(chosen))]

    pool = [w for w in all_words if (not category or w.get("category") == category)]
    if not pool:
        pool = all_words

    due = [w for w in pool if w.get("is_due")]
    new_words = [w for w in pool if int(w.get("mastery_level") or 0) == 0]
    learning = [w for w in pool if 1 <= int(w.get("mastery_level") or 0) <= 4]
    mastered = [w for w in pool if int(w.get("mastery_level") or 0) >= 5]
    weak = [w for w in pool if int(w.get("lapses") or 0) > 0 or int(w.get("total_wrong") or 0) > int(w.get("total_correct") or 0)]

    # Sort due words by lowest Retrievability (most urgent memory decay first!)
    due.sort(key=lambda w: (w.get("retrievability") if w.get("retrievability") is not None else 50, w.get("next_review_at") or ""))
    weak.sort(key=lambda w: (-int(w.get("lapses") or 0), -int(w.get("total_wrong") or 0)))
    random.shuffle(new_words)
    random.shuffle(learning)
    random.shuffle(mastered)

    selected: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    def add_from(lst: list[dict[str, Any]], limit: int) -> None:
        for w in lst:
            if len(selected) >= target_word_count or limit <= 0:
                break
            if w["id"] not in seen_ids:
                selected.append(w)
                seen_ids.add(w["id"])
                limit -= 1

    if session_type == "review_due":
        # Dedicated Review mode: focus strictly on already-learned words (due first, then in-progress/mastered)
        add_from(due, target_word_count)
        add_from(learning, target_word_count)
        add_from(mastered, target_word_count)
    elif session_type == "learn_new":
        # Dedicated Learn New Words mode: focus strictly on brand-new words (mastery_level == 0)
        add_from(new_words, target_word_count)
    elif session_type == "weak_words":
        add_from(weak, target_word_count)
        add_from(due, target_word_count)
        add_from(learning, target_word_count)
        add_from(pool, target_word_count)
    elif session_type == "mastered_refresh":
        add_from(mastered, target_word_count)
        add_from(learning, target_word_count)
        add_from(pool, target_word_count)
    else:  # smart_mix — alternative balanced mode combining due reviews & new words
        due_quota = max(2, int(target_word_count * 0.6))
        default_new = max(2, int(target_word_count * 0.35))
        new_quota = min(default_new, new_words_remaining) if (new_words_remaining is not None and due) else default_new
        add_from(due, due_quota)
        add_from(weak, 2)
        add_from(new_words, new_quota)
        add_from(learning, target_word_count)
        add_from(mastered, target_word_count)
        add_from(pool, target_word_count)

    return selected


PRACTICE_ONLY_SESSION_TYPES = {"weak_words", "mastered_refresh"}


def build_unified_session(
    all_words: list[dict[str, Any]],
    session_type: str = "learn_new",
    length: str = "standard",
    enabled_modes: list[str] | None = None,
    category: str = "",
    word_ids: list[int] | None = None,
    new_words_remaining: int | None = None,
    word_count: int | None = None,
) -> dict[str, Any]:
    """
    Build a cohesive multi-format game session following the Active Recall Ladder:
      - Day 0 (New/Learning): Discovery -> Recognition (Choice / Audio) -> Guided Context (Cloze options / Letter Forge)
      - Days 1-4 (Familiar/Practiced): Context Cloze / Audio -> Semi-Production (Letter Forge / Sentence Architect)
      - Days 8+ (Strong/Mastered): Full Active Recall (Cloze typing / Sentence Audio -> Sentence Architect / Spell Recall)
      - Finale: Boss Speed Match Matrix unifying the session's words!
    """
    if not all_words:
        return {"rounds": [], "words": [], "error": "Словник порожній — додай спершу кілька слів!"}

    length_cfg = {
        "quick": {"words": 4},
        "standard": {"words": 6},
        "marathon": {"words": 9},
    }.get(length, {"words": 6})

    requested_count = max(1, min(20, int(word_count))) if word_count is not None else length_cfg["words"]

    active_modes = [m for m in (enabled_modes or ALL_GAME_MODES) if m in ALL_GAME_MODES]
    if not active_modes:
        active_modes = list(ALL_GAME_MODES)

    non_boss_modes = [m for m in active_modes if m != "speed_match"]
    if not non_boss_modes:
        non_boss_modes = ["choice"]

    chosen_words = _select_session_words(
        all_words,
        session_type=session_type,
        target_word_count=min(requested_count, len(all_words)),
        category=category,
        word_ids=word_ids,
        new_words_remaining=new_words_remaining,
    )

    if not chosen_words:
        if session_type == "learn_new":
            return {"rounds": [], "words": [], "error": "Усі слова у словнику вже в процесі вивчення! Додай нові слова або встанови тематичний набір у «Словнику»."}
        if session_type == "review_due":
            return {"rounds": [], "words": [], "error": "Ще немає вивчених слів для повторення — спершу пройди «Вивчення нових слів»!"}
        return {"rounds": [], "words": [], "error": "Недостатньо слів для цього режиму."}

    affects_progress = session_type not in PRACTICE_ONLY_SESSION_TYPES

    rounds: list[dict[str, Any]] = []
    ex_cursor: dict[int, int] = {}
    for w in chosen_words:
        last_idx = int(w.get("last_example_index", -1))
        ex_cursor[w["id"]] = (last_idx + 1) % max(1, len(w.get("examples") or [1]))

    def next_example(w: dict[str, Any]) -> tuple[dict[str, str] | None, int]:
        exs = w.get("examples") or []
        if not exs:
            return None, 0
        idx = ex_cursor[w["id"]] % len(exs)
        ex_cursor[w["id"]] = (idx + 1) % len(exs)
        return exs[idx], idx

    def make_round(w: dict[str, Any], mode: str, wave: int) -> dict[str, Any]:
        distractors = _pick_distractors(w, all_words, 3)
        ml = int(w.get("mastery_level") or 0)
        base = {
            "round_id": f"r_{len(rounds) + 1}_{w['id']}_{mode}",
            "mode": mode,
            "mode_meta": MODE_LABELS[mode],
            "wave": wave,
            "word_id": w["id"],
            "word": w["word"],
            "translation": w["translation"],
            "alt_translations": w.get("alt_translations", []),
            "phonetic": w.get("phonetic", ""),
            "audio_url": w.get("audio_url", ""),
            "part_of_speech": w.get("part_of_speech", ""),
            "cefr": w.get("cefr", "B1"),
            "spelling_variants": w.get("spelling_variants", []),
            "mastery_level": ml,
            "fsrs_state": w.get("fsrs_state", "new"),
            "retrievability": w.get("retrievability"),
            "examples": w.get("examples", []),
        }

        if mode == "discovery":
            base["example_index"] = 0
            return base

        if mode == "choice":
            direction = "uk_to_en" if ml >= 2 else ("en_to_uk" if ml == 0 else random.choice(["en_to_uk", "uk_to_en"]))
            ex, ex_idx = next_example(w)
            opts = [w] + distractors
            random.shuffle(opts)
            if direction == "en_to_uk":
                options = [{"id": o["id"], "label": o["translation"], "sub": o.get("part_of_speech", ""), "is_correct": o["id"] == w["id"]} for o in opts]
                prompt_text = w["word"]
                prompt_hint = w.get("phonetic", "")
            else:
                options = [{"id": o["id"], "label": o["word"], "sub": o.get("phonetic", ""), "is_correct": o["id"] == w["id"]} for o in opts]
                prompt_text = w["translation"]
                prompt_hint = ", ".join(w.get("alt_translations", [])[:2])
            base.update({
                "direction": direction,
                "prompt": prompt_text,
                "prompt_hint": prompt_hint,
                "options": options,
                "example": ex,
                "example_index": ex_idx,
            })
            return base

        if mode == "cloze":
            ex, ex_idx = next_example(w)
            if not ex:
                return make_round(w, "choice", wave)
            masked, exact_form = mask_word_in_sentence(ex["en"], w["word"], w.get("spelling_variants"))
            # Active Recall Ladder: Day 0-1 (ml <= 2) -> options; Day 4+ (ml >= 3) -> active typing!
            input_style = "type" if ml >= 3 else "options"
            opts = [w] + distractors
            random.shuffle(opts)
            options = [
                {
                    "id": o["id"],
                    "label": exact_form if o["id"] == w["id"] else o["word"],
                    "base_word": o["word"],
                    "is_correct": o["id"] == w["id"],
                }
                for o in opts
            ]
            base.update({
                "input_style": input_style,
                "masked_sentence": masked,
                "full_sentence": ex["en"],
                "sentence_uk": ex["uk"],
                "expected_form": exact_form,
                "accepted_answers": list({exact_form.lower(), w["word"].lower(), *[v.lower() for v in w.get("spelling_variants", [])]}),
                "options": options,
                "example": ex,
                "example_index": ex_idx,
            })
            return base

        if mode == "letter_forge":
            ex, ex_idx = next_example(w)
            masked = mask_word_in_sentence(ex["en"], w["word"], w.get("spelling_variants"))[0] if ex else ""
            target_clean = w["word"].strip()
            letters = [ch for ch in target_clean if ch != " "]
            decoys = []
            if ml >= 2 and len(letters) <= 10:
                alphabet = "aeiorstnlcdmp"
                pool_dec = [c for c in alphabet if c not in letters]
                random.shuffle(pool_dec)
                decoys = pool_dec[:2]
            tiles = [{"idx": i, "char": ch, "is_decoy": False} for i, ch in enumerate(letters)]
            for j, ch in enumerate(decoys):
                tiles.append({"idx": len(letters) + j, "char": ch, "is_decoy": True})
            random.shuffle(tiles)
            word_lengths = [len(part) for part in target_clean.split(" ")]
            base.update({
                "target": target_clean,
                "target_no_spaces": "".join(letters),
                "word_lengths": word_lengths,
                "tiles": tiles,
                "context_clue": masked,
                "example": ex,
                "example_index": ex_idx,
            })
            return base

        if mode == "sentence_architect":
            ex, ex_idx = next_example(w)
            if not ex or len(tokenize_sentence_for_builder(ex["en"])) < 4:
                return make_round(w, "cloze" if "cloze" in non_boss_modes else "choice", wave)
            tokens = tokenize_sentence_for_builder(ex["en"])
            if len(tokens) > 18:
                shorter = [e for e in (w.get("examples") or []) if 4 <= len(tokenize_sentence_for_builder(e["en"])) <= 18]
                if shorter:
                    ex = shorter[0]
                    tokens = tokenize_sentence_for_builder(ex["en"])
            shuffled = [{"idx": i, "text": t} for i, t in enumerate(tokens)]
            random.shuffle(shuffled)
            if [s["text"] for s in shuffled] == tokens and len(shuffled) > 1:
                shuffled[0], shuffled[-1] = shuffled[-1], shuffled[0]
            base.update({
                "full_sentence": ex["en"],
                "sentence_uk": ex["uk"],
                "expected_tokens": tokens,
                "shuffled_tokens": shuffled,
                "example": ex,
                "example_index": ex_idx,
            })
            return base

        if mode == "audio_radar":
            ex, ex_idx = next_example(w)
            # Active Recall Ladder: higher mastery listens to FULL example sentences!
            listen_sentence = bool(ex and (ml >= 2 or random.random() < 0.4))
            opts = [w] + distractors
            random.shuffle(opts)
            if listen_sentence and ex:
                speak_text = ex["en"]
                prompt_sub = "Прослухай речення-приклад і обери значення ключового слова"
                options = [{"id": o["id"], "label": f"{o['word']} — {o['translation']}", "is_correct": o["id"] == w["id"]} for o in opts]
            else:
                speak_text = w["word"]
                prompt_sub = "Прослухай вимову та обери правильне слово"
                options = [{"id": o["id"], "label": o["translation"], "sub": o["word"], "is_correct": o["id"] == w["id"]} for o in opts]
            base.update({
                "listen_type": "sentence" if (listen_sentence and ex) else "word",
                "speak_text": speak_text,
                "prompt_sub": prompt_sub,
                "options": options,
                "example": ex,
                "example_index": ex_idx,
            })
            return base

        if mode == "voice_speak":
            ex, ex_idx = next_example(w)
            masked, exact_form = mask_word_in_sentence(ex["en"], w["word"], w.get("spelling_variants")) if ex else ("", w["word"])
            base.update({
                "masked_sentence": masked,
                "sentence_uk": ex["uk"] if ex else "",
                "expected": w["word"],
                "accepted_answers": list({w["word"].lower(), exact_form.lower(), *[v.lower() for v in w.get("spelling_variants", [])]}),
                "example": ex,
                "example_index": ex_idx,
            })
            return base

        # spell_recall
        ex, ex_idx = next_example(w)
        masked, exact_form = mask_word_in_sentence(ex["en"], w["word"], w.get("spelling_variants")) if ex else ("", w["word"])
        base.update({
            "masked_sentence": masked,
            "sentence_uk": ex["uk"] if ex else "",
            "expected": w["word"],
            "accepted_answers": list({w["word"].lower(), exact_form.lower(), *[v.lower() for v in w.get("spelling_variants", [])]}),
            "example": ex,
            "example_index": ex_idx,
        })
        return base

    # Step 0: Discovery cards for ALL brand-new words in this session
    new_in_session = [w for w in chosen_words if int(w.get("mastery_level") or 0) == 0]
    for w in new_in_session:
        rounds.append(make_round(w, "discovery", wave=0))

    last_mode = ""
    word_used_modes: dict[int, set[str]] = {w["id"]: set() for w in chosen_words}

    # Wave 1: Active Recall Ladder — Entry (matches word's FSRS stage!)
    w1_order = list(chosen_words)
    random.shuffle(w1_order)
    rotate_offset = 0
    for w in w1_order:
        ml = int(w.get("mastery_level") or 0)
        if ml <= 1:  # Day 0: Recognition first!
            prefs = ["choice", "audio_radar", "cloze"]
        elif ml <= 3:  # Days 1-4: Context & Audio!
            prefs = ["cloze", "audio_radar", "choice", "letter_forge"]
        else:  # Days 8+: Active recall immediately!
            prefs = ["cloze", "audio_radar", "spell_recall", "sentence_architect"]
        # Gently rotate so consecutive words feel diverse
        prefs = prefs[rotate_offset % len(prefs) :] + prefs[: rotate_offset % len(prefs)]
        rotate_offset += 1
        avail = [m for m in prefs if m in non_boss_modes and m != last_mode]
        if not avail:
            avail = [m for m in non_boss_modes if m != last_mode] or non_boss_modes
        picked = avail[0]
        rounds.append(make_round(w, picked, wave=1))
        last_mode = picked
        word_used_modes[w["id"]].add(picked)

    # Wave 2: Active Recall Ladder — Production & Sentence Mastery!
    w2_order = list(chosen_words)
    random.shuffle(w2_order)
    for w in w2_order:
        ml = int(w.get("mastery_level") or 0)
        if ml <= 1:  # Day 0: Guided context + spelling assembly + voice
            prefs = ["cloze", "letter_forge", "voice_speak", "audio_radar", "sentence_architect"]
        elif ml <= 3:  # Days 1-4: Spelling + Voice + Sentence Architect!
            prefs = ["voice_speak", "letter_forge", "sentence_architect", "cloze", "spell_recall"]
        else:  # Days 8+: Pure Active Production!
            prefs = ["spell_recall", "voice_speak", "sentence_architect", "cloze", "letter_forge"]
        prefs = prefs[rotate_offset % len(prefs) :] + prefs[: rotate_offset % len(prefs)]
        rotate_offset += 1
        avail = [m for m in prefs if m in non_boss_modes and m not in word_used_modes[w["id"]] and m != last_mode]
        if not avail:
            avail = [m for m in non_boss_modes if m not in word_used_modes[w["id"]]]
        if not avail:
            avail = [m for m in non_boss_modes if m != last_mode] or non_boss_modes
        picked = avail[0]
        rounds.append(make_round(w, picked, wave=2))
        last_mode = picked
        word_used_modes[w["id"]].add(picked)

    # Wave 3: BOSS FINALE — Speed Match Grid (scales up to 6 pairs for larger sessions!)
    if "speed_match" in active_modes and len(chosen_words) >= 3:
        boss_words = chosen_words[: min(6, len(chosen_words))]
        use_context_boss = random.random() < 0.45 and all(w.get("examples") for w in boss_words)
        pairs = []
        for bw in boss_words:
            ex, ex_idx = next_example(bw)
            if use_context_boss and ex:
                masked, _ = mask_word_in_sentence(ex["en"], bw["word"], bw.get("spelling_variants"))
                right_label = masked
                right_sub = bw["translation"]
            else:
                right_label = bw["translation"]
                right_sub = bw.get("part_of_speech", "")
            pairs.append({
                "word_id": bw["id"],
                "left": bw["word"],
                "left_sub": bw.get("phonetic", ""),
                "right": right_label,
                "right_sub": right_sub,
                "example_index": ex_idx,
            })
        rounds.append({
            "round_id": f"r_boss_{len(rounds) + 1}",
            "mode": "speed_match",
            "mode_meta": MODE_LABELS["speed_match"],
            "wave": 3,
            "is_boss": True,
            "boss_variant": "context" if use_context_boss else "translation",
            "pairs": pairs,
        })

    return {
        "session_type": session_type,
        "affects_progress": affects_progress,
        "length": length,
        "word_count": len(chosen_words),
        "total_rounds": len(rounds),
        "words": [{"id": w["id"], "word": w["word"], "translation": w["translation"], "mastery_level": w["mastery_level"]} for w in chosen_words],
        "rounds": rounds,
    }
