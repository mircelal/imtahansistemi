"""Sual kitabçası PDF → imtahan quruluşu və cavab açarı (Sonnet).

İmtahan sətri yazılmaz. Nəticə yaratma anında ExamCreate sahələrinə düşür.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from collections import Counter
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, Exam
from app.services.ai_question_generate import _chat_completions, _extract_json_object
from app.services.answer_key_validation import open_kind_map_for_exam, validate_answer_key_item
from app.services.dim_exam_preset import points_map_from_grading_policy

logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 40 * 1024 * 1024
MAX_PAGES = 40
TEXT_CHUNK_CHARS = 12_000
VISION_BATCH = 3
MIN_TEXT_CHARS = 80

_QTYPES = {"mcq", "choice_group", "grid_in", "essay", "tf"}

_SYSTEM = """Sən Azərbaycan imtahan sual kitabçasını oxuyursan.
Yalnız bir JSON obyekti qaytar, başqa mətn yazma.
Bu hissədə görünən hər sual üçün questions massivinə bir element əlavə et.

Sahələr:
- n: kitabçadakı sual nömrəsi (tam ədəd, 1-dən)
- qtype: mcq | choice_group | grid_in | essay | tf
- variant: kitabça variantı A, B, C və ya D. Variant yazılmayıbsa A
- choices: mcq üçün bənd sayı (2-5). choice_group üçün hər bəndin variant sayı (2-5)
- parts: yalnız choice_group — bənd sayı (1-12)
- lines: yalnız essay — cavab sətri sayı, bilinmirsə 9
- answer: mcq bir hərf (A-E); tf üçün T və ya F; choice_group hər bəndə bir hərf (məs. ABAC); grid_in rəqəm və ya onluq; essay qısa nümunə cavab
- subject: fənnin kodu və ya adı

Qapalı sual = mcq. Uyğunluq (bir neçə bənd, hər bəndə A/B) = choice_group.
Kodlaşdırılmış / rəqəm qutusu = grid_in. Açıq yazılı = essay. Doğru-yanlış = tf.

