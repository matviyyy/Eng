"""Multi-threaded HTTP REST API and static frontend server for LexiQuest."""

from __future__ import annotations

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

from backend.database import Database
from backend.dictionary_service import DictionaryService
from backend.srs import build_unified_session, compute_srs_update
from backend.updater import UpdateManager

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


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
        self.dictionary = DictionaryService(self.db)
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
            raw = self.rfile.read(min(length, 10 * 1024 * 1024))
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
                self._send_json({
                    "active_profile_id": pid,
                    "profile": ctx.db.get_profile(pid),
                    "profiles": ctx.db.list_profiles(),
                    "stats": ctx.db.get_statistics(pid),
                    "categories": ctx.db.get_categories(pid),
                    "update_config": ctx.updater.get_config(),
                    "active_game": ctx.db.get_active_game(pid),
                    "network": {
                        "local_url": f"http://127.0.0.1:{ctx.port}",
                        "lan_url": f"http://{lan_ip}:{ctx.port}",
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
                examples = [e for e in (body.get("examples") or []) if isinstance(e, dict) and (e.get("en") or "").strip()]
                # Ensure 3 example sentences automatically if fewer were supplied!
                if len(examples) < 3:
                    enriched = ctx.dictionary.lookup_word_details(word_txt)
                    seen_en = {e["en"].strip().lower() for e in examples}
                    for ex in enriched.get("examples", []):
                        if len(examples) >= 3:
                            break
                        if ex["en"].strip().lower() not in seen_en:
                            examples.append(ex)
                            seen_en.add(ex["en"].strip().lower())
                body["examples"] = examples[:3]
                word_obj, created = ctx.db.add_word(pid, body)
                self._send_json({"word": word_obj, "created": created, "profile": ctx.db.get_profile(pid)}, 201 if created else 200)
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

            if path == "/api/updates/config":
                cfg = ctx.updater.save_config(body)
                self._send_json(cfg)
                return

            if path == "/api/settings/app":
                if "lan_access_enabled" in body:
                    ctx.db.set_app_setting("lan_access_enabled", bool(body["lan_access_enabled"]))
                self._send_json({"ok": True, "settings": ctx.db.get_app_settings()})
                return

            self._send_json({"error": "Endpoint not found"}, 404)

        # ---------------- API DELETE ----------------

        def _handle_api_delete(self, path: str, query: dict[str, list[str]]) -> None:
            pid = self._profile_id(query)
            if path == "/api/game/active":
                ctx.db.clear_active_game(pid)
                self._send_json({"ok": True})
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
