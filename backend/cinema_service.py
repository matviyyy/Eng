"""YouTube Interactive Subtitle Cinema & Online Movie Subtitle Search Service (Pure Python stdlib)."""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse
import urllib.request
from typing import Any
from xml.etree import ElementTree as ET

from backend.database import Database
from backend.dictionary_service import DictionaryService, _gtranslate, _has_cyrillic, _http_get_json

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"

CURATED_YOUTUBE_PICKS: list[dict[str, str]] = [
    {
        "video_id": "UF8uR6Z6KLc",
        "title": "Steve Jobs' 2005 Stanford Commencement Address",
        "channel": "Stanford",
        "cefr": "B1–B2",
        "tag": "Натхнення · Чітка вимова",
    },
    {
        "video_id": "arj7oStGLkU",
        "title": "Inside the Mind of a Master Procrastinator | Tim Urban",
        "channel": "TED",
        "cefr": "B1–B2",
        "tag": "TED · Гумор і жива мова",
    },
    {
        "video_id": "8jPQjjsBbIc",
        "title": "How to stay calm when you know you'll be stressed | Daniel Levitin",
        "channel": "TED",
        "cefr": "B2",
        "tag": "TED · Психологія",
    },
    {
        "video_id": "Hu4Yvq-g7_Y",
        "title": "How to Get Your Brain to Focus | Chris Bailey",
        "channel": "TEDx Talks",
        "cefr": "B1",
        "tag": "Продуктивність",
    },
]


def extract_youtube_id(raw: str) -> str:
    """Extracts 11-character YouTube video ID from any YouTube URL or direct ID."""
    s = (raw or "").strip()
    if not s:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    patterns = [
        r"(?:v=|/v/|/embed/|/shorts/|/live/)([A-Za-z0-9_-]{11})",
        r"youtu\.be/([A-Za-z0-9_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            return m.group(1)
    return ""


def _clean_caption_text(raw: str) -> str:
    txt = html_mod.unescape(raw or "")
    txt = txt.replace("\u200b", "").replace("\ufeff", "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\{\\[^}]+\}", "", txt)  # ASS style overrides
    txt = txt.replace("\r", " ").replace("\n", " ")
    txt = re.sub(r"\s+", " ", txt).strip()
    # Skip pure non-speech tags like [Music], [Applause], (Laughter), ♪
    if re.fullmatch(r"(?:\[[^\]]{1,24}\]|\([^)]{1,24}\)|[♪♫\s.,!?-]+)+", txt):
        return ""
    return txt


def _parse_srt_time(ts: str) -> float:
    m = re.match(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{1,2})[.,](\d{1,3})", (ts or "").strip())
    if not m:
        return 0.0
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    sec = int(m.group(3) or 0)
    ms_str = m.group(4).ljust(3, "0")[:3]
    return round(h * 3600 + mi * 60 + sec + int(ms_str) / 1000.0, 3)


def parse_srt_vtt_cues(raw_text: str) -> list[dict[str, Any]]:
    """Parses .srt or .vtt text into timestamped subtitle cues [{start, end, text}]."""
    text = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n+", text.strip())
    cues: list[dict[str, Any]] = []
    time_re = re.compile(
        r"((?:\d{1,2}:)?\d{1,2}:\d{1,2}[.,]\d{1,3})\s*-->\s*((?:\d{1,2}:)?\d{1,2}:\d{1,2}[.,]\d{1,3})"
    )
    for blk in blocks:
        lines = [ln.strip() for ln in blk.split("\n") if ln.strip()]
        if not lines:
            continue
        t_idx = -1
        tm = None
        for i, ln in enumerate(lines[:3]):
            m = time_re.search(ln)
            if m:
                t_idx = i
                tm = m
                break
        if tm is None:
            continue
        start = _parse_srt_time(tm.group(1))
        end = _parse_srt_time(tm.group(2))
        if end <= start:
            end = round(start + 2.5, 3)
        body = _clean_caption_text(" ".join(lines[t_idx + 1:]))
        if not body:
            continue
        cues.append({"start": start, "end": end, "text": body})
    cues.sort(key=lambda c: c["start"])
    return cues


def _parse_simple_timestamp(ts: str) -> float | None:
    """Parses YouTube transcript timestamps like 0:04, 12:35, or 1:02:15 into seconds."""
    m = re.fullmatch(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})", (ts or "").strip())
    if not m:
        return None
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    sec = int(m.group(3) or 0)
    if mi >= 60 or sec >= 60:
        return None
    return float(h * 3600 + mi * 60 + sec)