Kitabçada çap olunmuş cavab varsa onu götür. Yoxdursa sualı həll et.
Bu hissədə olmayan sualı yazma. Nömrəni kitabçadakı kimi saxla.
"""


def build_booklet_draft(
    raw_questions: list[dict[str, Any]],
    profile_subjects: list[dict[str, Any]] | None = None,
    *,
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Modelin sual siyahısını imtahan sahələrinə çevirir."""
    warnings = list(extra_warnings or [])
    profile = _clean_profile(profile_subjects)
    by_variant: dict[str, dict[int, dict[str, Any]]] = {}

    for raw in raw_questions:
        if not isinstance(raw, dict):
            continue
        try:
            n = int(raw.get("n") or raw.get("question_number") or 0)
        except (TypeError, ValueError):
            continue
        if n < 1 or n > 200:
            continue
        variant = _variant(raw.get("variant"))
        qtype = _qtype(raw.get("qtype"))
        choices = _clamp_int(raw.get("choices"), 2, 5, 4 if qtype == "mcq" else 2)
        parts = _clamp_int(raw.get("parts"), 1, 12, 4)
        lines = _clamp_int(raw.get("lines"), 1, 40, 9)
        subject = str(raw.get("subject") or raw.get("subject_title") or "").strip()
        answer = str(raw.get("answer") or raw.get("correct_answer") or "").strip()
        if qtype == "tf":
            # Kart axını qapalı A/B kimi saxlayır — doğru A, yanlış B
            token = answer.upper()[:1]
            if token in ("T", "D", "Y", "1", "A"):
                answer = "A"
            elif token in ("F", "N", "0", "B"):
                answer = "B"
            else:
                answer = ""
            qtype = "mcq"
            choices = 2
        cell = by_variant.setdefault(variant, {})
        cell[n] = {
            "n": n,
            "qtype": qtype,
            "choices": choices,
            "parts": parts,
            "lines": lines,
            "subject": subject,
            "answer": answer,
        }

    if not by_variant:
        raise HTTPException(status_code=422, detail="Kitabçadan sual oxunmadı")

    primary = "A" if "A" in by_variant else sorted(by_variant)[0]
    numbers = [n for cells in by_variant.values() for n in cells]
    question_count = max(numbers)
    if question_count > 200:
        question_count = 200
        warnings.append("Sual sayı 200 ilə məhdudlaşdı.")

    base = by_variant[primary]
    mcq_choices = [int(base[n]["choices"]) for n in base if base[n]["qtype"] == "mcq"]
    options = Counter(mcq_choices).most_common(1)[0][0] if mcq_choices else 4
    options = max(2, min(5, int(options)))

    kind_by_q: dict[int, dict[str, Any]] = {}
    subject_by_q: dict[int, str] = {}
    for n in range(1, question_count + 1):
        src = base.get(n)
        if src is None:
            for cells in by_variant.values():
                if n in cells:
                    src = cells[n]
                    break
        if src is None:
            warnings.append(f"Sual {n} kitabçada tapılmadı — qapalı qəbul edildi.")
            kind_by_q[n] = {"qtype": "mcq"}
            subject_by_q[n] = ""
            continue
        kind_by_q[n] = {
            "qtype": src["qtype"],
            "parts": src["parts"],
            "choices": src["choices"],
            "lines": src["lines"],
        }
        subject_by_q[n] = str(src["subject"] or "")

    kind_runs = _collapse_kinds(kind_by_q)
    subjects = _subjects_from_labels(subject_by_q, question_count, profile, warnings)
    variants = [v for v in ("A", "B", "C", "D") if v in by_variant] or [primary]

    answers: list[dict[str, Any]] = []
    complete = True
    for variant in variants:
        cells = by_variant.get(variant) or {}
        variant_ok = True
        rows: list[dict[str, Any]] = []
        for n in range(1, question_count + 1):
            src = cells.get(n)
            kind = kind_by_q[n]["qtype"]
            if src is None:
                variant_ok = False
                warnings.append(f"Variant {variant}, sual {n}: cavab yoxdur.")
                continue
            normalized = _normalize_answer(n, kind, str(src["answer"]), kind_by_q[n], options)
            if normalized is None:
                variant_ok = False
                warnings.append(f"Variant {variant}, sual {n}: cavab uyğun gəlmədi.")
                continue
            rows.append({"variant": variant, "question_number": n, **normalized})
        if variant_ok and len(rows) == question_count:
            answers.extend(rows)
        else:
            complete = False

    if not complete:
        answers = []
        warnings.append("Cavab açarı tam deyil — imtahan quruluşu yazılacaq, açarı sonra doldurmaq olar.")

    return {
        "question_count": question_count,
        "options_per_question": options,
        "variants": variants,
        "subjects": subjects,
        "kind_runs": kind_runs,
        "answers": answers,
        "answers_complete": complete and bool(answers),
        "warnings": warnings,
    }


async def analyze_booklet_pdf(
    db: AsyncSession,
    pdf_bytes: bytes,
    profile_subjects: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="PDF faylı lazımdır")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=400, detail="PDF 40 MB-dan böyük ola bilməz")

    try:
        pages, page_count = _page_texts(pdf_bytes)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("booklet pdf text failed: %s", exc)
        raise HTTPException(status_code=400, detail="PDF oxuna bilmədi") from exc

    warnings: list[str] = []
    if page_count > MAX_PAGES:
        warnings.append(f"Kitabça {page_count} səhifədir — ilk {MAX_PAGES} səhifə analiz olunur.")

    profile_note = _profile_note(profile_subjects)
    found: list[dict[str, Any]] = []
    text = "\n".join(pages).strip()
    if len(text) >= MIN_TEXT_CHARS:
        chunks = _text_chunks(pages)
        for index, chunk in enumerate(chunks, start=1):
            user = (
                f"Hissə {index}/{len(chunks)}.\n{profile_note}\n"
                "Aşağıdakı kitabça mətnindən sualları çıxart:\n"
                f"{chunk}"
            )
            found.extend(await _ask_questions(db, user, images=None))
    else:
        batches, shown, total_pages = _vision_batches(pdf_bytes)
        if page_count == 0:
            page_count = total_pages
        if not batches:
            raise HTTPException(status_code=400, detail="PDF boşdur")
        warnings.append("Kitabça skan kimidir — səhifə şəkilləri oxunur.")
        for index, (start, images) in enumerate(batches, start=1):
            user = (
                f"Hissə {index}/{len(batches)}, səhifə {start + 1}–{start + len(images)}"
                f" (ümumi {shown}).\n{profile_note}\n"
                "Şəkillərdəki sualları çıxart."
            )
            found.extend(await _ask_questions(db, user, images=images))

    if not found:
        raise HTTPException(status_code=422, detail="Kitabçadan sual oxunmadı")
    return build_booklet_draft(found, profile_subjects, extra_warnings=warnings)


