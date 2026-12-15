"""Word (.docx) sual idxalı — Pandoc (rich HTML + media + LaTeX) və ya plain-text fallback."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any, Callable

from bs4 import BeautifulSoup, NavigableString, Tag
from docx import Document

from app.services.html_sanitize import normalize_math_delimiters, sanitize_question_html

logger = logging.getLogger(__name__)

_Q_START = re.compile(
    r"^\s*(?:sual\s*)?(\d{1,3})\s*[.)\-–:]\s*(.*)$",
    re.IGNORECASE,
)
_OPT = re.compile(
    r"^\s*([A-Ea-eА-Еа-е]|[1-5])\s*[.)\-–:]\s*(.+)$",
)
_OPT_HTML_START = re.compile(
    r"^\s*([A-Ea-e]|[1-5])\s*[.)\-–:]\s*(.*)$",
)
_Q_HTML_START = re.compile(
    r"^\s*(?:sual\s*)?(\d{1,3})\s*[.)\-–:]\s*(.*)$",
    re.IGNORECASE,
)

_CYR_MAP = str.maketrans({
    "А": "A", "а": "A",
    "В": "B", "в": "B",
    "Б": "B", "б": "B",
    "С": "C", "с": "C",
    "Д": "D", "д": "D",
    "Е": "E", "е": "E",
})

MediaUploader = Callable[[bytes, str, str], str]  # (data, content_type, filename) -> public url


@dataclass
class ParsedDocxQuestion:
    order_index: int
    stem: str
    options: list[str] = field(default_factory=list)
    qtype: str = "mcq"
    option_html: list[str] = field(default_factory=list)
    stem_is_html: bool = False


def _norm_opt_key(raw: str) -> str:
    s = raw.strip().translate(_CYR_MAP).upper()
    if s.isdigit():
        n = int(s)
        if 1 <= n <= 5:
            return chr(ord("A") + n - 1)
    if len(s) == 1 and "A" <= s <= "E":
        return s
    return s[:1].upper() if s else "A"


def pandoc_available() -> bool:
    return shutil.which("pandoc") is not None


def _paragraph_texts(data: bytes) -> list[str]:
    doc = Document(BytesIO(data))
    lines: list[str] = []
    for p in doc.paragraphs:
        t = (p.text or "").replace("\xa0", " ").strip()
        if t:
            lines.append(t)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                t = (cell.text or "").replace("\xa0", " ").strip()
                if t and t not in lines:
                    for part in t.splitlines():
                        pt = part.strip()
                        if pt:
                            lines.append(pt)
    return lines


def parse_questions_from_lines(lines: list[str]) -> list[ParsedDocxQuestion]:
    """Nömrələnmiş sətirlərdən sual və A–E variantlarını yığır."""
    if not lines:
        return []

    questions: list[ParsedDocxQuestion] = []
    current: ParsedDocxQuestion | None = None
    stem_parts: list[str] = []

    def flush() -> None:
        nonlocal current, stem_parts
        if current is None:
            return
        stem = " ".join(stem_parts).strip() or current.stem
        current.stem = stem
        if not current.options:
            current.qtype = "essay"
        questions.append(current)
        current = None
        stem_parts = []

    for line in lines:
        qm = _Q_START.match(line)
        if qm:
            flush()
            order_index = int(qm.group(1))
            rest = (qm.group(2) or "").strip()
            current = ParsedDocxQuestion(order_index=order_index, stem=rest)
            stem_parts = [rest] if rest else []
            continue

        om = _OPT.match(line)
        if om and current is not None:
            if stem_parts and not current.stem:
                current.stem = " ".join(stem_parts).strip()
            opt_text = (om.group(2) or "").strip()
            if opt_text:
                current.options.append(opt_text)
            continue

        if current is not None and not current.options:
            stem_parts.append(line)
        elif current is not None and current.options:
            current.options[-1] = f"{current.options[-1]} {line}".strip()

    flush()

    seen: set[int] = set()
    out: list[ParsedDocxQuestion] = []
    for q in sorted(questions, key=lambda x: x.order_index):
        if q.order_index in seen or not q.stem.strip():
            continue
        seen.add(q.order_index)
        out.append(q)
    return out


def parse_questions_from_docx_plain(data: bytes) -> list[ParsedDocxQuestion]:
    """Legacy plain-text parser (python-docx)."""
    return parse_questions_from_lines(_paragraph_texts(data))


def parse_questions_from_pdf(data: bytes) -> list[ParsedDocxQuestion]:
    """PDF mətnindən eyni nömrəli sual formatını oxuyur."""
    import fitz

    lines: list[str] = []
    with fitz.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            for line in (page.get_text("text") or "").splitlines():
                text = line.replace("\xa0", " ").strip()
                if text:
                    lines.append(text)
    return parse_questions_from_lines(lines)


def _docx_to_html_pandoc(data: bytes, media_dir: Path) -> str:
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)
    out_html = media_dir / "body.html"
    try:
        cmd = [
            "pandoc",
            str(tmp_path),
            "-f",
            "docx",
            "-t",
            "html5",
            "--mathjax",
            f"--extract-media={media_dir}",
            "-o",
            str(out_html),
        ]
        # Prefer LaTeX math if available
        try:
            subprocess.run(
                ["pandoc", "--list-output-formats"],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except Exception:
            pass
        # Use --webtex? Better: -t html + --mathml then convert — keep mathjax delims
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr or proc.stdout or "pandoc failed")
        raw = out_html.read_text(encoding="utf-8", errors="replace")
        # Convert MathJax-ish \( \) that pandoc emits
        return normalize_math_delimiters(raw)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass


def _plain_text(el: Tag | NavigableString | None) -> str:
    if el is None:
        return ""
    if isinstance(el, NavigableString):
        return str(el)
    return el.get_text(" ", strip=True)


def _inner_html(el: Tag) -> str:
    return "".join(str(c) for c in el.contents).strip()


def _relocate_media(html: str, media_dir: Path, upload: MediaUploader | None) -> str:
    if upload is None:
        return html
    soup = BeautifulSoup(html, "lxml")
    for img in soup.find_all("img"):
        src = (img.get("src") or "").strip()
        if not src:
            continue
        # pandoc writes media/media/... relative paths
        local = (media_dir / src).resolve()
        if not local.is_file():
            # try basename search
            candidates = list(media_dir.rglob(Path(src).name))
            local = candidates[0] if candidates else None  # type: ignore[assignment]
        if local is None or not Path(local).is_file():
            continue
        data = Path(local).read_bytes()
        suffix = Path(local).suffix.lower() or ".png"
        ctype = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
        }.get(suffix, "application/octet-stream")
        try:
            url = upload(data, ctype, f"{uuid.uuid4().hex}{suffix}")
            img["src"] = url
        except Exception as exc:
            logger.warning("media upload failed: %s", exc)
    return str(soup)


def parse_questions_from_html(html: str) -> list[ParsedDocxQuestion]:
    """Split Pandoc HTML into questions using numbering heuristics."""
    soup = BeautifulSoup(html, "lxml")
    body = soup.body or soup

    # Flatten block-level elements in order
    blocks: list[Tag] = []
    for el in body.descendants:
        if isinstance(el, Tag) and el.name in ("p", "h1", "h2", "h3", "li", "div", "table"):
            # skip nested duplicates
            if el.parent and el.parent.name in ("li",) and el.name == "p":
                continue
            if el.name == "div" and el.find(["p", "table", "li"]):
                continue
            blocks.append(el)

    questions: list[ParsedDocxQuestion] = []
    current: ParsedDocxQuestion | None = None
    stem_chunks: list[str] = []

    def flush() -> None:
        nonlocal current, stem_chunks
        if current is None:
            return
        stem_html = "".join(stem_chunks).strip() or current.stem
        current.stem = sanitize_question_html(stem_html)
        current.stem_is_html = True
        if current.option_html:
            current.options = [BeautifulSoup(h, "lxml").get_text(" ", strip=True) for h in current.option_html]
        if not current.option_html and not current.options:
            current.qtype = "essay"
        questions.append(current)
        current = None
        stem_chunks = []

    for el in blocks:
        text = _plain_text(el)
        has_media = el.name == "table" or el.find("img") is not None
        if not text.strip() and not has_media:
            continue
        qm = _Q_HTML_START.match(text)
        if qm and el.name in ("p", "h1", "h2", "h3", "li", "div"):
            flush()
            order_index = int(qm.group(1))
            rest = (qm.group(2) or "").strip()
            stem_html = f"<p>{html_escape_keep(rest)}</p>" if rest else ""
            current = ParsedDocxQuestion(order_index=order_index, stem=stem_html or rest, stem_is_html=True)
            stem_chunks = [stem_html] if stem_html else []
            continue

        om = _OPT_HTML_START.match(text)
        if om and current is not None:
            opt_rest = (om.group(2) or "").strip()
            opt_html = f"<p>{html_escape_keep(opt_rest)}</p>" if opt_rest else "<p></p>"
            current.option_html.append(sanitize_question_html(opt_html))
            continue

        if current is not None and not current.option_html:
            stem_chunks.append(str(el))
        elif current is not None and current.option_html:
            # continuation of last option
            current.option_html[-1] = sanitize_question_html(current.option_html[-1] + str(el))

    flush()

    seen: set[int] = set()
    out: list[ParsedDocxQuestion] = []
    for q in sorted(questions, key=lambda x: x.order_index):
        if q.order_index in seen or not (q.stem or "").strip():
            continue
        seen.add(q.order_index)
        out.append(q)
    return out


def html_escape_keep(text: str) -> str:
    from html import escape

    return escape(text, quote=False)


def parse_questions_from_docx(
    data: bytes,
    *,
    media_uploader: MediaUploader | None = None,
) -> list[ParsedDocxQuestion]:
    """
    Prefer Pandoc for rich HTML (equations, images, formatting).
    Falls back to plain python-docx text parser.
    """
    if pandoc_available():
        try:
            with tempfile.TemporaryDirectory(prefix="docx_import_") as tmp:
                media_dir = Path(tmp)
                html = _docx_to_html_pandoc(data, media_dir)
                html = _relocate_media(html, media_dir, media_uploader)
                parsed = parse_questions_from_html(html)
                if parsed:
                    return parsed
                logger.warning("Pandoc HTML produced no questions — falling back to plain parser")
        except Exception as exc:
            logger.warning("Pandoc import failed: %s — falling back", exc)
    return parse_questions_from_docx_plain(data)


def parsed_to_bank_options(q: ParsedDocxQuestion) -> dict[str, Any] | None:
    if q.qtype == "essay" or (not q.options and not q.option_html):
        return {"max_lines": 8, "rubric": ""}
    keys = "ABCDE"
    choices = []
    html_opts = q.option_html if q.option_html else None
    if html_opts:
        for i, h in enumerate(html_opts[:5]):
            key = keys[i]
            choices.append({"key": key, "html": sanitize_question_html(h)})
    else:
        for i, text in enumerate(q.options[:5]):
            key = keys[i]
            safe = text.replace("<", "&lt;").replace(">", "&gt;")
            choices.append({"key": key, "html": sanitize_question_html(f"<p>{safe}</p>")})
    if len(choices) < 2:
        return None
    return {"choices": choices, "correct_key": choices[0]["key"]}
