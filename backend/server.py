"""Multi-threaded HTTP REST API and static frontend server for LexiQuest."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from backend.ai_service import AIService
from backend.cinema_service import CinemaService, parse_srt_vtt_cues
from backend.database import Database
from backend.dictionary_service import DictionaryService
from backend.discovery_service import DiscoveryService
from backend.grammar_data import GRAMMAR_TOPICS, GRAMMAR_TOPICS_BY_ID
from backend.grammar_engine import generate_exercises, normalize_grammar_answer
from backend.grammar_service import GrammarService
from backend.lexicon_depth import LexiconDepthService
from backend.phonetics_data import MINIMAL_PAIR_GROUPS, MINIMAL_PAIR_GROUPS_BY_ID
from backend.placement_service import PlacementService
from backend.qr_svg import generate_qr_svg
from backend.reader_service import parse_plain_text, parse_uploaded_file
from backend.roleplay_service import RoleplayService
from backend.srs import build_unified_session, compute_srs_update
from backend.story_service import StoryService
from backend.text_analyzer import analyze_text_coverage, lemmatize_en
from backend.tts_service import TTSService
from backend.updater import UpdateManager

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/manifest+json", ".webmanifest")


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class AppContext:
    def __init__(self, app_root: Path, db_path: Path | None = None, port: int = 8795, host: str = "127.0.0.1"):
        self.app_root = Path(app_root).resolve()
        self.frontend_dir = self.app_root / "frontend"
        self.db = Database(db_path or (self.app_root / "data" / "lexiquest.db"))
        self.ai = AIService(self.db)
        cache_root = (Path(db_path).parent if db_path else (self.app_root / "data")) / "tts_cache"
        self.tts = TTSService(self.db, cache_root)
        self.dictionary = DictionaryService(self.db)
        self.discovery = DiscoveryService(self.db, self.dictionary)
        self.cinema = CinemaService(self.db, self.dictionary)
        self.grammar = GrammarService(self.db, self.ai)
        self.depth = LexiconDepthService(self.db, self.ai)
        self.placement = PlacementService(self.db)
        self.stories = StoryService(self.db, self.ai)
        self.roleplay = RoleplayService(self.db, self.ai)
        self.updater = UpdateManager(self.app_root, self.db)
        self.port = port
        self.host = host
        self.boot_id = uuid.uuid4().hex[:10]
        self.server: ThreadingHTTPServer | None = None


def make_handler(ctx: AppContext):
    class LexiQuestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Keep console clean unless debug env is set
            if os.environ.get("LEXIQUEST_DEBUG"):
                super().log_message(format, *args)

        def _profile_id(self, query: dict[str, list[str]] | None = None) -> int:
            hdr = self.headers.get("X-Profile-Id")
            if hdr and hdr.isdigit():
                pid = int(hdr)
                if ctx.db.get_profile(pid):
                    return pid
            if query and query.get("profile_id"):
                val = query["profile_id"][0]
                if val.isdigit() and ctx.db.get_profile(int(val)):
                    return int(val)
            return ctx.db.get_active_profile_id()

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(min(length, 26 * 1024 * 1024))
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {}

        def _send_json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(
            self,
            data: bytes,
            ctype: str,
            status: int = 200,
            cache_control: str = "public, max-age=86400",
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache_control)
            self.send_header("Access-Control-Allow-Origin", "*")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _send_file(self, path: Path) -> None:
            if not path.exists() or not path.is_file():
                self._send_json({"error": "Not found"}, 404)
                return
            mime, _ = mimetypes.guess_type(str(path))
            ctype = mime or "application/octet-stream"
            if ctype.startswith(("text/", "application/javascript", "application/json")):
                ctype += "; charset=utf-8"
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Profile-Id")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)

            try:
                if path.startswith("/api/"):
                    self._handle_api_get(path, query)
                    return

                # Serve static frontend files
                rel = path.lstrip("/")
                if not rel or rel == "/":
                    self._send_file(ctx.frontend_dir / "index.html")
                    return
                candidate = (ctx.frontend_dir / rel).resolve()
                if str(candidate).startswith(str(ctx.frontend_dir.resolve())) and candidate.is_file():
                    self._send_file(candidate)
                else:
                    # SPA fallback
                    self._send_file(ctx.frontend_dir / "index.html")
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            try:
                self._handle_api_post(path, query, self._read_json())
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)

        def do_PUT(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            try:
                self._handle_api_put(path, query, self._read_json())
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            try:
                self._handle_api_delete(path, query)
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)

        # ---------------- API GET ----------------

        def _handle_api_get(self, path: str, query: dict[str, list[str]]) -> None:
            pid = self._profile_id(query)

            if path == "/api/health":
                self._send_json({
                    "ok": True,
                    "app": "LexiQuest",
                    "boot_id": ctx.boot_id,
                    "version": ctx.updater.get_local_manifest().get("version", "1.0.0"),
                })
                return

            if path == "/api/bootstrap":
                app_cfg = ctx.db.get_app_settings()
                lan_ip = get_lan_ip()
                lan_on = app_cfg.get("lan_access_enabled", "false") == "true"
                lan_url = f"http://{lan_ip}:{ctx.port}"
                try:
                    lan_qr = generate_qr_svg(lan_url, module_px=5, border=3)
                except Exception:
                    lan_qr = ""
                self._send_json({
                    "active_profile_id": pid,
                    "profile": ctx.db.get_profile(pid),
                    "profiles": ctx.db.list_profiles(),
                    "stats": ctx.db.get_statistics(pid),
                    "categories": ctx.db.get_categories(pid),
                    "update_config": ctx.updater.get_config(),
                    "active_game": ctx.db.get_active_game(pid),
                    "active_grammar": ctx.db.get_active_grammar(pid),
                    "video_config": {
                        "vocaflare_configured": bool((app_cfg.get("vocaflare_api_key") or "").strip()),
                    },
                    "ai_config": ctx.ai.get_config(),
                    "tts_config": ctx.tts.get_tts_status(),
                    "radar": ctx.placement.build_weak_spot_radar(pid),
                    "preferred_browser": app_cfg.get("preferred_browser", "auto"),
                    "network": {
                        "local_url": f"http://127.0.0.1:{ctx.port}",
                        "lan_url": lan_url,
                        "lan_qr_svg": lan_qr,
                        "lan_enabled": lan_on,
                        "bound_host": ctx.host,
                    },
                })
                return

            if path == "/api/profiles":
                self._send_json({"profiles": ctx.db.list_profiles(), "active_profile_id": pid})
                return

            if path == "/api/words":
                words = ctx.db.list_words(
                    profile_id=pid,
                    search=query.get("search", [""])[0],
                    stage=query.get("stage", ["all"])[0],
                    category=query.get("category", [""])[0],
                    cefr=query.get("cefr", [""])[0],
                    scope=query.get("scope", ["all"])[0],
                    sort=query.get("sort", ["recent"])[0],
                )
                self._send_json({"words": words, "count": len(words)})
                return

            if path.startswith("/api/words/"):
                wid_str = path.split("/")[-1]
                if not wid_str.isdigit():
                    self._send_json({"error": "Invalid word id"}, 400)
                    return
                w = ctx.db.get_word(int(wid_str), pid)
                if not w:
                    self._send_json({"error": "Word not found"}, 404)
                    return
                self._send_json({"word": w})
                return

            if path == "/api/categories":
                self._send_json({"categories": ctx.db.get_categories(pid)})
                return

            if path == "/api/packs":
                self._send_json({"packs": ctx.db.list_packs(pid)})
                return

            if path == "/api/dictionary/suggest":
                q = query.get("q", [""])[0]
                res = ctx.dictionary.suggest_spellings(q)
                self._send_json(res)
                return

            if path == "/api/dictionary/lookup":
                word = query.get("word", [""])[0]
                refresh = query.get("refresh", ["0"])[0] in ("1", "true")
                prof = ctx.db.get_profile(pid) or {}
                res = ctx.dictionary.lookup_word_details(
                    word,
                    refresh_examples=refresh,
                    preferred_accent=prof.get("voice_accent", "en-US"),
                )
                existing = ctx.db.find_word_by_text(word, pid)
                res["already_in_vocabulary"] = bool(existing)
                res["existing_word_id"] = existing["id"] if existing else None
                self._send_json(res)
                return

            if path == "/api/game/active":
                self._send_json({"active_game": ctx.db.get_active_game(pid)})
                return

            if path == "/api/stats":
                self._send_json(ctx.db.get_statistics(pid))
                return

            if path == "/api/export":
                self._send_json(ctx.db.export_vocabulary(pid))
                return

            if path == "/api/updates/config":
                self._send_json(ctx.updater.get_config())
                return

            # ---- Reader, Gutendex, Discovery, Trivia & Video Clips ----

            if path == "/api/books":
                self._send_json({
                    "books": ctx.db.list_books(pid),
                    "known_words": ctx.db.get_known_words_map(pid),
                })
                return

            if path.startswith("/api/books/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid book id"}, 400)
                    return
                book = ctx.db.get_book(int(id_str), pid)
                if not book:
                    self._send_json({"error": "Book not found"}, 404)
                    return
                self._send_json({
                    "book": book,
                    "known_words": ctx.db.get_known_words_map(pid),
                })
                return

            if path == "/api/gutendex/search":
                q = query.get("q", [""])[0]
                topic = query.get("topic", [""])[0]
                page = int(query.get("page", ["1"])[0] or "1")
                res = ctx.discovery.search_gutendex(query=q, topic=topic, page=page)
                res["curated"] = ctx.discovery.get_curated_classics()
                self._send_json(res)
                return

            if path == "/api/discover/proverbs":
                cnt = int(query.get("count", ["6"])[0] or "6")
                refresh = query.get("refresh", ["0"])[0] in ("1", "true")
                res = ctx.discovery.get_proverbs(count=cnt, force_refresh=refresh)
                res["known_words"] = ctx.db.get_known_words_map(pid)
                self._send_json(res)
                return

            if path == "/api/discover/facts":
                cnt = int(query.get("count", ["4"])[0] or "4")
                res = ctx.discovery.get_fun_facts(count=cnt)
                res["known_words"] = ctx.db.get_known_words_map(pid)
                self._send_json(res)
                return

            if path == "/api/discover/trivia/categories":
                self._send_json({"categories": ctx.discovery.get_trivia_categories()})
                return

            if path == "/api/discover/trivia/questions":
                amt = int(query.get("amount", ["8"])[0] or "8")
                cat_raw = query.get("category", [""])[0]
                cat = int(cat_raw) if cat_raw.isdigit() else None
                diff = query.get("difficulty", [""])[0]
                res = ctx.discovery.get_trivia_questions(amount=amt, category=cat, difficulty=diff)
                res["known_words"] = ctx.db.get_known_words_map(pid)
                self._send_json(res)
                return

            if path == "/api/video-clips":
                word = query.get("word", [""])[0]
                self._send_json(ctx.discovery.get_video_clips(word))
                return

            if path == "/api/reader/known-words":
                self._send_json({"known_words": ctx.db.get_known_words_map(pid)})
                return

            # ---- YouTube Cinema & Subtitle Search GET ----

            if path == "/api/cinema/youtube":
                self._send_json({
                    "videos": ctx.db.list_youtube_videos(pid),
                    "curated": ctx.cinema.get_curated_youtube(),
                    "known_words": ctx.db.get_known_words_map(pid),
                })
                return

            if path == "/api/subtitles/search-titles":
                q = query.get("q", [""])[0]
                self._send_json(ctx.cinema.search_movie_titles(q))
                return

            if path == "/api/subtitles/tracks":
                imdb_id = query.get("imdb_id", [""])[0]
                kind = query.get("kind", ["movie"])[0]
                season = int(query.get("season", ["1"])[0] or "1")
                episode = int(query.get("episode", ["1"])[0] or "1")
                try:
                    self._send_json(ctx.cinema.search_movie_subtitles(imdb_id, kind=kind, season=season, episode=episode))
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                return

            # ---- Neural TTS, Human Audio Cache & QR GET ----

            if path == "/api/tts/status":
                self._send_json(ctx.tts.get_tts_status())
                return

            if path == "/api/tts/gemini":
                txt = query.get("text", [""])[0]
                voice = query.get("voice", [""])[0]
                accent = query.get("accent", ["en-US"])[0]
                slow = query.get("slow", ["0"])[0] in ("1", "true", "yes")
                try:
                    audio_bytes, ctype, src = ctx.tts.synthesize_gemini(
                        txt, voice=voice, accent=accent, slow=slow
                    )
                    self._send_bytes(
                        audio_bytes,
                        ctype,
                        extra_headers={"X-TTS-Source": src},
                    )
                except PermissionError as pe:
                    self._send_json({"error": str(pe)}, 400)
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 502)
                return

            if path == "/api/tts/proxy":
                audio_url = query.get("url", [""])[0]
                try:
                    audio_bytes, ctype, src = ctx.tts.fetch_cached_dictionary_audio(audio_url)
                    self._send_bytes(
                        audio_bytes,
                        ctype,
                        extra_headers={"X-TTS-Source": src},
                    )
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 502)
                return

            if path == "/api/qr":
                txt = (query.get("text", [""])[0] or "").strip()
                if not txt:
                    self._send_json({"error": "text required"}, 400)
                    return
                try:
                    svg = generate_qr_svg(txt, module_px=5, border=3)
                    self._send_bytes(svg.encode("utf-8"), "image/svg+xml; charset=utf-8")
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                return

            # ---- Phonetics / Minimal Pairs GET ----

            if path == "/api/phonetics/groups":
                pmap = ctx.db.get_phonetics_progress_map(pid)
                enriched = []
                tot_ear_d = tot_ear_c = tot_spk_d = tot_spk_c = mastered_cnt = 0
                for g in MINIMAL_PAIR_GROUPS:
                    pr = pmap.get(g["id"], {
                        "ear_done": 0, "ear_correct": 0, "ear_accuracy_pct": 0,
                        "speak_done": 0, "speak_correct": 0, "speak_accuracy_pct": 0,
                        "total_done": 0, "total_correct": 0, "accuracy_pct": 0,
                    })
                    tot_ear_d += pr["ear_done"]
                    tot_ear_c += pr["ear_correct"]
                    tot_spk_d += pr["speak_done"]
                    tot_spk_c += pr["speak_correct"]
                    if pr["total_done"] >= 8 and pr["accuracy_pct"] >= 80:
                        mastered_cnt += 1
                    enriched.append({**g, "progress": pr})
                self._send_json({
                    "groups": enriched,
                    "summary": {
                        "total_groups": len(MINIMAL_PAIR_GROUPS),
                        "total_pairs": sum(len(g["pairs"]) for g in MINIMAL_PAIR_GROUPS),
                        "mastered_groups": mastered_cnt,
                        "ear_done": tot_ear_d,
                        "ear_accuracy_pct": round((tot_ear_c / tot_ear_d) * 100) if tot_ear_d > 0 else 0,
                        "speak_done": tot_spk_d,
                        "speak_accuracy_pct": round((tot_spk_c / tot_spk_d) * 100) if tot_spk_d > 0 else 0,
                    },
                })
                return

            # ---- Language Depth (Collocations, Phrasal Verbs, False Friends, Word Families) & CEFR Placement GET ----

            if path == "/api/depth/hub":
                self._send_json(ctx.depth.get_depth_hub(pid))
                return

            if path == "/api/depth/quiz":
                kind = query.get("kind", ["mixed"])[0]
                cnt = int(query.get("count", ["8"])[0] or "8")
                self._send_json(ctx.depth.generate_depth_quiz(kind=kind, count=cnt))
                return

            if path == "/api/depth/word-family":
                w = query.get("word", [""])[0]
                use_ai = query.get("use_ai", ["0"])[0] in ("1", "true")
                res = ctx.depth.get_word_family_and_nuances(w, use_ai=use_ai)
                self._send_json(res, 400 if res.get("error") else 200)
                return

            if path == "/api/placement":
                self._send_json({
                    "questions": ctx.placement.get_test_questions(),
                    "latest": ctx.db.get_latest_placement_result(pid),
                    "history": ctx.db.list_placement_results(pid, limit=8),
                })
                return

            if path == "/api/radar":
                self._send_json(ctx.placement.build_weak_spot_radar(pid))
                return

            # ---- Personalized Stories & AI Roleplay Studio GET ----

            if path == "/api/stories":
                self._send_json({
                    **ctx.stories.get_options(pid),
                    "known_words": ctx.db.get_known_words_map(pid),
                })
                return

            if path.startswith("/api/stories/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid story id"}, 400)
                    return
                st_obj = ctx.db.get_generated_story(int(id_str), pid)
                if not st_obj:
                    self._send_json({"error": "Story not found"}, 404)
                    return
                self._send_json({"story": st_obj, "known_words": ctx.db.get_known_words_map(pid)})
                return

            if path == "/api/roleplay":
                self._send_json(ctx.roleplay.get_hub_data(pid))
                return

            if path.startswith("/api/roleplay/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid roleplay id"}, 400)
                    return
                sess = ctx.db.get_roleplay_session(int(id_str), pid)
                if not sess:
                    self._send_json({"error": "Session not found"}, 404)
                    return
                self._send_json({"session": sess, "ai_config": ctx.ai.get_config()})
                return

            # ---- Grammar Academy GET ----

            if path == "/api/grammar/active":
                self._send_json({"active_grammar": ctx.db.get_active_grammar(pid)})
                return

            if path == "/api/grammar/topics":
                pmap = ctx.db.get_grammar_progress_map(pid)
                enriched = []
                learned_cnt = 0
                due_cnt = 0
                tot_done = 0
                tot_corr = 0
                for t in GRAMMAR_TOPICS:
                    pr = pmap.get(t["id"], {})
                    m_pct = int(pr.get("mastery_pct") or 0)
                    done = int(pr.get("exercises_done") or 0)
                    corr = int(pr.get("exercises_correct") or 0)
                    is_due = bool(pr.get("is_due"))
                    if m_pct >= 60:
                        learned_cnt += 1
                    if is_due:
                        due_cnt += 1
                    tot_done += done
                    tot_corr += corr
                    enriched.append({
                        **t,
                        "progress": {
                            "mastery_pct": m_pct,
                            "exercises_done": done,
                            "exercises_correct": corr,
                            "accuracy_pct": int(pr.get("accuracy_pct") or 0),
                            "streak": int(pr.get("streak") or 0),
                            "is_due": is_due,
                            "last_practiced_at": pr.get("last_practiced_at"),
                            "next_review_at": pr.get("next_review_at"),
                        },
                    })
                self._send_json({
                    "topics": enriched,
                    "summary": {
                        "total_topics": len(GRAMMAR_TOPICS),
                        "learned_topics": learned_cnt,
                        "due_topics": due_cnt,
                        "total_exercises": tot_done,
                        "accuracy_pct": round((tot_corr / tot_done) * 100) if tot_done > 0 else 0,
                    },
                    "ai_config": ctx.grammar.get_ai_config(),
                    "known_words": ctx.db.get_known_words_map(pid),
                    "active_grammar": ctx.db.get_active_grammar(pid),
                })
                return

            if path.startswith("/api/grammar/topics/"):
                tid = path.split("/")[-1]
                topic = GRAMMAR_TOPICS_BY_ID.get(tid)
                if not topic:
                    self._send_json({"error": "Topic not found"}, 404)
                    return
                pr = ctx.db.get_grammar_progress_map(pid).get(tid, {})
                self._send_json({
                    "topic": {**topic, "progress": pr},
                    "ai_config": ctx.grammar.get_ai_config(),
                    "known_words": ctx.db.get_known_words_map(pid),
                    "active_grammar": ctx.db.get_active_grammar(pid),
                })
                return

            if path == "/api/placement/submit":
                answers = body.get("answers") if isinstance(body.get("answers"), dict) else {}
                res = ctx.placement.submit_placement(pid, answers)
                self._send_json(res, 201)
                return

            if path == "/api/depth/quiz/complete":
                correct = max(0, int(body.get("correct", 0) or 0))
                total = max(1, int(body.get("total", 1) or 1))
                xp = correct * 8 + (15 if total >= 5 and (correct / total) >= 0.8 else 0)
                prof = ctx.db.award_discovery_xp(pid, xp)
                self._send_json({"xp_earned": xp, "profile": prof})
                return

            # ---- Personalized Stories & AI Roleplay Studio POST ----

            if path == "/api/stories/generate":
                res = ctx.stories.generate_story(
                    pid,
                    genre=str(body.get("genre") or "detective"),
                    length_mode=str(body.get("length_mode") or "medium"),
                    cefr=str(body.get("cefr") or "B1"),
                    word_pool=str(body.get("word_pool") or "smart"),
                    category=str(body.get("category") or ""),
                    word_count=int(body["word_count"]) if body.get("word_count") else None,
                    custom_topic=str(body.get("custom_topic") or ""),
                )
                self._send_json(res, 400 if res.get("error") else 201)
                return

            if path.startswith("/api/stories/") and path.endswith("/save-to-library"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.stories.save_story_to_library(int(parts[2]), pid)
                    self._send_json(res, 404 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid story id"}, 400)
                return

            if path == "/api/roleplay/start":
                res = ctx.roleplay.start_session(
                    pid,
                    scenario_id=str(body.get("scenario_id") or "coffee_shop"),
                    cefr=str(body.get("cefr") or "B1"),
                    card_count=int(body.get("card_count", 10) or 10),
                    selection_mode=str(body.get("selection_mode") or "thematic"),
                    custom_title=str(body.get("custom_title") or ""),
                    custom_ai_role=str(body.get("custom_ai_role") or ""),
                    custom_situation=str(body.get("custom_situation") or ""),
                )
                self._send_json(res, 201)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/message"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.roleplay.send_turn(int(parts[2]), pid, str(body.get("text") or ""))
                    self._send_json(res, 400 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/finish"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    sess = ctx.db.get_roleplay_session(int(parts[2]), pid)
                    if not sess:
                        self._send_json({"error": "Session not found"}, 404)
                        return
                    upd, prof = ctx.db.update_roleplay_session(
                        int(parts[2]),
                        pid,
                        messages=sess["messages"],
                        used_word_ids=sess["used_word_ids"],
                        xp_delta=0,
                        status="completed",
                    )
                    self._send_json({"session": upd, "profile": prof})
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path == "/api/phonetics/complete":
                gid = str(body.get("group_id") or "").strip()
                if gid != "mixed" and gid not in MINIMAL_PAIR_GROUPS_BY_ID:
                    self._send_json({"error": "Невідома група звуків"}, 400)
                    return
                res = ctx.db.record_phonetics_session(
                    profile_id=pid,
                    group_id=gid,
                    mode=str(body.get("mode") or "ear"),
                    correct=int(body.get("correct", 0) or 0),
                    total=int(body.get("total", 1) or 1),
                )
                self._send_json(res)
                return

            if path == "/api/tts/cache/clear":
                removed = ctx.tts.clear_cache()
                self._send_json({"removed": removed, "cache": ctx.tts.get_cache_stats()})
                return

            if path == "/api/ai/test":
                self._send_json(ctx.ai.test_connection())
                return

            self._send_json({"error": "Endpoint not found"}, 404)

        # ---------------- API POST ----------------

        def _handle_api_post(self, path: str, query: dict[str, list[str]], body: dict[str, Any]) -> None:
            pid = self._profile_id(query)

            if path == "/api/profiles":
                prof = ctx.db.create_profile(
                    name=body.get("name", "Новий гравець"),
                    avatar=body.get("avatar", "🦊"),
                    accent_color=body.get("accent_color", "#10b981"),
                    daily_goal=int(body.get("daily_goal", 15)),
                )
                self._send_json({"profile": prof, "profiles": ctx.db.list_profiles()}, 201)
                return

            if path.startswith("/api/profiles/") and path.endswith("/activate"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    target_id = int(parts[2])
                    if ctx.db.get_profile(target_id):
                        ctx.db.set_app_setting("active_profile_id", str(target_id))
                        self._send_json({
                            "active_profile_id": target_id,
                            "profile": ctx.db.get_profile(target_id),
                            "stats": ctx.db.get_statistics(target_id),
                        })
                        return
                self._send_json({"error": "Profile not found"}, 404)
                return

            if path == "/api/dictionary/fast-lookup":
                word = str(body.get("word") or "")
                prof = ctx.db.get_profile(pid) or {}
                res = ctx.dictionary.fast_translate(
                    word,
                    preferred_accent=prof.get("voice_accent", "en-US"),
                    include_dict_meta=bool(body.get("include_dict_meta", True)),
                )
                existing = ctx.db.find_word_by_text(word, pid)
                res["already_in_vocabulary"] = bool(existing)
                res["existing_word_id"] = existing["id"] if existing else None
                self._send_json(res)
                return

            if path == "/api/dictionary/prefetch":
                words = body.get("words") if isinstance(body.get("words"), list) else []
                prof = ctx.db.get_profile(pid) or {}
                translations = ctx.dictionary.prefetch_words(words, preferred_accent=prof.get("voice_accent", "en-US"))
                self._send_json({"translations": translations, "count": len(translations)})
                return

            if path == "/api/dictionary/lookup":
                word = body.get("word", "")
                refresh = bool(body.get("refresh", False))
                exclude = body.get("exclude_sentences", [])
                prof = ctx.db.get_profile(pid) or {}
                res = ctx.dictionary.lookup_word_details(
                    word,
                    refresh_examples=refresh,
                    exclude_sentences=exclude,
                    preferred_accent=prof.get("voice_accent", "en-US"),
                )
                existing = ctx.db.find_word_by_text(word, pid)
                res["already_in_vocabulary"] = bool(existing)
                res["existing_word_id"] = existing["id"] if existing else None
                self._send_json(res)
                return

            if path == "/api/words":
                word_txt = (body.get("word") or "").strip()
                tr_txt = (body.get("translation") or "").strip()
                if not word_txt or not tr_txt:
                    self._send_json({"error": "Потрібно вказати англійське слово та переклад."}, 400)
                    return
                prof = ctx.db.get_profile(pid) or {}
                accent = prof.get("voice_accent", "en-US")
                raw_examples = [e for e in (body.get("examples") or []) if isinstance(e, dict) and (e.get("en") or "").strip()]
                # NEVER block Save button waiting for Tatoeba! Guarantee 3 examples in <1 ms and enrich in background!
                examples_3, temp_fb_en, needs_bg = ctx.dictionary.ensure_three_examples_instant(
                    word=word_txt,
                    translation=tr_txt,
                    existing_examples=raw_examples,
                    pos=str(body.get("part_of_speech") or ""),
                    cefr=str(body.get("cefr") or "B1"),
                    preferred_accent=accent,
                )
                body["examples"] = examples_3
                word_obj, created = ctx.db.add_word(pid, body)
                will_enrich = bool(created and (needs_bg or not (word_obj.get("phonetic") or "").strip()))
                if will_enrich:
                    ctx.dictionary.enrich_word_in_background(
                        word_id=word_obj["id"],
                        word_text=word_obj["word"],
                        replace_en_set=temp_fb_en,
                        preferred_accent=accent,
                    )
                self._send_json(
                    {
                        "word": word_obj,
                        "created": created,
                        "enriching_in_background": will_enrich,
                        "profile": ctx.db.get_profile(pid),
                    },
                    201 if created else 200,
                )
                return

            if path.startswith("/api/packs/") and path.endswith("/install"):
                parts = path.strip("/").split("/")
                pack_id = parts[2] if len(parts) == 4 else ""
                is_shared = bool(body.get("is_shared", True))
                res = ctx.db.install_pack(pack_id, pid, is_shared=is_shared)
                if "error" in res:
                    self._send_json(res, 404)
                    return
                self._send_json(res)
                return

            if path == "/api/game/session/start":
                all_words = ctx.db.list_words(pid)
                prof = ctx.db.get_profile(pid) or {}
                daily_new_limit = int(prof.get("daily_new_limit") or 10)
                today_new = int((prof.get("today") or {}).get("new_words_learned") or 0)
                remaining_new = max(0, daily_new_limit - today_new)
                raw_wc = body.get("word_count")
                word_count = int(raw_wc) if raw_wc is not None and str(raw_wc).isdigit() else None
                session = build_unified_session(
                    all_words=all_words,
                    session_type=body.get("session_type", "learn_new"),
                    length=body.get("length", "standard"),
                    enabled_modes=body.get("enabled_modes"),
                    category=body.get("category", ""),
                    word_ids=body.get("word_ids"),
                    new_words_remaining=remaining_new,
                    word_count=word_count,
                )
                self._send_json(session)
                return

            if path == "/api/game/answer":
                # Free-practice modes (weak_words, mastered_refresh) NEVER alter SRS or statistics!
                if body.get("affects_progress") is False:
                    self._send_json({"practice_only": True, "xp_earned": 0, "leveled_up_word": False})
                    return
                word_id = int(body.get("word_id", 0))
                w = ctx.db.get_word(word_id, pid)
                if not w:
                    self._send_json({"error": "Word not found"}, 404)
                    return
                prof = ctx.db.get_profile(pid) or {}
                is_correct = bool(body.get("is_correct", False))
                response_ms = int(body.get("response_ms", 3000))
                hint_used = bool(body.get("hint_used", False))
                game_mode = str(body.get("game_mode", "choice"))
                combo = int(body.get("combo", 1))
                ex_idx = body.get("example_index")

                base_xp = 15 if game_mode in ("sentence_architect", "spell_recall", "letter_forge") else 12
                if game_mode == "speed_match":
                    base_xp = 18
                combo_mult = min(3.0, 1.0 + max(0, combo - 1) * 0.15)
                speed_bonus = 4 if (is_correct and response_ms < 4500) else 0
                xp_earned = int(round(base_xp * combo_mult) + speed_bonus) if is_correct else 2
                if hint_used and is_correct:
                    xp_earned = max(5, int(xp_earned * 0.65))

                new_srs = compute_srs_update(
                    w,
                    is_correct=is_correct,
                    response_ms=response_ms,
                    hint_used=hint_used,
                    game_mode=game_mode,
                    target_retention=float(prof.get("target_retention") or 0.90),
                    same_day_hours=float(prof.get("same_day_hours") or 4.0),
                )
                outcome = ctx.db.record_review_and_update_progress(
                    profile_id=pid,
                    word_id=word_id,
                    game_mode=game_mode,
                    is_correct=is_correct,
                    response_ms=response_ms,
                    hint_used=hint_used,
                    xp_earned=xp_earned,
                    new_srs=new_srs,
                    example_index=int(ex_idx) if ex_idx is not None else None,
                )
                self._send_json({
                    "xp_earned": xp_earned,
                    "srs": new_srs,
                    **outcome,
                    "profile": ctx.db.get_profile(pid),
                })
                return

            if path == "/api/game/powerup":
                cost = max(0, int(body.get("cost", 15)))
                ok, balance = ctx.db.spend_sparks(pid, cost)
                self._send_json({"ok": ok, "sparks": balance})
                return

            if path == "/api/game/session/finish":
                ctx.db.clear_active_game(pid)
                if body.get("affects_progress") is False:
                    self._send_json({"practice_only": True, "newly_unlocked": [], "profile": ctx.db.get_profile(pid)})
                    return
                res = ctx.db.finish_game_session(pid, body)
                self._send_json(res)
                return

            if path == "/api/import":
                words_list = body.get("words", [])
                is_shared = bool(body.get("is_shared", True))
                res = ctx.db.import_vocabulary(pid, words_list, is_shared=is_shared)
                self._send_json(res)
                return

            if path == "/api/backup":
                bpath = ctx.db.create_db_backup(tag="manual")
                self._send_json({"ok": True, "backup_path": bpath})
                return

            if path == "/api/updates/check":
                res = ctx.updater.check_for_updates(
                    source_type=body.get("source_type"),
                    source_value=body.get("source_value"),
                )
                self._send_json(res)
                return

            if path == "/api/updates/apply":
                res = ctx.updater.apply_update(
                    download_url=body.get("download_url", ""),
                    source_type=body.get("source_type", ""),
                    expected_sha256=body.get("sha256", ""),
                )
                self._send_json(res)
                return

            if path == "/api/updates/build-release":
                res = ctx.updater.build_release_bundle(
                    output_dir=body.get("output_dir") or None,
                    new_version=body.get("new_version", ""),
                    changelog_note=body.get("changelog_note", ""),
                )
                self._send_json(res)
                return

            if path == "/api/system/restart":
                self._send_json({"ok": True, "old_boot_id": ctx.boot_id, "message": "Перезапуск сервера..."})
                try:
                    self.wfile.flush()
                except Exception:
                    pass

                def _do_restart():
                    time.sleep(0.2)
                    args = [
                        sys.executable,
                        str(ctx.app_root / "run.py"),
                        "--no-browser",
                        "--port",
                        str(ctx.port),
                        "--wait-port",
                    ]
                    popen_kwargs: dict[str, Any] = {
                        "cwd": str(ctx.app_root),
                        "close_fds": True,
                        "stdin": subprocess.DEVNULL,
                        "stdout": subprocess.DEVNULL,
                        "stderr": subprocess.DEVNULL,
                    }
                    if os.name == "nt":
                        popen_kwargs["creationflags"] = (
                            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                        )
                    subprocess.Popen(args, **popen_kwargs)
                    if ctx.server:
                        try:
                            ctx.server.server_close()
                        except Exception:
                            pass
                    os._exit(0)

                threading.Thread(target=_do_restart, daemon=True).start()
                return

            # ---- Reader, Gutendex, Discovery, Trivia POST ----

            if path == "/api/books/upload":
                filename = str(body.get("filename") or "document.txt")
                title_ov = str(body.get("title") or "")
                author_ov = str(body.get("author") or "")
                is_shared = bool(body.get("is_shared", True))
                b64 = body.get("content_base64")
                plain = body.get("text")
                try:
                    if b64:
                        raw_bytes = base64.b64decode(b64)
                        parsed = parse_uploaded_file(filename, raw_bytes, title_override=title_ov, author_override=author_ov)
                    elif plain is not None:
                        parsed = parse_plain_text(str(plain), title=title_ov or filename, author=author_ov)
                        if body.get("format"):
                            parsed["format"] = str(body["format"])
                    else:
                        self._send_json({"error": "Не передано файл або текст для імпорту"}, 400)
                        return
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                    return
                payload = {
                    "title": parsed["title"],
                    "author": parsed["author"],
                    "source_type": "upload" if b64 else "paste",
                    "source_id": "",
                    "format": parsed["format"],
                    "cover_url": "",
                    "language": "en",
                    "chapters": parsed["chapters"],
                    "total_words": parsed["total_words"],
                    "is_shared": is_shared,
                }
                book, created = ctx.db.create_book(pid, payload)
                self._send_json({"book": book, "created": created}, 201)
                return

            if path == "/api/books/gutendex":
                gid = body.get("gutenberg_id")
                if not gid or not str(gid).isdigit():
                    self._send_json({"error": "Потрібен числовий gutenberg_id"}, 400)
                    return
                res = ctx.discovery.download_gutendex_book(
                    profile_id=pid,
                    gutenberg_id=int(gid),
                    title=str(body.get("title") or ""),
                    author=str(body.get("author") or ""),
                    cover_url=str(body.get("cover_url") or ""),
                    formats=body.get("formats") if isinstance(body.get("formats"), dict) else None,
                )
                self._send_json(res, 201 if res.get("created") else 200)
                return

            if path.startswith("/api/books/") and path.endswith("/progress"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    prog = ctx.db.save_reading_progress(
                        profile_id=pid,
                        book_id=int(parts[2]),
                        chapter_index=int(body.get("chapter_index", 0)),
                        page_index=int(body.get("page_index", 0)),
                        scroll_pct=float(body.get("scroll_pct", 0.0)),
                        looked_up_delta=int(body.get("looked_up_delta", 0)),
                        saved_delta=int(body.get("saved_delta", 0)),
                    )
                    reward = None
                    if body.get("page_turned"):
                        reward = ctx.db.record_reward_activity(
                            profile_id=pid,
                            activity_type="reading",
                            units=1.0,
                            note=str(body.get("note") or "Прочитана сторінка книги"),
                        )
                    self._send_json({"progress": prog, "reward": reward})
                    return
                self._send_json({"error": "Invalid book id"}, 400)
                return

            if path == "/api/reader/lookup":
                res = ctx.discovery.inline_lookup(
                    text=str(body.get("text") or ""),
                    profile_id=pid,
                    context_sentence=str(body.get("context_sentence") or ""),
                )
                if body.get("book_id") and str(body["book_id"]).isdigit():
                    ctx.db.save_reading_progress(
                        profile_id=pid,
                        book_id=int(body["book_id"]),
                        chapter_index=int(body.get("chapter_index", 0)),
                        page_index=int(body.get("page_index", 0)),
                        scroll_pct=float(body.get("scroll_pct", 0.0)),
                        looked_up_delta=1,
                    )
                self._send_json(res)
                return

            if path == "/api/reader/quick-save":
                src_meta = {
                    "source_type": str(body.get("source_type") or "").strip(),
                    "source_video_id": str(body.get("source_video_id") or "").strip(),
                    "source_start_sec": body.get("source_start_sec"),
                    "source_end_sec": body.get("source_end_sec"),
                    "source_title": str(body.get("source_title") or "").strip(),
                    "context_uk": str(body.get("context_uk") or "").strip(),
                }
                if not any(v not in ("", None) for v in src_meta.values()):
                    src_meta = None
                try:
                    res = ctx.discovery.quick_save_from_context(
                        profile_id=pid,
                        text=str(body.get("text") or ""),
                        translation=str(body.get("translation") or ""),
                        context_sentence=str(body.get("context_sentence") or ""),
                        category=str(body.get("category") or "Читалка"),
                        source_meta=src_meta,
                    )
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                    return
                if body.get("book_id") and str(body["book_id"]).isdigit() and res.get("created"):
                    ctx.db.save_reading_progress(
                        profile_id=pid,
                        book_id=int(body["book_id"]),
                        chapter_index=int(body.get("chapter_index", 0)),
                        page_index=int(body.get("page_index", 0)),
                        scroll_pct=float(body.get("scroll_pct", 0.0)),
                        saved_delta=1,
                    )
                self._send_json({
                    **res,
                    "known_words": ctx.db.get_known_words_map(pid),
                }, 201 if res.get("created") else 200)
                return

            if path == "/api/analyzer/coverage":
                blocks = body.get("text_blocks")
                vid_rec = None
                if not isinstance(blocks, list):
                    blocks = []
                    if body.get("book_id") and str(body["book_id"]).isdigit():
                        bk = ctx.db.get_book(int(body["book_id"]), pid)
                        if bk and bk.get("chapters"):
                            ch_idx = max(0, min(len(bk["chapters"]) - 1, int(body.get("chapter_index", 0) or 0)))
                            blocks = bk["chapters"][ch_idx].get("paragraphs") or []
                    elif body.get("video_id"):
                        vid_rec = ctx.db.get_youtube_video(str(body["video_id"]).strip(), pid)
                        if vid_rec:
                            blocks = [str(c.get("text") or "") for c in (vid_rec.get("cues") or [])]
                    elif body.get("text"):
                        blocks = [str(body["text"])]

                known_map = ctx.db.get_known_words_map(pid)
                known_lemmas = ctx.db.get_user_known_lemmas(pid)
                top_n = max(5, min(40, int(body.get("top_n", 20) or 20)))
                analysis = analyze_text_coverage(blocks, known_map, known_lemmas, top_n=top_n)

                # Attach exact YouTube cue timestamps to each top_unknown item when analyzing a video!
                if vid_rec and analysis["top_unknown"]:
                    cues_list = vid_rec.get("cues") or []
                    vid_id_str = str(vid_rec.get("video_id") or "")
                    for item in analysis["top_unknown"]:
                        surf_l = (item.get("surface") or item.get("word") or "").lower()
                        lem_l = (item.get("lemma") or "").lower()
                        for cue in cues_list:
                            ct = str(cue.get("text") or "")
                            ctl = ct.lower()
                            if (surf_l and surf_l in ctl) or (lem_l and lem_l in ctl):
                                s0 = max(0.0, float(cue.get("start") or 0.0) - 0.4)
                                s1 = max(s0 + 2.5, float(cue.get("end") or (s0 + 4.0)) + 0.6)
                                item["source_type"] = "youtube"
                                item["source_video_id"] = vid_id_str
                                item["source_start_sec"] = round(s0, 2)
                                item["source_end_sec"] = round(s1, 2)
                                if not item.get("context_sentence"):
                                    item["context_sentence"] = ct
                                break

                if body.get("translate_top") and analysis["top_unknown"]:
                    words_to_tr = [item["word"] for item in analysis["top_unknown"]]
                    pref = ctx.dictionary.prefetch_words(words_to_tr)
                    for item in analysis["top_unknown"]:
                        tr_info = pref.get(item["word"].lower()) or {}
                        item["translation"] = tr_info.get("translation") or ""
                        item["phonetic"] = tr_info.get("phonetic") or ""
                        item["audio_url"] = tr_info.get("audio_url") or ""

                self._send_json(analysis)
                return

            if path == "/api/analyzer/mark-known":
                raw_list = body.get("lemmas") or []
                if isinstance(raw_list, str):
                    raw_list = [raw_list]
                lemmas = [lemmatize_en(str(x)) for x in raw_list if str(x or "").strip()]
                added = ctx.db.mark_lemmas_known(pid, lemmas)
                self._send_json({"ok": True, "added": added, "lemmas": lemmas})
                return

            if path == "/api/discover/trivia/complete":
                correct = max(0, int(body.get("correct", 0)))
                total = max(1, int(body.get("total", 1)))
                acc = correct / total
                xp_gain = correct * 8 + (15 if acc >= 0.8 and total >= 3 else 0)
                prof = ctx.db.award_discovery_xp(pid, xp_gain)
                reward = None
                if correct > 0:
                    reward = ctx.db.record_reward_activity(
                        profile_id=pid,
                        activity_type="discovery",
                        units=float(correct),
                        note=f"Вікторина: {correct}/{total} правильних",
                    )
                self._send_json({"xp_earned": xp_gain, "reward": reward, "profile": prof})
                return

            # ---- YouTube Cinema & Subtitles POST ----

            if path == "/api/cinema/youtube/load":
                url_or_id = str(body.get("url") or body.get("video_id") or "")
                force = bool(body.get("force_refresh", False))
                try:
                    res = ctx.cinema.load_youtube_video(url_or_id, pid, force_refresh=force)
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                    return
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 502)
                    return
                self._send_json(res)
                return

            if path == "/api/cinema/youtube/import-subtitles":
                url_or_id = str(body.get("video_id") or body.get("url") or "")
                raw_text = str(body.get("raw_text") or "")
                try:
                    res = ctx.cinema.import_manual_subtitles(
                        url_or_id,
                        pid,
                        raw_text,
                        raw_uk=str(body.get("raw_uk") or ""),
                        title=str(body.get("title") or ""),
                        channel=str(body.get("channel") or ""),
                        duration_sec=int(body.get("duration_sec") or 0),
                        caption_source=str(body.get("caption_source") or "manual_import"),
                    )
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                    return
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 500)
                    return
                self._send_json(res)
                return

            if path == "/api/cinema/youtube/progress":
                vid = str(body.get("video_id") or "").strip()
                if not vid:
                    self._send_json({"error": "video_id required"}, 400)
                    return
                prog = ctx.db.save_youtube_progress(
                    profile_id=pid,
                    video_id=vid,
                    current_sec=float(body.get("current_sec", 0.0) or 0.0),
                    subtitle_mode=str(body.get("subtitle_mode") or "peek"),
                    saved_delta=int(body.get("saved_delta", 0) or 0),
                )
                self._send_json({"progress": prog})
                return

            if path == "/api/cinema/translate-line":
                res = ctx.cinema.translate_subtitle_line(str(body.get("text") or ""))
                self._send_json(res)
                return

            if path == "/api/subtitles/fetch":
                raw_text = body.get("raw_text")
                sub_url = str(body.get("url") or "").strip()
                try:
                    if isinstance(raw_text, str) and raw_text.strip():
                        cues = parse_srt_vtt_cues(raw_text)
                        self._send_json({"cues": cues, "count": len(cues)})
                    elif sub_url:
                        self._send_json(ctx.cinema.fetch_subtitle_cues(sub_url))
                    else:
                        self._send_json({"error": "Потрібно передати url або raw_text"}, 400)
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                except Exception as exc:
                    self._send_json({"error": f"Не вдалося завантажити субтитри: {exc}"}, 502)
                return

            # ---- Grammar Academy POST ----

            if path == "/api/grammar/exercises":
                tid = str(body.get("topic_id") or "mixed")
                cnt = int(body.get("count", 8) or 8)
                mode = str(body.get("mode") or "mixed")
                cefr = str(body.get("cefr") or "")
                use_ai = bool(body.get("use_ai", False))
                if use_ai and tid in GRAMMAR_TOPICS_BY_ID:
                    res = ctx.grammar.generate_ai_exercises(tid, pid, count=cnt)
                else:
                    res = {
                        "exercises": generate_exercises(tid, count=cnt, mode=mode, cefr=cefr),
                        "source": "procedural",
                    }
                self._send_json(res)
                return

            if path == "/api/grammar/check-answer":
                user_ans = normalize_grammar_answer(str(body.get("user_answer") or ""))
                accepted = [normalize_grammar_answer(str(a)) for a in (body.get("accepted_answers") or [])]
                self._send_json({"is_correct": bool(user_ans and user_ans in accepted)})
                return

            if path == "/api/grammar/check-sentence":
                sent_str = str(body.get("sentence") or "").strip()
                res = ctx.grammar.check_sentence(
                    sentence=sent_str,
                    topic_id=str(body.get("topic_id") or ""),
                    include_ai=bool(body.get("include_ai", True)),
                )
                if not res.get("error") and len(sent_str.split()) >= 4 and len(res.get("issues") or []) == 0:
                    res["reward"] = ctx.db.record_reward_activity(
                        profile_id=pid,
                        activity_type="grammar",
                        units=1.0,
                        raw_uah=2.0,
                        note="Власне речення без помилок",
                    )
                self._send_json(res, 400 if res.get("error") else 200)
                return

            if path == "/api/grammar/complete":
                results = body.get("results") or []
                res = ctx.db.record_grammar_session(pid, results)
                ctx.db.clear_active_grammar(pid)
                self._send_json(res)
                return

            # ---- Activity Rewards & Balance Payouts ----

            if path == "/api/activity/track":
                atype = str(body.get("activity_type") or "").strip()
                if atype not in ("video", "discovery", "reading"):
                    self._send_json({"error": "Непідтримуваний тип активності"}, 400)
                    return
                units = max(0.25, min(3.0, float(body.get("units", 1.0) or 1.0)))
                note = str(body.get("note") or "").strip()
                res = ctx.db.record_reward_activity(profile_id=pid, activity_type=atype, units=units, note=note)
                self._send_json(res)
                return

            if path == "/api/rewards/redeem":
                try:
                    amt = float(body.get("amount_uah") or 0.0)
                    note = str(body.get("note") or "").strip()
                    res = ctx.db.redeem_reward_balance(profile_id=pid, amount_uah=amt, note=note)
                    self._send_json(res)
                except ValueError as ve:
                    self._send_json({"error": str(ve)}, 400)
                return

            if path == "/api/placement/submit":
                answers = body.get("answers") if isinstance(body.get("answers"), dict) else {}
                res = ctx.placement.submit_placement(pid, answers)
                self._send_json(res, 201)
                return

            if path == "/api/depth/quiz/complete":
                correct = max(0, int(body.get("correct", 0) or 0))
                total = max(1, int(body.get("total", 1) or 1))
                xp = correct * 8 + (15 if total >= 5 and (correct / total) >= 0.8 else 0)
                prof = ctx.db.award_discovery_xp(pid, xp)
                self._send_json({"xp_earned": xp, "profile": prof})
                return

            # ---- Personalized Stories & AI Roleplay Studio POST ----

            if path == "/api/stories/generate":
                res = ctx.stories.generate_story(
                    pid,
                    genre=str(body.get("genre") or "detective"),
                    length_mode=str(body.get("length_mode") or "medium"),
                    cefr=str(body.get("cefr") or "B1"),
                    word_pool=str(body.get("word_pool") or "smart"),
                    category=str(body.get("category") or ""),
                    word_count=int(body["word_count"]) if body.get("word_count") else None,
                    custom_topic=str(body.get("custom_topic") or ""),
                )
                self._send_json(res, 400 if res.get("error") else 201)
                return

            if path.startswith("/api/stories/") and path.endswith("/save-to-library"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.stories.save_story_to_library(int(parts[2]), pid)
                    self._send_json(res, 404 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid story id"}, 400)
                return

            if path == "/api/roleplay/start":
                res = ctx.roleplay.start_session(
                    pid,
                    scenario_id=str(body.get("scenario_id") or "coffee_shop"),
                    cefr=str(body.get("cefr") or "B1"),
                    card_count=int(body.get("card_count", 10) or 10),
                    selection_mode=str(body.get("selection_mode") or "thematic"),
                    custom_title=str(body.get("custom_title") or ""),
                    custom_ai_role=str(body.get("custom_ai_role") or ""),
                    custom_situation=str(body.get("custom_situation") or ""),
                )
                self._send_json(res, 201)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/message"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.roleplay.send_turn(int(parts[2]), pid, str(body.get("text") or ""))
                    self._send_json(res, 400 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/finish"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    sess = ctx.db.get_roleplay_session(int(parts[2]), pid)
                    if not sess:
                        self._send_json({"error": "Session not found"}, 404)
                        return
                    upd, prof = ctx.db.update_roleplay_session(
                        int(parts[2]),
                        pid,
                        messages=sess["messages"],
                        used_word_ids=sess["used_word_ids"],
                        xp_delta=0,
                        status="completed",
                    )
                    self._send_json({"session": upd, "profile": prof})
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path == "/api/phonetics/complete":
                gid = str(body.get("group_id") or "").strip()
                if gid != "mixed" and gid not in MINIMAL_PAIR_GROUPS_BY_ID:
                    self._send_json({"error": "Невідома група звуків"}, 400)
                    return
                res = ctx.db.record_phonetics_session(
                    profile_id=pid,
                    group_id=gid,
                    mode=str(body.get("mode") or "ear"),
                    correct=int(body.get("correct", 0) or 0),
                    total=int(body.get("total", 1) or 1),
                )
                self._send_json(res)
                return

            if path == "/api/tts/cache/clear":
                removed = ctx.tts.clear_cache()
                self._send_json({"removed": removed, "cache": ctx.tts.get_cache_stats()})
                return

            if path == "/api/ai/test":
                self._send_json(ctx.ai.test_connection())
                return

            self._send_json({"error": "Endpoint not found"}, 404)

        # ---------------- API PUT ----------------

        def _handle_api_put(self, path: str, query: dict[str, list[str]], body: dict[str, Any]) -> None:
            pid = self._profile_id(query)

            if path.startswith("/api/profiles/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid profile id"}, 400)
                    return
                updated = ctx.db.update_profile(int(id_str), body)
                if not updated:
                    self._send_json({"error": "Profile not found"}, 404)
                    return
                self._send_json({"profile": updated, "profiles": ctx.db.list_profiles()})
                return

            if path.startswith("/api/words/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid word id"}, 400)
                    return
                updated = ctx.db.update_word(int(id_str), pid, body)
                if not updated:
                    self._send_json({"error": "Word not found"}, 404)
                    return
                self._send_json({"word": updated})
                return

            if path == "/api/game/active":
                ctx.db.save_active_game(pid, body)
                self._send_json({"ok": True})
                return

            if path == "/api/grammar/active":
                ctx.db.save_active_grammar(pid, body)
                self._send_json({"ok": True})
                return

            if path == "/api/updates/config":
                cfg = ctx.updater.save_config(body)
                self._send_json(cfg)
                return

            if path == "/api/settings/app":
                if "lan_access_enabled" in body:
                    ctx.db.set_app_setting("lan_access_enabled", bool(body["lan_access_enabled"]))
                if "vocaflare_api_key" in body:
                    ctx.db.set_app_setting("vocaflare_api_key", str(body["vocaflare_api_key"] or "").strip())
                if "ai_provider" in body and body["ai_provider"] in ("gemini", "groq"):
                    ctx.db.set_app_setting("ai_provider", str(body["ai_provider"]))
                if "ai_api_key" in body:
                    ctx.db.set_app_setting("ai_api_key", str(body["ai_api_key"] or "").strip())
                if "preferred_browser" in body and body["preferred_browser"] in ("auto", "edge", "chrome"):
                    ctx.db.set_app_setting("preferred_browser", str(body["preferred_browser"]))
                app_cfg = ctx.db.get_app_settings()
                self._send_json({
                    "ok": True,
                    "settings": app_cfg,
                    "video_config": {
                        "vocaflare_configured": bool((app_cfg.get("vocaflare_api_key") or "").strip()),
                    },
                    "ai_config": ctx.ai.get_config(),
                    "tts_config": ctx.tts.get_tts_status(),
                    "radar": ctx.placement.build_weak_spot_radar(pid),
                    "preferred_browser": app_cfg.get("preferred_browser", "auto"),
                })
                return

            if path == "/api/placement/submit":
                answers = body.get("answers") if isinstance(body.get("answers"), dict) else {}
                res = ctx.placement.submit_placement(pid, answers)
                self._send_json(res, 201)
                return

            if path == "/api/depth/quiz/complete":
                correct = max(0, int(body.get("correct", 0) or 0))
                total = max(1, int(body.get("total", 1) or 1))
                xp = correct * 8 + (15 if total >= 5 and (correct / total) >= 0.8 else 0)
                prof = ctx.db.award_discovery_xp(pid, xp)
                self._send_json({"xp_earned": xp, "profile": prof})
                return

            # ---- Personalized Stories & AI Roleplay Studio POST ----

            if path == "/api/stories/generate":
                res = ctx.stories.generate_story(
                    pid,
                    genre=str(body.get("genre") or "detective"),
                    length_mode=str(body.get("length_mode") or "medium"),
                    cefr=str(body.get("cefr") or "B1"),
                    word_pool=str(body.get("word_pool") or "smart"),
                    category=str(body.get("category") or ""),
                    word_count=int(body["word_count"]) if body.get("word_count") else None,
                    custom_topic=str(body.get("custom_topic") or ""),
                )
                self._send_json(res, 400 if res.get("error") else 201)
                return

            if path.startswith("/api/stories/") and path.endswith("/save-to-library"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.stories.save_story_to_library(int(parts[2]), pid)
                    self._send_json(res, 404 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid story id"}, 400)
                return

            if path == "/api/roleplay/start":
                res = ctx.roleplay.start_session(
                    pid,
                    scenario_id=str(body.get("scenario_id") or "coffee_shop"),
                    cefr=str(body.get("cefr") or "B1"),
                    card_count=int(body.get("card_count", 10) or 10),
                    selection_mode=str(body.get("selection_mode") or "thematic"),
                    custom_title=str(body.get("custom_title") or ""),
                    custom_ai_role=str(body.get("custom_ai_role") or ""),
                    custom_situation=str(body.get("custom_situation") or ""),
                )
                self._send_json(res, 201)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/message"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.roleplay.send_turn(int(parts[2]), pid, str(body.get("text") or ""))
                    self._send_json(res, 400 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/finish"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    sess = ctx.db.get_roleplay_session(int(parts[2]), pid)
                    if not sess:
                        self._send_json({"error": "Session not found"}, 404)
                        return
                    upd, prof = ctx.db.update_roleplay_session(
                        int(parts[2]),
                        pid,
                        messages=sess["messages"],
                        used_word_ids=sess["used_word_ids"],
                        xp_delta=0,
                        status="completed",
                    )
                    self._send_json({"session": upd, "profile": prof})
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path == "/api/phonetics/complete":
                gid = str(body.get("group_id") or "").strip()
                if gid != "mixed" and gid not in MINIMAL_PAIR_GROUPS_BY_ID:
                    self._send_json({"error": "Невідома група звуків"}, 400)
                    return
                res = ctx.db.record_phonetics_session(
                    profile_id=pid,
                    group_id=gid,
                    mode=str(body.get("mode") or "ear"),
                    correct=int(body.get("correct", 0) or 0),
                    total=int(body.get("total", 1) or 1),
                )
                self._send_json(res)
                return

            if path == "/api/tts/cache/clear":
                removed = ctx.tts.clear_cache()
                self._send_json({"removed": removed, "cache": ctx.tts.get_cache_stats()})
                return

            if path == "/api/ai/test":
                self._send_json(ctx.ai.test_connection())
                return

            self._send_json({"error": "Endpoint not found"}, 404)

        # ---------------- API DELETE ----------------

        def _handle_api_delete(self, path: str, query: dict[str, list[str]]) -> None:
            pid = self._profile_id(query)
            if path == "/api/game/active":
                ctx.db.clear_active_game(pid)
                self._send_json({"ok": True})
                return

            if path == "/api/grammar/active":
                ctx.db.clear_active_grammar(pid)
                self._send_json({"ok": True})
                return

            if path.startswith("/api/stories/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid story id"}, 400)
                    return
                ok = ctx.db.delete_generated_story(int(id_str), pid)
                self._send_json({"deleted": ok}, 200 if ok else 404)
                return

            if path.startswith("/api/roleplay/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid roleplay id"}, 400)
                    return
                ok = ctx.db.delete_roleplay_session(int(id_str), pid)
                self._send_json({"deleted": ok}, 200 if ok else 404)
                return

            if path.startswith("/api/cinema/youtube/"):
                vid = path.split("/")[-1].strip()
                if not vid:
                    self._send_json({"error": "Invalid video id"}, 400)
                    return
                ok = ctx.db.delete_youtube_video(vid)
                self._send_json({"deleted": ok}, 200 if ok else 404)
                return

            if path.startswith("/api/books/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid book id"}, 400)
                    return
                ok = ctx.db.delete_book(int(id_str))
                self._send_json({"deleted": ok}, 200 if ok else 404)
                return

            if path.startswith("/api/words/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid word id"}, 400)
                    return
                ok = ctx.db.delete_word(int(id_str))
                self._send_json({"deleted": ok}, 200 if ok else 404)
                return

            if path.startswith("/api/profiles/"):
                id_str = path.split("/")[-1]
                if not id_str.isdigit():
                    self._send_json({"error": "Invalid profile id"}, 400)
                    return
                ok = ctx.db.delete_profile(int(id_str))
                if not ok:
                    self._send_json({"error": "Не можна видалити останній профіль"}, 400)
                    return
                self._send_json({"deleted": True, "profiles": ctx.db.list_profiles()})
                return

            if path == "/api/placement/submit":
                answers = body.get("answers") if isinstance(body.get("answers"), dict) else {}
                res = ctx.placement.submit_placement(pid, answers)
                self._send_json(res, 201)
                return

            if path == "/api/depth/quiz/complete":
                correct = max(0, int(body.get("correct", 0) or 0))
                total = max(1, int(body.get("total", 1) or 1))
                xp = correct * 8 + (15 if total >= 5 and (correct / total) >= 0.8 else 0)
                prof = ctx.db.award_discovery_xp(pid, xp)
                self._send_json({"xp_earned": xp, "profile": prof})
                return

            # ---- Personalized Stories & AI Roleplay Studio POST ----

            if path == "/api/stories/generate":
                res = ctx.stories.generate_story(
                    pid,
                    genre=str(body.get("genre") or "detective"),
                    length_mode=str(body.get("length_mode") or "medium"),
                    cefr=str(body.get("cefr") or "B1"),
                    word_pool=str(body.get("word_pool") or "smart"),
                    category=str(body.get("category") or ""),
                    word_count=int(body["word_count"]) if body.get("word_count") else None,
                    custom_topic=str(body.get("custom_topic") or ""),
                )
                self._send_json(res, 400 if res.get("error") else 201)
                return

            if path.startswith("/api/stories/") and path.endswith("/save-to-library"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.stories.save_story_to_library(int(parts[2]), pid)
                    self._send_json(res, 404 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid story id"}, 400)
                return

            if path == "/api/roleplay/start":
                res = ctx.roleplay.start_session(
                    pid,
                    scenario_id=str(body.get("scenario_id") or "coffee_shop"),
                    cefr=str(body.get("cefr") or "B1"),
                    card_count=int(body.get("card_count", 10) or 10),
                    selection_mode=str(body.get("selection_mode") or "thematic"),
                    custom_title=str(body.get("custom_title") or ""),
                    custom_ai_role=str(body.get("custom_ai_role") or ""),
                    custom_situation=str(body.get("custom_situation") or ""),
                )
                self._send_json(res, 201)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/message"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    res = ctx.roleplay.send_turn(int(parts[2]), pid, str(body.get("text") or ""))
                    self._send_json(res, 400 if res.get("error") else 200)
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path.startswith("/api/roleplay/") and path.endswith("/finish"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    sess = ctx.db.get_roleplay_session(int(parts[2]), pid)
                    if not sess:
                        self._send_json({"error": "Session not found"}, 404)
                        return
                    upd, prof = ctx.db.update_roleplay_session(
                        int(parts[2]),
                        pid,
                        messages=sess["messages"],
                        used_word_ids=sess["used_word_ids"],
                        xp_delta=0,
                        status="completed",
                    )
                    self._send_json({"session": upd, "profile": prof})
                    return
                self._send_json({"error": "Invalid roleplay id"}, 400)
                return

            if path == "/api/phonetics/complete":
                gid = str(body.get("group_id") or "").strip()
                if gid != "mixed" and gid not in MINIMAL_PAIR_GROUPS_BY_ID:
                    self._send_json({"error": "Невідома група звуків"}, 400)
                    return
                res = ctx.db.record_phonetics_session(
                    profile_id=pid,
                    group_id=gid,
                    mode=str(body.get("mode") or "ear"),
                    correct=int(body.get("correct", 0) or 0),
                    total=int(body.get("total", 1) or 1),
                )
                self._send_json(res)
                return

            if path == "/api/tts/cache/clear":
                removed = ctx.tts.clear_cache()
                self._send_json({"removed": removed, "cache": ctx.tts.get_cache_stats()})
                return

            if path == "/api/ai/test":
                self._send_json(ctx.ai.test_connection())
                return

            self._send_json({"error": "Endpoint not found"}, 404)

    return LexiQuestHandler


def create_server(app_root: Path, port: int = 8795, host: str | None = None, db_path: Path | None = None) -> tuple[ThreadingHTTPServer, AppContext]:
    ctx = AppContext(app_root=app_root, db_path=db_path, port=port)
    lan_enabled = ctx.db.get_app_settings().get("lan_access_enabled", "false") == "true"
    bind_host = host or ("0.0.0.0" if lan_enabled else "127.0.0.1")
    ctx.host = bind_host
    handler = make_handler(ctx)
    # On Windows, SO_REUSEADDR allows two different processes to bind the same port silently!
    ThreadingHTTPServer.allow_reuse_address = os.name != "nt"
    server = ThreadingHTTPServer((bind_host, port), handler)
    ctx.port = server.server_address[1]
    ctx.server = server
    return server, ctx