async def persist_initial_answer_keys(
    db: AsyncSession,
    exam: Exam,
    rows: list[Any],
) -> list[str]:
    """Tam variantları cavab açarına yazır. Natamam variant ötürülür."""
    expected = int(exam.question_count or 0)
    if expected < 1 or not rows:
        return []
    grouped: dict[str, list[Any]] = {}
    for row in rows:
        variant = _variant(getattr(row, "variant", None) if not isinstance(row, dict) else row.get("variant"))
        grouped.setdefault(variant, []).append(row)
    open_kinds = await open_kind_map_for_exam(db, exam)
    essay_nums = {n for n, kind in open_kinds.items() if kind == "essay"}
    pts_map = points_map_from_grading_policy(dict(exam.grading_policy or {}), expected, essay_question_numbers=essay_nums)
    opts = int(exam.options_per_question or 4)
    saved: list[str] = []
    for variant, items in grouped.items():
        if len(items) != expected:
            logger.info("booklet keys skip variant %s: %s/%s", variant, len(items), expected)
            continue
        normalized: list[tuple[int, str, float, list[str] | None]] = []
        try:
            seen: set[int] = set()
            for item in items:
                qn = int(item.question_number if not isinstance(item, dict) else item["question_number"])
                if qn in seen or qn < 1 or qn > expected:
                    raise HTTPException(status_code=400, detail=f"Sual nömrəsi uyğun deyil: {qn}")
                seen.add(qn)
                raw_answer = str(
                    item.correct_answer if not isinstance(item, dict) else item.get("correct_answer") or ""
                )
                accepted_raw = item.accepted_answers if not isinstance(item, dict) else item.get("accepted_answers")
                ca = validate_answer_key_item(
                    question_number=qn,
                    correct_answer=raw_answer,
                    points=1.0,
                    question=None,
                    options_per_question=opts,
                    open_kind=open_kinds.get(qn),
                )
                accepted = None
                if isinstance(accepted_raw, list):
                    accepted = [str(a).strip()[:20_000] for a in accepted_raw if str(a).strip()] or None
                pts = float(pts_map[qn]) if pts_map and qn in pts_map else 1.0
                normalized.append((qn, ca, pts, accepted))
        except HTTPException as exc:
            logger.info("booklet keys skip variant %s: %s", variant, exc.detail)
            continue
        if len(normalized) != expected:
            continue
        for qn, ca, pts, accepted in normalized:
            db.add(
                AnswerKey(
                    exam_id=exam.id,
                    question_id=None,
                    question_number=qn,
                    variant=variant,
                    correct_answer=ca,
                    points=pts,
                    accepted_answers=accepted,
                    tolerance=None,
                )
            )
        saved.append(variant)
    return saved


async def _ask_questions(
    db: AsyncSession,
    user_text: str,
    *,
    images: list[bytes] | None,
) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [{"role": "system", "content": _SYSTEM}]
    if images:
        content: list[dict[str, Any]] = [{"type": "text", "text": user_text}]
        for img in images:
            b64 = base64.b64encode(img).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        messages.append({"role": "user", "content": content})
    else:
        messages.append({"role": "user", "content": user_text})
    reply = await _chat_completions(db, messages=messages, max_tokens=16000)
    data = _extract_json_object(reply)
    raw = data.get("questions")
    if not isinstance(raw, list):
        raw = data.get("items")
    if not isinstance(raw, list):
        logger.info("booklet chunk returned no questions: %s", reply[:240])
        return []
    return [row for row in raw if isinstance(row, dict)]


