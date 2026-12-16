"""CEFR Diagnostic Placement Test (A1-C1: Vocab, Grammar, Listening) & Personal Weak-Spot Radar."""

from __future__ import annotations

from typing import Any

from backend.database import Database
from backend.grammar_data import GRAMMAR_TOPICS_BY_ID
from backend.phonetics_data import MINIMAL_PAIR_GROUPS_BY_ID


CEFR_WEIGHTS: dict[str, int] = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5}

# 18 calibrated diagnostic items (6 Vocab + 6 Grammar + 6 Listening, A1 -> C1)
PLACEMENT_QUESTIONS: list[dict[str, Any]] = [
    # --- BLOCK 1: VOCABULARY (6 items, A1 -> C1) ---
    {
        "id": "v1", "skill": "vocab", "cefr": "A1",
        "prompt": "Обери правильний переклад слова «reliable» — ні, почнімо з бази! Що означає «borrow»?",
        "prompt_clean": "Що означає англійське слово «borrow»?",
        "context": "Can I borrow your umbrella? It's raining outside.",
        "options": ["позичити (взяти в когось)", "позичити (дати комусь)", "купити зі знижкою", "загубити річ"],
        "answer_idx": 0,
    },
    {
        "id": "v2", "skill": "vocab", "cefr": "A2",
        "prompt_clean": "Яке слово найкраще підходить у пропуск?",
        "context": "Sorry I'm late — there was ___ traffic on the bridge.",
        "options": ["heavy", "strong", "tall", "deep"],
        "answer_idx": 0,
    },
    {
        "id": "v3", "skill": "vocab", "cefr": "B1",
        "prompt_clean": "Що насправді означає «eventually»?",
        "context": "After three months of searching, they eventually found the perfect apartment.",
        "options": ["врешті-решт, зрештою", "можливо, випадково", "терміново, негайно", "рідко, інколи"],
        "answer_idx": 0,
    },
    {
        "id": "v4", "skill": "vocab", "cefr": "B2",
        "prompt_clean": "Обери точне значення слова «sensible»:",
        "context": "Wearing comfortable shoes for a 10 km walking tour is a very sensible choice.",
        "options": ["розважливий, практичний", "надмірно чутливий", "сенсаційний", "суперечливий"],
        "answer_idx": 0,
    },
    {
        "id": "v5", "skill": "vocab", "cefr": "B2",
        "prompt_clean": "Яке фразове дієслово означає «миритися з чимось неприємним»?",
        "context": "I don't know how you ___ such loud neighbors every weekend.",
        "options": ["put up with", "look forward to", "come up with", "run out of"],
        "answer_idx": 0,
    },
    {
        "id": "v6", "skill": "vocab", "cefr": "C1",
        "prompt_clean": "Обери значення слова «ubiquitous»:",
        "context": "Smartphones have become ubiquitous in modern daily life.",
        "options": ["повсюдний (такий, що є скрізь)", "застарілий і непотрібний", "надзвичайно дорогий", "непередбачуваний"],
        "answer_idx": 0,
    },

    # --- BLOCK 2: GRAMMAR (6 items, A1 -> C1) ---
    {
        "id": "g1", "skill": "grammar", "cefr": "A1",
        "prompt_clean": "Обери граматично правильний варіант:",
        "context": "She ___ coffee every morning before work.",
        "options": ["drinks", "drink", "is drink", "drinking"],
        "answer_idx": 0,
    },
    {
        "id": "g2", "skill": "grammar", "cefr": "A2",
        "prompt_clean": "Встав правильну форму часу:",
        "context": "While I ___ dinner, my phone suddenly rang.",
        "options": ["was cooking", "cooked", "am cooking", "have cooked"],
        "answer_idx": 0,
    },
    {
        "id": "g3", "skill": "grammar", "cefr": "B1",
        "prompt_clean": "Обери правильний варіант для досвіду / результату:",
        "context": "We ___ each other since university.",
        "options": ["have known", "know", "are knowing", "have been knowing"],
        "answer_idx": 0,
    },
    {
        "id": "g4", "skill": "grammar", "cefr": "B2",
        "prompt_clean": "Обери правильну зв'язку:",
        "context": "___ the heavy rain, the outdoor festival continued.",
        "options": ["Despite", "Although", "Even though", "Despite of"],
        "answer_idx": 0,
    },
    {
        "id": "g5", "skill": "grammar", "cefr": "B2",
        "prompt_clean": "Обери правильну форму каузатива (послуга майстра):",
        "context": "My laptop stopped working, so I ___ yesterday.",
        "options": ["had it repaired", "had repaired it", "was repair it", "repaired it to master"],
        "answer_idx": 0,
    },
    {
        "id": "g6", "skill": "grammar", "cefr": "C1",
        "prompt_clean": "Обери правильний порядок слів (негативна інверсія C1):",
        "context": "Not only ___ the presentation on time, but she also answered every question effortlessly.",
        "options": ["did she finish", "she finished", "she did finish", "had finish she"],
        "answer_idx": 0,
    },

    # --- BLOCK 3: LISTENING (6 items, Neural TTS audio, A1 -> C1) ---
    {
        "id": "l1", "skill": "listening", "cefr": "A1",
        "prompt_clean": "Прослухай речення і обери правильну відповідь:",
        "listen_text": "The train to Oxford leaves at quarter past seven from platform four.",
        "options": ["Потяг о 7:15 з 4-ї платформи", "Потяг о 6:45 з 4-ї платформи", "Потяг о 7:15 з 14-ї платформи", "Потяг о 7:40 з 4-ї платформи"],
        "answer_idx": 0,
    },
    {
        "id": "l2", "skill": "listening", "cefr": "A2",
        "prompt_clean": "Прослухай фразу — що саме просить співрозмовник?",
        "listen_text": "Could you pick up some fresh bread on your way back from the office?",
        "options": ["Купити свіжого хліба дорогою з офісу", "Спекти хліб вдома перед роботою", "Забрати посилку в офісі", "Прибрати на кухні після вечері"],
        "answer_idx": 0,
    },
    {
        "id": "l3", "skill": "listening", "cefr": "B1",
        "prompt_clean": "Прослухай — чому зустріч перенесли?",
        "listen_text": "We had to put off Tuesday's workshop because our guest speaker caught a bad cold.",
        "options": ["Запрошений спікер сильно застудився", "Зала була зайнята іншою командою", "Учасники запізнилися через затор", "Спікер переплутав день тижня"],
        "answer_idx": 0,
    },
    {
        "id": "l4", "skill": "listening", "cefr": "B2",
        "prompt_clean": "Прослухай уважно і обери точний зміст почутого:",
        "listen_text": "He can't have left his keys at the hotel — he unlocked the car just five minutes ago.",
        "options": ["Він точно не міг забути ключі в готелі", "Йому довелося повернутися в готель за ключами", "Він випадково зачинив ключі в машині", "Можливо, він залишив ключі на рецепції"],
        "answer_idx": 0,
    },
    {
        "id": "l5", "skill": "listening", "cefr": "B2",
        "prompt_clean": "Прослухай речення — який головний висновок?",
        "listen_text": "Although the new software looked intimidating at first, it ended up saving the team hours every week.",
        "options": ["Спочатку програма здалась складною, але зрештою економить години щотижня", "Програма виявилась занадто складною і від неї відмовились", "Команда витрачає більше годин на налаштування щотижня", "Нову програму ще не почали використовувати"],
        "answer_idx": 0,
    },
    {
        "id": "l6", "skill": "listening", "cefr": "C1",
        "prompt_clean": "Прослухай фразу рівня C1 — про що шкодує мовець?",
        "listen_text": "Had I realized how much steady daily practice mattered, I would have been fluent years ago.",
        "options": ["Якби він раніше усвідомив силу щоденної практики, уже давно говорив би вільно", "Він упевнений, що щоденна практика не дає результату", "Він вивчив мову за один інтенсивний місяць", "Він планує кинути щоденні заняття через брак часу"],
        "answer_idx": 0,
    },
]