def parse_youtube_transcript_or_srt(raw_text: str) -> list[dict[str, Any]]:
    """
    Parses manually pasted OR extension-exported subtitles from:
      1) YouTube timedtext XML / JSON3, OR
      2) Standard .srt / .vtt files, OR
      3) YouTube's built-in 'Show transcript' copy-paste (e.g. '0:00\\nHello...' or '0:00 Hello...').
    """
    stripped = (raw_text or "").lstrip("\ufeff").strip()
    if stripped.startswith("{") or stripped.startswith("<?xml") or stripped.startswith("<timedtext") or stripped.startswith("<transcript"):
        yt_cues = _parse_youtube_timedtext(stripped)
        if yt_cues:
            return yt_cues

    cues = parse_srt_vtt_cues(raw_text)
    if cues:
        return cues

    text = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.strip() for ln in text.split("\n")]
    ts_only_re = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})$")
    ts_inline_re = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+(.+)$")

    raw_items: list[tuple[float, list[str]]] = []
    for ln in lines:
        if not ln:
            continue
        m_only = ts_only_re.match(ln)
        if m_only:
            t = _parse_simple_timestamp(ln)
            if t is not None:
                raw_items.append((t, []))
                continue
        m_inl = ts_inline_re.match(ln)
        if m_inl:
            t_str = ln[: ln.find(m_inl.group(4))].strip()
            t = _parse_simple_timestamp(t_str)
            if t is not None:
                raw_items.append((t, [m_inl.group(4).strip()]))
                continue
        if raw_items:
            raw_items[-1][1].append(ln)

    parsed: list[dict[str, Any]] = []
    for start_s, parts in raw_items:
        clean = _clean_caption_text(" ".join(parts))
        if not clean:
            continue
        parsed.append({"start": round(start_s, 3), "end": round(start_s + 4.0, 3), "text": clean})

    if not parsed:
        return []

    parsed.sort(key=lambda c: c["start"])
    for i in range(len(parsed)):
        if i + 1 < len(parsed):
            nxt = parsed[i + 1]["start"]
            if nxt > parsed[i]["start"] + 0.4:
                parsed[i]["end"] = round(min(nxt - 0.05, parsed[i]["start"] + 12.0), 3)
            else:
                parsed[i]["end"] = round(parsed[i]["start"] + 2.5, 3)
        else:
            est = max(2.5, min(10.0, len(parsed[i]["text"]) * 0.07 + 1.5))
            parsed[i]["end"] = round(parsed[i]["start"] + est, 3)
    return parsed


