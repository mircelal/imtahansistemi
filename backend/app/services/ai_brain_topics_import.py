"""AI Beyni mövzu idxalı — Excel, PDF, Word."""

from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO

from openpyxl import load_workbook


@dataclass
class TopicRow:
    grade_level: int | None
    subject_name: str
    topic_title: str
    subtopic_title: str | None
    source: str


_HEADER_MAP = {
    "sinif": "grade",
    "grade": "grade",
    "grade_level": "grade",
    "fənn": "subject",
    "fenn": "subject",
    "subject": "subject",
    "mövzu": "topic",
    "movzu": "topic",
    "topic": "topic",
    "alt mövzu": "subtopic",
    "alt_movzu": "subtopic",
    "altmovzu": "subtopic",
    "subtopic": "subtopic",
}


def _norm_header(cell: object) -> str:
    s = str(cell or "").strip().lower().replace("ı", "i").replace("ə", "e")
    s = re.sub(r"\s+", " ", s)
    return s


def _parse_grade(raw: object) -> int | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        g = int(raw)
        return g if 1 <= g <= 11 else None
    m = re.search(r"(\d{1,2})", str(raw))
    if not m:
        return None
    g = int(m.group(1))
    return g if 1 <= g <= 11 else None


def parse_topics_from_excel(data: bytes) -> list[TopicRow]:
    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        return []
    cols: dict[str, int] = {}
    for i, cell in enumerate(header or ()):
        key = _HEADER_MAP.get(_norm_header(cell))
        if key is not None and key not in cols:
            cols[key] = i
    if "topic" not in cols and "subject" not in cols:
        # Başlıqsız: A=sinif B=fənn C=mövzu D=alt
        cols = {"grade": 0, "subject": 1, "topic": 2, "subtopic": 3}
    out: list[TopicRow] = []
    for row in rows_iter:
        if not row:
            continue

        def cell(name: str) -> object:
            idx = cols.get(name)
            if idx is None or idx >= len(row):
                return None
            return row[idx]

        subject = str(cell("subject") or "").strip()
        topic = str(cell("topic") or "").strip()
        sub = str(cell("subtopic") or "").strip() or None
        if not topic and subject:
            topic = subject
            subject = "Ümumi"
        if not topic:
            continue
        if not subject:
            subject = "Ümumi"
        out.append(
            TopicRow(
                grade_level=_parse_grade(cell("grade")),
                subject_name=subject[:128],
                topic_title=topic[:512],
                subtopic_title=sub[:512] if sub else None,
                source="excel",
            )
        )
    return out


def _extract_pdf_text(data: bytes) -> str:
    import fitz  # PyMuPDF

    doc = fitz.open(stream=data, filetype="pdf")
    parts: list[str] = []
    try:
        for page in doc:
            parts.append(page.get_text("text") or "")
    finally:
        doc.close()
    return "\n".join(parts)


def _extract_docx_text(data: bytes) -> str:
    from docx import Document

    doc = Document(BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs if (p.text or "").strip())


def _parse_text_lines(text: str, source: str) -> list[TopicRow]:
    """Sətirləri mövzuya çevir. 'Sinif | Fənn | Mövzu | Alt' və ya sadə siyahı."""
    out: list[TopicRow] = []
    current_grade: int | None = None
    current_subject = "Ümumi"
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # cədvəl ayrıcıları
        if "|" in line or "\t" in line:
            parts = [p.strip() for p in re.split(r"[|\t]", line) if p.strip()]
            if len(parts) >= 2:
                g = _parse_grade(parts[0]) if _parse_grade(parts[0]) else current_grade
                if len(parts) == 2:
                    out.append(
                        TopicRow(g, parts[0][:128], parts[1][:512], None, source)
                    )
                elif len(parts) == 3:
                    out.append(
                        TopicRow(
                            _parse_grade(parts[0]) or g,
                            parts[1][:128],
                            parts[2][:512],
                            None,
                            source,
                        )
                    )
                else:
                    out.append(
                        TopicRow(
                            _parse_grade(parts[0]) or g,
                            parts[1][:128],
                            parts[2][:512],
                            parts[3][:512],
                            source,
                        )
                    )
                continue
        # 9-ci / 9-cu / 10-cu / 11-ci sinif
        m_grade = re.match(
            r"^(?:sinif\s*)?(\d{1,2})\s*(?:-?(?:ci|cu|cü|cı))?\s*sinif\s*:?\s*$",
            line,
            re.I,
        )
        if m_grade:
            current_grade = _parse_grade(m_grade.group(1))
            continue
        m_subj = re.match(r"^(?:fənn|fenn|subject)\s*[:\-–]\s*(.+)$", line, re.I)
        if m_subj:
            current_subject = m_subj.group(1).strip()[:128] or "Ümumi"
            continue
        # nömrələnmiş / tireli mövzu
        cleaned = re.sub(r"^[\d\.\)\-–•]+\s*", "", line).strip()
        if len(cleaned) < 2:
            continue
        out.append(
            TopicRow(
                current_grade,
                current_subject,
                cleaned[:512],
                None,
                source,
            )
        )
    return out


def parse_topics_from_pdf(data: bytes) -> list[TopicRow]:
    return _parse_text_lines(_extract_pdf_text(data), "pdf")


def parse_topics_from_docx(data: bytes) -> list[TopicRow]:
    return _parse_text_lines(_extract_docx_text(data), "docx")


def parse_topics_file(filename: str, data: bytes) -> list[TopicRow]:
    name = (filename or "").lower()
    if name.endswith(".xlsx") or name.endswith(".xls"):
        return parse_topics_from_excel(data)
    if name.endswith(".pdf"):
        return parse_topics_from_pdf(data)
    if name.endswith(".docx") or name.endswith(".doc"):
        # .doc üçün python-docx işləməyə bilər — cəhd et
        return parse_topics_from_docx(data)
    raise ValueError("Yalnız Excel (.xlsx), PDF və Word (.docx) qəbul olunur")