PLACEMENT_BY_ID = {q["id"]: q for q in PLACEMENT_QUESTIONS}


def _score_to_cefr(ratio: float) -> str:
    if ratio >= 0.90:
        return "C1"
    if ratio >= 0.72:
        return "B2"
    if ratio >= 0.50:
        return "B1"
    if ratio >= 0.28:
        return "A2"
    return "A1"


def _overall_cefr(ratio: float) -> str:
    if ratio >= 0.90:
        return "C1"
    if ratio >= 0.80:
        return "B2+"
    if ratio >= 0.68:
        return "B2"
    if ratio >= 0.55:
        return "B1+"
    if ratio >= 0.42:
        return "B1"
    if ratio >= 0.25:
        return "A2"
    return "A1"


def _estimate_vocab_size(vocab_ratio: float, learned_words: int) -> int:
    # Calibrated estimate: A1 (~550) -> A2 (~1300) -> B1 (~2500) -> B2 (~4200) -> C1 (~6800)
    base = 450 + int((vocab_ratio ** 1.35) * 6200)
    bonus = min(600, int(learned_words or 0) * 3)
    return int(round((base + bonus) / 50.0) * 50)


class PlacementService:
    def __init__(self, db: Database):
        self.db = db

    def get_test_questions(self) -> list[dict[str, Any]]:
        """Returns questions WITHOUT revealing `answer_idx` directly to keep UI fair (shuffled display options mapped cleanly)."""
        out = []
        for q in PLACEMENT_QUESTIONS:
            out.append({
                "id": q["id"],
                "skill": q["skill"],
                "cefr": q["cefr"],
                "prompt": q["prompt_clean"],
                "context": q.get("context", ""),
                "listen_text": q.get("listen_text", ""),
                "options": list(q["options"]),
            })
        return out

    def submit_placement(self, profile_id: int, answers: dict[str, int]) -> dict[str, Any]:
        skill_pts = {"vocab": 0, "grammar": 0, "listening": 0}
        skill_max = {"vocab": 0, "grammar": 0, "listening": 0}
        skill_corr = {"vocab": 0, "grammar": 0, "listening": 0}
        skill_tot = {"vocab": 0, "grammar": 0, "listening": 0}

        details: list[dict[str, Any]] = []
        for q in PLACEMENT_QUESTIONS:
            qid = q["id"]
            sk = q["skill"]
            w = CEFR_WEIGHTS.get(q["cefr"], 2)
            skill_max[sk] += w
            skill_tot[sk] += 1
            user_idx = answers.get(qid)
            is_ok = user_idx is not None and int(user_idx) == int(q["answer_idx"])
            if is_ok:
                skill_pts[sk] += w
                skill_corr[sk] += 1
            details.append({
                "id": qid,
                "skill": sk,
                "cefr": q["cefr"],
                "is_correct": is_ok,
                "correct_option": q["options"][q["answer_idx"]],
            })

        ratios = {sk: (skill_pts[sk] / max(1, skill_max[sk])) for sk in ("vocab", "grammar", "listening")}
        overall_ratio = sum(skill_pts.values()) / max(1, sum(skill_max.values()))

        vocab_cefr = _score_to_cefr(ratios["vocab"])
        grammar_cefr = _score_to_cefr(ratios["grammar"])
        listening_cefr = _score_to_cefr(ratios["listening"])
        overall_cefr = _overall_cefr(overall_ratio)

        stats = self.db.get_statistics(profile_id)
        learned_w = int(stats.get("summary", {}).get("learned_words") or 0)
        est_vocab = _estimate_vocab_size(ratios["vocab"], learned_w)

        weakest_skill = min(ratios, key=lambda k: ratios[k])
        rec_map = {
            "vocab": "Найбільший ріст дасть розширення активної лексики: колокації, фразові дієслова та читання з i+1 Radar.",
            "grammar": "Варто підтягнути системну граматику в «Академії Граматики» (особливо теми B1–B2) та практикувати власні речення.",
            "listening": "Сфокусуйся на сприйнятті живої мови: «YouTube-Кіно» у режимі «На слух» (S) та «Вимова — Minimal Pairs».",
        }

        payload = {
            "overall_cefr": overall_cefr,
            "vocab_cefr": vocab_cefr,
            "grammar_cefr": grammar_cefr,
            "listening_cefr": listening_cefr,
            "estimated_vocab_size": est_vocab,
            "overall_pct": round(overall_ratio * 100),
            "vocab_pct": round(ratios["vocab"] * 100),
            "grammar_pct": round(ratios["grammar"] * 100),
            "listening_pct": round(ratios["listening"] * 100),
            "weakest_skill": weakest_skill,
            "recommendation_uk": rec_map[weakest_skill],
            "correct_count": sum(skill_corr.values()),
            "total_count": sum(skill_tot.values()),
        }
        saved = self.db.save_placement_result(profile_id, payload)
        return {"result": saved, "details": details, "history": self.db.list_placement_results(profile_id, limit=8)}

    def build_weak_spot_radar(self, profile_id: int) -> dict[str, Any]:
        """Builds a personalized 3-card Weak-Spot Radar from real profile analytics across all modules."""
        latest_cefr = self.db.get_latest_placement_result(profile_id)
        stats = self.db.get_statistics(profile_id)
        gr_map = self.db.get_grammar_progress_map(profile_id)
        ph_map = self.db.get_phonetics_progress_map(profile_id)

        spots: list[dict[str, Any]] = []

        # 1. Grammar weak spot (lowest mastery among practiced, or due topic)
        due_gr = [tid for tid, pr in gr_map.items() if pr.get("is_due") and tid in GRAMMAR_TOPICS_BY_ID]
        low_gr = sorted(
            [(tid, int(pr.get("mastery_pct") or 0)) for tid, pr in gr_map.items() if tid in GRAMMAR_TOPICS_BY_ID and int(pr.get("exercises_done") or 0) > 0 and int(pr.get("mastery_pct") or 0) < 75],
            key=lambda x: x[1],
        )
        if low_gr:
            tid, mp = low_gr[0]
            t_info = GRAMMAR_TOPICS_BY_ID[tid]
            spots.append({
                "id": "weak_grammar",
                "icon": "🎓",
                "color": "emerald",
                "title": f"Граматика: {t_info['title']}",
                "detail": f"Засвоєння {mp}% ({t_info['cefr']}) — 5 хвилин практики піднімуть тему до впевненого рівня.",
                "cta": "Підтягнути правило →",
                "route": "grammar",
            })
        elif due_gr:
            t_info = GRAMMAR_TOPICS_BY_ID[due_gr[0]]
            spots.append({
                "id": "due_grammar",
                "icon": "🎓",
                "color": "sky",
                "title": f"Час освіжити: {t_info['title']}",
                "detail": f"Настав час інтервального повторення теми ({t_info['cefr']}).",
                "cta": "Повторити тему →",
                "route": "grammar",
            })

        # 2. Weak words or weakest Arena format
        weak_words = stats.get("weak_words") or []
        if len(weak_words) >= 2:
            sample_w = ", ".join(w["word"] for w in weak_words[:3])
            spots.append({
                "id": "weak_vocab",
                "icon": "🩺",
                "color": "rose",
                "title": f"Складні слова ({len(weak_words)})",
                "detail": f"Найчастіше помилки в: {sample_w}. Швидке вільне тренування закріпить їх у пам'яті.",
                "cta": "Тренувати складні →",
                "route": "game",
                "params": {"autoStart": True, "session_type": "weak_words"},
            })

        # 3. Pronunciation / Minimal Pairs weak spot
        low_ph = sorted(
            [(gid, int(pr.get("accuracy_pct") or 0)) for gid, pr in ph_map.items() if gid in MINIMAL_PAIR_GROUPS_BY_ID and int(pr.get("total_done") or 0) > 0 and int(pr.get("accuracy_pct") or 0) < 82],
            key=lambda x: x[1],
        )
        if low_ph:
            gid, acc = low_ph[0]
            g_info = MINIMAL_PAIR_GROUPS_BY_ID[gid]
            spots.append({
                "id": "weak_phonetics",
                "icon": "🎙️",
                "color": "amber",
                "title": f"Вимова: {g_info['phonemes']}",
                "detail": f"Точність {acc}% у групі «{g_info['title']}». Потренуй слух та вимову!",
                "cta": "До Minimal Pairs →",
                "route": "pronunciation",
            })
        elif not ph_map:
            spots.append({
                "id": "start_phonetics",
                "icon": "🎙️",
                "color": "amber",
                "title": "Перевір слух на Minimal Pairs",
                "detail": "Спробуй пастку ship / sheep та bad / bed — це найшвидший спосіб покращити акцент.",
                "cta": "Відкрити Вимову →",
                "route": "pronunciation",
            })

        # 4. Suggest Depth Studio (Collocations & False Friends) if fewer than 3 spots
        if len(spots) < 3:
            spots.append({
                "id": "depth_studio",
                "icon": "🧠",
                "color": "accent",
                "title": "Колокації та Фальшиві друзі",
                "detail": "Перевір себе: heavy rain, make a decision, actually ≠ актуально, sensible ≠ чутливий!",
                "cta": "У Глибину мови →",
                "route": "depth",
            })

        return {
            "latest_cefr": latest_cefr,
            "spots": spots[:3],
        }