def _parse_youtube_timedtext(raw_body: str) -> list[dict[str, Any]]:
    """Parses YouTube timedtext XML (format=3 srv3 OR classic <text start dur>) OR json3."""
    body = (raw_body or "").strip()
    if not body:
        return []

    raw_cues: list[dict[str, Any]] = []

    # JSON3 format
    if body.startswith("{"):
        try:
            data = json.loads(body)
            for ev in data.get("events") or []:
                segs = ev.get("segs") or []
                txt = _clean_caption_text("".join(str(s.get("utf8") or "") for s in segs if isinstance(s, dict)))
                if not txt:
                    continue
                t_ms = int(ev.get("tStartMs") or 0)
                d_ms = int(ev.get("dDurationMs") or 2600)
                raw_cues.append({
                    "start": round(t_ms / 1000.0, 3),
                    "end": round((t_ms + max(600, d_ms)) / 1000.0, 3),
                    "text": txt,
                })
        except Exception:
            return []
    else:
        # XML format (timedtext format="3" with <p t="" d=""> or classic <text start="" dur="">)
        try:
            root = ET.fromstring(body)
        except Exception:
            return []

        p_nodes = root.findall(".//p")
        if p_nodes:
            for p in p_nodes:
                t_attr = p.attrib.get("t")
                if t_attr is None:
                    continue
                d_attr = p.attrib.get("d")
                text_parts = list(p.itertext())
                txt = _clean_caption_text("".join(text_parts))
                if not txt:
                    continue
                start_s = round(int(t_attr) / 1000.0, 3)
                dur_ms = int(d_attr) if d_attr and d_attr.isdigit() else 2800
                end_s = round((int(t_attr) + max(500, dur_ms)) / 1000.0, 3)
                raw_cues.append({"start": start_s, "end": end_s, "text": txt})
        else:
            for node in root.findall(".//text"):
                txt = _clean_caption_text("".join(node.itertext()))
                if not txt:
                    continue
                start_s = round(float(node.attrib.get("start") or 0.0), 3)
                dur_s = float(node.attrib.get("dur") or 2.8)
                end_s = round(start_s + max(0.5, dur_s), 3)
                raw_cues.append({"start": start_s, "end": end_s, "text": txt})

    if not raw_cues:
        return []

    raw_cues.sort(key=lambda c: c["start"])

    # Normalize overlapping ASR fragments & merge tiny 1-3 word micro-chunks into comfortable subtitle lines
    merged: list[dict[str, Any]] = []
    for cue in raw_cues:
        txt = cue["text"]
        # Skip pure duplicate consecutive lines
        if merged and merged[-1]["text"].lower() == txt.lower() and abs(cue["start"] - merged[-1]["start"]) < 2.0:
            merged[-1]["end"] = max(merged[-1]["end"], cue["end"])
            continue

        # Merge very short adjacent chunks (typical of auto-generated ASR) if gap < 0.35s and combined <= 95 chars
        if (
            merged
            and (cue["start"] - merged[-1]["start"]) < 4.5
            and (cue["start"] - merged[-1]["end"]) <= 0.35
            and len(merged[-1]["text"]) < 46
            and (len(merged[-1]["text"]) + len(txt) + 1) <= 98
            and not re.search(r"[.!?]$", merged[-1]["text"])
        ):
            merged[-1]["text"] = (merged[-1]["text"] + " " + txt).strip()
            merged[-1]["end"] = max(merged[-1]["end"], cue["end"])
        else:
            merged.append(dict(cue))

    # Clamp overlapping end times cleanly so active cue highlight never flickers
    for i in range(len(merged) - 1):
        if merged[i]["end"] > merged[i + 1]["start"]:
            merged[i]["end"] = round(max(merged[i]["start"] + 0.35, merged[i + 1]["start"] - 0.04), 3)

    return merged


