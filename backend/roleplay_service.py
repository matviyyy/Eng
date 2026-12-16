"""AI Roleplay Studio ("💬 Живі діалоги") — Real-life scenarios with hidden-translation mission cards & mandatory per-turn review.

IMPORTANT DESIGN GUARANTEE:
Roleplay sessions award ONLY bonus XP (and NEVER alter FSRS / user_word_progress intervals or mastery!).
"""

from __future__ import annotations

import random
import re
from typing import Any

from backend.ai_service import AIService
from backend.database import Database
from backend.text_analyzer import lemmatize_en, word_stem_forms


ROLEPLAY_SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "coffee_shop",
        "title": "Кав'ярня в Лондоні",
        "icon": "☕",
        "cefr": "A2–B1",
        "desc": "Замов напій і десерт, уточни інгредієнти та розрахуйся.",
        "ai_role": "A friendly, slightly chatty barista at a cozy independent coffee shop in London.",
        "user_role": "A customer ordering coffee and snacks with a special preference.",
        "opener": "Hey there! Welcome to Maple & Bean. What can I get started for you today?",
        "opener_uk": "Привіт! Ласкаво просимо до Maple & Bean. Що вам приготувати сьогодні?",
        "keywords": ["coffee", "order", "milk", "cup", "pay", "sweet", "recommend", "flavor", "table", "food", "їжа", "побут"],
    },
    {
        "id": "job_interview",
        "title": "Співбесіда (IT / Офіс)",
        "icon": "💼",
        "cefr": "B1–B2",
        "desc": "Розкажи про свій досвід, сильні сторони та складну задачу.",
        "ai_role": "An encouraging yet professional hiring manager interviewing a candidate for an international remote team.",
        "user_role": "A job candidate talking about their background, skills, and goals.",
        "opener": "Thanks for joining the call today! Before we dive into technical questions, could you tell me a bit about yourself and what sparked your interest in this role?",
        "opener_uk": "Дякую, що долучилися до дзвінка сьогодні! Перш ніж перейти до технічних питань, розкажіть трохи про себе і що зацікавило вас у цій ролі?",
        "keywords": ["work", "project", "team", "negotiate", "deadline", "goal", "achieve", "experience", "challenge", "робота", "кар'єра", "it"],
    },
    {
        "id": "hotel_checkin",
        "title": "Проблема в готелі",
        "icon": "🏨",
        "cefr": "B1",
        "desc": "Заселись у номер і ввічливо виріши проблему з бронюванням або шумом.",
        "ai_role": "A polite front-desk receptionist at a boutique hotel in Barcelona who is eager to help solve a mix-up.",
        "user_role": "A tired traveler checking in and noticing an issue with the room booking.",
        "opener": "Good evening and welcome to Hotel Sol! Do you have a reservation with us tonight?",
        "opener_uk": "Добрий вечір і ласкаво просимо до Hotel Sol! У вас є бронювання на сьогодні?",
        "keywords": ["room", "hotel", "book", "noise", "key", "stay", "view", "night", "подорож", "travel"],
    },
    {
        "id": "airport_customs",
        "title": "Аеропорт та паспортний контроль",
        "icon": "✈️",
        "cefr": "A2–B1",
        "desc": "Пройди паспортний контроль і поясни мету та маршрут поїздки.",
        "ai_role": "A calm, brisk border control officer at JFK Airport asking standard entry questions.",
        "user_role": "A traveler arriving for a 10-day trip.",
        "opener": "Next, please! May I see your passport? What is the purpose of your visit to the United States?",
        "opener_uk": "Наступний, будь ласка! Можна ваш паспорт? Яка мета вашого візиту до Сполучених Штатів?",
        "keywords": ["flight", "bag", "trip", "stay", "visit", "ticket", "passport", "подорож", "travel"],
    },
    {
        "id": "doctor_visit",
        "title": "Візит до лікаря",
        "icon": "🩺",
        "cefr": "B1",
        "desc": "Опиши симптоми, уточни лікування та режим відновлення.",
        "ai_role": "A warm, attentive family doctor listening carefully to a patient's symptoms.",
        "user_role": "A patient explaining how they have been feeling for the past few days.",
        "opener": "Hi, come on in and have a seat. What brings you in today? How have you been feeling?",
        "opener_uk": "Привіт, заходьте і присідайте. Що вас привело сьогодні? Як ви себе почуваєте?",
        "keywords": ["pain", "sleep", "stress", "tired", "medicine", "health", "feel", "здоров'я"],
    },
    {
        "id": "movie_discussion",
        "title": "Обговорення фільму з другом",
        "icon": "🎬",
        "cefr": "B1–B2",
        "desc": "Поділись враженнями від фільму чи серіалу, подискутуй про сюжет і акторів.",
        "ai_role": "An enthusiastic English-speaking friend who just watched a movie with you and loves debating plot twists.",
        "user_role": "A friend sharing opinions about a movie or series you watched recently.",
        "opener": "Okay, be completely honest — what did you think of that ending? I'm still not sure whether I loved it or hated it!",
        "opener_uk": "Гаразд, будь абсолютно чесним — що ти думаєш про ту кінцівку? Я досі не впевнений, чи мені вона сподобалась, чи ні!",
        "keywords": ["story", "vivid", "character", "plot", "twist", "emotion", "ending", "кіно", "емоції"],
    },
    {
        "id": "shop_return",
        "title": "Повернення товару в магазині",
        "icon": "🛍️",
        "cefr": "B1",
        "desc": "Поверни або обміняй куплену річ, пояснивши дефект або невідповідність.",
        "ai_role": "A helpful customer service associate at an electronics/clothing store.",
        "user_role": "A customer who wants to return or exchange an item bought last week.",
        "opener": "Hello! Welcome to Customer Care. How can I help you today?",
        "opener_uk": "Вітаю! Ласкаво просимо до служби підтримки клієнтів. Чим я можу допомогти?",
        "keywords": ["buy", "price", "receipt", "broken", "refund", "exchange", "quality", "покупки"],
    },
    {
        "id": "restaurant_dinner",
        "title": "Вечеря в ресторані",
        "icon": "🍽️",
        "cefr": "A2–B1",
        "desc": "Запитай про фірмові страви, обери вечерю та попроси рахунок.",
        "ai_role": "A charming waiter at a bustling Italian restaurant.",
        "user_role": "A guest deciding on dinner and asking for recommendations.",
        "opener": "Good evening! Here are your menus. Can I start you off with something to drink while you look things over?",
        "opener_uk": "Добрий вечір! Ось ваші меню. Можу принести вам щось випити, поки ви переглядаєте страви?",
        "keywords": ["food", "taste", "delicious", "menu", "dish", "bill", "recommend", "їжа"],
    },
    {
        "id": "networking_conf",
        "title": "Нетворкінг на конференції",
        "icon": "🤝",
        "cefr": "B2",
        "desc": "Познайомся з новою людиною, обговори тренди, хобі та ідеї.",
        "ai_role": "A curious product designer from Amsterdam grabbing coffee between conference talks.",
        "user_role": "An attendee striking up an engaging conversation.",
        "opener": "That last talk was surprisingly good, wasn't it? Hi, I'm Alex — what kind of work are you into?",
        "opener_uk": "Той останній виступ був напрочуд хорошим, правда? Привіт, я Алекс — чим ти займаєшся?",
        "keywords": ["idea", "future", "trend", "connect", "build", "create", "breakthrough", "робота", "розвиток"],
    },
    {
        "id": "rent_apartment",
        "title": "Оренда квартири",
        "icon": "🏠",
        "cefr": "B1–B2",
        "desc": "Розпитай власника про умови оренди, комунальні, район та депозит.",
        "ai_role": "A friendly landlord showing a bright two-room apartment to a prospective tenant.",
        "user_role": "A tenant asking smart questions before signing a lease.",
        "opener": "So this is the living room — it gets tons of morning sunlight! What questions do you have about the apartment or the neighborhood?",
        "opener_uk": "Ось це вітальня — вранці тут дуже багато сонячного світла! Які у вас є питання про квартиру чи район?",
        "keywords": ["rent", "deposit", "quiet", "neighbor", "price", "contract", "area", "побут"],
    },
    {
        "id": "client_meeting",
        "title": "Робочий дзвінок із клієнтом",
        "icon": "💻",
        "cefr": "B2–C1",
        "desc": "Узгодь дедлайни, поясни затримку або запропонуй краще рішення.",
        "ai_role": "A sharp, results-oriented client from New York discussing project timeline and scope.",
        "user_role": "A specialist/lead negotiating scope and proposing a realistic plan.",
        "opener": "Hey, glad we could jump on a quick call. I noticed the new feature might slip past Friday — walk me through where things stand and what options we have.",
        "opener_uk": "Привіт, радий, що вдалося швидко зідзвонитись. Я помітив, що нова фіча може не встигнути до п'ятниці — розкажи, як зараз справи і які є варіанти.",
        "keywords": ["negotiate", "deadline", "compromise", "consistent", "solution", "priority", "team", "робота"],
    },
    {
        "id": "london_taxi",
        "title": "Розмова з водієм у подорожі",
        "icon": "🚕",
        "cefr": "A2–B1",
        "desc": "Невимушений small talk про місто, погоду та що варто побачити.",
        "ai_role": "A warm, talkative London cab driver who knows every hidden gem in the city.",
        "user_role": "A visitor chatting on the way from the station to the city center.",
        "opener": "Alright, we're off! First time in London, or have you been here before?",
        "opener_uk": "Гаразд, поїхали! Вперше в Лондоні, чи вже бували тут раніше?",
        "keywords": ["city", "weather", "place", "visit", "local", "amazing", "street", "подорож"],
    },
]