def _page_texts(pdf_bytes: bytes) -> tuple[list[str], int]:
    import fitz

    pages: list[str] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        total = int(doc.page_count or 0)
        for i, page in enumerate(doc):
            if i >= MAX_PAGES:
                break
            text = (page.get_text("text") or "").strip()
            if text:
                pages.append(f"--- səhifə {i + 1} ---\n{text[:20_000]}")
    return pages, total


def _text_chunks(pages: list[str]) -> list[str]:
    chunks: list[str] = []
    buf: list[str] = []
    size = 0
    for page in pages:
        if buf and size + len(page) > TEXT_CHUNK_CHARS:
            chunks.append("\n\n".join(buf))
            buf = []
            size = 0
        buf.append(page)
        size += len(page)
    if buf:
        chunks.append("\n\n".join(buf))
    return chunks or [""]


def _vision_batches(pdf_bytes: bytes) -> tuple[list[tuple[int, list[bytes]]], int, int]:
    import fitz

    batches: list[tuple[int, list[bytes]]] = []
    current: list[bytes] = []
    start = 0
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        total = int(doc.page_count or 0)
        shown = min(total, MAX_PAGES)
        for i in range(shown):
            if not current:
                start = i
            pix = doc.load_page(i).get_pixmap(matrix=fitz.Matrix(1.25, 1.25), alpha=False)
            current.append(pix.tobytes("png"))
            if len(current) >= VISION_BATCH or i == shown - 1:
                batches.append((start, current))
                current = []
    return batches, shown if batches else 0, total if batches else 0


def _profile_note(profile_subjects: list[dict[str, Any]] | None) -> str:
    rows = _clean_profile(profile_subjects)
    if not rows:
        return "Fənn kodu verilməyib — kitabçadakı fənn adını subject sahəsinə yaz."
    lines = [f"- {row['code']}: {row['title']}" for row in rows]
    return "subject sahəsində bu profil kodlarından birini yaz:\n" + "\n".join(lines)


