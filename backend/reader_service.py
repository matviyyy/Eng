"""Multi-format Book & Text Parser for LexiQuest Reader (Pure Python stdlib).

Supports:
- .txt / .md (including Project Gutenberg header/footer cleanup & chapter splitting)
- .epub (ZIP + OPF spine + XHTML chapters)
- .fb2 & .fb2.zip (FictionBook XML sections)
- .docx (ZIP + word/document.xml paragraphs)
- .srt / .vtt (Movie & TV series subtitles grouped into readable scenes)
- .html / .htm (Clean text & paragraph extraction)
- Plain pasted text / browser-extracted PDF text
"""

from __future__ import annotations

import html as html_mod
import io
import re
import zipfile
from html.parser import HTMLParser
from typing import Any
from xml.etree import ElementTree as ET


WORDS_PER_AUTO_CHAPTER = 1400
MAX_UPLOAD_BYTES = 18 * 1024 * 1024  # 18 MB


class _HTMLTextExtractor(HTMLParser):
    """Extracts clean paragraphs and headings from HTML/XHTML."""

    BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "section", "article", "tr"}
    SKIP_TAGS = {"script", "style", "head", "nav", "noscript", "svg", "footer"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[str] = []
        self.title: str = ""
        self._buf: list[str] = []
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if t == "title":
            self._in_title = True
        if self._skip_depth > 0:
            return
        if t in self.BLOCK_TAGS or t == "br":
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        if self._skip_depth > 0:
            return
        if t in self.BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._in_title and not self.title:
            cleaned = re.sub(r"\s+", " ", data).strip()
            if cleaned:
                self.title = cleaned
        if self._skip_depth > 0:
            return
        self._buf.append(data)

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        self._buf.clear()
        if text and len(text) >= 2:
            self.paragraphs.append(text)

    def finish(self) -> list[str]:
        self._flush()
        return self.paragraphs


def _count_words(chapters: list[dict[str, Any]]) -> int:
    total = 0
    for ch in chapters:
        for p in ch.get("paragraphs") or []:
            total += len(re.findall(r"[A-Za-z0-9']+", p))
    return total


def _clean_text_paragraphs(raw_text: str) -> list[str]:
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Strip Project Gutenberg boilerplate if present
    start_m = re.search(r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*", text, flags=re.IGNORECASE)
    if start_m:
        text = text[start_m.end():]
    end_m = re.search(r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*", text, flags=re.IGNORECASE)
    if end_m:
        text = text[:end_m.start()]

    blocks = re.split(r"\n\s*\n+", text.strip())
    paragraphs: list[str] = []
    for b in blocks:
        cleaned = re.sub(r"[ \t\n]+", " ", b).strip()
        if cleaned:
            paragraphs.append(cleaned)
    return paragraphs


def _split_paragraphs_into_chapters(paragraphs: list[str], default_title: str = "Частина 1") -> list[dict[str, Any]]:
    """Splits a flat paragraph list into chapters using heading regex or word-count chunking."""
    if not paragraphs:
        return [{"title": default_title, "paragraphs": ["(Порожній документ)"]}]

    heading_re = re.compile(
        r"^(?:CHAPTER|BOOK|PART|ACT|SCENE|EPILOGUE|PROLOGUE|LETTER|SECTION|STAVE)\b[\s.:—\-A-Za-z0-9IVXLCDM]{0,60}$"
        r"|^(?:[IVXLCDM]{1,7})\.?\s+[A-Z][A-Za-z0-9 ,'\-:;]{2,60}$",
        flags=re.IGNORECASE,
    )

    chapters: list[dict[str, Any]] = []
    current_title = "Вступ"
    current_paras: list[str] = []

    for p in paragraphs:
        if len(p) <= 95 and heading_re.match(p.strip()):
            if current_paras:
                chapters.append({"title": current_title, "paragraphs": current_paras})
            current_title = p.strip()
            current_paras = []
        else:
            current_paras.append(p)

    if current_paras:
        chapters.append({"title": current_title if chapters else default_title, "paragraphs": current_paras})

    # If no headings were found and the document is long, auto-chunk into comfortable parts
    if len(chapters) <= 2 and _count_words(chapters) > WORDS_PER_AUTO_CHAPTER * 1.4:
        flat = [p for ch in chapters for p in ch["paragraphs"]]
        chunked: list[dict[str, Any]] = []
        buf: list[str] = []
        wc = 0
        for p in flat:
            pw = len(re.findall(r"[A-Za-z0-9']+", p))
            if buf and wc + pw > WORDS_PER_AUTO_CHAPTER:
                chunked.append({"title": f"Розділ {len(chunked) + 1}", "paragraphs": buf})
                buf = [p]
                wc = pw
            else:
                buf.append(p)
                wc += pw
        if buf:
            chunked.append({"title": f"Розділ {len(chunked) + 1}", "paragraphs": buf})
        chapters = chunked

    # Filter out tiny empty frontmatter-only chapters if we have real ones
    non_empty = [ch for ch in chapters if ch.get("paragraphs")]
    return non_empty or [{"title": default_title, "paragraphs": paragraphs[:200]}]


def parse_plain_text(raw_text: str, title: str = "Без назви", author: str = "") -> dict[str, Any]:
    paragraphs = _clean_text_paragraphs(raw_text)
    chapters = _split_paragraphs_into_chapters(paragraphs, default_title=title or "Текст")
    return {
        "title": title.strip() or "Без назви",
        "author": author.strip(),
        "format": "txt",
        "chapters": chapters,
        "total_words": _count_words(chapters),
    }


def parse_html_bytes(raw_bytes: bytes, fallback_title: str = "Веб-документ") -> dict[str, Any]:
    text = raw_bytes.decode("utf-8", errors="replace")
    parser = _HTMLTextExtractor()
    parser.feed(text)
    paras = parser.finish()
    title = parser.title or fallback_title
    chapters = _split_paragraphs_into_chapters(paras, default_title=title)
    return {
        "title": title,
        "author": "",
        "format": "html",
        "chapters": chapters,
        "total_words": _count_words(chapters),
    }


def parse_srt_vtt(raw_text: str, fallback_title: str = "Субтитри") -> dict[str, Any]:
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"^WEBVTT.*?\n\n", "", text, flags=re.DOTALL)
    blocks = re.split(r"\n\s*\n+", text.strip())
    lines: list[str] = []
    for block in blocks:
        parts = [ln.strip() for ln in block.split("\n") if ln.strip()]
        spoken: list[str] = []
        for ln in parts:
            if re.match(r"^\d+$", ln):
                continue
            if "-->" in ln:
                continue
            clean = re.sub(r"<[^>]+>", "", ln)
            clean = html_mod.unescape(clean).strip()
            if clean:
                spoken.append(clean)
        if spoken:
            lines.append(" ".join(spoken))

    # Group dialogue lines into readable paragraphs (~5 subtitle entries per paragraph)
    paragraphs: list[str] = []
    for i in range(0, len(lines), 5):
        paragraphs.append(" ".join(lines[i:i + 5]))

    chapters = _split_paragraphs_into_chapters(paragraphs, default_title="Сцена 1")
    return {
        "title": fallback_title,
        "author": "Субтитри",
        "format": "srt",
        "chapters": chapters,
        "total_words": _count_words(chapters),
    }


def parse_docx_bytes(raw_bytes: bytes, fallback_title: str = "Документ Word") -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Некоректний DOCX-файл: відсутній word/document.xml")
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for p_el in root.iter():
        if p_el.tag.endswith("}p") or p_el.tag == "p":
            chunks = [t.text for t in p_el.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text]
            line = re.sub(r"\s+", " ", "".join(chunks)).strip()
            if line:
                paragraphs.append(line)
    chapters = _split_paragraphs_into_chapters(paragraphs, default_title=fallback_title)
    return {
        "title": fallback_title,
        "author": "",
        "format": "docx",
        "chapters": chapters,
        "total_words": _count_words(chapters),
    }


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_fb2_bytes(raw_bytes: bytes, fallback_title: str = "Книга FB2") -> dict[str, Any]:
    if raw_bytes[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            fb2_names = [n for n in zf.namelist() if n.lower().endswith(".fb2")]
            if not fb2_names:
                raise ValueError("У ZIP-архіві не знайдено файл .fb2")
            raw_bytes = zf.read(fb2_names[0])

    try:
        root = ET.fromstring(raw_bytes)
    except ET.ParseError:
        text = raw_bytes.decode("utf-8", errors="replace")
        root = ET.fromstring(text.encode("utf-8"))

    title = fallback_title
    author_parts: list[str] = []
    for el in root.iter():
        tag = _strip_ns(el.tag)
        if tag == "book-title" and el.text and el.text.strip():
            title = el.text.strip()
        elif tag == "author" and not author_parts:
            fn = ""
            ln = ""
            for ch in el:
                ct = _strip_ns(ch.tag)
                if ct == "first-name" and ch.text:
                    fn = ch.text.strip()
                elif ct == "last-name" and ch.text:
                    ln = ch.text.strip()
            full = f"{fn} {ln}".strip()
            if full:
                author_parts.append(full)

    chapters: list[dict[str, Any]] = []

    def _collect_section(sec: ET.Element, idx: int) -> None:
        sec_title = ""
        paras: list[str] = []
        sub_sections: list[ET.Element] = []
        for child in sec:
            ct = _strip_ns(child.tag)
            if ct == "title":
                sec_title = re.sub(r"\s+", " ", "".join(child.itertext())).strip()
            elif ct in ("p", "subtitle", "cite", "poem"):
                txt = re.sub(r"\s+", " ", "".join(child.itertext())).strip()
                if txt:
                    paras.append(txt)
            elif ct == "section":
                sub_sections.append(child)
        if paras:
            chapters.append({"title": sec_title or f"Розділ {len(chapters) + 1}", "paragraphs": paras})
        for sub in sub_sections:
            _collect_section(sub, len(chapters) + 1)

    for body in root:
        if _strip_ns(body.tag) == "body":
            for child in body:
                if _strip_ns(child.tag) == "section":
                    _collect_section(child, len(chapters) + 1)
            break

    if not chapters:
        flat_paras = [
            re.sub(r"\s+", " ", "".join(el.itertext())).strip()
            for el in root.iter()
            if _strip_ns(el.tag) == "p"
        ]
        chapters = _split_paragraphs_into_chapters([p for p in flat_paras if p], default_title=title)

    return {
        "title": title,
        "author": ", ".join(author_parts),
        "format": "fb2",
        "chapters": chapters,
        "total_words": _count_words(chapters),
    }


def parse_epub_bytes(raw_bytes: bytes, fallback_title: str = "Книга EPUB") -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = set(zf.namelist())
        opf_path = ""
        if "META-INF/container.xml" in names:
            c_root = ET.fromstring(zf.read("META-INF/container.xml"))
            for el in c_root.iter():
                if _strip_ns(el.tag) == "rootfile" and el.attrib.get("full-path"):
                    opf_path = el.attrib["full-path"]
                    break
        if not opf_path:
            opf_candidates = [n for n in names if n.lower().endswith(".opf")]
            opf_path = opf_candidates[0] if opf_candidates else ""

        title = fallback_title
        author = ""
        ordered_files: list[str] = []

        if opf_path and opf_path in names:
            opf_dir = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
            opf_root = ET.fromstring(zf.read(opf_path))
            manifest: dict[str, str] = {}
            for el in opf_root.iter():
                tag = _strip_ns(el.tag)
                if tag == "title" and el.text and el.text.strip() and title == fallback_title:
                    title = el.text.strip()
                elif tag == "creator" and el.text and el.text.strip() and not author:
                    author = el.text.strip()
                elif tag == "item" and el.attrib.get("id") and el.attrib.get("href"):
                    href = el.attrib["href"]
                    mtype = (el.attrib.get("media-type") or "").lower()
                    if "html" in mtype or href.lower().endswith((".xhtml", ".html", ".htm")):
                        manifest[el.attrib["id"]] = opf_dir + href
            for el in opf_root.iter():
                if _strip_ns(el.tag) == "itemref":
                    idref = el.attrib.get("idref", "")
                    if idref in manifest and manifest[idref] in names:
                        ordered_files.append(manifest[idref])

        if not ordered_files:
            ordered_files = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))

        chapters: list[dict[str, Any]] = []
        for fpath in ordered_files:
            try:
                raw_html = zf.read(fpath).decode("utf-8", errors="replace")
            except Exception:
                continue
            ext = _HTMLTextExtractor()
            ext.feed(raw_html)
            paras = ext.finish()
            # Skip tiny cover/TOC stubs with fewer than 12 words
            word_cnt = sum(len(re.findall(r"[A-Za-z0-9']+", p)) for p in paras)
            if word_cnt < 12:
                continue
            ch_title = ext.title or (paras[0][:68] if paras and len(paras[0]) <= 80 else f"Розділ {len(chapters) + 1}")
            chapters.append({"title": ch_title, "paragraphs": paras})

        if not chapters:
            raise ValueError("Не вдалося витягнути текст із цього EPUB-файлу")

        return {
            "title": title,
            "author": author,
            "format": "epub",
            "chapters": chapters,
            "total_words": _count_words(chapters),
        }


def parse_uploaded_file(filename: str, raw_bytes: bytes, title_override: str = "", author_override: str = "") -> dict[str, Any]:
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Файл занадто великий (максимум 18 МБ)")
    fname = (filename or "book.txt").strip()
    lower = fname.lower()
    stem = re.sub(r"\.(fb2\.zip|epub|fb2|docx|txt|md|html|htm|srt|vtt)$", "", fname, flags=re.IGNORECASE).strip() or "Моя книга"

    if lower.endswith(".epub"):
        res = parse_epub_bytes(raw_bytes, fallback_title=stem)
    elif lower.endswith(".fb2") or lower.endswith(".fb2.zip"):
        res = parse_fb2_bytes(raw_bytes, fallback_title=stem)
    elif lower.endswith(".docx"):
        res = parse_docx_bytes(raw_bytes, fallback_title=stem)
    elif lower.endswith((".srt", ".vtt")):
        res = parse_srt_vtt(raw_bytes.decode("utf-8", errors="replace"), fallback_title=stem)
    elif lower.endswith((".html", ".htm")):
        res = parse_html_bytes(raw_bytes, fallback_title=stem)
    else:
        res = parse_plain_text(raw_bytes.decode("utf-8", errors="replace"), title=stem)

    if title_override.strip():
        res["title"] = title_override.strip()
    if author_override.strip():
        res["author"] = author_override.strip()
    return res