ROLEPLAY_SCENARIO_MAP = {s["id"]: s for s in ROLEPLAY_SCENARIOS}


def detect_used_mission_words(
    user_text: str,
    mission_words: list[dict[str, Any]],
    already_used_ids: list[int],
) -> list[int]:
    """Detects newly used mission words in `user_text` (exact, inflected lemma, or spelling variant)."""
    raw_low = (user_text or "").lower()
    if not raw_low.strip():
        return []
    used_set = set(int(x) for x in (already_used_ids or []))
    tokens = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", raw_low)
    token_lemmas = {lemmatize_en(t) for t in tokens}
    token_stems: set[str] = set()
    for t in tokens:
        token_stems.update(word_stem_forms(t))

    newly_used: list[int] = []
    for mw in (mission_words or []):
        wid = int(mw.get("id") or 0)
        if not wid or wid in used_set:
            continue
        w = str(mw.get("word") or "").strip().lower()
        if not w:
            continue

        matched = False
        # 1. Exact word or multi-word phrase boundary match
        if re.search(rf"\b{re.escape(w)}\b", raw_low):
            matched = True
        # 2. Lemma / e-stem match for single words (e.g., decide -> decided/deciding, negotiate -> negotiated)
        elif " " not in w and (word_stem_forms(w) & token_stems):
            matched = True
        # 3. Known irregular/spelling variants
        else:
            for var in (mw.get("spelling_variants") or []):
                vl = str(var or "").strip().lower()
                if vl and re.search(rf"\b{re.escape(vl)}\b", raw_low):
                    matched = True
                    break
            # 4. Multi-word phrasal verb inflected first verb (e.g. "figure out" -> "figured out")
            if not matched and " " in w:
                parts = w.split()
                first_stems = word_stem_forms(parts[0])
                rest = " ".join(parts[1:])
                for i in range(len(tokens) - len(parts) + 1):
                    if word_stem_forms(tokens[i]) & first_stems:
                        tail = " ".join(tokens[i + 1 : i + len(parts)])
                        if tail == rest:
                            matched = True
                            break
        if matched:
            newly_used.append(wid)
            used_set.add(wid)
    return newly_used


