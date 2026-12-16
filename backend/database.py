"""SQLite persistence layer with multi-profile support, shared/personal decks, SRS logs, and analytics."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.seed_data import STARTER_WORDS, THEMED_PACKS


ACHIEVEMENT_DEFS: list[dict[str, Any]] = [
    {"id": "first_step", "title": "Перший крок", "desc": "Заверши свою першу ігрову сесію", "icon": "🚀", "xp": 50},
    {"id": "word_collector_5", "title": "Збирач слів", "desc": "Додай 5 власних слів до словника", "icon": "📝", "xp": 75},
    {"id": "word_collector_25", "title": "Архітектор лексикону", "desc": "Додай 25 власних слів до словника", "icon": "📚", "xp": 200},
    {"id": "master_5", "title": "Впевнений старт", "desc": "Засвой 5 слів до рівня Майстер", "icon": "🌟", "xp": 100},
    {"id": "master_20", "title": "Знавець слів", "desc": "Засвой 20 слів до рівня Майстер", "icon": "🏆", "xp": 250},
    {"id": "master_50", "title": "Поліглот", "desc": "Засвой 50 слів до рівня Майстер", "icon": "👑", "xp": 500},
    {"id": "streak_3", "title": "Іскра звички", "desc": "Займайся 3 дні поспіль", "icon": "🔥", "xp": 80},
    {"id": "streak_7", "title": "Тиждень без зупинок", "desc": "Займайся 7 днів поспіль", "icon": "⚡", "xp": 200},
    {"id": "streak_30", "title": "Залізна дисципліна", "desc": "Займайся 30 днів поспіль", "icon": "💎", "xp": 600},
    {"id": "perfect_session", "title": "Бездоганний раунд", "desc": "Пройди сесію зі 100% точністю (від 6 раундів)", "icon": "🎯", "xp": 120},
    {"id": "combo_10", "title": "Вогняне комбо", "desc": "Збери серію з 10 правильних відповідей поспіль", "icon": "💥", "xp": 120},
    {"id": "boss_slayer", "title": "Переможець Боса", "desc": "Пройди фінальний раунд Матриці Пар у сесії", "icon": "⚔️", "xp": 100},
    {"id": "context_pro", "title": "Майстер контексту", "desc": "Дай 25 правильних відповідей у реченнях-прикладах", "icon": "🧩", "xp": 150},
    {"id": "sonic_ear", "title": "Музичний слух", "desc": "Дай 15 правильних відповідей в Аудіо-Радарі", "icon": "🎧", "xp": 150},
    {"id": "xp_1000", "title": "Тисяча досвіду", "desc": "Набери 1 000 XP у своєму профілі", "icon": "✨", "xp": 100},
    {"id": "duo_sync", "title": "Разом сильніші", "desc": "Обидва профілі позаймалися в один день", "icon": "💑", "xp": 150},
]

LEVEL_RANKS: list[tuple[int, str]] = [
    (1, "Новачок"),
    (3, "Дослідник"),
    (6, "Мандрівник слів"),
    (10, "Знавець"),
    (15, "Майстер контексту"),
    (22, "Мовний стратег"),
    (30, "Поліглот"),
    (45, "Легенда англійської"),
]

# Test Economy ("Баланс смаколиків", в гривнях ₴):
# Effort-weighted rates + per-category daily caps so heavy active learning pays the most
# while easy/passive activities (video, facts/news, word adding) stay gently capped.
REWARD_ACTIVITIES: list[dict[str, Any]] = [
    {
        "id": "words_study",
        "label": "Вивчення слів",
        "short_label": "Слова",
        "icon": "🎮",
        "color": "#5b4ee6",
        "unit_uah": 1.0,
        "daily_cap_uah": 45.0,
        "rate_desc": "1 ₴ / правильна відповідь + 5 ₴ за сесію",
        "effort": "Високе навантаження",
    },
    {
        "id": "grammar",
        "label": "Граматика",
        "short_label": "Граматика",
        "icon": "🎓",
        "color": "#10b981",
        "unit_uah": 1.5,
        "daily_cap_uah": 30.0,
        "rate_desc": "1.50 ₴ / вправа · 2 ₴ / чисте речення",
        "effort": "Високе навантаження",
    },
    {
        "id": "reading",
        "label": "Читання книг",
        "short_label": "Книги",
        "icon": "📖",
        "color": "#f59e0b",
        "unit_uah": 1.5,
        "daily_cap_uah": 25.0,
        "rate_desc": "1.50 ₴ / прочитана сторінка (≥15 с)",
        "effort": "Середнє навантаження",
    },
    {
        "id": "words_add",
        "label": "Додавання слів",
        "short_label": "Додавання",
        "icon": "✨",
        "color": "#ec4899",
        "unit_uah": 1.0,
        "daily_cap_uah": 15.0,
        "rate_desc": "1 ₴ / нове слово у словник",
        "effort": "Легке (ліміт 15 слів/день)",
    },
    {
        "id": "discovery",
        "label": "Новини / Відкриття",
        "short_label": "Новини",
        "icon": "💡",
        "color": "#0ea5e9",
        "unit_uah": 0.5,
        "daily_cap_uah": 12.0,
        "rate_desc": "0.50 ₴ / вікторина, факти, прислів'я",
        "effort": "Легке (відпочинок)",
    },
    {
        "id": "video",
        "label": "Перегляд відео",
        "short_label": "Відео",
        "icon": "🎬",
        "color": "#8b5cf6",
        "unit_uah": 1.0,
        "daily_cap_uah": 15.0,
        "rate_desc": "1 ₴ / 5 хв активного перегляду (12 ₴/год)",
        "effort": "Легке / пасивне",
    },
]

REWARD_ACTIVITY_MAP: dict[str, dict[str, Any]] = {a["id"]: a for a in REWARD_ACTIVITIES}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_today_str() -> str:
    return date.today().isoformat()


def calc_level_info(xp: int) -> dict[str, Any]:
    """Progressive RPG-like level calculation."""
    xp = max(0, int(xp or 0))
    level = 1
    needed = 120
    spent = 0
    while xp >= spent + needed:
        spent += needed
        level += 1
        needed = int(120 + (level - 1) * 55 + ((level - 1) ** 1.35) * 18)
    in_level = xp - spent
    rank = LEVEL_RANKS[0][1]
    for min_lvl, title in LEVEL_RANKS:
        if level >= min_lvl:
            rank = title
    return {
        "level": level,
        "rank": rank,
        "xp": xp,
        "current_level_xp": in_level,
        "next_level_xp": needed,
        "progress_pct": round(min(100.0, (in_level / max(1, needed)) * 100), 1),
    }


class Database:
    """Thread-safe SQLite manager for LexiQuest."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()
        self._seed_initial_data()

    @contextmanager
    def connect(self):
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=20.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    avatar TEXT NOT NULL DEFAULT '🦊',
                    accent_color TEXT NOT NULL DEFAULT '#7c5cff',
                    daily_goal INTEGER NOT NULL DEFAULT 15,
                    voice_accent TEXT NOT NULL DEFAULT 'en-US',
                    speech_rate REAL NOT NULL DEFAULT 1.0,
                    sound_enabled INTEGER NOT NULL DEFAULT 1,
                    theme TEXT NOT NULL DEFAULT 'dark',
                    xp INTEGER NOT NULL DEFAULT 0,
                    sparks INTEGER NOT NULL DEFAULT 120,
                    streak_days INTEGER NOT NULL DEFAULT 0,
                    best_streak INTEGER NOT NULL DEFAULT 0,
                    last_study_date TEXT,
                    total_study_seconds INTEGER NOT NULL DEFAULT 0,
                    settings_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS words (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    word TEXT NOT NULL,
                    word_lower TEXT NOT NULL,
                    translation TEXT NOT NULL,
                    alt_translations_json TEXT NOT NULL DEFAULT '[]',
                    phonetic TEXT NOT NULL DEFAULT '',
                    audio_url TEXT NOT NULL DEFAULT '',
                    part_of_speech TEXT NOT NULL DEFAULT '',
                    cefr TEXT NOT NULL DEFAULT 'B1',
                    category TEXT NOT NULL DEFAULT 'Мій словник',
                    spelling_variants_json TEXT NOT NULL DEFAULT '[]',
                    definition_en TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    is_shared INTEGER NOT NULL DEFAULT 1,
                    owner_profile_id INTEGER NOT NULL DEFAULT 1,
                    is_custom INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_words_lower ON words(word_lower);
                CREATE INDEX IF NOT EXISTS idx_words_owner ON words(owner_profile_id, is_shared);

                CREATE TABLE IF NOT EXISTS word_examples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL,
                    sentence_en TEXT NOT NULL,
                    sentence_uk TEXT NOT NULL DEFAULT ''
                );

                CREATE INDEX IF NOT EXISTS idx_examples_word ON word_examples(word_id, position);

                CREATE TABLE IF NOT EXISTS user_word_progress (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
                    mastery_level INTEGER NOT NULL DEFAULT 0,
                    ease_factor REAL NOT NULL DEFAULT 2.5,
                    interval_days REAL NOT NULL DEFAULT 0.0,
                    repetitions INTEGER NOT NULL DEFAULT 0,
                    lapses INTEGER NOT NULL DEFAULT 0,
                    streak_correct INTEGER NOT NULL DEFAULT 0,
                    total_correct INTEGER NOT NULL DEFAULT 0,
                    total_wrong INTEGER NOT NULL DEFAULT 0,
                    avg_response_ms INTEGER NOT NULL DEFAULT 0,
                    last_example_index INTEGER NOT NULL DEFAULT -1,
                    next_review_at TEXT,
                    last_reviewed_at TEXT,
                    is_favorite INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (profile_id, word_id)
                );

                CREATE INDEX IF NOT EXISTS idx_progress_due ON user_word_progress(profile_id, next_review_at);

                CREATE TABLE IF NOT EXISTS review_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
                    session_id INTEGER,
                    game_mode TEXT NOT NULL,
                    is_correct INTEGER NOT NULL,
                    response_ms INTEGER NOT NULL DEFAULT 0,
                    hint_used INTEGER NOT NULL DEFAULT 0,
                    xp_earned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_review_logs_prof ON review_logs(profile_id, created_at);

                CREATE TABLE IF NOT EXISTS game_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    session_type TEXT NOT NULL,
                    total_rounds INTEGER NOT NULL DEFAULT 0,
                    correct_rounds INTEGER NOT NULL DEFAULT 0,
                    max_combo INTEGER NOT NULL DEFAULT 0,
                    xp_earned INTEGER NOT NULL DEFAULT 0,
                    sparks_earned INTEGER NOT NULL DEFAULT 0,
                    words_practiced INTEGER NOT NULL DEFAULT 0,
                    words_leveled_up INTEGER NOT NULL DEFAULT 0,
                    boss_cleared INTEGER NOT NULL DEFAULT 0,
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_prof ON game_sessions(profile_id, created_at);

                CREATE TABLE IF NOT EXISTS daily_activity (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    study_date TEXT NOT NULL,
                    reviews_count INTEGER NOT NULL DEFAULT 0,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    new_words_learned INTEGER NOT NULL DEFAULT 0,
                    words_added INTEGER NOT NULL DEFAULT 0,
                    xp_earned INTEGER NOT NULL DEFAULT 0,
                    study_seconds INTEGER NOT NULL DEFAULT 0,
                    sessions_completed INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (profile_id, study_date)
                );

                CREATE TABLE IF NOT EXISTS profile_achievements (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    achievement_id TEXT NOT NULL,
                    unlocked_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, achievement_id)
                );

                CREATE TABLE IF NOT EXISTS lookup_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS active_game_sessions (
                    profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS active_grammar_sessions (
                    profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS books (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    author TEXT NOT NULL DEFAULT '',
                    source_type TEXT NOT NULL DEFAULT 'upload',
                    source_id TEXT NOT NULL DEFAULT '',
                    format TEXT NOT NULL DEFAULT 'txt',
                    cover_url TEXT NOT NULL DEFAULT '',
                    language TEXT NOT NULL DEFAULT 'en',
                    chapters_json TEXT NOT NULL DEFAULT '[]',
                    total_words INTEGER NOT NULL DEFAULT 0,
                    total_chapters INTEGER NOT NULL DEFAULT 1,
                    owner_profile_id INTEGER NOT NULL DEFAULT 1,
                    is_shared INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reading_progress (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
                    chapter_index INTEGER NOT NULL DEFAULT 0,
                    page_index INTEGER NOT NULL DEFAULT 0,
                    scroll_pct REAL NOT NULL DEFAULT 0.0,
                    words_looked_up INTEGER NOT NULL DEFAULT 0,
                    words_saved INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, book_id)
                );

                CREATE TABLE IF NOT EXISTS grammar_progress (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    topic_id TEXT NOT NULL,
                    mastery_pct INTEGER NOT NULL DEFAULT 0,
                    exercises_done INTEGER NOT NULL DEFAULT 0,
                    exercises_correct INTEGER NOT NULL DEFAULT 0,
                    streak INTEGER NOT NULL DEFAULT 0,
                    last_practiced_at TEXT,
                    next_review_at TEXT,
                    PRIMARY KEY (profile_id, topic_id)
                );

                CREATE TABLE IF NOT EXISTS youtube_videos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    video_id TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL DEFAULT '',
                    channel TEXT NOT NULL DEFAULT '',
                    duration_sec INTEGER NOT NULL DEFAULT 0,
                    thumbnail_url TEXT NOT NULL DEFAULT '',
                    cues_json TEXT NOT NULL DEFAULT '[]',
                    uk_cues_json TEXT NOT NULL DEFAULT '[]',
                    caption_source TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS youtube_progress (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    video_id TEXT NOT NULL,
                    current_sec REAL NOT NULL DEFAULT 0.0,
                    words_saved INTEGER NOT NULL DEFAULT 0,
                    subtitle_mode TEXT NOT NULL DEFAULT 'peek',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, video_id)
                );

                CREATE TABLE IF NOT EXISTS activity_ledger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    study_date TEXT NOT NULL,
                    activity_type TEXT NOT NULL,
                    units REAL NOT NULL DEFAULT 1.0,
                    amount_uah REAL NOT NULL DEFAULT 0.0,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_activity_ledger_prof_date
                    ON activity_ledger(profile_id, study_date, activity_type);

                CREATE TABLE IF NOT EXISTS ai_cache (
                    cache_key TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_ai_cache_ns ON ai_cache(namespace);

                CREATE TABLE IF NOT EXISTS phonetics_progress (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    group_id TEXT NOT NULL,
                    ear_done INTEGER NOT NULL DEFAULT 0,
                    ear_correct INTEGER NOT NULL DEFAULT 0,
                    speak_done INTEGER NOT NULL DEFAULT 0,
                    speak_correct INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, group_id)
                );

                CREATE TABLE IF NOT EXISTS user_known_lemmas (
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    lemma TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, lemma)
                );

                CREATE TABLE IF NOT EXISTS generated_stories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    genre TEXT NOT NULL DEFAULT 'adventure',
                    cefr TEXT NOT NULL DEFAULT 'B1',
                    length_mode TEXT NOT NULL DEFAULT 'medium',
                    word_count INTEGER NOT NULL DEFAULT 0,
                    target_words_json TEXT NOT NULL DEFAULT '[]',
                    paragraphs_json TEXT NOT NULL DEFAULT '[]',
                    summary_uk TEXT NOT NULL DEFAULT '',
                    saved_book_id INTEGER,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_stories_prof ON generated_stories(profile_id, id DESC);

                CREATE TABLE IF NOT EXISTS roleplay_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    scenario_id TEXT NOT NULL,
                    scenario_title TEXT NOT NULL,
                    ai_role TEXT NOT NULL DEFAULT '',
                    user_role TEXT NOT NULL DEFAULT '',
                    cefr TEXT NOT NULL DEFAULT 'B1',
                    mission_words_json TEXT NOT NULL DEFAULT '[]',
                    used_word_ids_json TEXT NOT NULL DEFAULT '[]',
                    messages_json TEXT NOT NULL DEFAULT '[]',
                    xp_earned INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_roleplay_prof ON roleplay_sessions(profile_id, updated_at DESC);

                CREATE TABLE IF NOT EXISTS placement_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    overall_cefr TEXT NOT NULL,
                    vocab_cefr TEXT NOT NULL,
                    grammar_cefr TEXT NOT NULL,
                    listening_cefr TEXT NOT NULL,
                    estimated_vocab_size INTEGER NOT NULL DEFAULT 1000,
                    overall_pct INTEGER NOT NULL DEFAULT 0,
                    vocab_pct INTEGER NOT NULL DEFAULT 0,
                    grammar_pct INTEGER NOT NULL DEFAULT 0,
                    listening_pct INTEGER NOT NULL DEFAULT 0,
                    weakest_skill TEXT NOT NULL DEFAULT 'vocab',
                    recommendation_uk TEXT NOT NULL DEFAULT '',
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    total_count INTEGER NOT NULL DEFAULT 18,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_placement_prof ON placement_results(profile_id, id DESC);
                """
            )
            self._migrate_schema_conn(conn)

    def _migrate_schema_conn(self, conn: sqlite3.Connection) -> None:
        """Non-destructive schema migration for FSRS, voice & daily preferences."""
        def ensure_columns(table: str, cols: list[tuple[str, str]]) -> None:
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, ddl in cols:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

        ensure_columns(
            "profiles",
            [
                ("target_retention", "REAL NOT NULL DEFAULT 0.90"),
                ("daily_new_limit", "INTEGER NOT NULL DEFAULT 10"),
                ("same_day_hours", "REAL NOT NULL DEFAULT 4.0"),
                ("tts_engine", "TEXT NOT NULL DEFAULT 'auto'"),
                ("preferred_voice", "TEXT NOT NULL DEFAULT ''"),
                ("gemini_voice", "TEXT NOT NULL DEFAULT 'Aoede'"),
            ],
        )
        ensure_columns(
            "user_word_progress",
            [
                ("fsrs_stability", "REAL NOT NULL DEFAULT 0.0"),
                ("fsrs_difficulty", "REAL NOT NULL DEFAULT 5.0"),
                ("fsrs_state", "TEXT NOT NULL DEFAULT 'new'"),
                ("learning_step", "INTEGER NOT NULL DEFAULT 0"),
            ],
        )
        ensure_columns(
            "word_examples",
            [
                ("source_type", "TEXT NOT NULL DEFAULT ''"),
                ("source_video_id", "TEXT NOT NULL DEFAULT ''"),
                ("source_start_sec", "REAL"),
                ("source_end_sec", "REAL"),
                ("source_title", "TEXT NOT NULL DEFAULT ''"),
            ],
        )

    def _seed_initial_data(self) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            p_count = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            if p_count == 0:
                conn.execute(
                    """
                    INSERT INTO profiles (name, avatar, accent_color, daily_goal, theme, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    ("Гравець 1", "🦁", "#5b4ee6", 15, "light", now),
                )
                conn.execute(
                    """
                    INSERT INTO profiles (name, avatar, accent_color, daily_goal, theme, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    ("Гравець 2", "🦋", "#ec4899", 15, "light", now),
                )

            defaults = {
                "active_profile_id": "1",
                "auto_update_enabled": "true",
                "auto_install_updates": "false",
                "update_source_type": "github",
                "update_source_value": "",
                "lan_access_enabled": "false",
                "last_update_check": "",
                "installed_packs_json": "[]",
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                    (k, v),
                )

            w_count = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
            if w_count == 0:
                for item in STARTER_WORDS:
                    self._insert_word_conn(conn, item, owner_profile_id=1, is_shared=True, is_custom=False)

    def _insert_word_conn(
        self,
        conn: sqlite3.Connection,
        data: dict[str, Any],
        owner_profile_id: int = 1,
        is_shared: bool = True,
        is_custom: bool = True,
    ) -> int:
        now = utc_now_iso()
        word_text = data["word"].strip()
        word_lower = word_text.lower()
        cur = conn.execute(
            """
            INSERT INTO words (
                word, word_lower, translation, alt_translations_json, phonetic, audio_url,
                part_of_speech, cefr, category, spelling_variants_json, definition_en,
                notes, is_shared, owner_profile_id, is_custom, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                word_text,
                word_lower,
                data.get("translation", "").strip(),
                json.dumps(data.get("alt_translations", []), ensure_ascii=False),
                data.get("phonetic", "").strip(),
                data.get("audio_url", "").strip(),
                data.get("part_of_speech", "").strip(),
                data.get("cefr", "B1").strip() or "B1",
                data.get("category", "Мій словник").strip() or "Мій словник",
                json.dumps(data.get("spelling_variants", []), ensure_ascii=False),
                data.get("definition_en", "").strip(),
                data.get("notes", "").strip(),
                1 if is_shared else 0,
                int(owner_profile_id),
                1 if is_custom else 0,
                now,
                now,
            ),
        )
        word_id = int(cur.lastrowid)
        examples = data.get("examples", [])[:3]
        for idx, ex in enumerate(examples):
            en = (ex.get("en") or ex.get("sentence_en") or "").strip()
            uk = (ex.get("uk") or ex.get("sentence_uk") or "").strip()
            if en:
                conn.execute(
                    """
                    INSERT INTO word_examples (
                        word_id, position, sentence_en, sentence_uk,
                        source_type, source_video_id, source_start_sec, source_end_sec, source_title
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        word_id,
                        idx,
                        en,
                        uk,
                        str(ex.get("source_type") or "").strip(),
                        str(ex.get("source_video_id") or "").strip(),
                        float(ex["source_start_sec"]) if ex.get("source_start_sec") is not None else None,
                        float(ex["source_end_sec"]) if ex.get("source_end_sec") is not None else None,
                        str(ex.get("source_title") or "").strip()[:140],
                    ),
                )
        return word_id

    # ---------------- App Settings ----------------

    def get_app_settings(self) -> dict[str, str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
            return {r["key"]: r["value"] for r in rows}

    def set_app_setting(self, key: str, value: Any) -> None:
        if isinstance(value, bool):
            sval = "true" if value else "false"
        elif isinstance(value, (dict, list)):
            sval = json.dumps(value, ensure_ascii=False)
        else:
            sval = str(value)
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, sval),
            )

    # ---------------- AI Response Cache ----------------

    def get_ai_cache(self, cache_key: str, max_age_days: int = 0) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json, created_at FROM ai_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            if max_age_days > 0 and row["created_at"]:
                try:
                    created_dt = datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                    if (datetime.now(timezone.utc) - created_dt) > timedelta(days=max_age_days):
                        return None
                except ValueError:
                    pass
            try:
                data = json.loads(row["payload_json"])
                return data if isinstance(data, dict) else None
            except Exception:
                return None

    def set_ai_cache(self, cache_key: str, namespace: str, payload: dict[str, Any]) -> None:
        now = utc_now_iso()
        raw = json.dumps(payload, ensure_ascii=False)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_cache (cache_key, namespace, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    namespace = excluded.namespace,
                    payload_json = excluded.payload_json,
                    created_at = excluded.created_at
                """,
                (cache_key, namespace or "", raw, now),
            )

    # ---------------- Profiles ----------------

    def _hydrate_profile(self, row: sqlite3.Row, conn: sqlite3.Connection) -> dict[str, Any]:
        p = dict(row)
        p["sound_enabled"] = bool(p["sound_enabled"])
        try:
            p["settings"] = json.loads(p.pop("settings_json", "{}") or "{}")
        except Exception:
            p["settings"] = {}
        # Check if streak expired (older than yesterday)
        today = date.today()
        last_str = p.get("last_study_date")
        if last_str:
            try:
                last_d = date.fromisoformat(last_str)
                if (today - last_d).days > 1:
                    p["streak_days"] = 0
            except ValueError:
                pass
        p["level_info"] = calc_level_info(p["xp"])
        today_row = conn.execute(
            "SELECT * FROM daily_activity WHERE profile_id = ? AND study_date = ?",
            (p["id"], local_today_str()),
        ).fetchone()
        p["today"] = dict(today_row) if today_row else {
            "reviews_count": 0,
            "correct_count": 0,
            "new_words_learned": 0,
            "words_added": 0,
            "xp_earned": 0,
            "study_seconds": 0,
            "sessions_completed": 0,
        }
        return p

    def list_profiles(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM profiles ORDER BY id ASC").fetchall()
            return [self._hydrate_profile(r, conn) for r in rows]

    def get_profile(self, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            return self._hydrate_profile(row, conn) if row else None

    def get_active_profile_id(self) -> int:
        settings = self.get_app_settings()
        try:
            pid = int(settings.get("active_profile_id", "1"))
        except ValueError:
            pid = 1
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM profiles WHERE id = ?", (pid,)).fetchone()
            if row:
                return int(row["id"])
            first = conn.execute("SELECT id FROM profiles ORDER BY id ASC LIMIT 1").fetchone()
            return int(first["id"]) if first else 1

    def create_profile(self, name: str, avatar: str = "🦊", accent_color: str = "#10b981", daily_goal: int = 15) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO profiles (name, avatar, accent_color, daily_goal, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name.strip() or "Новий гравець", avatar.strip() or "🦊", accent_color or "#10b981", max(5, int(daily_goal)), now),
            )
            pid = int(cur.lastrowid)
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (pid,)).fetchone()
            return self._hydrate_profile(row, conn)

    def update_profile(self, profile_id: int, updates: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "name", "avatar", "accent_color", "daily_goal", "voice_accent",
            "speech_rate", "sound_enabled", "theme",
            "target_retention", "daily_new_limit", "same_day_hours",
            "tts_engine", "preferred_voice", "gemini_voice",
        }
        fields = []
        values = []
        for k, v in updates.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                if k == "sound_enabled":
                    values.append(1 if v else 0)
                elif k == "daily_goal":
                    values.append(max(5, min(200, int(v))))
                elif k == "speech_rate":
                    values.append(max(0.5, min(1.5, float(v))))
                elif k == "target_retention":
                    values.append(round(max(0.80, min(0.97, float(v))), 2))
                elif k == "daily_new_limit":
                    values.append(max(3, min(50, int(v))))
                elif k == "same_day_hours":
                    values.append(round(max(1.0, min(12.0, float(v))), 1))
                elif k == "tts_engine":
                    val = str(v or "auto").strip().lower()
                    values.append(val if val in ("auto", "gemini", "browser") else "auto")
                elif k in ("preferred_voice", "gemini_voice"):
                    values.append(str(v or "").strip()[:120])
                else:
                    values.append(v)
        if "settings" in updates and isinstance(updates["settings"], dict):
            fields.append("settings_json = ?")
            values.append(json.dumps(updates["settings"], ensure_ascii=False))
        if not fields:
            return self.get_profile(profile_id)
        values.append(profile_id)
        with self.connect() as conn:
            conn.execute(f"UPDATE profiles SET {', '.join(fields)} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            return self._hydrate_profile(row, conn) if row else None

    def delete_profile(self, profile_id: int) -> bool:
        with self.connect() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            if cnt <= 1:
                return False
            conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
            active = self.get_active_profile_id()
            if active == profile_id:
                first = conn.execute("SELECT id FROM profiles ORDER BY id ASC LIMIT 1").fetchone()
                if first:
                    conn.execute(
                        "INSERT INTO app_settings (key, value) VALUES ('active_profile_id', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (str(first["id"]),),
                    )
            return True

    # ---------------- Words & Examples ----------------

    def _attach_examples(self, conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        if not rows:
            return []
        ids = [int(r["id"]) for r in rows]
        placeholders = ",".join("?" for _ in ids)
        ex_rows = conn.execute(
            f"SELECT * FROM word_examples WHERE word_id IN ({placeholders}) ORDER BY word_id, position ASC",
            ids,
        ).fetchall()
        ex_map: dict[int, list[dict[str, Any]]] = {}
        for er in ex_rows:
            ex_obj: dict[str, Any] = {
                "id": er["id"],
                "position": er["position"],
                "en": er["sentence_en"],
                "uk": er["sentence_uk"],
                "source_type": er["source_type"] or "",
                "source_video_id": er["source_video_id"] or "",
                "source_start_sec": er["source_start_sec"],
                "source_end_sec": er["source_end_sec"],
                "source_title": er["source_title"] or "",
            }
            ex_map.setdefault(int(er["word_id"]), []).append(ex_obj)

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        out = []
        for r in rows:
            d = dict(r)
            d["alt_translations"] = json.loads(d.pop("alt_translations_json", "[]") or "[]")
            d["spelling_variants"] = json.loads(d.pop("spelling_variants_json", "[]") or "[]")
            d["is_shared"] = bool(d["is_shared"])
            d["is_custom"] = bool(d["is_custom"])
            d["is_favorite"] = bool(d.get("is_favorite", 0))
            d["mastery_level"] = int(d.get("mastery_level") or 0)
            d["ease_factor"] = float(d.get("ease_factor") or 2.5)
            d["interval_days"] = float(d.get("interval_days") or 0.0)
            d["repetitions"] = int(d.get("repetitions") or 0)
            d["lapses"] = int(d.get("lapses") or 0)
            d["streak_correct"] = int(d.get("streak_correct") or 0)
            d["total_correct"] = int(d.get("total_correct") or 0)
            d["total_wrong"] = int(d.get("total_wrong") or 0)
            d["avg_response_ms"] = int(d.get("avg_response_ms") or 0)
            d["last_example_index"] = int(d["last_example_index"]) if d.get("last_example_index") is not None else -1
            d["fsrs_stability"] = float(d.get("fsrs_stability") or 0.0)
            d["fsrs_difficulty"] = float(d.get("fsrs_difficulty") or 5.0)
            d["fsrs_state"] = str(d.get("fsrs_state") or ("new" if d["mastery_level"] == 0 else "review"))
            d["learning_step"] = int(d.get("learning_step") or 0)

            # Live FSRS Retrievability (0..100%) using power-law forgetting curve: R(t,S) = (1 + (19/81)*t/S)^(-0.5)
            retr_pct = None
            last_rev = d.get("last_reviewed_at")
            if last_rev and d["mastery_level"] > 0:
                try:
                    last_dt = datetime.strptime(last_rev, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                    elapsed_days = max(0.0, (now_dt - last_dt).total_seconds() / 86400.0)
                    stab = d["fsrs_stability"] if d["fsrs_stability"] > 0.05 else max(0.25, d["interval_days"] or 0.35)
                    r_val = (1.0 + (19.0 / 81.0) * (elapsed_days / stab)) ** (-0.5)
                    retr_pct = int(round(max(0.0, min(1.0, r_val)) * 100))
                except ValueError:
                    retr_pct = None
            d["retrievability"] = retr_pct

            nrev = d.get("next_review_at")
            d["is_due"] = bool(nrev and nrev <= now_iso and d["mastery_level"] > 0)
            d["examples"] = ex_map.get(int(d["id"]), [])
            out.append(d)
        return out

    def list_words(
        self,
        profile_id: int,
        search: str = "",
        stage: str = "all",
        category: str = "",
        cefr: str = "",
        scope: str = "all",
        sort: str = "recent",
    ) -> list[dict[str, Any]]:
        now_iso = utc_now_iso()
        where = ["(w.is_shared = 1 OR w.owner_profile_id = ?)"]
        params: list[Any] = [profile_id]

        if search.strip():
            q = f"%{search.strip().lower()}%"
            where.append("(w.word_lower LIKE ? OR LOWER(w.translation) LIKE ? OR LOWER(w.category) LIKE ?)")
            params.extend([q, q, q])
        if category.strip():
            where.append("w.category = ?")
            params.append(category.strip())
        if cefr.strip():
            where.append("w.cefr = ?")
            params.append(cefr.strip())
        if scope == "shared":
            where.append("w.is_shared = 1")
        elif scope == "personal":
            where.append("w.is_shared = 0 AND w.owner_profile_id = ?")
            params.append(profile_id)
        elif scope == "favorites":
            where.append("COALESCE(p.is_favorite, 0) = 1")

        if stage == "new":
            where.append("COALESCE(p.mastery_level, 0) = 0")
        elif stage == "learning":
            where.append("COALESCE(p.mastery_level, 0) BETWEEN 1 AND 2")
        elif stage == "practiced":
            where.append("COALESCE(p.mastery_level, 0) BETWEEN 3 AND 4")
        elif stage == "mastered":
            where.append("COALESCE(p.mastery_level, 0) >= 5")
        elif stage == "due":
            where.append("COALESCE(p.mastery_level, 0) > 0 AND p.next_review_at IS NOT NULL AND p.next_review_at <= ?")
            params.append(now_iso)
        elif stage == "weak":
            where.append("(COALESCE(p.lapses, 0) > 0 OR COALESCE(p.total_wrong, 0) > COALESCE(p.total_correct, 0))")

        order_map = {
            "recent": "w.id DESC",
            "alpha": "w.word_lower ASC",
            "mastery_desc": "COALESCE(p.mastery_level, 0) DESC, w.word_lower ASC",
            "mastery_asc": "COALESCE(p.mastery_level, 0) ASC, w.id DESC",
            "due": "CASE WHEN p.next_review_at IS NULL THEN 1 ELSE 0 END, p.next_review_at ASC",
            "weak": "COALESCE(p.lapses, 0) DESC, COALESCE(p.total_wrong, 0) DESC",
        }
        order_sql = order_map.get(sort, "w.id DESC")

        sql = f"""
            SELECT w.*,
                   COALESCE(p.mastery_level, 0) AS mastery_level,
                   COALESCE(p.ease_factor, 2.5) AS ease_factor,
                   COALESCE(p.interval_days, 0.0) AS interval_days,
                   COALESCE(p.repetitions, 0) AS repetitions,
                   COALESCE(p.lapses, 0) AS lapses,
                   COALESCE(p.streak_correct, 0) AS streak_correct,
                   COALESCE(p.total_correct, 0) AS total_correct,
                   COALESCE(p.total_wrong, 0) AS total_wrong,
                   COALESCE(p.avg_response_ms, 0) AS avg_response_ms,
                   COALESCE(p.last_example_index, -1) AS last_example_index,
                   COALESCE(p.fsrs_stability, 0.0) AS fsrs_stability,
                   COALESCE(p.fsrs_difficulty, 5.0) AS fsrs_difficulty,
                   COALESCE(p.fsrs_state, 'new') AS fsrs_state,
                   COALESCE(p.learning_step, 0) AS learning_step,
                   p.next_review_at,
                   p.last_reviewed_at,
                   COALESCE(p.is_favorite, 0) AS is_favorite,
                   owner.name AS owner_name,
                   owner.avatar AS owner_avatar
            FROM words w
            LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.profile_id = ?
            LEFT JOIN profiles owner ON owner.id = w.owner_profile_id
            WHERE {' AND '.join(where)}
            ORDER BY {order_sql}
        """
        with self.connect() as conn:
            rows = conn.execute(sql, [profile_id] + params).fetchall()
            return self._attach_examples(conn, rows)

    def get_word(self, word_id: int, profile_id: int) -> dict[str, Any] | None:
        sql = """
            SELECT w.*,
                   COALESCE(p.mastery_level, 0) AS mastery_level,
                   COALESCE(p.ease_factor, 2.5) AS ease_factor,
                   COALESCE(p.interval_days, 0.0) AS interval_days,
                   COALESCE(p.repetitions, 0) AS repetitions,
                   COALESCE(p.lapses, 0) AS lapses,
                   COALESCE(p.streak_correct, 0) AS streak_correct,
                   COALESCE(p.total_correct, 0) AS total_correct,
                   COALESCE(p.total_wrong, 0) AS total_wrong,
                   COALESCE(p.avg_response_ms, 0) AS avg_response_ms,
                   COALESCE(p.last_example_index, -1) AS last_example_index,
                   COALESCE(p.fsrs_stability, 0.0) AS fsrs_stability,
                   COALESCE(p.fsrs_difficulty, 5.0) AS fsrs_difficulty,
                   COALESCE(p.fsrs_state, 'new') AS fsrs_state,
                   COALESCE(p.learning_step, 0) AS learning_step,
                   p.next_review_at,
                   p.last_reviewed_at,
                   COALESCE(p.is_favorite, 0) AS is_favorite,
                   owner.name AS owner_name,
                   owner.avatar AS owner_avatar
            FROM words w
            LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.profile_id = ?
            LEFT JOIN profiles owner ON owner.id = w.owner_profile_id
            WHERE w.id = ?
        """
        with self.connect() as conn:
            row = conn.execute(sql, (profile_id, word_id)).fetchone()
            if not row:
                return None
            return self._attach_examples(conn, [row])[0]

    def find_word_by_text(self, word: str, profile_id: int) -> dict[str, Any] | None:
        w = word.strip().lower()
        if not w:
            return None
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM words WHERE word_lower = ? AND (is_shared = 1 OR owner_profile_id = ?) LIMIT 1",
                (w, profile_id),
            ).fetchone()
            if not row:
                return None
        return self.get_word(int(row["id"]), profile_id)

    def add_word(self, profile_id: int, data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Add a word. Returns (word_dict, created_new). Avoids duplicates for same profile."""
        existing = self.find_word_by_text(data.get("word", ""), profile_id)
        if existing:
            return existing, False
        is_shared = bool(data.get("is_shared", True))
        with self.connect() as conn:
            wid = self._insert_word_conn(conn, data, owner_profile_id=profile_id, is_shared=is_shared, is_custom=True)
            # Track daily words_added & award small XP
            today = local_today_str()
            conn.execute(
                """
                INSERT INTO daily_activity (profile_id, study_date, words_added, xp_earned)
                VALUES (?, ?, 1, 10)
                ON CONFLICT(profile_id, study_date) DO UPDATE SET
                    words_added = words_added + 1,
                    xp_earned = xp_earned + 10
                """,
                (profile_id, today),
            )
            conn.execute("UPDATE profiles SET xp = xp + 10, sparks = sparks + 5 WHERE id = ?", (profile_id,))
            self._record_reward_conn(
                conn,
                profile_id=profile_id,
                activity_type="words_add",
                units=1.0,
                note=f"Додано слово: {(data.get('word') or '').strip()}",
            )
        self.evaluate_achievements(profile_id)
        word_obj = self.get_word(wid, profile_id)
        return word_obj, True  # type: ignore[return-value]

    def update_word(self, word_id: int, profile_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM words WHERE id = ?", (word_id,)).fetchone()
            if not row:
                return None
            fields = ["updated_at = ?"]
            vals: list[Any] = [now]
            str_map = ["word", "translation", "phonetic", "audio_url", "part_of_speech", "cefr", "category", "definition_en", "notes"]
            for f in str_map:
                if f in data:
                    val = str(data[f]).strip()
                    fields.append(f"{f} = ?")
                    vals.append(val)
                    if f == "word":
                        fields.append("word_lower = ?")
                        vals.append(val.lower())
            if "alt_translations" in data:
                fields.append("alt_translations_json = ?")
                vals.append(json.dumps(data["alt_translations"], ensure_ascii=False))
            if "spelling_variants" in data:
                fields.append("spelling_variants_json = ?")
                vals.append(json.dumps(data["spelling_variants"], ensure_ascii=False))
            if "is_shared" in data:
                fields.append("is_shared = ?")
                vals.append(1 if data["is_shared"] else 0)
            vals.append(word_id)
            conn.execute(f"UPDATE words SET {', '.join(fields)} WHERE id = ?", vals)

            if "examples" in data and isinstance(data["examples"], list):
                old_meta_by_pos: dict[int, dict[str, Any]] = {}
                for old_r in conn.execute(
                    "SELECT position, source_type, source_video_id, source_start_sec, source_end_sec, source_title FROM word_examples WHERE word_id = ?",
                    (word_id,),
                ).fetchall():
                    old_meta_by_pos[int(old_r["position"])] = dict(old_r)
                conn.execute("DELETE FROM word_examples WHERE word_id = ?", (word_id,))
                for idx, ex in enumerate(data["examples"][:3]):
                    en = (ex.get("en") or ex.get("sentence_en") or "").strip()
                    uk = (ex.get("uk") or ex.get("sentence_uk") or "").strip()
                    if en:
                        prev = old_meta_by_pos.get(idx, {})
                        s_type = str(ex.get("source_type") if "source_type" in ex else (prev.get("source_type") or "")).strip()
                        s_vid = str(ex.get("source_video_id") if "source_video_id" in ex else (prev.get("source_video_id") or "")).strip()
                        s_start = ex.get("source_start_sec") if "source_start_sec" in ex else prev.get("source_start_sec")
                        s_end = ex.get("source_end_sec") if "source_end_sec" in ex else prev.get("source_end_sec")
                        s_title = str(ex.get("source_title") if "source_title" in ex else (prev.get("source_title") or "")).strip()[:140]
                        conn.execute(
                            """
                            INSERT INTO word_examples (
                                word_id, position, sentence_en, sentence_uk,
                                source_type, source_video_id, source_start_sec, source_end_sec, source_title
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                word_id,
                                idx,
                                en,
                                uk,
                                s_type,
                                s_vid,
                                float(s_start) if s_start is not None else None,
                                float(s_end) if s_end is not None else None,
                                s_title,
                            ),
                        )

            if "is_favorite" in data:
                fav = 1 if data["is_favorite"] else 0
                conn.execute(
                    """
                    INSERT INTO user_word_progress (profile_id, word_id, is_favorite)
                    VALUES (?, ?, ?)
                    ON CONFLICT(profile_id, word_id) DO UPDATE SET is_favorite = excluded.is_favorite
                    """,
                    (profile_id, word_id, fav),
                )
        return self.get_word(word_id, profile_id)

    def delete_word(self, word_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM words WHERE id = ?", (word_id,))
            return cur.rowcount > 0

    def get_categories(self, profile_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT w.category,
                       COUNT(*) AS total,
                       SUM(CASE WHEN COALESCE(p.mastery_level, 0) >= 5 THEN 1 ELSE 0 END) AS mastered
                FROM words w
                LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.profile_id = ?
                WHERE w.is_shared = 1 OR w.owner_profile_id = ?
                GROUP BY w.category
                ORDER BY total DESC, w.category ASC
                """,
                (profile_id, profile_id),
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------------- Themed Packs ----------------

    def list_packs(self, profile_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            existing = {
                r["word_lower"]
                for r in conn.execute(
                    "SELECT word_lower FROM words WHERE is_shared = 1 OR owner_profile_id = ?",
                    (profile_id,),
                ).fetchall()
            }
        packs = []
        for pid, pack in THEMED_PACKS.items():
            total = len(pack["words"])
            already = sum(1 for w in pack["words"] if w["word"].lower() in existing)
            packs.append(
                {
                    "id": pid,
                    "title": pack["title"],
                    "description": pack["description"],
                    "cefr": pack["cefr"],
                    "icon": pack["icon"],
                    "word_count": total,
                    "installed_count": already,
                    "is_installed": already >= total,
                    "preview_words": [w["word"] for w in pack["words"][:5]],
                }
            )
        return packs

    def install_pack(self, pack_id: str, profile_id: int, is_shared: bool = True) -> dict[str, Any]:
        pack = THEMED_PACKS.get(pack_id)
        if not pack:
            return {"error": "Pack not found", "added": 0}
        added = 0
        skipped = 0
        with self.connect() as conn:
            existing = {
                r["word_lower"]
                for r in conn.execute(
                    "SELECT word_lower FROM words WHERE is_shared = 1 OR owner_profile_id = ?",
                    (profile_id,),
                ).fetchall()
            }
            for item in pack["words"]:
                if item["word"].lower() in existing:
                    skipped += 1
                    continue
                self._insert_word_conn(conn, item, owner_profile_id=profile_id, is_shared=is_shared, is_custom=False)
                existing.add(item["word"].lower())
                added += 1
        return {"pack_id": pack_id, "title": pack["title"], "added": added, "skipped": skipped}

    # ---------------- Progress, Reviews, Sessions & Streaks ----------------

    def record_review_and_update_progress(
        self,
        profile_id: int,
        word_id: int,
        game_mode: str,
        is_correct: bool,
        response_ms: int,
        hint_used: bool,
        xp_earned: int,
        new_srs: dict[str, Any],
        example_index: int | None = None,
        session_id: int | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        today = local_today_str()
        with self.connect() as conn:
            prev = conn.execute(
                "SELECT * FROM user_word_progress WHERE profile_id = ? AND word_id = ?",
                (profile_id, word_id),
            ).fetchone()
            prev_mastery = int(prev["mastery_level"]) if prev else 0
            was_new = prev_mastery == 0 and new_srs["mastery_level"] > 0

            last_ex = example_index if example_index is not None else (int(prev["last_example_index"]) if prev else -1)

            conn.execute(
                """
                INSERT INTO user_word_progress (
                    profile_id, word_id, mastery_level, ease_factor, interval_days,
                    repetitions, lapses, streak_correct, total_correct, total_wrong,
                    avg_response_ms, last_example_index,
                    fsrs_stability, fsrs_difficulty, fsrs_state, learning_step,
                    next_review_at, last_reviewed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, word_id) DO UPDATE SET
                    mastery_level = excluded.mastery_level,
                    ease_factor = excluded.ease_factor,
                    interval_days = excluded.interval_days,
                    repetitions = excluded.repetitions,
                    lapses = excluded.lapses,
                    streak_correct = excluded.streak_correct,
                    total_correct = excluded.total_correct,
                    total_wrong = excluded.total_wrong,
                    avg_response_ms = excluded.avg_response_ms,
                    last_example_index = excluded.last_example_index,
                    fsrs_stability = excluded.fsrs_stability,
                    fsrs_difficulty = excluded.fsrs_difficulty,
                    fsrs_state = excluded.fsrs_state,
                    learning_step = excluded.learning_step,
                    next_review_at = excluded.next_review_at,
                    last_reviewed_at = excluded.last_reviewed_at
                """,
                (
                    profile_id,
                    word_id,
                    new_srs["mastery_level"],
                    new_srs["ease_factor"],
                    new_srs["interval_days"],
                    new_srs["repetitions"],
                    new_srs["lapses"],
                    new_srs["streak_correct"],
                    new_srs["total_correct"],
                    new_srs["total_wrong"],
                    new_srs["avg_response_ms"],
                    last_ex,
                    float(new_srs.get("fsrs_stability", 0.0)),
                    float(new_srs.get("fsrs_difficulty", 5.0)),
                    str(new_srs.get("fsrs_state", "learning")),
                    int(new_srs.get("learning_step", 0)),
                    new_srs["next_review_at"],
                    now,
                ),
            )

            conn.execute(
                """
                INSERT INTO review_logs (
                    profile_id, word_id, session_id, game_mode, is_correct, response_ms, hint_used, xp_earned, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (profile_id, word_id, session_id, game_mode, 1 if is_correct else 0, int(response_ms), 1 if hint_used else 0, int(xp_earned), now),
            )

            conn.execute(
                """
                INSERT INTO daily_activity (profile_id, study_date, reviews_count, correct_count, new_words_learned, xp_earned)
                VALUES (?, ?, 1, ?, ?, ?)
                ON CONFLICT(profile_id, study_date) DO UPDATE SET
                    reviews_count = reviews_count + 1,
                    correct_count = correct_count + excluded.correct_count,
                    new_words_learned = new_words_learned + excluded.new_words_learned,
                    xp_earned = xp_earned + excluded.xp_earned
                """,
                (profile_id, today, 1 if is_correct else 0, 1 if was_new else 0, int(xp_earned)),
            )

            self._touch_streak_conn(conn, profile_id, today, xp_delta=int(xp_earned), sparks_delta=(3 if is_correct else 0))
            if is_correct:
                self._record_reward_conn(
                    conn,
                    profile_id=profile_id,
                    activity_type="words_study",
                    units=1.0,
                    note=f"Правильна відповідь ({game_mode})",
                )

        return {
            "leveled_up_word": new_srs["mastery_level"] > prev_mastery,
            "prev_mastery": prev_mastery,
            "new_mastery": new_srs["mastery_level"],
        }

    def _touch_streak_conn(
        self,
        conn: sqlite3.Connection,
        profile_id: int,
        today_str: str,
        xp_delta: int = 0,
        sparks_delta: int = 0,
        seconds_delta: int = 0,
    ) -> None:
        row = conn.execute(
            "SELECT streak_days, best_streak, last_study_date FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if not row:
            return
        streak = int(row["streak_days"] or 0)
        best = int(row["best_streak"] or 0)
        last_str = row["last_study_date"]
        today_d = date.fromisoformat(today_str)

        if last_str != today_str:
            if last_str:
                try:
                    diff = (today_d - date.fromisoformat(last_str)).days
                    streak = streak + 1 if diff == 1 else 1
                except ValueError:
                    streak = 1
            else:
                streak = 1
            best = max(best, streak)

        conn.execute(
            """
            UPDATE profiles SET
                streak_days = ?,
                best_streak = ?,
                last_study_date = ?,
                xp = xp + ?,
                sparks = MAX(0, sparks + ?),
                total_study_seconds = total_study_seconds + ?
            WHERE id = ?
            """,
            (streak, best, today_str, xp_delta, sparks_delta, seconds_delta, profile_id),
        )

    def spend_sparks(self, profile_id: int, amount: int) -> tuple[bool, int]:
        with self.connect() as conn:
            row = conn.execute("SELECT sparks FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            if not row or int(row["sparks"]) < amount:
                return False, int(row["sparks"]) if row else 0
            new_bal = int(row["sparks"]) - amount
            conn.execute("UPDATE profiles SET sparks = ? WHERE id = ?", (new_bal, profile_id))
            return True, new_bal

    def finish_game_session(self, profile_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        today = local_today_str()
        total_rounds = int(payload.get("total_rounds", 0))
        correct_rounds = int(payload.get("correct_rounds", 0))
        max_combo = int(payload.get("max_combo", 0))
        bonus_xp = int(payload.get("bonus_xp", 0))
        sparks_earned = int(payload.get("sparks_earned", 15))
        duration = max(1, int(payload.get("duration_seconds", 0)))
        boss_cleared = 1 if payload.get("boss_cleared") else 0
        words_practiced = int(payload.get("words_practiced", 0))
        words_leveled_up = int(payload.get("words_leveled_up", 0))
        session_xp = int(payload.get("total_xp", bonus_xp))

        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO game_sessions (
                    profile_id, session_type, total_rounds, correct_rounds, max_combo,
                    xp_earned, sparks_earned, words_practiced, words_leveled_up,
                    boss_cleared, duration_seconds, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    str(payload.get("session_type", "smart_mix")),
                    total_rounds,
                    correct_rounds,
                    max_combo,
                    session_xp,
                    sparks_earned,
                    words_practiced,
                    words_leveled_up,
                    boss_cleared,
                    duration,
                    now,
                ),
            )
            sid = int(cur.lastrowid)
            conn.execute(
                """
                INSERT INTO daily_activity (profile_id, study_date, xp_earned, study_seconds, sessions_completed)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(profile_id, study_date) DO UPDATE SET
                    xp_earned = xp_earned + excluded.xp_earned,
                    study_seconds = study_seconds + excluded.study_seconds,
                    sessions_completed = sessions_completed + 1
                """,
                (profile_id, today, bonus_xp, duration),
            )
            self._touch_streak_conn(conn, profile_id, today, xp_delta=bonus_xp, sparks_delta=sparks_earned, seconds_delta=duration)
            if total_rounds >= 4 and (correct_rounds / max(1, total_rounds)) >= 0.6:
                self._record_reward_conn(
                    conn,
                    profile_id=profile_id,
                    activity_type="words_study",
                    units=1.0,
                    raw_uah=5.0,
                    note=f"Бонус за сесію ({correct_rounds}/{total_rounds})",
                )

        newly_unlocked = self.evaluate_achievements(profile_id)
        profile = self.get_profile(profile_id)
        return {
            "session_id": sid,
            "newly_unlocked": newly_unlocked,
            "profile": profile,
        }

    # ---------------- Achievements ----------------

    def evaluate_achievements(self, profile_id: int) -> list[dict[str, Any]]:
        now = utc_now_iso()
        today = local_today_str()
        unlocked_now: list[dict[str, Any]] = []

        with self.connect() as conn:
            already = {
                r["achievement_id"]
                for r in conn.execute(
                    "SELECT achievement_id FROM profile_achievements WHERE profile_id = ?",
                    (profile_id,),
                ).fetchall()
            }
            prof = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            if not prof:
                return []

            sessions_cnt = conn.execute("SELECT COUNT(*) FROM game_sessions WHERE profile_id = ?", (profile_id,)).fetchone()[0]
            custom_words = conn.execute("SELECT COUNT(*) FROM words WHERE owner_profile_id = ? AND is_custom = 1", (profile_id,)).fetchone()[0]
            mastered_cnt = conn.execute(
                "SELECT COUNT(*) FROM user_word_progress WHERE profile_id = ? AND mastery_level >= 5",
                (profile_id,),
            ).fetchone()[0]
            perfect_sess = conn.execute(
                "SELECT COUNT(*) FROM game_sessions WHERE profile_id = ? AND total_rounds >= 6 AND correct_rounds = total_rounds",
                (profile_id,),
            ).fetchone()[0]
            max_combo = conn.execute(
                "SELECT COALESCE(MAX(max_combo), 0) FROM game_sessions WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()[0]
            boss_cnt = conn.execute(
                "SELECT COUNT(*) FROM game_sessions WHERE profile_id = ? AND boss_cleared = 1",
                (profile_id,),
            ).fetchone()[0]
            context_ok = conn.execute(
                "SELECT COUNT(*) FROM review_logs WHERE profile_id = ? AND is_correct = 1 AND game_mode IN ('cloze', 'sentence_architect')",
                (profile_id,),
            ).fetchone()[0]
            audio_ok = conn.execute(
                "SELECT COUNT(*) FROM review_logs WHERE profile_id = ? AND is_correct = 1 AND game_mode = 'audio_radar'",
                (profile_id,),
            ).fetchone()[0]
            duo_today = conn.execute(
                "SELECT COUNT(DISTINCT profile_id) FROM daily_activity WHERE study_date = ? AND reviews_count > 0",
                (today,),
            ).fetchone()[0]

            checks = {
                "first_step": sessions_cnt >= 1,
                "word_collector_5": custom_words >= 5,
                "word_collector_25": custom_words >= 25,
                "master_5": mastered_cnt >= 5,
                "master_20": mastered_cnt >= 20,
                "master_50": mastered_cnt >= 50,
                "streak_3": int(prof["best_streak"] or 0) >= 3,
                "streak_7": int(prof["best_streak"] or 0) >= 7,
                "streak_30": int(prof["best_streak"] or 0) >= 30,
                "perfect_session": perfect_sess >= 1,
                "combo_10": int(max_combo or 0) >= 10,
                "boss_slayer": boss_cnt >= 1,
                "context_pro": context_ok >= 25,
                "sonic_ear": audio_ok >= 15,
                "xp_1000": int(prof["xp"] or 0) >= 1000,
                "duo_sync": duo_today >= 2,
            }

            for adef in ACHIEVEMENT_DEFS:
                aid = adef["id"]
                if aid not in already and checks.get(aid, False):
                    conn.execute(
                        "INSERT OR IGNORE INTO profile_achievements (profile_id, achievement_id, unlocked_at) VALUES (?, ?, ?)",
                        (profile_id, aid, now),
                    )
                    conn.execute(
                        "UPDATE profiles SET xp = xp + ?, sparks = sparks + 25 WHERE id = ?",
                        (adef["xp"], profile_id),
                    )
                    unlocked_now.append(adef)
        return unlocked_now

    def list_achievements(self, profile_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT achievement_id, unlocked_at FROM profile_achievements WHERE profile_id = ?",
                (profile_id,),
            ).fetchall()
            unlocked = {r["achievement_id"]: r["unlocked_at"] for r in rows}
        return [
            {
                **adef,
                "unlocked": adef["id"] in unlocked,
                "unlocked_at": unlocked.get(adef["id"]),
            }
            for adef in ACHIEVEMENT_DEFS
        ]

    # ---------------- Rich Statistics & Duo Analytics ----------------

    def get_statistics(self, profile_id: int) -> dict[str, Any]:
        now_iso = utc_now_iso()
        today = date.today()
        today_str = today.isoformat()
        profile = self.get_profile(profile_id)
        if not profile:
            return {}

        with self.connect() as conn:
            # Mastery counts
            word_rows = conn.execute(
                """
                SELECT w.id, w.word, w.translation, w.cefr, w.category, w.phonetic,
                       COALESCE(p.mastery_level, 0) AS mastery_level,
                       COALESCE(p.total_correct, 0) AS total_correct,
                       COALESCE(p.total_wrong, 0) AS total_wrong,
                       COALESCE(p.lapses, 0) AS lapses,
                       p.next_review_at,
                       p.last_reviewed_at
                FROM words w
                LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.profile_id = ?
                WHERE w.is_shared = 1 OR w.owner_profile_id = ?
                """,
                (profile_id, profile_id),
            ).fetchall()

            total_words = len(word_rows)
            mastery_dist = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
            cefr_dist: dict[str, dict[str, int]] = {}
            due_count = 0
            weak_words = []
            mastered_recent = []

            for r in word_rows:
                ml = min(5, max(0, int(r["mastery_level"])))
                mastery_dist[ml] += 1
                lvl = (r["cefr"] or "B1").upper()
                cefr_entry = cefr_dist.setdefault(lvl, {"total": 0, "mastered": 0})
                cefr_entry["total"] += 1
                if ml >= 5:
                    cefr_entry["mastered"] += 1
                    mastered_recent.append(dict(r))
                if ml > 0 and r["next_review_at"] and r["next_review_at"] <= now_iso:
                    due_count += 1
                tc = int(r["total_correct"])
                tw = int(r["total_wrong"])
                if tw > 0 and (int(r["lapses"]) > 0 or tw / max(1, tc + tw) >= 0.3):
                    acc = round((tc / max(1, tc + tw)) * 100)
                    weak_words.append(
                        {
                            "id": r["id"],
                            "word": r["word"],
                            "translation": r["translation"],
                            "phonetic": r["phonetic"],
                            "lapses": int(r["lapses"]),
                            "total_wrong": tw,
                            "total_correct": tc,
                            "accuracy": acc,
                            "mastery_level": ml,
                        }
                    )

            weak_words.sort(key=lambda x: (-x["lapses"], x["accuracy"], -x["total_wrong"]))
            mastered_recent.sort(key=lambda x: x.get("last_reviewed_at") or "", reverse=True)

            # Overall accuracy
            rev_tot = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(is_correct), 0) AS ok, COALESCE(AVG(response_ms), 0) AS avg_ms FROM review_logs WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()
            total_reviews = int(rev_tot["cnt"] or 0)
            total_ok = int(rev_tot["ok"] or 0)
            accuracy_pct = round((total_ok / total_reviews) * 100, 1) if total_reviews else 0.0
            avg_response_ms = int(rev_tot["avg_ms"] or 0)

            # 84-day activity heatmap (12 weeks)
            start_84 = (today - timedelta(days=83)).isoformat()
            act_rows = conn.execute(
                "SELECT * FROM daily_activity WHERE profile_id = ? AND study_date >= ? ORDER BY study_date ASC",
                (profile_id, start_84),
            ).fetchall()
            act_map = {r["study_date"]: dict(r) for r in act_rows}
            heatmap = []
            for offset in range(83, -1, -1):
                d_str = (today - timedelta(days=offset)).isoformat()
                row = act_map.get(d_str)
                revs = int(row["reviews_count"]) if row else 0
                xp = int(row["xp_earned"]) if row else 0
                level = 0
                if revs >= 30:
                    level = 4
                elif revs >= 18:
                    level = 3
                elif revs >= 8:
                    level = 2
                elif revs >= 1:
                    level = 1
                heatmap.append({"date": d_str, "reviews": revs, "xp": xp, "level": level})

            # Last 30 days detailed chart (daily_14 is slice of last 14 days)
            daily_30 = []
            for offset in range(29, -1, -1):
                d_obj = today - timedelta(days=offset)
                d_str = d_obj.isoformat()
                row = act_map.get(d_str)
                revs = int(row["reviews_count"]) if row else 0
                corr = int(row["correct_count"]) if row else 0
                daily_30.append(
                    {
                        "date": d_str,
                        "label": d_obj.strftime("%d.%m"),
                        "reviews": revs,
                        "correct": corr,
                        "accuracy": round((corr / revs) * 100) if revs else 0,
                        "xp": int(row["xp_earned"]) if row else 0,
                        "new_words": int(row["new_words_learned"]) if row else 0,
                        "study_seconds": int(row["study_seconds"]) if row else 0,
                    }
                )
            daily_14 = daily_30[-14:]

            # 7-day rolling accuracy & study minutes + total sessions count
            last7 = daily_30[-7:]
            wk_revs = sum(d["reviews"] for d in last7)
            wk_corr = sum(d["correct"] for d in last7)
            weekly_accuracy_pct = round((wk_corr / wk_revs) * 100, 1) if wk_revs else accuracy_pct
            weekly_study_minutes = round(sum(d["study_seconds"] for d in last7) / 60, 1)
            total_sessions_cnt = conn.execute(
                "SELECT COUNT(*) FROM game_sessions WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()[0]

            # Performance by unified game mode
            mode_rows = conn.execute(
                """
                SELECT game_mode,
                       COUNT(*) AS total,
                       SUM(is_correct) AS correct,
                       AVG(response_ms) AS avg_ms
                FROM review_logs
                WHERE profile_id = ?
                GROUP BY game_mode
                ORDER BY total DESC
                """,
                (profile_id,),
            ).fetchall()
            game_modes = [
                {
                    "mode": r["game_mode"],
                    "total": int(r["total"]),
                    "correct": int(r["correct"] or 0),
                    "accuracy": round((int(r["correct"] or 0) / max(1, int(r["total"]))) * 100, 1),
                    "avg_ms": int(r["avg_ms"] or 0),
                }
                for r in mode_rows
            ]

            # Recent sessions
            sess_rows = conn.execute(
                "SELECT * FROM game_sessions WHERE profile_id = ? ORDER BY id DESC LIMIT 12",
                (profile_id,),
            ).fetchall()
            recent_sessions = [dict(r) for r in sess_rows]

            # Duo / All-profiles friendly leaderboard!
            all_profiles = conn.execute("SELECT * FROM profiles ORDER BY xp DESC, id ASC").fetchall()
            week_start = (today - timedelta(days=6)).isoformat()
            duo_board = []
            for pr in all_profiles:
                pid = int(pr["id"])
                wk = conn.execute(
                    "SELECT COALESCE(SUM(xp_earned), 0) AS wk_xp, COALESCE(SUM(reviews_count), 0) AS wk_rev FROM daily_activity WHERE profile_id = ? AND study_date >= ?",
                    (pid, week_start),
                ).fetchone()
                td = conn.execute(
                    "SELECT COALESCE(reviews_count, 0) AS rev, COALESCE(xp_earned, 0) AS xp FROM daily_activity WHERE profile_id = ? AND study_date = ?",
                    (pid, today_str),
                ).fetchone()
                mast = conn.execute(
                    "SELECT COUNT(*) FROM user_word_progress WHERE profile_id = ? AND mastery_level >= 5",
                    (pid,),
                ).fetchone()[0]
                pr_learned = conn.execute(
                    "SELECT COUNT(*) FROM user_word_progress WHERE profile_id = ? AND mastery_level >= 1",
                    (pid,),
                ).fetchone()[0]
                pr_total_w = conn.execute(
                    "SELECT COUNT(*) FROM words WHERE is_shared = 1 OR owner_profile_id = ?",
                    (pid,),
                ).fetchone()[0]
                pr_streak = int(pr["streak_days"] or 0)
                if pr["last_study_date"]:
                    try:
                        if (today - date.fromisoformat(pr["last_study_date"])).days > 1:
                            pr_streak = 0
                    except ValueError:
                        pass
                duo_board.append(
                    {
                        "id": pid,
                        "name": pr["name"],
                        "avatar": pr["avatar"],
                        "accent_color": pr["accent_color"],
                        "xp": int(pr["xp"] or 0),
                        "level": calc_level_info(int(pr["xp"] or 0))["level"],
                        "rank": calc_level_info(int(pr["xp"] or 0))["rank"],
                        "streak_days": pr_streak,
                        "mastered": int(mast),
                        "learned_words": int(pr_learned),
                        "total_words": int(pr_total_w),
                        "weekly_xp": int(wk["wk_xp"] or 0),
                        "weekly_reviews": int(wk["wk_rev"] or 0),
                        "today_reviews": int(td["rev"]) if td else 0,
                        "daily_goal": int(pr["daily_goal"] or 15),
                        "is_current": pid == profile_id,
                    }
                )

            # Word of the Day (deterministic per day)
            wotd = None
            if word_rows:
                idx = int(today.strftime("%Y%m%d")) % len(word_rows)
                wotd_id = int(word_rows[idx]["id"])
                wotd_row = conn.execute(
                    """
                    SELECT w.*, COALESCE(p.mastery_level, 0) AS mastery_level,
                           COALESCE(p.ease_factor, 2.5) AS ease_factor,
                           COALESCE(p.interval_days, 0.0) AS interval_days,
                           COALESCE(p.repetitions, 0) AS repetitions,
                           COALESCE(p.lapses, 0) AS lapses,
                           COALESCE(p.streak_correct, 0) AS streak_correct,
                           COALESCE(p.total_correct, 0) AS total_correct,
                           COALESCE(p.total_wrong, 0) AS total_wrong,
                           COALESCE(p.avg_response_ms, 0) AS avg_response_ms,
                           COALESCE(p.last_example_index, -1) AS last_example_index,
                           p.next_review_at, p.last_reviewed_at,
                           COALESCE(p.is_favorite, 0) AS is_favorite
                    FROM words w
                    LEFT JOIN user_word_progress p ON p.word_id = w.id AND p.profile_id = ?
                    WHERE w.id = ?
                    """,
                    (profile_id, wotd_id),
                ).fetchone()
                if wotd_row:
                    wotd = self._attach_examples(conn, [wotd_row])[0]

        learned_words = total_words - mastery_dist[0]
        mastered_words = mastery_dist[5]

        return {
            "profile": profile,
            "summary": {
                "total_words": total_words,
                "new_words": mastery_dist[0],
                "learning_words": mastery_dist[1] + mastery_dist[2],
                "practiced_words": mastery_dist[3] + mastery_dist[4],
                "mastered_words": mastered_words,
                "learned_words": learned_words,
                "due_count": due_count,
                "total_reviews": total_reviews,
                "total_sessions": int(total_sessions_cnt or 0),
                "accuracy_pct": accuracy_pct,
                "weekly_accuracy_pct": weekly_accuracy_pct,
                "avg_response_ms": avg_response_ms,
                "total_study_minutes": round(int(profile["total_study_seconds"] or 0) / 60, 1),
                "weekly_study_minutes": weekly_study_minutes,
            },
            "mastery_distribution": [
                {"level": 0, "label": "Нові", "count": mastery_dist[0], "color": "#5b4ee6"},
                {"level": 1, "label": "Початок", "count": mastery_dist[1], "color": "#8b80f9"},
                {"level": 2, "label": "Знайомі", "count": mastery_dist[2], "color": "#cbd5e1"},
                {"level": 3, "label": "Закріплення", "count": mastery_dist[3], "color": "#94a3b8"},
                {"level": 4, "label": "Впевнені", "count": mastery_dist[4], "color": "#6ee7b7"},
                {"level": 5, "label": "Засвоєні", "count": mastery_dist[5], "color": "#10b981"},
            ],
            "cefr_distribution": [
                {"cefr": lvl, **cefr_dist.get(lvl, {"total": 0, "mastered": 0})}
                for lvl in ["A1", "A2", "B1", "B2", "C1", "C2"]
                if cefr_dist.get(lvl, {}).get("total", 0) > 0
            ],
            "heatmap": heatmap,
            "daily_14": daily_14,
            "daily_30": daily_30,
            "game_modes": game_modes,
            "weak_words": weak_words[:10],
            "mastered_recent": [
                {"id": r["id"], "word": r["word"], "translation": r["translation"], "cefr": r["cefr"]}
                for r in mastered_recent[:8]
            ],
            "recent_sessions": recent_sessions,
            "duo_leaderboard": duo_board,
            "word_of_the_day": wotd,
            "achievements": self.list_achievements(profile_id),
            "activity_rewards": self.get_activity_rewards_summary(profile_id),
        }

    # ---------------- Active (Paused / Resumable) Game Sessions ----------------

    def get_active_game(self, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT state_json, updated_at FROM active_game_sessions WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()
            if not row:
                return None
            try:
                state = json.loads(row["state_json"])
                if isinstance(state, dict):
                    state["saved_at"] = row["updated_at"]
                    return state
            except Exception:
                return None
        return None

    def save_active_game(self, profile_id: int, state: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO active_game_sessions (profile_id, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (profile_id, json.dumps(state, ensure_ascii=False), now),
            )

    def clear_active_game(self, profile_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM active_game_sessions WHERE profile_id = ?", (profile_id,))

    # ---------------- Active (Paused / Resumable) Grammar Sessions ----------------

    def get_active_grammar(self, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT state_json, updated_at FROM active_grammar_sessions WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()
            if not row:
                return None
            try:
                state = json.loads(row["state_json"])
                if isinstance(state, dict):
                    state["saved_at"] = row["updated_at"]
                    return state
            except Exception:
                return None
        return None

    def save_active_grammar(self, profile_id: int, state: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO active_grammar_sessions (profile_id, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (profile_id, json.dumps(state, ensure_ascii=False), now),
            )

    def clear_active_grammar(self, profile_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM active_grammar_sessions WHERE profile_id = ?", (profile_id,))

    # ---------------- Lookup Cache ----------------

    def get_cache(self, key: str, max_age_days: int = 30) -> Any | None:
        with self.connect() as conn:
            row = conn.execute("SELECT payload_json, updated_at FROM lookup_cache WHERE cache_key = ?", (key,)).fetchone()
            if not row:
                return None
            try:
                dt = datetime.strptime(row["updated_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - dt > timedelta(days=max_age_days):
                    return None
                return json.loads(row["payload_json"])
            except Exception:
                return None

    def set_cache(self, key: str, payload: Any) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO lookup_cache (cache_key, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET payload_json=excluded.payload_json, updated_at=excluded.updated_at
                """,
                (key, json.dumps(payload, ensure_ascii=False), utc_now_iso()),
            )

    # ---------------- Export / Import & Backup ----------------

    def export_vocabulary(self, profile_id: int) -> dict[str, Any]:
        words = self.list_words(profile_id)
        return {
            "app": "LexiQuest",
            "exported_at": utc_now_iso(),
            "word_count": len(words),
            "words": [
                {
                    "word": w["word"],
                    "translation": w["translation"],
                    "alt_translations": w["alt_translations"],
                    "phonetic": w["phonetic"],
                    "audio_url": w["audio_url"],
                    "part_of_speech": w["part_of_speech"],
                    "cefr": w["cefr"],
                    "category": w["category"],
                    "spelling_variants": w["spelling_variants"],
                    "definition_en": w["definition_en"],
                    "notes": w["notes"],
                    "is_shared": w["is_shared"],
                    "examples": [{"en": e["en"], "uk": e["uk"]} for e in w["examples"]],
                }
                for w in words
            ],
        }

    def import_vocabulary(self, profile_id: int, words_list: list[dict[str, Any]], is_shared: bool = True) -> dict[str, int]:
        added = 0
        skipped = 0
        for item in words_list:
            if not isinstance(item, dict) or not item.get("word") or not item.get("translation"):
                skipped += 1
                continue
            item_copy = dict(item)
            item_copy.setdefault("is_shared", is_shared)
            _, created = self.add_word(profile_id, item_copy)
            if created:
                added += 1
            else:
                skipped += 1
        return {"added": added, "skipped": skipped}

    def create_db_backup(self, tag: str = "manual") -> str:
        backups_dir = self.db_path.parent / "backups"
        backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = backups_dir / f"lexiquest_{tag}_{stamp}.db"
        with self._lock:
            shutil.copy2(self.db_path, dest)
        return str(dest)

    # ------------------------------------------------------------------
    # Books & Interactive Reader Library
    # ------------------------------------------------------------------

    def list_books(self, profile_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT b.id, b.title, b.author, b.source_type, b.source_id, b.format,
                       b.cover_url, b.language, b.total_words, b.total_chapters,
                       b.owner_profile_id, b.is_shared, b.created_at,
                       COALESCE(rp.chapter_index, 0) AS chapter_index,
                       COALESCE(rp.page_index, 0) AS page_index,
                       COALESCE(rp.scroll_pct, 0.0) AS scroll_pct,
                       COALESCE(rp.words_looked_up, 0) AS words_looked_up,
                       COALESCE(rp.words_saved, 0) AS words_saved,
                       rp.updated_at AS last_read_at
                FROM books b
                LEFT JOIN reading_progress rp
                  ON rp.book_id = b.id AND rp.profile_id = ?
                WHERE b.is_shared = 1 OR b.owner_profile_id = ?
                ORDER BY COALESCE(rp.updated_at, b.created_at) DESC
                """,
                (profile_id, profile_id),
            ).fetchall()
            result: list[dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["is_shared"] = bool(d["is_shared"])
                result.append(d)
            return result

    def get_book(self, book_id: int, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT b.*,
                       COALESCE(rp.chapter_index, 0) AS chapter_index,
                       COALESCE(rp.page_index, 0) AS page_index,
                       COALESCE(rp.scroll_pct, 0.0) AS scroll_pct,
                       COALESCE(rp.words_looked_up, 0) AS words_looked_up,
                       COALESCE(rp.words_saved, 0) AS words_saved,
                       rp.updated_at AS last_read_at
                FROM books b
                LEFT JOIN reading_progress rp
                  ON rp.book_id = b.id AND rp.profile_id = ?
                WHERE b.id = ?
                """,
                (profile_id, book_id),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["chapters"] = json.loads(d.pop("chapters_json", "[]") or "[]")
            d["is_shared"] = bool(d["is_shared"])
            return d

    def create_book(self, profile_id: int, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        now = utc_now_iso()
        source_type = (payload.get("source_type") or "upload").strip()
        source_id = str(payload.get("source_id") or "").strip()
        chapters = payload.get("chapters") or []
        with self._lock, self.connect() as conn:
            if source_id:
                existing = conn.execute(
                    "SELECT id FROM books WHERE source_type = ? AND source_id = ?",
                    (source_type, source_id),
                ).fetchone()
                if existing:
                    book = self.get_book(int(existing["id"]), profile_id)
                    return book or {"id": int(existing["id"])}, False

            cur = conn.execute(
                """
                INSERT INTO books (
                    title, author, source_type, source_id, format, cover_url,
                    language, chapters_json, total_words, total_chapters,
                    owner_profile_id, is_shared, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    (payload.get("title") or "Без назви").strip(),
                    (payload.get("author") or "").strip(),
                    source_type,
                    source_id,
                    (payload.get("format") or "txt").strip().lower(),
                    (payload.get("cover_url") or "").strip(),
                    (payload.get("language") or "en").strip(),
                    json.dumps(chapters, ensure_ascii=False),
                    int(payload.get("total_words") or 0),
                    max(1, len(chapters)),
                    profile_id,
                    1 if payload.get("is_shared", True) else 0,
                    now,
                ),
            )
            bid = int(cur.lastrowid)
        return self.get_book(bid, profile_id) or {"id": bid}, True

    def delete_book(self, book_id: int) -> bool:
        with self._lock, self.connect() as conn:
            cur = conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
            return cur.rowcount > 0

    def save_reading_progress(
        self,
        profile_id: int,
        book_id: int,
        chapter_index: int = 0,
        page_index: int = 0,
        scroll_pct: float = 0.0,
        looked_up_delta: int = 0,
        saved_delta: int = 0,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO reading_progress (
                    profile_id, book_id, chapter_index, page_index, scroll_pct,
                    words_looked_up, words_saved, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, book_id) DO UPDATE SET
                    chapter_index = excluded.chapter_index,
                    page_index = excluded.page_index,
                    scroll_pct = excluded.scroll_pct,
                    words_looked_up = reading_progress.words_looked_up + ?,
                    words_saved = reading_progress.words_saved + ?,
                    updated_at = excluded.updated_at
                """,
                (
                    profile_id,
                    book_id,
                    max(0, int(chapter_index)),
                    max(0, int(page_index)),
                    max(0.0, min(100.0, float(scroll_pct))),
                    max(0, int(looked_up_delta)),
                    max(0, int(saved_delta)),
                    now,
                    max(0, int(looked_up_delta)),
                    max(0, int(saved_delta)),
                ),
            )
            row = conn.execute(
                "SELECT * FROM reading_progress WHERE profile_id = ? AND book_id = ?",
                (profile_id, book_id),
            ).fetchone()
            return dict(row) if row else {}

    def get_known_words_map(self, profile_id: int) -> dict[str, dict[str, Any]]:
        """Lightweight map of profile's visible vocabulary for Reader & Discovery highlighting."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT w.id, w.word, w.word_lower, w.translation, w.cefr,
                       COALESCE(p.mastery_level, 0) AS mastery_level
                FROM words w
                LEFT JOIN user_word_progress p
                  ON p.word_id = w.id AND p.profile_id = ?
                WHERE w.is_shared = 1 OR w.owner_profile_id = ?
                """,
                (profile_id, profile_id),
            ).fetchall()
            out: dict[str, dict[str, Any]] = {}
            for r in rows:
                out[r["word_lower"]] = {
                    "id": int(r["id"]),
                    "word": r["word"],
                    "translation": r["translation"],
                    "cefr": r["cefr"],
                    "mastery_level": int(r["mastery_level"]),
                }
            return out

    def award_discovery_xp(self, profile_id: int, xp_amount: int) -> dict[str, Any]:
        """Awards XP from Open Trivia / Discovery without altering FSRS word progress."""
        xp_gain = max(0, min(200, int(xp_amount)))
        with self._lock, self.connect() as conn:
            if xp_gain > 0:
                conn.execute("UPDATE profiles SET xp = xp + ? WHERE id = ?", (xp_gain, profile_id))
                conn.execute(
                    """
                    INSERT INTO daily_activity (profile_id, study_date, xp_earned)
                    VALUES (?, ?, ?)
                    ON CONFLICT(profile_id, study_date) DO UPDATE SET
                        xp_earned = daily_activity.xp_earned + ?
                    """,
                    (profile_id, date.today().isoformat(), xp_gain, xp_gain),
                )
        return self.get_profile(profile_id) or {}

    # ------------------------------------------------------------------
    # Grammar Academy Progress & Spaced Review
    # ------------------------------------------------------------------

    def get_grammar_progress_map(self, profile_id: int) -> dict[str, dict[str, Any]]:
        now_iso = utc_now_iso()
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM grammar_progress WHERE profile_id = ?",
                (profile_id,),
            ).fetchall()
            out: dict[str, dict[str, Any]] = {}
            for r in rows:
                d = dict(r)
                nrev = d.get("next_review_at")
                d["is_due"] = bool(nrev and nrev <= now_iso)
                done = int(d.get("exercises_done") or 0)
                corr = int(d.get("exercises_correct") or 0)
                d["accuracy_pct"] = round((corr / done) * 100) if done > 0 else 0
                out[d["topic_id"]] = d
            return out

    def record_grammar_session(
        self,
        profile_id: int,
        topic_results: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Updates mastery & spaced review for practiced grammar topics and awards XP."""
        now = datetime.now(timezone.utc)
        now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        grouped: dict[str, list[bool]] = {}
        total_correct = 0
        total_items = 0

        for r in topic_results:
            tid = str(r.get("topic_id") or "").strip()
            if not tid:
                continue
            ok = bool(r.get("is_correct"))
            grouped.setdefault(tid, []).append(ok)
            total_items += 1
            if ok:
                total_correct += 1

        with self._lock, self.connect() as conn:
            for tid, outcomes in grouped.items():
                done_delta = len(outcomes)
                corr_delta = sum(1 for x in outcomes if x)
                acc_now = corr_delta / max(1, done_delta)
                row = conn.execute(
                    "SELECT * FROM grammar_progress WHERE profile_id = ? AND topic_id = ?",
                    (profile_id, tid),
                ).fetchone()
                prev_mastery = int(row["mastery_pct"]) if row else 0
                prev_streak = int(row["streak"]) if row else 0

                if acc_now >= 0.8:
                    new_streak = prev_streak + 1
                    new_mastery = min(100, max(prev_mastery + 22, round(acc_now * 100)))
                    interval_days = [1, 3, 7, 14, 30][min(4, new_streak - 1)]
                elif acc_now >= 0.5:
                    new_streak = max(1, prev_streak)
                    new_mastery = min(90, max(prev_mastery + 10, round(acc_now * 85)))
                    interval_days = 1
                else:
                    new_streak = 0
                    new_mastery = max(15, prev_mastery - 10)
                    interval_days = 0.25  # review again in 6 hours

                next_rev = (now + timedelta(days=interval_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
                conn.execute(
                    """
                    INSERT INTO grammar_progress (
                        profile_id, topic_id, mastery_pct, exercises_done,
                        exercises_correct, streak, last_practiced_at, next_review_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(profile_id, topic_id) DO UPDATE SET
                        mastery_pct = excluded.mastery_pct,
                        exercises_done = grammar_progress.exercises_done + excluded.exercises_done,
                        exercises_correct = grammar_progress.exercises_correct + excluded.exercises_correct,
                        streak = excluded.streak,
                        last_practiced_at = excluded.last_practiced_at,
                        next_review_at = excluded.next_review_at
                    """,
                    (profile_id, tid, new_mastery, done_delta, corr_delta, new_streak, now_iso, next_rev),
                )

        xp_earned = total_correct * 6 + (15 if total_items >= 4 and (total_correct / max(1, total_items)) >= 0.8 else 0)
        prof = self.award_discovery_xp(profile_id, xp_earned)
        reward = None
        if total_correct > 0:
            reward = self.record_reward_activity(
                profile_id=profile_id,
                activity_type="grammar",
                units=float(total_correct),
                note=f"Граматика: {total_correct}/{total_items} правильних",
            )
        return {
            "xp_earned": xp_earned,
            "total_items": total_items,
            "total_correct": total_correct,
            "accuracy_pct": round((total_correct / max(1, total_items)) * 100) if total_items else 0,
            "reward": reward,
            "profile": prof,
            "progress_map": self.get_grammar_progress_map(profile_id),
        }

    # ------------------------------------------------------------------
    # Background Word Enrichment (Non-destructive)
    # ------------------------------------------------------------------

    def enrich_word_missing_fields(
        self,
        word_id: int,
        enriched: dict[str, Any],
        replace_en_set: set[str] | None = None,
        context_en: str = "",
        context_uk: str = "",
    ) -> bool:
        """Safely fills empty metadata & upgrades temporary fallback examples in background."""
        now = utc_now_iso()
        repl_low = {s.strip().lower() for s in (replace_en_set or set()) if s}
        ctx_low = (context_en or "").strip().lower()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
            if not row:
                return False

            updates: list[str] = []
            vals: list[Any] = []

            def maybe_fill_str(col: str, key: str) -> None:
                cur_val = (row[col] or "").strip()
                new_val = str(enriched.get(key) or "").strip()
                if not cur_val and new_val:
                    updates.append(f"{col} = ?")
                    vals.append(new_val)

            maybe_fill_str("phonetic", "phonetic")
            maybe_fill_str("audio_url", "audio_url")
            maybe_fill_str("definition_en", "definition_en")
            if not (row["part_of_speech"] or "").strip() or row["part_of_speech"] == "word":
                new_pos = str(enriched.get("part_of_speech") or "").strip()
                if new_pos and new_pos != "word":
                    updates.append("part_of_speech = ?")
                    vals.append(new_pos)
            if enriched.get("cefr") and (row["cefr"] or "") in ("", "B1"):
                updates.append("cefr = ?")
                vals.append(str(enriched["cefr"]).strip())

            try:
                cur_alts = json.loads(row["alt_translations_json"] or "[]")
            except Exception:
                cur_alts = []
            if not cur_alts and enriched.get("alt_translations"):
                updates.append("alt_translations_json = ?")
                vals.append(json.dumps(enriched["alt_translations"][:6], ensure_ascii=False))

            try:
                cur_vars = json.loads(row["spelling_variants_json"] or "[]")
            except Exception:
                cur_vars = []
            if not cur_vars and enriched.get("spelling_variants"):
                updates.append("spelling_variants_json = ?")
                vals.append(json.dumps(enriched["spelling_variants"][:6], ensure_ascii=False))

            if updates:
                updates.append("updated_at = ?")
                vals.append(now)
                vals.append(word_id)
                conn.execute(f"UPDATE words SET {', '.join(updates)} WHERE id = ?", vals)

            # Upgrade temporary fallback examples & fill missing Ukrainian translation of context sentence
            cur_ex_rows = conn.execute(
                """
                SELECT id, position, sentence_en, sentence_uk,
                       source_type, source_video_id, source_start_sec, source_end_sec, source_title
                FROM word_examples WHERE word_id = ? ORDER BY position ASC
                """,
                (word_id,),
            ).fetchall()
            kept: list[dict[str, Any]] = []
            for r in cur_ex_rows:
                en = (r["sentence_en"] or "").strip()
                uk = (r["sentence_uk"] or "").strip()
                en_l = en.lower()
                if en_l in repl_low:
                    continue
                if ctx_low and en_l == ctx_low and not uk and context_uk:
                    uk = context_uk.strip()
                if en:
                    kept.append({
                        "en": en,
                        "uk": uk,
                        "source_type": r["source_type"] or "",
                        "source_video_id": r["source_video_id"] or "",
                        "source_start_sec": r["source_start_sec"],
                        "source_end_sec": r["source_end_sec"],
                        "source_title": r["source_title"] or "",
                    })

            seen_en = {e["en"].lower() for e in kept}
            for ex in (enriched.get("examples") or []):
                if len(kept) >= 3:
                    break
                en = (ex.get("en") or "").strip()
                uk = (ex.get("uk") or "").strip()
                if en and en.lower() not in seen_en:
                    kept.append({"en": en, "uk": uk})
                    seen_en.add(en.lower())

            if kept:
                conn.execute("DELETE FROM word_examples WHERE word_id = ?", (word_id,))
                for idx, ex in enumerate(kept[:3]):
                    conn.execute(
                        """
                        INSERT INTO word_examples (
                            word_id, position, sentence_en, sentence_uk,
                            source_type, source_video_id, source_start_sec, source_end_sec, source_title
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            word_id,
                            idx,
                            ex["en"],
                            ex["uk"],
                            str(ex.get("source_type") or ""),
                            str(ex.get("source_video_id") or ""),
                            ex.get("source_start_sec"),
                            ex.get("source_end_sec"),
                            str(ex.get("source_title") or ""),
                        ),
                    )
            return True

    # ------------------------------------------------------------------
    # YouTube Cinema History & Progress
    # ------------------------------------------------------------------

    def upsert_youtube_video(self, payload: dict[str, Any]) -> dict[str, Any]:
        vid = str(payload.get("video_id") or "").strip()
        now = utc_now_iso()
        cues = payload.get("cues") or []
        uk_cues = payload.get("uk_cues") or []
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO youtube_videos (
                    video_id, title, channel, duration_sec, thumbnail_url,
                    cues_json, uk_cues_json, caption_source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    title = CASE WHEN excluded.title != '' THEN excluded.title ELSE youtube_videos.title END,
                    channel = CASE WHEN excluded.channel != '' THEN excluded.channel ELSE youtube_videos.channel END,
                    duration_sec = CASE WHEN excluded.duration_sec > 0 THEN excluded.duration_sec ELSE youtube_videos.duration_sec END,
                    thumbnail_url = CASE WHEN excluded.thumbnail_url != '' THEN excluded.thumbnail_url ELSE youtube_videos.thumbnail_url END,
                    cues_json = CASE WHEN excluded.cues_json != '[]' THEN excluded.cues_json ELSE youtube_videos.cues_json END,
                    uk_cues_json = CASE WHEN excluded.uk_cues_json != '[]' THEN excluded.uk_cues_json ELSE youtube_videos.uk_cues_json END,
                    caption_source = CASE WHEN excluded.caption_source != '' THEN excluded.caption_source ELSE youtube_videos.caption_source END
                """,
                (
                    vid,
                    str(payload.get("title") or "").strip(),
                    str(payload.get("channel") or "").strip(),
                    int(payload.get("duration_sec") or 0),
                    str(payload.get("thumbnail_url") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg").strip(),
                    json.dumps(cues, ensure_ascii=False),
                    json.dumps(uk_cues, ensure_ascii=False),
                    str(payload.get("caption_source") or "").strip(),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM youtube_videos WHERE video_id = ?", (vid,)).fetchone()
        return self._row_to_yt(row) if row else {}

    def _row_to_yt(self, row: sqlite3.Row, include_cues: bool = True) -> dict[str, Any]:
        d = dict(row)
        if include_cues:
            try:
                d["cues"] = json.loads(d.pop("cues_json", "[]") or "[]")
            except Exception:
                d["cues"] = []
            try:
                d["uk_cues"] = json.loads(d.pop("uk_cues_json", "[]") or "[]")
            except Exception:
                d["uk_cues"] = []
        else:
            d.pop("cues_json", None)
            d.pop("uk_cues_json", None)
        return d

    def get_youtube_video(self, video_id: str, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT v.*,
                       COALESCE(p.current_sec, 0.0) AS current_sec,
                       COALESCE(p.words_saved, 0) AS words_saved,
                       COALESCE(p.subtitle_mode, 'peek') AS subtitle_mode,
                       p.updated_at AS last_watched_at
                FROM youtube_videos v
                LEFT JOIN youtube_progress p
                    ON p.video_id = v.video_id AND p.profile_id = ?
                WHERE v.video_id = ?
                """,
                (profile_id, video_id),
            ).fetchone()
        return self._row_to_yt(row, include_cues=True) if row else None

    def list_youtube_videos(self, profile_id: int, limit: int = 30) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT v.id, v.video_id, v.title, v.channel, v.duration_sec, v.thumbnail_url,
                       v.caption_source, v.created_at,
                       COALESCE(p.current_sec, 0.0) AS current_sec,
                       COALESCE(p.words_saved, 0) AS words_saved,
                       COALESCE(p.subtitle_mode, 'peek') AS subtitle_mode,
                       p.updated_at AS last_watched_at
                FROM youtube_videos v
                LEFT JOIN youtube_progress p
                    ON p.video_id = v.video_id AND p.profile_id = ?
                ORDER BY COALESCE(p.updated_at, v.created_at) DESC
                LIMIT ?
                """,
                (profile_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_youtube_progress(
        self,
        profile_id: int,
        video_id: str,
        current_sec: float = 0.0,
        subtitle_mode: str = "peek",
        saved_delta: int = 0,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO youtube_progress (profile_id, video_id, current_sec, words_saved, subtitle_mode, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, video_id) DO UPDATE SET
                    current_sec = CASE WHEN excluded.current_sec > 0 THEN excluded.current_sec ELSE youtube_progress.current_sec END,
                    words_saved = youtube_progress.words_saved + ?,
                    subtitle_mode = COALESCE(NULLIF(excluded.subtitle_mode, ''), youtube_progress.subtitle_mode),
                    updated_at = excluded.updated_at
                """,
                (profile_id, video_id, float(current_sec or 0.0), max(0, int(saved_delta)), subtitle_mode, now, max(0, int(saved_delta))),
            )
            row = conn.execute(
                "SELECT * FROM youtube_progress WHERE profile_id = ? AND video_id = ?",
                (profile_id, video_id),
            ).fetchone()
        return dict(row) if row else {}

    def delete_youtube_video(self, video_id: str) -> bool:
        with self.connect() as conn:
            conn.execute("DELETE FROM youtube_progress WHERE video_id = ?", (video_id,))
            cur = conn.execute("DELETE FROM youtube_videos WHERE video_id = ?", (video_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Activity Rewards Ledger ("Баланс смаколиків", в гривнях ₴)
    # ------------------------------------------------------------------

    def _record_reward_conn(
        self,
        conn: sqlite3.Connection,
        profile_id: int,
        activity_type: str,
        units: float = 1.0,
        raw_uah: float | None = None,
        note: str = "",
        study_date: str | None = None,
    ) -> dict[str, Any]:
        meta = REWARD_ACTIVITY_MAP.get(activity_type)
        if not meta:
            return {"credited_uah": 0.0, "capped": False, "today_cat_uah": 0.0, "cap_uah": 0.0}
        d_str = study_date or local_today_str()
        u = max(0.0, float(units or 0.0))
        want_uah = round(float(raw_uah) if raw_uah is not None else (u * float(meta["unit_uah"])), 2)
        cap = float(meta["daily_cap_uah"])

        row = conn.execute(
            "SELECT COALESCE(SUM(amount_uah), 0.0) AS s FROM activity_ledger WHERE profile_id = ? AND study_date = ? AND activity_type = ?",
            (profile_id, d_str, activity_type),
        ).fetchone()
        already_today = float(row["s"] or 0.0)
        remaining = max(0.0, round(cap - already_today, 2))
        credited = round(min(max(0.0, want_uah), remaining), 2)
        capped = credited < want_uah

        conn.execute(
            """
            INSERT INTO activity_ledger (profile_id, study_date, activity_type, units, amount_uah, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (profile_id, d_str, activity_type, u, credited, (note or "")[:140], utc_now_iso()),
        )
        return {
            "activity_type": activity_type,
            "credited_uah": credited,
            "capped": capped,
            "today_cat_uah": round(already_today + credited, 2),
            "cap_uah": cap,
        }

    def record_reward_activity(
        self,
        profile_id: int,
        activity_type: str,
        units: float = 1.0,
        raw_uah: float | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        with self.connect() as conn:
            res = self._record_reward_conn(
                conn,
                profile_id=profile_id,
                activity_type=activity_type,
                units=units,
                raw_uah=raw_uah,
                note=note,
            )
            bal_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN activity_type != 'redeem' THEN amount_uah ELSE 0 END), 0.0) AS earned,
                    COALESCE(SUM(CASE WHEN activity_type = 'redeem' THEN amount_uah ELSE 0 END), 0.0) AS redeemed
                FROM activity_ledger WHERE profile_id = ?
                """,
                (profile_id,),
            ).fetchone()
        bal = round(max(0.0, float(bal_row["earned"] or 0.0) - float(bal_row["redeemed"] or 0.0)), 2)
        res["balance_uah"] = bal
        return res

    def redeem_reward_balance(self, profile_id: int, amount_uah: float, note: str = "") -> dict[str, Any]:
        amt = round(float(amount_uah or 0.0), 2)
        if amt <= 0:
            raise ValueError("Сума списання має бути більшою за 0 ₴")
        with self.connect() as conn:
            bal_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN activity_type != 'redeem' THEN amount_uah ELSE 0 END), 0.0) AS earned,
                    COALESCE(SUM(CASE WHEN activity_type = 'redeem' THEN amount_uah ELSE 0 END), 0.0) AS redeemed
                FROM activity_ledger WHERE profile_id = ?
                """,
                (profile_id,),
            ).fetchone()
            current_bal = round(max(0.0, float(bal_row["earned"] or 0.0) - float(bal_row["redeemed"] or 0.0)), 2)
            if amt > current_bal + 0.001:
                raise ValueError(f"На балансі лише {current_bal:.2f} ₴ — не можна списати {amt:.2f} ₴")
            conn.execute(
                """
                INSERT INTO activity_ledger (profile_id, study_date, activity_type, units, amount_uah, note, created_at)
                VALUES (?, ?, 'redeem', 1.0, ?, ?, ?)
                """,
                (profile_id, local_today_str(), amt, (note or "Смаколики 🍬")[:140], utc_now_iso()),
            )
            new_bal = round(max(0.0, current_bal - amt), 2)
        return {"ok": True, "redeemed_uah": amt, "balance_uah": new_bal}

    def get_activity_rewards_summary(self, profile_id: int) -> dict[str, Any]:
        today = date.today()
        today_str = today.isoformat()
        start_30 = (today - timedelta(days=29)).isoformat()
        start_7 = (today - timedelta(days=6)).isoformat()
        type_ids = [a["id"] for a in REWARD_ACTIVITIES]

        with self.connect() as conn:
            totals_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN activity_type != 'redeem' THEN amount_uah ELSE 0 END), 0.0) AS earned,
                    COALESCE(SUM(CASE WHEN activity_type = 'redeem' THEN amount_uah ELSE 0 END), 0.0) AS redeemed,
                    COALESCE(SUM(CASE WHEN activity_type != 'redeem' AND study_date = ? THEN amount_uah ELSE 0 END), 0.0) AS today_earned
                FROM activity_ledger WHERE profile_id = ?
                """,
                (today_str, profile_id),
            ).fetchone()

            # Per-day & per-type breakdown for last 30 days
            d_rows = conn.execute(
                """
                SELECT study_date, activity_type,
                       COALESCE(SUM(amount_uah), 0.0) AS uah,
                       COALESCE(SUM(units), 0.0) AS units
                FROM activity_ledger
                WHERE profile_id = ? AND study_date >= ? AND activity_type != 'redeem'
                GROUP BY study_date, activity_type
                """,
                (profile_id, start_30),
            ).fetchall()

            # All-time per-type totals
            all_rows = conn.execute(
                """
                SELECT activity_type,
                       COALESCE(SUM(amount_uah), 0.0) AS uah,
                       COALESCE(SUM(units), 0.0) AS units
                FROM activity_ledger
                WHERE profile_id = ? AND activity_type != 'redeem'
                GROUP BY activity_type
                """,
                (profile_id,),
            ).fetchall()

            recent_redeems = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, study_date, amount_uah, note, created_at FROM activity_ledger WHERE profile_id = ? AND activity_type = 'redeem' ORDER BY id DESC LIMIT 12",
                    (profile_id,),
                ).fetchall()
            ]

            recent_events = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, study_date, activity_type, units, amount_uah, note, created_at FROM activity_ledger WHERE profile_id = ? AND activity_type != 'redeem' ORDER BY id DESC LIMIT 15",
                    (profile_id,),
                ).fetchall()
            ]

        day_map: dict[str, dict[str, tuple[float, float]]] = {}
        for r in d_rows:
            day_map.setdefault(r["study_date"], {})[r["activity_type"]] = (
                round(float(r["uah"] or 0.0), 2),
                round(float(r["units"] or 0.0), 2),
            )

        all_map: dict[str, tuple[float, float]] = {
            r["activity_type"]: (round(float(r["uah"] or 0.0), 2), round(float(r["units"] or 0.0), 2))
            for r in all_rows
        }

        daily_30: list[dict[str, Any]] = []
        cat_week_uah = {t: 0.0 for t in type_ids}
        cat_week_units = {t: 0.0 for t in type_ids}
        cat_month_uah = {t: 0.0 for t in type_ids}
        cat_month_units = {t: 0.0 for t in type_ids}
        cat_today_uah = {t: 0.0 for t in type_ids}

        for offset in range(29, -1, -1):
            d_obj = today - timedelta(days=offset)
            d_str = d_obj.isoformat()
            dm = day_map.get(d_str, {})
            by_type: dict[str, float] = {}
            units_by_type: dict[str, float] = {}
            day_tot = 0.0
            for t in type_ids:
                u_val, cnt_val = dm.get(t, (0.0, 0.0))
                by_type[t] = u_val
                units_by_type[t] = cnt_val
                day_tot += u_val
                cat_month_uah[t] += u_val
                cat_month_units[t] += cnt_val
                if d_str >= start_7:
                    cat_week_uah[t] += u_val
                    cat_week_units[t] += cnt_val
                if d_str == today_str:
                    cat_today_uah[t] += u_val
            daily_30.append(
                {
                    "date": d_str,
                    "label": d_obj.strftime("%d.%m"),
                    "total_uah": round(day_tot, 2),
                    "by_type": by_type,
                    "units_by_type": units_by_type,
                }
            )

        categories: list[dict[str, Any]] = []
        for meta in REWARD_ACTIVITIES:
            tid = meta["id"]
            all_u, all_cnt = all_map.get(tid, (0.0, 0.0))
            categories.append(
                {
                    **meta,
                    "today_uah": round(cat_today_uah[tid], 2),
                    "week_uah": round(cat_week_uah[tid], 2),
                    "month_uah": round(cat_month_uah[tid], 2),
                    "all_uah": round(all_u, 2),
                    "week_units": round(cat_week_units[tid], 1),
                    "month_units": round(cat_month_units[tid], 1),
                    "all_units": round(all_cnt, 1),
                }
            )

        earned = round(float(totals_row["earned"] or 0.0), 2)
        redeemed = round(float(totals_row["redeemed"] or 0.0), 2)
        today_earned = round(float(totals_row["today_earned"] or 0.0), 2)
        balance = round(max(0.0, earned - redeemed), 2)
        daily_max = round(sum(float(a["daily_cap_uah"]) for a in REWARD_ACTIVITIES), 2)

        return {
            "currency": "₴",
            "balance_uah": balance,
            "total_earned_uah": earned,
            "total_redeemed_uah": redeemed,
            "today_earned_uah": today_earned,
            "daily_max_possible_uah": daily_max,
            "categories": categories,
            "daily_30": daily_30,
            "recent_redeems": recent_redeems,
            "recent_events": recent_events,
        }

    # ---------------- Phonetics / Minimal Pairs Progress ----------------

    def get_phonetics_progress_map(self, profile_id: int) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM phonetics_progress WHERE profile_id = ?",
                (profile_id,),
            ).fetchall()
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            ear_d = int(r["ear_done"] or 0)
            ear_c = int(r["ear_correct"] or 0)
            spk_d = int(r["speak_done"] or 0)
            spk_c = int(r["speak_correct"] or 0)
            tot_d = ear_d + spk_d
            tot_c = ear_c + spk_c
            out[str(r["group_id"])] = {
                "ear_done": ear_d,
                "ear_correct": ear_c,
                "ear_accuracy_pct": round((ear_c / ear_d) * 100) if ear_d > 0 else 0,
                "speak_done": spk_d,
                "speak_correct": spk_c,
                "speak_accuracy_pct": round((spk_c / spk_d) * 100) if spk_d > 0 else 0,
                "total_done": tot_d,
                "total_correct": tot_c,
                "accuracy_pct": round((tot_c / tot_d) * 100) if tot_d > 0 else 0,
                "updated_at": r["updated_at"],
            }
        return out

    def record_phonetics_session(
        self,
        profile_id: int,
        group_id: str,
        mode: str,
        correct: int,
        total: int,
    ) -> dict[str, Any]:
        gid = (group_id or "").strip()
        m = "speak" if str(mode or "").strip().lower() == "speak" else "ear"
        tot = max(1, int(total or 1))
        corr = max(0, min(tot, int(correct or 0)))
        now = utc_now_iso()
        today_str = local_today_str()
        acc = corr / tot
        xp_earned = corr * (10 if m == "speak" else 8) + (20 if acc >= 0.8 and tot >= 6 else 0)

        with self.connect() as conn:
            if m == "speak":
                conn.execute(
                    """
                    INSERT INTO phonetics_progress (profile_id, group_id, speak_done, speak_correct, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(profile_id, group_id) DO UPDATE SET
                        speak_done = speak_done + excluded.speak_done,
                        speak_correct = speak_correct + excluded.speak_correct,
                        updated_at = excluded.updated_at
                    """,
                    (profile_id, gid, tot, corr, now),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO phonetics_progress (profile_id, group_id, ear_done, ear_correct, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(profile_id, group_id) DO UPDATE SET
                        ear_done = ear_done + excluded.ear_done,
                        ear_correct = ear_correct + excluded.ear_correct,
                        updated_at = excluded.updated_at
                    """,
                    (profile_id, gid, tot, corr, now),
                )

            # Award XP & touch daily streak cleanly
            conn.execute(
                "UPDATE profiles SET xp = xp + ?, last_study_date = ? WHERE id = ?",
                (xp_earned, today_str, profile_id),
            )
            conn.execute(
                """
                INSERT INTO daily_activity (profile_id, study_date, xp_earned)
                VALUES (?, ?, ?)
                ON CONFLICT(profile_id, study_date) DO UPDATE SET
                    xp_earned = xp_earned + excluded.xp_earned
                """,
                (profile_id, today_str, xp_earned),
            )
            prof_row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            profile = self._hydrate_profile(prof_row, conn) if prof_row else None

        return {
            "group_id": gid,
            "mode": m,
            "correct": corr,
            "total": tot,
            "accuracy_pct": round(acc * 100),
            "xp_earned": xp_earned,
            "profile": profile,
            "progress": self.get_phonetics_progress_map(profile_id),
        }

    # ---------------- User Known Lemmas (for i+1 Coverage Radar) ----------------

    def get_user_known_lemmas(self, profile_id: int) -> set[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT lemma FROM user_known_lemmas WHERE profile_id = ?",
                (profile_id,),
            ).fetchall()
        return {str(r["lemma"]).strip().lower() for r in rows if r["lemma"]}

    def mark_lemmas_known(self, profile_id: int, lemmas: list[str]) -> int:
        now = utc_now_iso()
        clean = [str(x or "").strip().lower() for x in (lemmas or []) if str(x or "").strip()]
        if not clean:
            return 0
        added = 0
        with self.connect() as conn:
            for lem in clean[:100]:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO user_known_lemmas (profile_id, lemma, created_at) VALUES (?, ?, ?)",
                    (profile_id, lem[:60], now),
                )
                if cur.rowcount:
                    added += 1
        return added

    # ---------------- Generated Stories (Stage 4) ----------------

    def save_generated_story(self, profile_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO generated_stories (
                    profile_id, title, genre, cefr, length_mode, word_count,
                    target_words_json, paragraphs_json, summary_uk, saved_book_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    str(payload.get("title") or "Персональна історія").strip()[:160],
                    str(payload.get("genre") or "daily").strip(),
                    str(payload.get("cefr") or "B1").strip(),
                    str(payload.get("length_mode") or "medium").strip(),
                    int(payload.get("word_count") or 0),
                    json.dumps(payload.get("target_words") or [], ensure_ascii=False),
                    json.dumps(payload.get("paragraphs") or [], ensure_ascii=False),
                    str(payload.get("summary_uk") or "").strip(),
                    payload.get("saved_book_id"),
                    now,
                ),
            )
            sid = int(cur.lastrowid)
        return self.get_generated_story(sid, profile_id)  # type: ignore[return-value]

    def _hydrate_story(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["target_words"] = json.loads(d.pop("target_words_json", "[]") or "[]")
        d["paragraphs"] = json.loads(d.pop("paragraphs_json", "[]") or "[]")
        return d

    def list_generated_stories(self, profile_id: int, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM generated_stories WHERE profile_id = ? ORDER BY id DESC LIMIT ?",
                (profile_id, max(1, min(50, int(limit)))),
            ).fetchall()
        return [self._hydrate_story(r) for r in rows]

    def get_generated_story(self, story_id: int, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM generated_stories WHERE id = ? AND profile_id = ?",
                (story_id, profile_id),
            ).fetchone()
        return self._hydrate_story(row) if row else None

    def mark_story_saved_as_book(self, story_id: int, profile_id: int, book_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE generated_stories SET saved_book_id = ? WHERE id = ? AND profile_id = ?",
                (book_id, story_id, profile_id),
            )

    def delete_generated_story(self, story_id: int, profile_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM generated_stories WHERE id = ? AND profile_id = ?",
                (story_id, profile_id),
            )
            return cur.rowcount > 0

    # ---------------- AI Roleplay Sessions (XP ONLY — NEVER touches FSRS!) ----------------

    def _hydrate_roleplay(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["mission_words"] = json.loads(d.pop("mission_words_json", "[]") or "[]")
        d["used_word_ids"] = json.loads(d.pop("used_word_ids_json", "[]") or "[]")
        d["messages"] = json.loads(d.pop("messages_json", "[]") or "[]")
        return d

    def create_roleplay_session(self, profile_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO roleplay_sessions (
                    profile_id, scenario_id, scenario_title, ai_role, user_role, cefr,
                    mission_words_json, used_word_ids_json, messages_json, xp_earned, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, '[]', ?, 0, 'active', ?, ?)
                """,
                (
                    profile_id,
                    str(payload.get("scenario_id") or "custom").strip(),
                    str(payload.get("scenario_title") or "Живий діалог").strip()[:140],
                    str(payload.get("ai_role") or "").strip()[:240],
                    str(payload.get("user_role") or "").strip()[:240],
                    str(payload.get("cefr") or "B1").strip(),
                    json.dumps(payload.get("mission_words") or [], ensure_ascii=False),
                    json.dumps(payload.get("messages") or [], ensure_ascii=False),
                    now,
                    now,
                ),
            )
            rid = int(cur.lastrowid)
        return self.get_roleplay_session(rid, profile_id)  # type: ignore[return-value]

    def get_roleplay_session(self, session_id: int, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM roleplay_sessions WHERE id = ? AND profile_id = ?",
                (session_id, profile_id),
            ).fetchone()
        return self._hydrate_roleplay(row) if row else None

    def list_roleplay_sessions(self, profile_id: int, limit: int = 15) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM roleplay_sessions WHERE profile_id = ? ORDER BY updated_at DESC LIMIT ?",
                (profile_id, max(1, min(40, int(limit)))),
            ).fetchall()
        return [self._hydrate_roleplay(r) for r in rows]

    def update_roleplay_session(
        self,
        session_id: int,
        profile_id: int,
        *,
        messages: list[dict[str, Any]],
        used_word_ids: list[int],
        xp_delta: int = 0,
        status: str | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """Updates Roleplay session & awards ONLY XP (explicitly NEVER modifies FSRS/user_word_progress!)."""
        now = utc_now_iso()
        today_str = local_today_str()
        xp_add = max(0, int(xp_delta or 0))
        with self.connect() as conn:
            if status:
                conn.execute(
                    """
                    UPDATE roleplay_sessions
                    SET messages_json = ?, used_word_ids_json = ?, xp_earned = xp_earned + ?,
                        status = ?, updated_at = ?
                    WHERE id = ? AND profile_id = ?
                    """,
                    (
                        json.dumps(messages, ensure_ascii=False),
                        json.dumps(used_word_ids, ensure_ascii=False),
                        xp_add,
                        status,
                        now,
                        session_id,
                        profile_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE roleplay_sessions
                    SET messages_json = ?, used_word_ids_json = ?, xp_earned = xp_earned + ?, updated_at = ?
                    WHERE id = ? AND profile_id = ?
                    """,
                    (
                        json.dumps(messages, ensure_ascii=False),
                        json.dumps(used_word_ids, ensure_ascii=False),
                        xp_add,
                        now,
                        session_id,
                        profile_id,
                    ),
                )
            if xp_add > 0:
                conn.execute(
                    "UPDATE profiles SET xp = xp + ?, last_study_date = ? WHERE id = ?",
                    (xp_add, today_str, profile_id),
                )
                conn.execute(
                    """
                    INSERT INTO daily_activity (profile_id, study_date, xp_earned)
                    VALUES (?, ?, ?)
                    ON CONFLICT(profile_id, study_date) DO UPDATE SET
                        xp_earned = xp_earned + excluded.xp_earned
                    """,
                    (profile_id, today_str, xp_add),
                )
            prof_row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            profile = self._hydrate_profile(prof_row, conn) if prof_row else None
        return self.get_roleplay_session(session_id, profile_id), profile

    def delete_roleplay_session(self, session_id: int, profile_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM roleplay_sessions WHERE id = ? AND profile_id = ?",
                (session_id, profile_id),
            )
            return cur.rowcount > 0

    # ---------------- CEFR Placement Test History (Stage 5) ----------------

    def save_placement_result(self, profile_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO placement_results (
                    profile_id, overall_cefr, vocab_cefr, grammar_cefr, listening_cefr,
                    estimated_vocab_size, overall_pct, vocab_pct, grammar_pct, listening_pct,
                    weakest_skill, recommendation_uk, correct_count, total_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    str(payload.get("overall_cefr") or "B1"),
                    str(payload.get("vocab_cefr") or "B1"),
                    str(payload.get("grammar_cefr") or "B1"),
                    str(payload.get("listening_cefr") or "B1"),
                    int(payload.get("estimated_vocab_size") or 1000),
                    int(payload.get("overall_pct") or 0),
                    int(payload.get("vocab_pct") or 0),
                    int(payload.get("grammar_pct") or 0),
                    int(payload.get("listening_pct") or 0),
                    str(payload.get("weakest_skill") or "vocab"),
                    str(payload.get("recommendation_uk") or ""),
                    int(payload.get("correct_count") or 0),
                    int(payload.get("total_count") or 18),
                    now,
                ),
            )
            rid = int(cur.lastrowid)
            row = conn.execute("SELECT * FROM placement_results WHERE id = ?", (rid,)).fetchone()
            return dict(row) if row else {**payload, "id": rid, "created_at": now}

    def get_latest_placement_result(self, profile_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM placement_results WHERE profile_id = ? ORDER BY id DESC LIMIT 1",
                (profile_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_placement_results(self, profile_id: int, limit: int = 10) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM placement_results WHERE profile_id = ? ORDER BY id DESC LIMIT ?",
                (profile_id, max(1, min(30, int(limit)))),
            ).fetchall()
        return [dict(r) for r in rows]