def _clean_profile(profile_subjects: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for raw in profile_subjects or []:
        if not isinstance(raw, dict):
            continue
        code = str(raw.get("code") or "").strip()
        title = str(raw.get("title") or code).strip()
        if not code:
            continue
        out.append({"code": code, "title": title or code})
    return out


def _subjects_from_labels(
    subject_by_q: dict[int, str],
    question_count: int,
    profile: list[dict[str, str]],
    warnings: list[str],
) -> list[dict[str, Any]]:
    groups: list[tuple[str, int, int]] = []
    current = ""
    start = 1
    for n in range(1, question_count + 1):
        label = subject_by_q.get(n) or ""
        if n == 1:
            current = label
            start = 1
            continue
        if label != current:
            groups.append((current, start, n - 1))
            current = label
            start = n
    groups.append((current, start, question_count))

    matched: list[dict[str, str] | None] = [_match_profile(label, profile) for label, _, _ in groups]
    if profile and groups and all(item is None for item in matched) and len(groups) == len(profile):
        matched = profile
        warnings.append("Fənn adları profil kodu ilə tutmadı — sıra ilə profil fənlərinə bağlandı.")

    subjects: list[dict[str, Any]] = []
    used: set[str] = set()
    for index, ((label, lo, hi), hit) in enumerate(zip(groups, matched), start=1):
        if hit is not None and hit["code"] not in used:
            code, title = hit["code"], hit["title"]
        else:
            code = _fresh_code(label, index, used)
            title = label.strip() or f"Fənn {index}"
        used.add(code)
        subjects.append({"code": code, "title": title, "from_q": lo, "to_q": hi})
    return subjects


def _match_profile(label: str, profile: list[dict[str, str]]) -> dict[str, str] | None:
    needle = label.strip().casefold()
    if not needle or not profile:
        return None
    for row in profile:
        code = row["code"].casefold()
        title = row["title"].casefold()
        if needle == code or needle == title:
            return row
    for row in profile:
        title = row["title"].casefold()
        if len(needle) >= 3 and (needle in title or title in needle):
            return row
    return None


def _fresh_code(label: str, index: int, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_")[:16] or f"fenn_{index}"
    code = base
    n = 2
    while code in used:
        code = f"{base}_{n}"
        n += 1
    return code


def _collapse_kinds(kind_by_q: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for n in sorted(kind_by_q):
        cell = kind_by_q[n]
        kind = str(cell.get("qtype") or "mcq")
        last = runs[-1] if runs else None
        same = (
            last
            and last["qtype"] == kind
            and int(last["to_q"]) + 1 == n
            and (
                kind != "choice_group"
                or (
                    int(last.get("parts") or 4) == int(cell.get("parts") or 4)
                    and int(last.get("choices") or 2) == int(cell.get("choices") or 2)
                )
            )
            and (kind != "essay" or int(last.get("lines") or 9) == int(cell.get("lines") or 9))
        )
        if same and last:
            last["to_q"] = n
            continue
        item: dict[str, Any] = {"from_q": n, "to_q": n, "qtype": kind}
        if kind == "choice_group":
            item["parts"] = int(cell.get("parts") or 4)
            item["choices"] = int(cell.get("choices") or 2)
        if kind == "essay":
            item["lines"] = int(cell.get("lines") or 9)
        runs.append(item)
    return runs


def _normalize_answer(
    n: int,
    qtype: str,
    answer: str,
    cell: dict[str, Any],
    options: int,
) -> dict[str, Any] | None:
    raw = answer.strip()
    if qtype == "essay":
        text = raw if raw not in ("-", "—", "–") else ""
        out: dict[str, Any] = {"correct_answer": text[:64]}
        if text:
            out["accepted_answers"] = [text[:20_000]]
        return out
    if qtype == "tf":
        token = raw.upper()[:1]
        if token in ("T", "D", "Y", "1"):
            return {"correct_answer": "T"}
        if token in ("F", "N", "0"):
            return {"correct_answer": "F"}
        return None
    if qtype == "grid_in":
        compact = raw.replace(" ", "").replace(",", ".")
        if not compact or len(compact) > 6:
            return None
        if any(ch not in "0123456789." for ch in compact):
            return None
        return {"correct_answer": compact}
    if qtype == "choice_group":
        parts = int(cell.get("parts") or 4)
        choices = int(cell.get("choices") or 2)
        letters = "".join(ch for ch in raw.upper() if "A" <= ch <= "E")
        if len(letters) < parts:
            return None
        letters = letters[:parts]
        allowed = "ABCDE"[: max(2, min(choices, 5))]
        if any(ch not in allowed for ch in letters):
            return None
        return {"correct_answer": letters}
    letter = "".join(ch for ch in raw.upper() if "A" <= ch <= "E")[:1]
    if not letter or letter not in "ABCDE"[:options]:
        return None
    return {"correct_answer": letter}


def _qtype(raw: Any) -> str:
    kind = str(raw or "mcq").strip().lower().replace("-", "_")
    if kind in ("closed", "qapali", "qapalı", "multiple_choice"):
        return "mcq"
    if kind in ("open", "written", "yazili", "yazılı"):
        return "essay"
    if kind in ("code", "kod", "numeric"):
        return "grid_in"
    if kind in ("match", "matching", "uygunluq", "uyğunluq"):
        return "choice_group"
    if kind in _QTYPES:
        return kind
    return "mcq"


def _variant(raw: Any) -> str:
    match = re.search(r"[A-D]", str(raw or "A").upper())
    return match.group(0) if match else "A"


def _clamp_int(raw: Any, lo: int, hi: int, default: int) -> int:
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def parse_profile_subjects(raw: str | None) -> list[dict[str, Any]]:
    text = (raw or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="profile_subjects JSON deyil") from exc
    if not isinstance(data, list):
        raise HTTPException(status_code=400, detail="profile_subjects siyahı olmalıdır")
    return [row for row in data if isinstance(row, dict)]