class RoleplayService:
    def __init__(self, db: Database, ai: AIService):
        self.db = db
        self.ai = ai

    def get_hub_data(self, profile_id: int) -> dict[str, Any]:
        return {
            "scenarios": ROLEPLAY_SCENARIOS,
            "ai_config": self.ai.get_config(),
            "sessions": self.db.list_roleplay_sessions(profile_id, limit=15),
        }

    def pick_mission_words(
        self,
        profile_id: int,
        *,
        scenario: dict[str, Any] | None = None,
        count: int = 10,
        selection_mode: str = "thematic",
    ) -> list[dict[str, Any]]:
        all_words = self.db.list_words(profile_id)
        if not all_words:
            return []
        cnt = max(3, min(12, int(count or 10)))

        if selection_mode == "thematic" and scenario:
            kws = [str(k).lower() for k in (scenario.get("keywords") or [])]
            title_low = str(scenario.get("title") or "").lower()

            def relevance(w: dict[str, Any]) -> tuple[int, float]:
                blob = f"{w['word']} {w.get('translation','')} {w.get('category','')} {w.get('definition_en','')}".lower()
                hits = sum(1 for kw in kws if kw in blob)
                if title_low and any(part in blob for part in title_low.split() if len(part) >= 4):
                    hits += 1
                # Slightly prefer words user is actively learning (mastery 1..4) so mission is meaningful!
                ml = int(w.get("mastery_level") or 0)
                active_bonus = 1 if 1 <= ml <= 4 else 0
                return (hits * 3 + active_bonus, random.random())

            ranked = sorted(all_words, key=relevance, reverse=True)
            chosen = ranked[:cnt]
        else:
            shuffled = list(all_words)
            random.shuffle(shuffled)
            chosen = shuffled[:cnt]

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

    def start_session(
        self,
        profile_id: int,
        *,
        scenario_id: str = "coffee_shop",
        cefr: str = "B1",
        card_count: int = 10,
        selection_mode: str = "thematic",
        custom_title: str = "",
        custom_ai_role: str = "",
        custom_situation: str = "",
    ) -> dict[str, Any]:
        level = cefr if cefr in ("A2", "B1", "B2", "C1") else "B1"
        if scenario_id == "custom":
            title = (custom_title or "Власний діалог").strip()[:100]
            ai_role = (custom_ai_role or "A friendly native English conversation partner").strip()[:220]
            sit = (custom_situation or title).strip()[:240]
            scenario = {
                "id": "custom",
                "title": title,
                "ai_role": f"{ai_role}. Situation: {sit}",
                "user_role": f"Learner practicing: {sit}",
                "keywords": [tok for tok in re.findall(r"[A-Za-zА-Яа-яІіЇїЄє]{4,}", f"{title} {sit}")][:10],
            }
            opener = f"Hi! Let's jump right into our conversation about {title}. How would you like to start?"
            opener_uk = f"Привіт! Почнімо нашу розмову на тему «{title}». З чого хочеш почати?"
            if self.ai.get_config()["configured"]:
                gen, _err = self.ai.call_json_detailed(
                    f"Create a natural 1-2 sentence opening line in English (CEFR {level}) for this roleplay.\n"
                    f"Your role: {scenario['ai_role']}\n"
                    'Return JSON: {"opener": "English opening line", "opener_uk": "Ukrainian translation"}',
                    temperature=0.7,
                    max_tokens=300,
                    timeout=14.0,
                )
                if gen and gen.get("opener"):
                    opener = str(gen["opener"]).strip()
                    opener_uk = str(gen.get("opener_uk") or "").strip()
        else:
            scenario = ROLEPLAY_SCENARIO_MAP.get(scenario_id, ROLEPLAY_SCENARIOS[0])
            opener = scenario["opener"]
            opener_uk = scenario["opener_uk"]

        missions = self.pick_mission_words(
            profile_id,
            scenario=scenario,
            count=card_count,
            selection_mode=selection_mode,
        )

        initial_messages = [
            {
                "role": "assistant",
                "text": opener,
                "uk": opener_uk,
            }
        ]
        session = self.db.create_roleplay_session(
            profile_id,
            {
                "scenario_id": scenario["id"],
                "scenario_title": scenario["title"],
                "ai_role": scenario["ai_role"],
                "user_role": scenario["user_role"],
                "cefr": level,
                "mission_words": missions,
                "messages": initial_messages,
            },
        )
        return {"session": session}

    def send_turn(self, session_id: int, profile_id: int, user_text: str) -> dict[str, Any]:
        clean = re.sub(r"\s+", " ", (user_text or "")).strip()
        if not clean:
            return {"error": "Напиши або скажи свою репліку англійською."}
        if len(clean) > 700:
            clean = clean[:700].strip()

        session = self.db.get_roleplay_session(session_id, profile_id)
        if not session:
            return {"error": "Сесію діалогу не знайдено."}
        if not self.ai.get_config()["configured"]:
            return {"error": "Для живого діалогу потрібен безкоштовний API-ключ Gemini або Groq (Налаштування → AI-репетитор)."}

        missions = session.get("mission_words") or []
        prev_used = [int(x) for x in (session.get("used_word_ids") or [])]
        newly_used = detect_used_mission_words(clean, missions, prev_used)
        all_used = prev_used + newly_used

        # Build concise conversation history for LLM
        history = session.get("messages") or []
        chat_msgs: list[dict[str, str]] = []
        for m in history[-12:]:
            chat_msgs.append({"role": m.get("role", "user"), "content": str(m.get("text") or "")})
        chat_msgs.append({"role": "user", "content": clean})

        remaining_words = [mw["word"] for mw in missions if int(mw["id"]) not in set(all_used)][:5]
        system_prompt = (
            f"You are playing a live English conversation roleplay with a Ukrainian learner (CEFR {session['cefr']}).\n"
            f"Your character/role: {session['ai_role']}\n"
            f"Learner's role: {session['user_role']}\n"
            f"Scenario: {session['scenario_title']}\n"
            + (f"Optional context hint (do NOT force them, just stay open to natural topics): {', '.join(remaining_words)}\n" if remaining_words else "")
            + "\nFor EVERY learner message, you MUST return STRICT JSON with exact keys:\n"
            "{\n"
            '  "review": {\n'
            '    "status": "perfect" | "minor" | "needs_fix",\n'
            '    "corrected": "Corrected version of the learner\'s English message (or exact same if perfect)",\n'
            '    "errors_uk": ["List of clear Ukrainian explanations of grammar/vocab/article/preposition mistakes, empty [] if perfect"],\n'
            '    "natural_native": "How a native speaker would say the learner\'s exact idea most naturally in this situation",\n'
            '    "tip_uk": "One short, encouraging Ukrainian tip or praise"\n'
            "  },\n"
            '  "reply": "Your natural in-character English reply (2-3 sentences, end with a question or hook to keep the dialogue flowing)",\n'
            '  "reply_uk": "Natural Ukrainian translation of your reply"\n'
            "}\n"
            "Always provide a thorough, helpful review after EVERY single message."
        )

        parsed, err = self.ai.call_chat_json(
            chat_msgs,
            system_prompt=system_prompt,
            temperature=0.6,
            max_tokens=1400,
            timeout=24.0,
        )
        if not parsed:
            return {"error": err or "AI не відповів. Спробуй надіслати репліку ще раз."}

        raw_rev = parsed.get("review") if isinstance(parsed.get("review"), dict) else {}
        status_val = str(raw_rev.get("status") or "minor").strip().lower()
        if status_val not in ("perfect", "minor", "needs_fix"):
            status_val = "minor"
        errors_uk = [str(e).strip() for e in (raw_rev.get("errors_uk") or []) if str(e).strip()]
        review = {
            "status": status_val,
            "corrected": str(raw_rev.get("corrected") or clean).strip(),
            "errors_uk": errors_uk,
            "natural_native": str(raw_rev.get("natural_native") or raw_rev.get("corrected") or clean).strip(),
            "tip_uk": str(raw_rev.get("tip_uk") or ("Чудова репліка!" if status_val == "perfect" else "Гарний хід, зверни увагу на природніший варіант носія.")).strip(),
        }

        ai_reply = str(parsed.get("reply") or "").strip()
        if not ai_reply:
            return {"error": "AI повернув порожню відповідь. Спробуй ще раз."}
        ai_reply_uk = str(parsed.get("reply_uk") or "").strip()

        # XP ONLY calculation (NEVER touches FSRS!)
        turn_xp = 5 if len(clean.split()) >= 3 else 2
        mission_xp = len(newly_used) * 15
        completed_all_now = bool(missions) and len(all_used) >= len(missions) and len(prev_used) < len(missions)
        bonus_all_xp = 50 if completed_all_now else 0
        xp_delta = turn_xp + mission_xp + bonus_all_xp

        new_messages = list(history) + [
            {
                "role": "user",
                "text": clean,
                "review": review,
                "newly_used_ids": newly_used,
                "xp_gained": xp_delta,
            },
            {
                "role": "assistant",
                "text": ai_reply,
                "uk": ai_reply_uk,
            },
        ]

        updated_session, profile = self.db.update_roleplay_session(
            session_id,
            profile_id,
            messages=new_messages,
            used_word_ids=all_used,
            xp_delta=xp_delta,
        )
        return {
            "session": updated_session,
            "profile": profile,
            "review": review,
            "reply": ai_reply,
            "reply_uk": ai_reply_uk,
            "newly_used_ids": newly_used,
            "xp_gained": xp_delta,
            "all_missions_completed": completed_all_now,
        }