class CinemaService:
    """YouTube interactive caption loader + OpenSubtitles movie/series subtitle finder for Chrome Extension."""

    def __init__(self, db: Database, dictionary: DictionaryService):
        self.db = db
        self.dictionary = dictionary

    def get_curated_youtube(self) -> list[dict[str, str]]:
        return CURATED_YOUTUBE_PICKS

    def load_youtube_video(self, url_or_id: str, profile_id: int, force_refresh: bool = False) -> dict[str, Any]:
        vid = extract_youtube_id(url_or_id)
        if not vid:
            raise ValueError("Не вдалося розпізнати YouTube-посилання або ID відео.")

        if not force_refresh:
            existing = self.db.get_youtube_video(vid, profile_id)
            if existing and existing.get("cues"):
                return {
                    "video": existing,
                    "known_words": self.db.get_known_words_map(profile_id),
                    "cached": True,
                }

        meta = self._fetch_youtube_player_and_captions(vid)
        saved = self.db.upsert_youtube_video(meta)
        full = self.db.get_youtube_video(vid, profile_id) or saved
        return {
            "video": full,
            "known_words": self.db.get_known_words_map(profile_id),
            "cached": False,
        }

    def import_manual_subtitles(
        self,
        url_or_id: str,
        profile_id: int,
        raw_text: str,
        *,
        raw_uk: str = "",
        title: str = "",
        channel: str = "",
        duration_sec: int = 0,
        caption_source: str = "manual_import",
    ) -> dict[str, Any]:
        """Imports user-pasted transcript, .srt/.vtt, or signed-in Chrome extension YouTube subtitles."""
        vid = extract_youtube_id(url_or_id)
        if not vid:
            raise ValueError("Не вдалося розпізнати ID YouTube-відео.")
        cues = parse_youtube_transcript_or_srt(raw_text)
        if not cues:
            raise ValueError(
                "Не знайдено реплік із таймкодами. Встав текст із YouTube «Показати текст відео» (формат 0:00 ...) або .SRT/.VTT."
            )
        uk_cues = parse_youtube_transcript_or_srt(raw_uk) if (raw_uk or "").strip() else []
        existing = self.db.get_youtube_video(vid, profile_id) or {}
        final_title = (title or "").strip() or existing.get("title") or f"YouTube ({vid})"
        final_channel = (channel or "").strip() or existing.get("channel") or "YouTube"
        final_duration = int(duration_sec or existing.get("duration_sec") or 0)
        if not final_duration and cues:
            final_duration = int(cues[-1]["end"] + 2)
        saved = self.db.upsert_youtube_video({
            "video_id": vid,
            "title": final_title,
            "channel": final_channel,
            "duration_sec": final_duration,
            "thumbnail_url": existing.get("thumbnail_url") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "cues": cues,
            "uk_cues": uk_cues or (existing.get("uk_cues") or []),
            "caption_source": caption_source or "manual_import",
        })
        full = self.db.get_youtube_video(vid, profile_id) or saved
        return {
            "video": full,
            "known_words": self.db.get_known_words_map(profile_id),
            "imported_count": len(cues),
        }

    def _fetch_youtube_player_and_captions(self, vid: str) -> dict[str, Any]:
        watch_url = f"https://www.youtube.com/watch?v={vid}&hl=en"
        req = urllib.request.Request(
            watch_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "en-US,en;q=0.9",
                "Cookie": "CONSENT=YES+cb.20210328-17-p0.en+FX+917",
            },
        )
        html_str = ""
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                html_str = r.read(3 * 1024 * 1024).decode("utf-8", errors="replace")
        except Exception as exc:
            raise RuntimeError(f"Не вдалося відкрити сторінку YouTube: {exc}")

        m_key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html_str)
        title = ""
        channel = ""
        duration_sec = 0
        tracks: list[dict[str, Any]] = []
        playability_status = ""

        if m_key:
            key = m_key.group(1)
            iurl = f"https://www.youtube.com/youtubei/v1/player?key={key}"
            payload = json.dumps({
                "context": {
                    "client": {
                        "clientName": "ANDROID",
                        "clientVersion": "20.10.38",
                        "hl": "en",
                    }
                },
                "videoId": vid,
            }).encode("utf-8")
            ireq = urllib.request.Request(
                iurl,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "com.google.android.youtube/20.10.38 (Linux; U; Android 14) gzip",
                },
            )
            try:
                with urllib.request.urlopen(ireq, timeout=10) as ir:
                    pdata = json.loads(ir.read().decode("utf-8", errors="replace"))
                ps = pdata.get("playabilityStatus") or {}
                playability_status = str(ps.get("status") or "").upper()
                vd = pdata.get("videoDetails") or {}
                title = str(vd.get("title") or "").strip()
                channel = str(vd.get("author") or "").strip()
                duration_sec = int(vd.get("lengthSeconds") or 0)
                tracks = (
                    pdata.get("captions", {})
                    .get("playerCaptionsTracklistRenderer", {})
                    .get("captionTracks", [])
                    or []
                )
            except Exception:
                pass

        # Fallback: extract ytInitialPlayerResponse directly from watch page HTML for public videos
        if not tracks:
            m_init = re.search(r"var ytInitialPlayerResponse\s*=\s*(\{.*?\});\s*(?:var|</script>)", html_str)
            if m_init:
                try:
                    init_data = json.loads(m_init.group(1))
                    init_ps = str((init_data.get("playabilityStatus") or {}).get("status") or "").upper()
                    if not playability_status and init_ps:
                        playability_status = init_ps
                    vd2 = init_data.get("videoDetails") or {}
                    title = title or str(vd2.get("title") or "").strip()
                    channel = channel or str(vd2.get("author") or "").strip()
                    duration_sec = duration_sec or int(vd2.get("lengthSeconds") or 0)
                    init_tracks = (
                        init_data.get("captions", {})
                        .get("playerCaptionsTracklistRenderer", {})
                        .get("captionTracks", [])
                        or []
                    )
                    if init_tracks:
                        tracks = init_tracks
                except Exception:
                    pass

        # Fallback title via oEmbed if Innertube didn't provide it
        if not title:
            oembed = _http_get_json(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json", timeout=5.0)
            if isinstance(oembed, dict):
                title = str(oembed.get("title") or "").strip()
                channel = channel or str(oembed.get("author_name") or "").strip()

        # Select best English track (prefer manual over ASR) & optional Ukrainian track
        en_manual = [t for t in tracks if str(t.get("languageCode", "")).lower().startswith("en") and t.get("kind") != "asr"]
        en_asr = [t for t in tracks if str(t.get("languageCode", "")).lower().startswith("en") and t.get("kind") == "asr"]
        uk_tracks = [t for t in tracks if str(t.get("languageCode", "")).lower().startswith("uk")]

        chosen_en = (en_manual[0] if en_manual else (en_asr[0] if en_asr else (tracks[0] if tracks else None)))
        caption_source = "youtube_login_required" if (not tracks and playability_status == "LOGIN_REQUIRED") else "none"
        en_cues: list[dict[str, Any]] = []
        uk_cues: list[dict[str, Any]] = []

        if chosen_en and chosen_en.get("baseUrl"):
            lang = str(chosen_en.get("languageCode") or "en")
            kind = "asr" if chosen_en.get("kind") == "asr" else "manual"
            caption_source = f"youtube_{lang}_{kind}"
            en_cues = self._download_yt_track(chosen_en["baseUrl"])

        if uk_tracks and uk_tracks[0].get("baseUrl"):
            uk_cues = self._download_yt_track(uk_tracks[0]["baseUrl"])

        return {
            "video_id": vid,
            "title": title or f"YouTube ({vid})",
            "channel": channel or "YouTube",
            "duration_sec": duration_sec,
            "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "cues": en_cues,
            "uk_cues": uk_cues,
            "caption_source": caption_source,
        }

    def _download_yt_track(self, base_url: str) -> list[dict[str, Any]]:
        try:
            req = urllib.request.Request(base_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read(6 * 1024 * 1024).decode("utf-8", errors="replace")
            return _parse_youtube_timedtext(raw)
        except Exception:
            return []

    def translate_subtitle_line(self, text: str) -> dict[str, str]:
        """Fast cached EN -> UK translation of a single subtitle line (for 'U' hotkey)."""
        clean = re.sub(r"\s+", " ", (text or "").strip())
        if not clean:
            return {"en": "", "uk": ""}
        key = f"sub_line_v1:{clean.lower()}"
        cached = self.db.get_cache(key, max_age_days=60)
        if isinstance(cached, dict) and cached.get("uk"):
            return {"en": clean, "uk": cached["uk"]}
        gt = _gtranslate(clean, sl="en", tl="uk", include_dict=False)
        uk = (gt.get("primary") or "").strip()
        if uk:
            self.db.set_cache(key, {"uk": uk})
        return {"en": clean, "uk": uk}

    # ------------------------------------------------------------------
    # Movie & TV Series Subtitle Search (for Chrome Extension on Kinogo)
    # ------------------------------------------------------------------

    def search_movie_titles(self, query: str) -> dict[str, Any]:
        """
        Finds movies/series IMDb IDs by English OR Russian/Ukrainian title
        (automatically translates Cyrillic Kinogo titles to English!).
        """
        raw_q = re.sub(r"\s+", " ", (query or "").strip())
        if not raw_q:
            return {"query": "", "translated_query": "", "results": []}

        # Strip common Kinogo suffixes like "(2010) смотреть онлайн бесплатно в хорошем качестве HD"
        cleaned_q = re.split(r"(?:смотреть онлайн|дивитись онлайн|онлайн бесплатно|\bHD\s*720|\b1080p|\bсезон|\bсерия)", raw_q, flags=re.IGNORECASE)[0]
        cleaned_q = re.sub(r"\(\s*\d{4}(?:\s*[-–]\s*\d{4})?\s*\)", " ", cleaned_q)
        cleaned_q = re.sub(r"[|—–\-]+$", "", cleaned_q).strip(" .,:;-—–")
        if not cleaned_q:
            cleaned_q = raw_q

        queries_to_try = [cleaned_q]
        translated_q = ""
        if _has_cyrillic(cleaned_q):
            gt = _gtranslate(cleaned_q, sl="auto", tl="en", include_dict=False)
            translated_q = (gt.get("primary") or "").strip()
            if translated_q and translated_q.lower() != cleaned_q.lower():
                queries_to_try.insert(0, translated_q)

        results: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for q in queries_to_try:
            q_slug = urllib.parse.quote(q[:60])
            first_ch = re.sub(r"[^a-z0-9]", "", q.lower())[:1] or "x"
            url = f"https://v3.sg.media-imdb.com/suggestion/{first_ch}/{q_slug}.json"
            data = _http_get_json(url, timeout=6.0)
            if not isinstance(data, dict):
                continue
            for item in data.get("d") or []:
                imdb_id = str(item.get("id") or "")
                if not imdb_id.startswith("tt") or imdb_id in seen_ids:
                    continue
                qid = str(item.get("qid") or item.get("q") or "").lower()
                is_series = "tv" in qid or "series" in qid or "mini" in qid
                seen_ids.add(imdb_id)
                img = item.get("i") if isinstance(item.get("i"), dict) else {}
                results.append({
                    "imdb_id": imdb_id,
                    "title": str(item.get("l") or ""),
                    "year": item.get("y") or "",
                    "kind": "series" if is_series else "movie",
                    "stars": str(item.get("s") or ""),
                    "poster": str(img.get("imageUrl") or ""),
                })
                if len(results) >= 10:
                    break
            if results:
                break

        return {
            "query": cleaned_q,
            "translated_query": translated_q,
            "results": results,
        }

    def search_movie_subtitles(
        self,
        imdb_id: str,
        kind: str = "movie",
        season: int = 1,
        episode: int = 1,
    ) -> dict[str, Any]:
        """Fetches English & Ukrainian subtitle tracks from OpenSubtitles v3 Stremio API (no key needed)."""
        iid = str(imdb_id or "").strip()
        if not re.fullmatch(r"tt\d{5,10}", iid):
            raise ValueError("Невірний IMDb ID (очікується формат tt1234567)")

        k = "series" if kind == "series" else "movie"
        if k == "series":
            url = f"https://opensubtitles-v3.strem.io/subtitles/series/{iid}:{max(1, int(season))}:{max(1, int(episode))}.json"
        else:
            url = f"https://opensubtitles-v3.strem.io/subtitles/movie/{iid}.json"

        cache_key = f"osub_v1:{k}:{iid}:{season}:{episode}"
        cached = self.db.get_cache(cache_key, max_age_days=2)
        if isinstance(cached, dict) and cached.get("en") is not None:
            return cached

        data = _http_get_json(url, timeout=9.0)
        raw_subs = data.get("subtitles", []) if isinstance(data, dict) else []

        en_tracks: list[dict[str, Any]] = []
        uk_tracks: list[dict[str, Any]] = []

        for idx, s in enumerate(raw_subs):
            if not isinstance(s, dict) or not s.get("url"):
                continue
            lang = str(s.get("lang") or "").lower()
            entry = {
                "id": str(s.get("id") or idx),
                "lang": lang,
                "url": str(s.get("url")),
                "label": f"{'🇬🇧 EN' if lang == 'eng' else '🇺🇦 UK'} #{len(en_tracks) + 1 if lang == 'eng' else len(uk_tracks) + 1}",
            }
            if lang == "eng" and len(en_tracks) < 12:
                en_tracks.append(entry)
            elif lang == "ukr" and len(uk_tracks) < 6:
                uk_tracks.append(entry)

        res = {
            "imdb_id": iid,
            "kind": k,
            "season": int(season) if k == "series" else 0,
            "episode": int(episode) if k == "series" else 0,
            "en": en_tracks,
            "uk": uk_tracks,
        }
        if en_tracks or uk_tracks:
            self.db.set_cache(cache_key, res)
        return res

    def fetch_subtitle_cues(self, subtitle_url: str) -> dict[str, Any]:
        """Downloads an external UTF-8 .srt/.vtt subtitle URL and parses into clean timestamped cues."""
        u = (subtitle_url or "").strip()
        if not u.startswith(("https://", "http://")):
            raise ValueError("Невірне посилання на субтитри")
        req = urllib.request.Request(u, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw_bytes = resp.read(5 * 1024 * 1024)
        for enc in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
            try:
                raw_text = raw_bytes.decode(enc)
                break
            except Exception:
                continue
        else:
            raw_text = raw_bytes.decode("utf-8", errors="replace")
        cues = parse_srt_vtt_cues(raw_text)
        return {"cues": cues, "count": len(cues)}
