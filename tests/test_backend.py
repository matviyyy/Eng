"""Comprehensive automated tests for LexiQuest backend, SRS, dictionary service, API, and auto-updater."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_ROOT))

from backend.database import Database
from backend.dictionary_service import DictionaryService
from backend.server import create_server
from backend.srs import build_unified_session, compute_srs_update, mask_word_in_sentence
from backend.updater import UpdateManager, is_newer_version


class LexiQuestTestSuite(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.db_path = self.tmp_path / "test.db"
        self.db = Database(self.db_path)
        self.dict_svc = DictionaryService(self.db)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_01_multi_profile_seed_and_shared_vs_personal(self):
        profiles = self.db.list_profiles()
        self.assertEqual(len(profiles), 2)
        p1, p2 = profiles[0]["id"], profiles[1]["id"]

        # Starter words seeded & each has 3 examples
        w1 = self.db.list_words(p1)
        self.assertGreaterEqual(len(w1), 20)
        for w in w1:
            self.assertEqual(len(w["examples"]), 3, f"Starter word {w['word']} should have 3 examples")

        # Add shared word as P1 -> visible in P2 too!
        shared_word, created = self.db.add_word(p1, {
            "word": "luminous",
            "translation": "сяючий",
            "is_shared": True,
            "examples": [
                {"en": "The luminous moon lit up the quiet sea.", "uk": "Сяючий місяць освітив тихе море."},
                {"en": "She wore a luminous smile after winning.", "uk": "Вона сяяла усмішкою після перемоги."},
                {"en": "Luminous paint glows softly in the dark.", "uk": "Сяюча фарба м'яко світиться в темряві."},
            ],
        })
        self.assertTrue(created)
        self.assertIsNotNone(self.db.find_word_by_text("luminous", p2))

        # Add personal word as P2 -> NOT visible in P1!
        _, created2 = self.db.add_word(p2, {
            "word": "whimsical",
            "translation": "химерний",
            "is_shared": False,
            "examples": [
                {"en": "The café has a whimsical vintage design.", "uk": "Кав'ярня має химерний вінтажний дизайн."},
                {"en": "He told a whimsical story to the kids.", "uk": "Він розповів дітям казкову історію."},
                {"en": "Her whimsical drawings cheered everyone up.", "uk": "Її химерні малюнки підняли всім настрій."},
            ],
        })
        self.assertTrue(created2)
        self.assertIsNotNone(self.db.find_word_by_text("whimsical", p2))
        self.assertIsNone(self.db.find_word_by_text("whimsical", p1))

        # Progress on shared word is completely independent per profile!
        new_srs = compute_srs_update(shared_word, is_correct=True, response_ms=2200, game_mode="cloze")
        self.db.record_review_and_update_progress(p1, shared_word["id"], "cloze", True, 2200, False, 15, new_srs, example_index=0)
        p1_word = self.db.get_word(shared_word["id"], p1)
        p2_word = self.db.get_word(shared_word["id"], p2)
        self.assertGreater(p1_word["mastery_level"], 0)
        self.assertEqual(p2_word["mastery_level"], 0)

        # When BOTH study on same day, duo_sync achievement unlocks!
        new_srs2 = compute_srs_update(p2_word, is_correct=True, response_ms=2000, game_mode="choice")
        self.db.record_review_and_update_progress(p2, shared_word["id"], "choice", True, 2000, False, 12, new_srs2, example_index=1)
        unlocked_p2 = self.db.evaluate_achievements(p2)
        self.assertTrue(any(a["id"] == "duo_sync" for a in unlocked_p2))

    def test_02_spelling_suggestions_and_three_examples(self):
        # Typo fix: recieve -> suggests receive!
        sug_typo = self.dict_svc.suggest_spellings("recieve")
        words_typo = [s["word"] for s in sug_typo["suggestions"]]
        self.assertIn("receive", words_typo, f"Expected 'receive' in suggestions: {words_typo}")
        self.assertGreaterEqual(len(words_typo), 3)

        # UK/US spelling variants: color -> includes colour!
        sug_color = self.dict_svc.suggest_spellings("color")
        words_color = [s["word"] for s in sug_color["suggestions"]]
        self.assertIn("colour", words_color, f"Expected 'colour' in UK/US suggestions: {words_color}")

        # Ukrainian -> English suggestions
        sug_uk = self.dict_svc.suggest_spellings("натхнення")
        self.assertTrue(sug_uk["is_ukrainian"])
        self.assertGreaterEqual(len(sug_uk["suggestions"]), 1)

        # OpenDictionary v3 irregular verb lookup (choose -> chose/chosen + verified MP3 + 3 examples!)
        irreg = self.dict_svc.lookup_word_details("choose", preferred_accent="en-US")
        self.assertEqual(irreg["source"], "opendictionary_v3")
        self.assertIn("chose", [v.lower() for v in irreg["spelling_variants"]])
        self.assertTrue(irreg["audio_url"].startswith("https://"))
        self.assertEqual(len(irreg["examples"]), 3)
        masked_irreg, form_irreg = mask_word_in_sentence("I chose a nice ripe apple from the fruit bowl.", "choose", irreg["spelling_variants"])
        self.assertIn("_____", masked_irreg)
        self.assertEqual(form_irreg.lower(), "chose")

        # Live lookup of a non-starter word guarantees 3 rich 10-15 word examples with Ukrainian translations!
        details = self.dict_svc.lookup_word_details("accomplish")
        self.assertEqual(details["word"], "accomplish")
        self.assertTrue(details["translation"])
        self.assertEqual(len(details["examples"]), 3)
        for ex in details["examples"]:
            self.assertTrue(ex["en"].strip())
            self.assertTrue(ex["uk"].strip())
            wc = len(ex["en"].split())
            self.assertGreaterEqual(wc, 9, f"Sentence too short ({wc} words): {ex['en']}")
            self.assertLessEqual(wc, 16, f"Sentence too long ({wc} words): {ex['en']}")

    def test_03_unified_game_session_and_cloze_masking(self):
        masked, form = mask_word_in_sentence("She achieved remarkable progress today.", "achieve")
        self.assertIn("_____", masked)
        self.assertEqual(form.lower(), "achieved")

        words = self.db.list_words(1)
        session = build_unified_session(words, session_type="smart_mix", length="standard")
        self.assertGreaterEqual(len(session["rounds"]), 10)
        modes_present = {r["mode"] for r in session["rounds"]}
        # Unified session combines multiple distinct game formats + boss finale!
        self.assertGreaterEqual(len(modes_present), 4, f"Expected >=4 unified modes, got {modes_present}")
        self.assertIn("speed_match", modes_present)
        self.assertEqual(session["rounds"][-1]["mode"], "speed_match")

        # Verify FSRS full lifecycle:
        # 1) Day 0 Session 1: 3 correct answers in one sitting stay in 'learning' at +4h (evening step, NEVER jumping to +1d or +3d!)
        w0 = {
            "mastery_level": 0, "ease_factor": 2.5, "interval_days": 0.0, "repetitions": 0,
            "lapses": 0, "streak_correct": 0, "total_correct": 0, "total_wrong": 0,
            "avg_response_ms": 0, "fsrs_stability": 0.0, "fsrs_difficulty": 5.0,
            "fsrs_state": "new", "learning_step": 0, "next_review_at": None, "last_reviewed_at": None,
        }
        s1 = compute_srs_update(w0, is_correct=True, game_mode="choice", target_retention=0.90, same_day_hours=4.0)
        self.assertEqual(s1["fsrs_state"], "learning")
        self.assertAlmostEqual(s1["interval_days"], 4.0 / 24.0, places=2)
        s2 = compute_srs_update(s1, is_correct=True, game_mode="cloze", target_retention=0.90, same_day_hours=4.0)
        self.assertEqual(s2["fsrs_state"], "learning")
        self.assertEqual(s2["next_review_at"], s1["next_review_at"])  # Same 4h evening slot!
        s3 = compute_srs_update(s2, is_correct=True, game_mode="speed_match", target_retention=0.90, same_day_hours=4.0)
        self.assertEqual(s3["fsrs_state"], "learning")
        self.assertEqual(s3["next_review_at"], s1["next_review_at"])

        # 2) Day 0 Evening check-in (4h later, now due) -> graduates to 'review' at ~1 day (tomorrow after sleep!)
        s_eve = compute_srs_update({**s3, "next_review_at": "2020-01-01T00:00:00Z"}, is_correct=True, game_mode="cloze", target_retention=0.90)
        self.assertEqual(s_eve["fsrs_state"], "review")
        self.assertGreaterEqual(s_eve["interval_days"], 0.9)
        self.assertLessEqual(s_eve["interval_days"], 1.5)

        # 3) Day 1 Review -> expands to ~2.5-4.5 days
        s_d1 = compute_srs_update({**s_eve, "next_review_at": "2020-01-01T00:00:00Z"}, is_correct=True, game_mode="letter_forge", target_retention=0.90)
        self.assertGreaterEqual(s_d1["interval_days"], 2.4)
        self.assertLessEqual(s_d1["interval_days"], 5.5)

        # 4) Soft Relearning on mistake for a mature 30-day word -> 15m refresh, preserves partial stability (~5d, NOT 0!)
        mature = {**s_d1, "fsrs_state": "review", "fsrs_stability": 30.0, "interval_days": 30.0, "mastery_level": 5, "next_review_at": "2020-01-01T00:00:00Z"}
        s_lapse = compute_srs_update(mature, is_correct=False, game_mode="spell_recall", target_retention=0.90)
        self.assertEqual(s_lapse["fsrs_state"], "relearning")
        self.assertGreater(s_lapse["fsrs_stability"], 4.0)
        s_recover = compute_srs_update({**s_lapse, "next_review_at": "2020-01-01T00:00:00Z"}, is_correct=True, game_mode="spell_recall", target_retention=0.90)
        self.assertEqual(s_recover["fsrs_state"], "review")
        self.assertGreater(s_recover["interval_days"], 4.0)

        # 5) Retention sensitivity: 0.94 tighter than 0.90, 0.85 wider than 0.90
        r94 = compute_srs_update({**s_eve, "next_review_at": "2020-01-01T00:00:00Z"}, is_correct=True, game_mode="choice", target_retention=0.94)
        r85 = compute_srs_update({**s_eve, "next_review_at": "2020-01-01T00:00:00Z"}, is_correct=True, game_mode="choice", target_retention=0.85)
        self.assertLess(r94["interval_days"], r85["interval_days"])

    def test_04_auto_updater_build_check_and_safe_apply(self):
        self.assertTrue(is_newer_version("1.0.1", "1.0.0"))
        self.assertTrue(is_newer_version("1.2.0", "1.1.9"))
        self.assertFalse(is_newer_version("1.0.0", "1.0.0"))

        # Clone app into isolated fake installation directory to test real update end-to-end!
        install_dir = self.tmp_path / "install_copy"
        install_dir.mkdir()
        for item in ["backend", "frontend", "run.py", "version.json", "LexiQuest.bat"]:
            src = APP_ROOT / item
            dst = install_dir / item
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
            elif src.exists():
                shutil.copy2(src, dst)

        user_db = Database(install_dir / "data" / "lexiquest.db")
        user_db.add_word(1, {
            "word": "cherish",
            "translation": "цінувати",
            "examples": [
                {"en": "I cherish every peaceful morning.", "uk": "Я ціную кожен спокійний ранок."},
                {"en": "Cherish the memories you make together.", "uk": "Бережи спогади, які ви створюєте разом."},
                {"en": "They cherish their family traditions.", "uk": "Вони бережуть сімейні традиції."},
            ],
        })

        # Verify user's database, profile XP, FSRS progress, paused game & custom word ALL survived 100% intact!
        user_db.update_profile(1, {"name": "Матвій", "daily_new_limit": 12})
        w_cherish = user_db.find_word_by_text("cherish", 1)
        srs_up = compute_srs_update(w_cherish, is_correct=True, game_mode="cloze")
        user_db.record_review_and_update_progress(1, w_cherish["id"], "cloze", True, 2100, False, 15, srs_up, example_index=0)
        user_db.save_active_game(1, {"index": 3, "rounds": [{"mode": "choice"}] * 8, "combo": 2})

        # Build a v1.2.0 release into shared folder using real source copy
        rel_source_dir = self.tmp_path / "rel_source"
        shutil.copytree(install_dir, rel_source_dir, ignore=shutil.ignore_patterns("data"))
        release_share = self.tmp_path / "shared_updates_folder"
        builder = UpdateManager(rel_source_dir, Database(self.tmp_path / "builder.db"))
        bundle = builder.build_release_bundle(output_dir=release_share, new_version="9.9.9", changelog_note="Тестове оновлення")
        self.assertTrue(bundle["ok"])
        self.assertTrue(Path(bundle["zip_path"]).exists())

        # Now check & apply update on user's install_dir!
        updater = UpdateManager(install_dir, user_db)
        updater.save_config({"source_type": "folder", "source_value": str(release_share), "auto_update_enabled": True})
        chk = updater.check_for_updates()
        self.assertTrue(chk["update_available"], f"Update check failed: {chk}")
        self.assertEqual(chk["latest_version"], "9.9.9")

        applied = updater.apply_update(download_url=chk["download_url"], source_type="folder", expected_sha256=chk["sha256"])
        self.assertTrue(applied["ok"], f"Apply failed: {applied}")
        self.assertEqual(applied["new_version"], "9.9.9")
        self.assertTrue(Path(applied["backup_path"]).exists())

        # Verify ALL data & progress survived 100% intact after update!
        reloaded_db = Database(install_dir / "data" / "lexiquest.db")
        reloaded_prof = reloaded_db.get_profile(1)
        self.assertEqual(reloaded_prof["name"], "Матвій")
        self.assertEqual(reloaded_prof["daily_new_limit"], 12)
        self.assertGreater(reloaded_prof["xp"], 0)
        reloaded_word = reloaded_db.find_word_by_text("cherish", 1)
        self.assertIsNotNone(reloaded_word)
        self.assertEqual(reloaded_word["mastery_level"], 1)
        self.assertEqual(reloaded_word["fsrs_state"], "learning")
        reloaded_paused = reloaded_db.get_active_game(1)
        self.assertIsNotNone(reloaded_paused)
        self.assertEqual(reloaded_paused["index"], 3)

    def test_05_http_api_end_to_end(self):
        server, _ = create_server(APP_ROOT, port=0, host="127.0.0.1", db_path=self.db_path)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{port}"
            def call(method, path, payload=None, headers=None):
                data = json.dumps(payload).encode("utf-8") if payload is not None else None
                req = urllib.request.Request(
                    base + path,
                    data=data,
                    method=method,
                    headers={"Content-Type": "application/json", **(headers or {})},
                )
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            st, boot = call("GET", "/api/bootstrap")
            self.assertEqual(st, 200)
            self.assertEqual(len(boot["profiles"]), 2)
            self.assertGreaterEqual(boot["stats"]["summary"]["total_words"], 20)

            # Add word via API without examples -> server guarantees 3 examples!
            st, added = call("POST", "/api/words", {"word": "gratitude", "translation": "вдячність", "is_shared": True})
            self.assertEqual(st, 201)
            self.assertEqual(len(added["word"]["examples"]), 3)

            # Install pack via API
            st, pk = call("POST", "/api/packs/it_tech/install", {"is_shared": True})
            self.assertEqual(st, 200)
            self.assertGreater(pk["added"], 0)

            # 1) Start primary 'learn_new' with custom word_count=5 -> Discovery for ALL 5 + mixed formats + Boss!
            st, sess = call("POST", "/api/game/session/start", {"session_type": "learn_new", "word_count": 5})
            self.assertEqual(st, 200)
            self.assertEqual(sess["word_count"], 5)
            self.assertTrue(sess["affects_progress"])
            self.assertEqual(sum(1 for r in sess["rounds"] if r["mode"] == "discovery"), 5)
            self.assertEqual(sess["rounds"][-1]["mode"], "speed_match")

            # 2) Save paused active game, read it back via /api/game/active & /api/bootstrap!
            st, _ = call("PUT", "/api/game/active", {"session": sess, "rounds": sess["rounds"], "index": 4, "combo": 3})
            self.assertEqual(st, 200)
            st, act = call("GET", "/api/game/active")
            self.assertEqual(st, 200)
            self.assertEqual(act["active_game"]["index"], 4)

            # 3) Practice-only mode ('weak_words') MUST NOT affect stats, XP, or word progress!
            st, before_stats = call("GET", "/api/stats")
            st, prac_sess = call("POST", "/api/game/session/start", {"session_type": "weak_words", "length": "quick"})
            self.assertEqual(st, 200)
            self.assertFalse(prac_sess["affects_progress"])
            prac_round = next(r for r in prac_sess["rounds"] if r.get("word_id"))
            st, prac_ans = call("POST", "/api/game/answer", {
                "word_id": prac_round["word_id"],
                "game_mode": prac_round["mode"],
                "is_correct": True,
                "affects_progress": False,
            })
            self.assertEqual(st, 200)
            self.assertTrue(prac_ans["practice_only"])
            self.assertEqual(prac_ans["xp_earned"], 0)
            st, prac_fin = call("POST", "/api/game/session/finish", {
                "session_type": "weak_words",
                "affects_progress": False,
                "total_rounds": 4,
                "correct_rounds": 4,
            })
            self.assertTrue(prac_fin["practice_only"])
            st, after_prac_stats = call("GET", "/api/stats")
            self.assertEqual(before_stats["profile"]["xp"], after_prac_stats["profile"]["xp"])
            self.assertEqual(before_stats["summary"]["total_reviews"], after_prac_stats["summary"]["total_reviews"])

            # 4) Graded answer & finish DO update XP, progress & achievements, and clear active_game!
            first_graded = next(r for r in sess["rounds"] if r.get("word_id") and r["mode"] != "discovery")
            st, ans = call("POST", "/api/game/answer", {
                "word_id": first_graded["word_id"],
                "game_mode": first_graded["mode"],
                "is_correct": True,
                "response_ms": 1800,
                "combo": 1,
                "example_index": 0,
                "affects_progress": True,
            })
            self.assertEqual(st, 200)
            self.assertGreater(ans["xp_earned"], 0)

            st, fin = call("POST", "/api/game/session/finish", {
                "session_type": "learn_new",
                "affects_progress": True,
                "total_rounds": 8,
                "correct_rounds": 8,
                "max_combo": 8,
                "total_xp": 140,
                "bonus_xp": 50,
                "boss_cleared": True,
                "duration_seconds": 65,
            })
            self.assertEqual(st, 200)
            self.assertTrue(any(a["id"] == "first_step" for a in fin["newly_unlocked"]))
            st, act_after = call("GET", "/api/game/active")
            self.assertIsNone(act_after["active_game"])

            # HTML index served cleanly
            with urllib.request.urlopen(base + "/", timeout=5) as r:
                html = r.read().decode("utf-8")
                self.assertIn("LexiQuest", html)
        finally:
            server.shutdown()
            server.server_close()

    def test_06_reader_parsers_and_discovery_apis(self):
        import base64
        import io
        import zipfile
        from backend.reader_service import parse_uploaded_file

        # 1) Test EPUB parser (pure stdlib ZIP + OPF + XHTML)
        epub_buf = io.BytesIO()
        with zipfile.ZipFile(epub_buf, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
            zf.writestr(
                "OEBPS/content.opf",
                '<?xml version="1.0"?><package><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Sample EPUB</dc:title><dc:creator>Jane Doe</dc:creator></metadata>'
                '<manifest><item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>'
                '<spine><itemref idref="ch1"/></spine></package>',
            )
            zf.writestr("OEBPS/ch1.xhtml", "<html><head><title>Chapter One</title></head><body><p>Curiosity is the compass that guides every lifelong learner through unfamiliar territory every single day.</p></body></html>")
        parsed_epub = parse_uploaded_file("sample.epub", epub_buf.getvalue())
        self.assertEqual(parsed_epub["title"], "Sample EPUB")
        self.assertEqual(parsed_epub["author"], "Jane Doe")
        self.assertEqual(parsed_epub["format"], "epub")
        self.assertGreater(parsed_epub["total_words"], 10)

        # 2) Test FB2 parser
        fb2_xml = b'<?xml version="1.0" encoding="utf-8"?><FictionBook><description><title-info><author><first-name>Arthur</first-name><last-name>Doyle</last-name></author><book-title>FB2 Story</book-title></title-info></description><body><section><title><p>Part 1</p></title><p>Sherlock Holmes observed the dusty footsteps near the quiet fireplace with remarkable precision.</p></section></body></FictionBook>'
        parsed_fb2 = parse_uploaded_file("story.fb2", fb2_xml)
        self.assertEqual(parsed_fb2["title"], "FB2 Story")
        self.assertEqual(parsed_fb2["author"], "Arthur Doyle")
        self.assertEqual(len(parsed_fb2["chapters"]), 1)

        # 3) Test DOCX & SRT parsers
        docx_buf = io.BytesIO()
        with zipfile.ZipFile(docx_buf, "w") as zf:
            zf.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Reading authentic English stories builds deep intuition for grammar and vocabulary.</w:t></w:r></w:p></w:body></w:document>')
        parsed_docx = parse_uploaded_file("notes.docx", docx_buf.getvalue())
        self.assertEqual(parsed_docx["format"], "docx")
        self.assertGreater(parsed_docx["total_words"], 8)

        srt_raw = b"1\n00:00:01,000 --> 00:00:04,000\nNever take good moments for granted.\n\n2\n00:00:05,000 --> 00:00:08,000\nEvery small step counts.\n"
        parsed_srt = parse_uploaded_file("movie.srt", srt_raw)
        self.assertEqual(parsed_srt["format"], "srt")
        self.assertIn("Never take good moments", parsed_srt["chapters"][0]["paragraphs"][0])

        # 4) Test HTTP endpoints for Books, Inline Phrase Lookup, Context Save, Video Clips & Trivia
        server, _ = create_server(APP_ROOT, port=0, host="127.0.0.1", db_path=self.db_path)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{port}"
            def call(method, path, payload=None):
                data = json.dumps(payload).encode("utf-8") if payload is not None else None
                req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            st, up = call("POST", "/api/books/upload", {
                "filename": "sample.epub",
                "content_base64": base64.b64encode(epub_buf.getvalue()).decode("ascii"),
            })
            self.assertEqual(st, 201)
            bid = up["book"]["id"]

            st, prog = call("POST", f"/api/books/{bid}/progress", {"chapter_index": 0, "page_index": 1, "scroll_pct": 42.5})
            self.assertEqual(st, 200)
            self.assertEqual(prog["progress"]["page_index"], 1)

            st, lkp = call("POST", "/api/reader/lookup", {
                "text": "take for granted",
                "context_sentence": "People often take for granted the quiet support of their closest friends.",
                "book_id": bid,
            })
            self.assertEqual(st, 200)
            self.assertTrue(lkp["is_phrase"])
            self.assertTrue(lkp["translation"])

            st, saved = call("POST", "/api/reader/quick-save", {
                "text": "lifelong",
                "translation": "довічний",
                "context_sentence": "Curiosity is the compass that guides every lifelong learner through unfamiliar territory.",
                "category": "Читалка",
                "book_id": bid,
            })
            self.assertEqual(st, 201)
            self.assertEqual(len(saved["word"]["examples"]), 3)
            self.assertIn("Curiosity is the compass", saved["word"]["examples"][0]["en"])

            st, vid = call("GET", "/api/video-clips?word=resilient")
            self.assertEqual(st, 200)
            self.assertIn("youglish_urls", vid)
            self.assertIn("us", vid["youglish_urls"])

            st, trv = call("POST", "/api/discover/trivia/complete", {"correct": 5, "total": 5})
            self.assertEqual(st, 200)
            self.assertGreater(trv["xp_earned"], 0)

            st, dl = call("DELETE", f"/api/books/{bid}")
            self.assertEqual(st, 200)
            self.assertTrue(dl["deleted"])
        finally:
            server.shutdown()
            server.server_close()

    def test_07_grammar_academy_generator_languagetool_and_bundle_privacy(self):
        import zipfile
        from backend.grammar_data import GRAMMAR_TOPICS
        from backend.grammar_engine import generate_exercises, normalize_grammar_answer

        # 1) Every single one of the 24 A1-C1 topics must generate clean procedural drills!
        self.assertGreaterEqual(len(GRAMMAR_TOPICS), 24)
        for t in GRAMMAR_TOPICS:
            items = generate_exercises(t["id"], count=5, mode="mixed")
            self.assertGreaterEqual(len(items), 3, f"Too few items for {t['id']}")
            for it in items:
                self.assertTrue(it["prompt"])
                self.assertTrue(it["answer"])
                self.assertTrue(it["explanation_uk"])

        self.assertEqual(normalize_grammar_answer("She does not work"), normalize_grammar_answer("she doesn't work!"))

        # 2) HTTP API E2E: topics, procedural generator, live LanguageTool sentence check, mastery completion
        server, _ = create_server(APP_ROOT, port=0, host="127.0.0.1", db_path=self.db_path)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{port}"
            def call(method, path, payload=None):
                data = json.dumps(payload).encode("utf-8") if payload is not None else None
                req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            st, t_res = call("GET", "/api/grammar/topics")
            self.assertEqual(st, 200)
            self.assertEqual(t_res["summary"]["total_topics"], len(GRAMMAR_TOPICS))

            st, ex_res = call("POST", "/api/grammar/exercises", {"topic_id": "present_perfect_vs_past_simple", "count": 6, "mode": "mixed"})
            self.assertEqual(st, 200)
            self.assertEqual(len(ex_res["exercises"]), 6)

            st, chk = call("POST", "/api/grammar/check-sentence", {
                "sentence": "She don't like coffee yesterday.",
                "topic_id": "past_simple",
                "include_ai": False,
            })
            self.assertEqual(st, 200)
            self.assertIn("corrected", chk)
            if chk["source"] == "languagetool":
                self.assertGreater(len(chk["issues"]), 0)

            st, fin = call("POST", "/api/grammar/complete", {
                "results": [{"topic_id": "present_simple", "is_correct": True} for _ in range(5)],
            })
            self.assertEqual(st, 200)
            self.assertGreater(fin["xp_earned"], 0)
            self.assertGreaterEqual(fin["progress_map"]["present_simple"]["mastery_pct"], 80)
        finally:
            server.shutdown()
            server.server_close()

        # 3) Privacy check: release .zip MUST NEVER include data/, .db, or any saved API keys!
        self.db.set_app_setting("vocaflare_api_key", "SECRET_VF_123")
        self.db.set_app_setting("ai_api_key", "SECRET_AI_456")
        out_dir = self.tmp_path / "privacy_release"
        updater = UpdateManager(APP_ROOT, self.db)
        bundle = updater.build_release_bundle(output_dir=out_dir)
        self.assertTrue(bundle["ok"])
        with zipfile.ZipFile(bundle["zip_path"], "r") as zf:
            names = zf.namelist()
            self.assertFalse(any(n.startswith("data/") or n.endswith(".db") for n in names))
            for fn in names:
                raw = zf.read(fn)
                self.assertNotIn(b"SECRET_VF_123", raw)
                self.assertNotIn(b"SECRET_AI_456", raw)

    def test_08_fast_translate_background_save_youtube_and_kinogo_subtitles(self):
        # 1) Verify Chrome extension manifest & files exist and are valid JSON
        ext_dir = APP_ROOT / "extension"
        manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["manifest_version"], 3)
        self.assertTrue((ext_dir / "background.js").exists())
        self.assertTrue((ext_dir / "content.js").exists())
        self.assertTrue((ext_dir / "popup.html").exists())

        # 2) HTTP API E2E for fast lookup, prefetch, non-blocking save, YouTube Cinema, and Kinogo subtitle search
        server, _ = create_server(APP_ROOT, port=0, host="127.0.0.1", db_path=self.db_path)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{port}"

            def call(method, path, payload=None):
                data = json.dumps(payload).encode("utf-8") if payload is not None else None
                req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            # Fast lookup (< 1s)
            st, fl = call("POST", "/api/dictionary/fast-lookup", {"word": "resilience"})
            self.assertEqual(st, 200)
            self.assertTrue(fl["translation"])

            # Batch prefetch
            st, pf = call("POST", "/api/dictionary/prefetch", {"words": ["clarity", "momentum", "vivid"]})
            self.assertEqual(st, 200)
            self.assertGreaterEqual(pf["count"], 3)

            # Non-blocking Save BEFORE examples finish loading -> immediate 201 + 3 examples!
            st, saved = call("POST", "/api/words", {
                "word": "eloquence",
                "translation": "красномовність",
                "examples": [],
                "is_shared": True,
            })
            self.assertEqual(st, 201)
            self.assertEqual(len(saved["word"]["examples"]), 3)
            self.assertTrue(saved.get("enriching_in_background"))

            # YouTube Cinema: load video + extract real timestamped captions + save progress + delete
            st, yt = call("POST", "/api/cinema/youtube/load", {"url": "https://www.youtube.com/watch?v=UF8uR6Z6KLc"})
            self.assertEqual(st, 200)
            self.assertEqual(yt["video"]["video_id"], "UF8uR6Z6KLc")
            self.assertGreater(len(yt["video"]["cues"]), 20)

            st, pr = call("POST", "/api/cinema/youtube/progress", {
                "video_id": "UF8uR6Z6KLc",
                "current_sec": 42.5,
                "subtitle_mode": "peek",
            })
            self.assertEqual(st, 200)
            self.assertAlmostEqual(pr["progress"]["current_sec"], 42.5, places=1)

            st, ln = call("POST", "/api/cinema/translate-line", {"text": "Stay hungry, stay foolish."})
            self.assertEqual(st, 200)
            self.assertTrue(ln["uk"])

            st, dl = call("DELETE", "/api/cinema/youtube/UF8uR6Z6KLc")
            self.assertEqual(st, 200)
            self.assertTrue(dl["deleted"])

            # Kinogo Subtitle Search: Cyrillic title -> English IMDb match + OpenSubtitles tracks + raw SRT parse!
            st, titles = call("GET", "/api/subtitles/search-titles?q=%D0%9D%D0%B0%D1%87%D0%B0%D0%BB%D0%BE")
            self.assertEqual(st, 200)
            self.assertGreater(len(titles["results"]), 0)

            st, tracks = call("GET", "/api/subtitles/tracks?imdb_id=tt1375666&kind=movie")
            self.assertEqual(st, 200)
            self.assertGreater(len(tracks["en"]), 0)

            st, parsed = call("POST", "/api/subtitles/fetch", {
                "raw_text": "1\n00:00:01,000 --> 00:00:03,500\nYou mustn't be afraid to dream a little bigger.\n"
            })
            self.assertEqual(st, 200)
            self.assertEqual(parsed["count"], 1)
            self.assertIn("dream a little bigger", parsed["cues"][0]["text"])

            # 3) Activity Rewards & Treats Balance: track video, verify daily cap, redeem balance & stats chart payload
            st, tr1 = call("POST", "/api/activity/track", {"activity_type": "video", "units": 2.0, "note": "YouTube test"})
            self.assertEqual(st, 200)
            self.assertAlmostEqual(tr1["credited_uah"], 2.0, places=2)

            # Hammer video cap (15 UAH/day) -> must never exceed 15 UAH/day!
            for _ in range(8):
                call("POST", "/api/activity/track", {"activity_type": "video", "units": 3.0, "note": "Farm check"})
            st, st_after = call("GET", "/api/stats")
            self.assertEqual(st, 200)
            ar = st_after["activity_rewards"]
            vid_cat = next(c for c in ar["categories"] if c["id"] == "video")
            self.assertAlmostEqual(vid_cat["today_uah"], 15.0, places=2)
            self.assertEqual(len(ar["categories"]), 6)
            self.assertEqual(len(ar["daily_30"]), 30)
            bal_before = ar["balance_uah"]
            self.assertGreaterEqual(bal_before, 15.0)

            # Redeem 10 UAH for treats
            st, rdm = call("POST", "/api/rewards/redeem", {"amount_uah": 10.0, "note": "Кава і круасан"})
            self.assertEqual(st, 200)
            self.assertAlmostEqual(rdm["balance_uah"], bal_before - 10.0, places=2)
        finally:
            server.shutdown()
            server.server_close()

    def test_10_active_grammar_session_persistence(self):
        profiles = self.db.list_profiles()
        p1, p2 = profiles[0]["id"], profiles[1]["id"]

        # DB isolation per profile
        self.assertIsNone(self.db.get_active_grammar(p1))
        sample_state = {
            "screen": "topic",
            "topicId": "present_simple",
            "topicTitle": "Present Simple",
            "topicIcon": "⏰",
            "drillIdx": 3,
            "drillItems": [{"topic_id": "present_simple", "prompt": "She ___ daily.", "answer": "works"}] * 8,
            "drillResults": [{"topic_id": "present_simple", "is_correct": True}] * 3,
        }
        self.db.save_active_grammar(p1, sample_state)
        got_p1 = self.db.get_active_grammar(p1)
        self.assertIsNotNone(got_p1)
        self.assertEqual(got_p1["drillIdx"], 3)
        self.assertEqual(got_p1["topicId"], "present_simple")
        self.assertIn("saved_at", got_p1)
        self.assertIsNone(self.db.get_active_grammar(p2))

        self.db.clear_active_grammar(p1)
        self.assertIsNone(self.db.get_active_grammar(p1))

        # HTTP API round-trip: PUT / GET / bootstrap / topics / complete / DELETE
        sandbox_root = self.tmp_path / "app_grammar_active"
        (sandbox_root / "data").mkdir(parents=True, exist_ok=True)
        shutil.copytree(APP_ROOT / "frontend", sandbox_root / "frontend")
        shutil.copy2(APP_ROOT / "version.json", sandbox_root / "version.json")

        server, ctx = create_server(sandbox_root, port=0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{ctx.port}"

        def call(method: str, path: str, body: dict | None = None, pid: int = 1):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"X-Profile-Id": str(pid)}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            st, empty_res = call("GET", "/api/grammar/active")
            self.assertEqual(st, 200)
            self.assertIsNone(empty_res["active_grammar"])

            st, put_res = call("PUT", "/api/grammar/active", sample_state)
            self.assertEqual(st, 200)
            self.assertTrue(put_res["ok"])

            st, got_res = call("GET", "/api/grammar/active")
            self.assertEqual(st, 200)
            self.assertEqual(got_res["active_grammar"]["drillIdx"], 3)

            st, boot = call("GET", "/api/bootstrap")
            self.assertEqual(st, 200)
            self.assertEqual(boot["active_grammar"]["topicId"], "present_simple")

            st, topics_res = call("GET", "/api/grammar/topics")
            self.assertEqual(st, 200)
            self.assertEqual(topics_res["active_grammar"]["drillIdx"], 3)

            # Completing a grammar session clears saved active grammar
            st, comp = call("POST", "/api/grammar/complete", {
                "results": [{"topic_id": "present_simple", "is_correct": True}] * 4,
            })
            self.assertEqual(st, 200)
            self.assertEqual(comp["total_correct"], 4)

            st, after_comp = call("GET", "/api/grammar/active")
            self.assertEqual(st, 200)
            self.assertIsNone(after_comp["active_grammar"])

            # Save again and explicitly DELETE
            call("PUT", "/api/grammar/active", sample_state)
            st, del_res = call("DELETE", "/api/grammar/active")
            self.assertEqual(st, 200)
            self.assertTrue(del_res["ok"])
            st, after_del = call("GET", "/api/grammar/active")
            self.assertEqual(st, 200)
            self.assertIsNone(after_del["active_grammar"])
        finally:
            server.shutdown()
            server.server_close()

    def test_11_stage1_tts_ai_cache_qr_and_pwa(self):
        from backend.ai_service import AIService, _extract_json_object
        from backend.qr_svg import generate_qr_svg
        from backend.tts_service import TTSService, pcm_to_wav_bytes

        # 1. Pure-stdlib PCM -> WAV conversion
        wav = pcm_to_wav_bytes(b"\x00\x01" * 400, sample_rate=24000)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn(b"WAVE", wav[:16])
        self.assertGreater(len(wav), 800)

        # 2. QR SVG generation for LAN URLs
        svg = generate_qr_svg("http://192.168.1.42:8795")
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)
        with self.assertRaises(ValueError):
            generate_qr_svg("http://example.com/" + "a" * 150)

        # 3. Robust LLM JSON extraction & SQLite AI cache
        self.assertEqual(_extract_json_object('```json\n{"ok": true}\n```'), {"ok": True})
        self.assertEqual(_extract_json_object('Sure! Here is JSON: {"x": 42} hope it helps'), {"x": 42})
        self.db.set_ai_cache("unit:test1", "unit", {"hello": "world"})
        self.assertEqual(self.db.get_ai_cache("unit:test1"), {"hello": "world"})

        # 4. TTSService proxy host allowlist & disk cache stats/clear
        tts = TTSService(self.db, self.tmp_path / "tts_cache_unit")
        with self.assertRaises(ValueError):
            tts.fetch_cached_dictionary_audio("https://evil.example.com/a.mp3")
        self.assertEqual(tts.resolve_gemini_voice("Puck"), "Puck")
        self.assertEqual(tts.resolve_gemini_voice("unknown", "en-GB"), "Zephyr")
        (self.tmp_path / "tts_cache_unit" / "dummy.wav").write_bytes(wav)
        self.assertEqual(tts.get_cache_stats()["files"], 1)
        self.assertEqual(tts.clear_cache(), 1)
        self.assertEqual(tts.get_cache_stats()["files"], 0)

        # 5. Live HTTP integration: bootstrap, profile voice fields, AI test, QR & PWA static files
        sandbox_root = self.tmp_path / "stage1_server_root"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(APP_ROOT / "frontend", sandbox_root / "frontend")
        shutil.copy2(APP_ROOT / "version.json", sandbox_root / "version.json")

        server, ctx = create_server(sandbox_root, port=0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{ctx.port}"

        def call_json(method: str, path: str, body: dict | None = None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"X-Profile-Id": "1"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            st, boot = call_json("GET", "/api/bootstrap")
            self.assertEqual(st, 200)
            self.assertIn("tts_config", boot)
            self.assertIn("ai_config", boot)
            self.assertIn("<svg", boot["network"]["lan_qr_svg"])

            st, upd_p = call_json("PUT", "/api/profiles/1", {
                "tts_engine": "auto",
                "preferred_voice": "Microsoft Ava Online (Natural) - English (United States)",
                "gemini_voice": "Kore",
            })
            self.assertEqual(st, 200)
            self.assertEqual(upd_p["profile"]["gemini_voice"], "Kore")
            self.assertIn("Ava", upd_p["profile"]["preferred_voice"])

            st, app_set = call_json("PUT", "/api/settings/app", {"preferred_browser": "edge"})
            self.assertEqual(st, 200)
            self.assertEqual(app_set["preferred_browser"], "edge")

            st, tts_st = call_json("GET", "/api/tts/status")
            self.assertEqual(st, 200)
            self.assertGreaterEqual(len(tts_st["voices"]), 6)

            st, ai_t = call_json("POST", "/api/ai/test", {})
            self.assertEqual(st, 200)
            self.assertFalse(ai_t["ok"])  # No key configured in fresh sandbox

            # QR endpoint + PWA static assets
            with urllib.request.urlopen(f"{base}/api/qr?text=http://192.168.1.50:8795", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("image/svg+xml", r.headers.get("Content-Type", ""))
                self.assertIn("<svg", r.read().decode("utf-8"))

            for asset in ("/manifest.webmanifest", "/sw.js", "/icons/icon.svg"):
                with urllib.request.urlopen(f"{base}{asset}", timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertGreater(len(r.read()), 50)
        finally:
            server.shutdown()
            server.server_close()

    def test_12_stage2_voice_round_and_minimal_pairs(self):
        from backend.phonetics_data import MINIMAL_PAIR_GROUPS

        # 1. Verify voice_speak round generation & FSRS hard_mode handling
        words = self.db.list_words(1)
        session = build_unified_session(
            all_words=words,
            session_type="learn_new",
            word_count=4,
            enabled_modes=["voice_speak"],
        )
        voice_rounds = [r for r in session["rounds"] if r["mode"] == "voice_speak"]
        self.assertGreaterEqual(len(voice_rounds), 4)
        for vr in voice_rounds:
            self.assertTrue(vr.get("expected"))
            self.assertTrue(vr.get("accepted_answers"))
            self.assertEqual(vr["mode_meta"]["icon"], "🎙️")

        srs_upd = compute_srs_update({"mastery_level": 2, "fsrs_state": "review", "fsrs_stability": 2.0, "interval_days": 2.0, "repetitions": 2}, True, response_ms=2500, game_mode="voice_speak")
        self.assertGreater(srs_upd["fsrs_stability"], 2.0)

        # 2. Verify Minimal Pairs dataset integrity (8 groups, >= 55 pairs, IPA & Ukrainian translations)
        self.assertEqual(len(MINIMAL_PAIR_GROUPS), 8)
        total_pairs = sum(len(g["pairs"]) for g in MINIMAL_PAIR_GROUPS)
        self.assertGreaterEqual(total_pairs, 55)
        for g in MINIMAL_PAIR_GROUPS:
            self.assertTrue(g["tip_uk"] and g["trap_uk"])
            for pair in g["pairs"]:
                self.assertTrue(pair["a"] and pair["b"] and pair["a_ipa"] and pair["b_ipa"])
                self.assertNotEqual(pair["a"].lower(), pair["b"].lower())

        # 3. HTTP integration for /api/phonetics/groups & /api/phonetics/complete
        sandbox_root = self.tmp_path / "stage2_server_root"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(APP_ROOT / "frontend", sandbox_root / "frontend")
        shutil.copy2(APP_ROOT / "version.json", sandbox_root / "version.json")

        server, ctx = create_server(sandbox_root, port=0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{ctx.port}"

        def call_json(method: str, path: str, body: dict | None = None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"X-Profile-Id": "1"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            st, grp = call_json("GET", "/api/phonetics/groups")
            self.assertEqual(st, 200)
            self.assertEqual(grp["summary"]["total_groups"], 8)
            self.assertEqual(grp["summary"]["ear_done"], 0)

            st, comp_ear = call_json("POST", "/api/phonetics/complete", {
                "group_id": "short_i_vs_long_i",
                "mode": "ear",
                "correct": 9,
                "total": 10,
            })
            self.assertEqual(st, 200)
            self.assertGreater(comp_ear["xp_earned"], 0)
            self.assertEqual(comp_ear["accuracy_pct"], 90)

            st, comp_spk = call_json("POST", "/api/phonetics/complete", {
                "group_id": "short_i_vs_long_i",
                "mode": "speak",
                "correct": 7,
                "total": 8,
            })
            self.assertEqual(st, 200)
            self.assertGreater(comp_spk["xp_earned"], 0)

            st, grp2 = call_json("GET", "/api/phonetics/groups")
            self.assertEqual(st, 200)
            self.assertEqual(grp2["summary"]["ear_done"], 10)
            self.assertEqual(grp2["summary"]["speak_done"], 8)
            self.assertEqual(grp2["summary"]["mastered_groups"], 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_13_stage3_i1_radar_and_sentence_mining(self):
        from backend.text_analyzer import analyze_text_coverage, lemmatize_en

        # 1. Lemmatizer checks (irregulars, plurals, -ing, -ed, contractions)
        self.assertEqual(lemmatize_en("went"), "go")
        self.assertEqual(lemmatize_en("children"), "child")
        self.assertEqual(lemmatize_en("running"), "run")
        self.assertEqual(lemmatize_en("studies"), "study")
        self.assertEqual(lemmatize_en("don't"), "do")
        self.assertEqual(lemmatize_en("won't"), "will")

        # 2. Coverage analyzer & mark-known boost
        sample = [
            "We went to the ancient labyrinth where mysterious shadows whispered silently.",
            "The labyrinth felt eerie and enigmatic, yet we kept walking through the labyrinth.",
        ]
        res1 = analyze_text_coverage(sample, known_vocab_map={}, user_known_lemmas=set(), top_n=10)
        self.assertGreater(res1["total_tokens"], 15)
        self.assertGreater(res1["unique_unknown"], 0)
        self.assertEqual(res1["top_unknown"][0]["lemma"], "labyrinth")
        self.assertEqual(res1["top_unknown"][0]["count"], 3)

        # Marking 'labyrinth' as known increases coverage_pct and removes it from top_unknown
        res2 = analyze_text_coverage(sample, known_vocab_map={}, user_known_lemmas={"labyrinth"}, top_n=10)
        self.assertGreater(res2["coverage_pct"], res1["coverage_pct"])
        self.assertFalse(any(x["lemma"] == "labyrinth" for x in res2["top_unknown"]))

        # 3. Sentence Mining 2.0 metadata persistence through DB + background enrichment + update_word!
        sandbox_root = self.tmp_path / "stage3_server_root"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(APP_ROOT / "frontend", sandbox_root / "frontend")
        shutil.copy2(APP_ROOT / "version.json", sandbox_root / "version.json")

        server, ctx = create_server(sandbox_root, port=0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{ctx.port}"

        def call_json(method: str, path: str, body: dict | None = None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"X-Profile-Id": "1"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            # Save a word with YouTube Sentence Mining metadata
            st, saved = call_json("POST", "/api/reader/quick-save", {
                "text": "serendipity",
                "translation": "щасливий випадок",
                "context_sentence": "Finding that old bookstore was pure serendipity.",
                "category": "YouTube: TED",
                "source_type": "youtube",
                "source_video_id": "UF8uR6Z6KLc",
                "source_start_sec": 124.5,
                "source_end_sec": 130.2,
                "source_title": "Steve Jobs Stanford Speech",
            })
            self.assertEqual(st, 201)
            wid = saved["word"]["id"]
            ex0 = saved["word"]["examples"][0]
            self.assertEqual(ex0["source_type"], "youtube")
            self.assertEqual(ex0["source_video_id"], "UF8uR6Z6KLc")
            self.assertAlmostEqual(ex0["source_start_sec"], 124.5, places=1)
            self.assertAlmostEqual(ex0["source_end_sec"], 130.2, places=1)

            # Verify instant translation & enrich_word_missing_fields preserves YouTube clip metadata!
            self.assertTrue(ex0["uk"])
            ctx.db.enrich_word_missing_fields(
                word_id=wid,
                enriched={"examples": [{"en": "Life is full of serendipity.", "uk": "Життя сповнене щасливих випадків."}]},
                replace_en_set=set(),
                context_en="Finding that old bookstore was pure serendipity.",
                context_uk="Знайти ту стару книгарню було справжнім щасливим випадком.",
            )
            after_enr = ctx.db.get_word(wid, 1)
            self.assertEqual(after_enr["examples"][0]["source_video_id"], "UF8uR6Z6KLc")
            self.assertTrue(after_enr["examples"][0]["uk"])

            # Verify HTTP /api/analyzer/coverage & /api/analyzer/mark-known
            st, cov1 = call_json("POST", "/api/analyzer/coverage", {
                "text_blocks": sample,
                "translate_top": False,
                "top_n": 10,
            })
            self.assertEqual(st, 200)
            self.assertEqual(cov1["top_unknown"][0]["lemma"], "labyrinth")

            st, mk = call_json("POST", "/api/analyzer/mark-known", {"lemmas": ["labyrinth"]})
            self.assertEqual(st, 200)
            self.assertEqual(mk["added"], 1)

            st, cov2 = call_json("POST", "/api/analyzer/coverage", {
                "text_blocks": sample,
                "translate_top": False,
                "top_n": 10,
            })
            self.assertEqual(st, 200)
            self.assertGreater(cov2["coverage_pct"], cov1["coverage_pct"])

            # Verify /api/analyzer/coverage by video_id directly (returns YouTube cue timestamps!)
            ctx.db.upsert_youtube_video({
                "video_id": "testVid0001",
                "title": "Test TED Talk",
                "channel": "TED",
                "duration_sec": 120,
                "thumbnail_url": "",
                "cues": [
                    {"start": 5.0, "end": 9.5, "text": "The ancient labyrinth had mysterious corridors."},
                    {"start": 10.0, "end": 14.0, "text": "Walking through that labyrinth felt extraordinary."},
                ],
                "uk_cues": [],
                "caption_source": "manual",
            })
            st, cov_vid = call_json("POST", "/api/analyzer/coverage", {
                "video_id": "testVid0001",
                "translate_top": False,
                "top_n": 10,
            })
            self.assertEqual(st, 200)
            self.assertGreater(cov_vid["total_tokens"], 5)
            self.assertEqual(cov_vid["top_unknown"][0]["source_video_id"], "testVid0001")
        finally:
            server.shutdown()
            server.server_close()

    def test_14_stage4_stories_and_roleplay_fsrs_safety(self):
        from backend.roleplay_service import detect_used_mission_words

        # 1. Word-form & phrasal verb usage detector
        sample_missions = [
            {"id": 1, "word": "negotiate", "spelling_variants": []},
            {"id": 2, "word": "figure out", "spelling_variants": []},
            {"id": 3, "word": "choose", "spelling_variants": ["chose", "chosen"]},
        ]
        found = detect_used_mission_words(
            "Yesterday we negotiated the contract and finally figured out which option she chose.",
            sample_missions,
            already_used_ids=[],
        )
        self.assertEqual(set(found), {1, 2, 3})

        # 2. Live HTTP end-to-end with deterministic mocked AIService (verifies Stories, Roleplay & ZERO FSRS mutation!)
        sandbox_root = self.tmp_path / "stage4_server_root"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(APP_ROOT / "frontend", sandbox_root / "frontend")
        shutil.copy2(APP_ROOT / "version.json", sandbox_root / "version.json")

        server, ctx = create_server(sandbox_root, port=0)
        # Enable AI config & mock LLM responses deterministically
        ctx.db.set_app_setting("ai_provider", "gemini")
        ctx.db.set_app_setting("ai_api_key", "test-mock-key")

        def fake_story_llm(prompt, **kwargs):
            return {
                "title": "The Midnight Negotiation",
                "summary_uk": "Захоплива історія про нічну угоду в старому готелі.",
                "paragraphs": [
                    "It was a vivid evening when Claire decided to negotiate a bold deal at the Grand Hotel.",
                    "Her consistent effort finally led to an unexpected breakthrough before midnight.",
                ],
            }, ""

        def fake_roleplay_llm(messages, **kwargs):
            return {
                "review": {
                    "status": "minor",
                    "corrected": "I would like to negotiate a better price for this consistent service.",
                    "errors_uk": ["Краще використати артикль «a» перед «better price»."],
                    "natural_native": "Could we work out a slightly better rate for ongoing service?",
                    "tip_uk": "Чудове вживання ділової лексики!",
                },
                "reply": "That sounds reasonable! What kind of timeline did you have in mind?",
                "reply_uk": "Звучить розумно! Які терміни ви мали на увазі?",
            }, ""

        ctx.ai.call_json_detailed = fake_story_llm  # type: ignore[method-assign]
        ctx.ai.call_chat_json = fake_roleplay_llm  # type: ignore[method-assign]

        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{ctx.port}"

        def call_json(method: str, path: str, body: dict | None = None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"X-Profile-Id": "1"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            # A) Personalized Story generation & Save to Library
            st, st_res = call_json("POST", "/api/stories/generate", {
                "genre": "detective",
                "length_mode": "medium",
                "cefr": "B1",
                "word_pool": "smart",
                "word_count": 12,
            })
            self.assertEqual(st, 201)
            story = st_res["story"]
            self.assertEqual(story["title"], "The Midnight Negotiation")
            self.assertEqual(len(story["paragraphs"]), 2)

            st, lib_res = call_json("POST", f"/api/stories/{story['id']}/save-to-library", {})
            self.assertEqual(st, 200)
            self.assertTrue(lib_res["book"]["id"])

            # B) Roleplay Studio: 10 mission cards, turn review, XP gain, and STRICT ZERO FSRS MUTATION!
            with ctx.db.connect() as conn:
                fsrs_before = [dict(r) for r in conn.execute("SELECT * FROM user_word_progress ORDER BY profile_id, word_id").fetchall()]
            xp_before = ctx.db.get_profile(1)["xp"]

            st, rp_start = call_json("POST", "/api/roleplay/start", {
                "scenario_id": "job_interview",
                "cefr": "B1",
                "card_count": 10,
                "selection_mode": "thematic",
            })
            self.assertEqual(st, 201)
            rp_sess = rp_start["session"]
            self.assertEqual(len(rp_sess["mission_words"]), 10)
            w0 = rp_sess["mission_words"][0]["word"]
            w1 = rp_sess["mission_words"][1]["word"]

            st, turn = call_json("POST", f"/api/roleplay/{rp_sess['id']}/message", {
                "text": f"I really want to {w0} and make sure we stay {w1} during the project.",
            })
            self.assertEqual(st, 200)
            self.assertEqual(len(turn["newly_used_ids"]), 2)
            self.assertGreaterEqual(turn["xp_gained"], 35)  # 5 turn + 2*15 missions
            self.assertTrue(turn["review"]["natural_native"])
            self.assertTrue(turn["reply"])

            # Verify XP increased while FSRS user_word_progress stayed 100% UNCHANGED!
            xp_after = ctx.db.get_profile(1)["xp"]
            self.assertGreater(xp_after, xp_before)
            with ctx.db.connect() as conn:
                fsrs_after = [dict(r) for r in conn.execute("SELECT * FROM user_word_progress ORDER BY profile_id, word_id").fetchall()]
            self.assertEqual(fsrs_before, fsrs_after)

            st, fin = call_json("POST", f"/api/roleplay/{rp_sess['id']}/finish", {})
            self.assertEqual(st, 200)
            self.assertEqual(fin["session"]["status"], "completed")
        finally:
            server.shutdown()
            server.server_close()

    def test_15_stage5_36_grammar_depth_and_cefr_placement(self):
        from backend.grammar_data import GRAMMAR_TOPICS
        from backend.grammar_engine import generate_exercises
        from backend.placement_service import PLACEMENT_QUESTIONS

        # 1. All 36 grammar topics must have valid procedural exercise generators!
        self.assertEqual(len(GRAMMAR_TOPICS), 36)
        for topic in GRAMMAR_TOPICS:
            exs = generate_exercises(topic["id"], count=5)
            self.assertGreaterEqual(len(exs), 4, f"Topic {topic['id']} generated too few exercises")
            for ex in exs:
                self.assertTrue(ex.get("prompt") and ex.get("answer"))

        # 2. Live HTTP end-to-end: Depth Hub, Quizzes, Word Families, CEFR Placement (0%, 50%, 100%) & Radar
        sandbox_root = self.tmp_path / "stage5_server_root"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(APP_ROOT / "frontend", sandbox_root / "frontend")
        shutil.copy2(APP_ROOT / "version.json", sandbox_root / "version.json")

        server, ctx = create_server(sandbox_root, port=0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{ctx.port}"

        def call_json(method: str, path: str, body: dict | None = None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            headers = {"X-Profile-Id": "1"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            st, gr_topics = call_json("GET", "/api/grammar/topics")
            self.assertEqual(st, 200)
            self.assertEqual(gr_topics["summary"]["total_topics"], 36)

            st, depth = call_json("GET", "/api/depth/hub")
            self.assertEqual(st, 200)
            self.assertGreaterEqual(depth["counts"]["collocations"], 30)
            self.assertGreaterEqual(depth["counts"]["phrasal_verbs"], 30)
            self.assertGreaterEqual(depth["counts"]["false_friends"], 25)

            for kind in ("mixed", "collocations", "phrasal_verbs", "false_friends"):
                st, q = call_json("GET", f"/api/depth/quiz?kind={kind}&count=6")
                self.assertEqual(st, 200)
                self.assertEqual(len(q["items"]), 6)

            # Curated Word Family lookup (exact + reverse alias "decision" -> "decide")
            st, wf = call_json("GET", "/api/depth/word-family?word=decision")
            self.assertEqual(st, 200)
            self.assertEqual(wf["root"], "decide")
            self.assertGreaterEqual(len(wf["family"]), 4)
            self.assertGreaterEqual(len(wf["nuances"]), 2)

            # CEFR Placement Test: edge scores 0%, ~50%, and 100%
            st, pl = call_json("GET", "/api/placement")
            self.assertEqual(st, 200)
            self.assertEqual(len(pl["questions"]), 18)

            all_wrong = {q["id"]: 3 for q in PLACEMENT_QUESTIONS}
            st, res0 = call_json("POST", "/api/placement/submit", {"answers": all_wrong})
            self.assertEqual(st, 201)
            self.assertEqual(res0["result"]["overall_cefr"], "A1")

            half_right = {q["id"]: (0 if i % 2 == 0 else 2) for i, q in enumerate(PLACEMENT_QUESTIONS)}
            st, res50 = call_json("POST", "/api/placement/submit", {"answers": half_right})
            self.assertEqual(st, 201)
            self.assertIn(res50["result"]["overall_cefr"], ("B1", "B1+"))

            all_right = {q["id"]: 0 for q in PLACEMENT_QUESTIONS}
            st, res100 = call_json("POST", "/api/placement/submit", {"answers": all_right})
            self.assertEqual(st, 201)
            self.assertEqual(res100["result"]["overall_cefr"], "C1")
            self.assertGreaterEqual(res100["result"]["estimated_vocab_size"], 6000)

            # Weak-spot radar & bootstrap integration
            st, boot = call_json("GET", "/api/bootstrap")
            self.assertEqual(st, 200)
            self.assertEqual(boot["radar"]["latest_cefr"]["overall_cefr"], "C1")
            self.assertGreaterEqual(len(boot["radar"]["spots"]), 2)
        finally:
            server.shutdown()
            server.server_close()

    def test_16_stage6_extension_v2_integrity(self):
        ext_dir = APP_ROOT / "extension"
        manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(str(manifest["version"]).startswith("2."))
        js_list = [js for entry in manifest["content_scripts"] for js in entry.get("js", [])]
        self.assertIn("content.js", js_list)
        self.assertIn("web_translator.js", js_list)
        self.assertIn("youtube_bridge.js", js_list)
        for fname in ("background.js", "content.js", "web_translator.js", "youtube_bridge.js", "popup.html", "popup.js"):
            fpath = ext_dir / fname
            self.assertTrue(fpath.is_file(), f"Missing extension file: {fname}")
            self.assertGreater(fpath.stat().st_size, 500)


if __name__ == "__main__":
    unittest.main(verbosity=2)
