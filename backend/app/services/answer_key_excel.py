"""Cavab açarı Excel şablon və idxal — tək imtahan / sessiya toplu."""

from __future__ import annotations

from io import BytesIO
from typing import Any, Sequence

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, Exam, Question
from app.services.answer_key_validation import validate_answer_key_item

SINGLE_HEADERS = ["Sual", "Variant", "Cavab", "Xal", "Qəbul_olunan", "Tolerans"]
SINGLE_BLOK_HEADERS = ["Sual", "Variant", "Blok", "Cavab", "Xal", "Qəbul_olunan", "Tolerans"]
BULK_HEADERS = ["Sinif", "Dil", "Variant", "Sual", "Cavab", "Xal", "Qəbul_olunan", "Tolerans"]
BULK_BLOK_HEADERS = ["Sinif", "Dil", "Variant", "Blok", "Sual", "Cavab", "Xal", "Qəbul_olunan", "Tolerans"]


def _cell_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def _parse_accepted(raw: str) -> list[str] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.replace(",", ";").split(";") if p.strip()]
    return parts or None


def _parse_tolerance(raw: str) -> float | None:
    if not raw:
        return None
    try:
        return float(raw.replace(",", "."))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Tolerans rəqəm olmalıdır: {raw}") from exc


def build_single_template(
    *,
    question_count: int = 10,
    variant: str = "A",
    variants: Sequence[str] | None = None,
    points_by_q: dict[int, float] | None = None,
    block_scopes: Sequence[str] | None = None,
) -> bytes:
    """Bir və ya bir neçə kitabça variantı üçün şablon.

    `variants` verilərsə (məs. A–D) bütün variantlar eyni vərəqdə — bir Excel
    idxalı ilə bütün açar tamamlanır.
    `points_by_q` — imtahan şablonunun (DİM) xal cədvəli; yoxdursa 1.0.
    """
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "Açar"
    scopes = [str(s).strip() for s in (block_scopes or []) if str(s).strip()]
    ws.append(SINGLE_BLOK_HEADERS if scopes else SINGLE_HEADERS)
    answer_col = "D" if scopes else "C"
    # Cavab sütunu görünən olsun
    ws[f"{answer_col}1"].font = Font(bold=True, color="9A3412")
    ws[f"{answer_col}1"].fill = PatternFill("solid", fgColor="FFEDD5")
    qc = max(1, int(question_count))
    if variants:
        var_list = [str(v).strip().upper()[:8] or "A" for v in variants if str(v).strip()]
        if not var_list:
            var_list = [(variant or "A").upper()[:8] or "A"]
    else:
        var_list = [(variant or "A").upper()[:8] or "A"]
    scope_list = scopes or [""]
    for scope in scope_list:
        for var in var_list:
            for i in range(1, qc + 1):
                pts = float((points_by_q or {}).get(i, 1.0))
                if scopes:
                    ws.append([i, var, scope, "", pts, "", ""])
                else:
                    ws.append([i, var, "", pts, "", ""])
    last_row = ws.max_row
    if last_row >= 2:
        dv = DataValidation(
            type="list",
            formula1='"A,B,C,D,E,T,F"',
            allow_blank=True,
            showErrorMessage=True,
            errorTitle="Cavab",
            error="Cavab A–E və ya T/F olmalıdır",
        )
        ws.add_data_validation(dv)
        dv.add(f"{answer_col}2:{answer_col}{last_row}")
    widths = (8, 10, 12, 12, 8, 14, 10) if scopes else (8, 10, 12, 8, 14, 10)
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"
    tip = wb.create_sheet("Oxu")
    tip.append(["Cavab sütununu doldurun (A–E)."])
    tip.append([f"Variantlar: {', '.join(var_list)}"])
    if scopes:
        tip.append(["Blok: I-RK, I-RI, II, III-DT, III-TC, III-DT+TC, IV"])
    tip.append(["Sonra faylı yükləyin."])
    wb.active = ws
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_bulk_template(
    grades: list[tuple],
) -> bytes:
    """grades: (grade_level, language_section, question_count[, is_blok])."""
    from app.services.blok_answer_scope import BLOK_ANSWER_SCOPES

    wb = Workbook()
    # Vərəq 1: toplu cədvəl
    ws = wb.active
    ws.title = "Açar"
    any_blok = any(len(item) > 3 and item[3] for item in grades)
    ws.append(BULK_BLOK_HEADERS if any_blok else BULK_HEADERS)
    for item in grades:
        grade, lang, qc = item[0], item[1], item[2]
        scopes = [code for code, _label in BLOK_ANSWER_SCOPES] if len(item) > 3 and item[3] else [""]
        for scope in scopes:
            for i in range(1, max(1, int(qc)) + 1):
                if any_blok:
                    ws.append([grade, lang, "A", scope, i, "", 1.0, "", ""])
                else:
                    ws.append([grade, lang, "A", i, "", 1.0, "", ""])
    # Əlavə: hər sinif×dil üçün ayrıca vərəq
    for item in grades:
        grade, lang, qc = item[0], item[1], item[2]
        name = f"{grade}-{lang}"[:31]
        if name in wb.sheetnames:
            continue
        sh = wb.create_sheet(name)
        scopes = [code for code, _label in BLOK_ANSWER_SCOPES] if len(item) > 3 and item[3] else []
        sh.append(SINGLE_BLOK_HEADERS if scopes else SINGLE_HEADERS)
        for scope in scopes or [""]:
            for i in range(1, max(1, int(qc)) + 1):
                if scopes:
                    sh.append([i, "A", scope, "", 1.0, "", ""])
                else:
                    sh.append([i, "A", "", 1.0, "", ""])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _header_map(row: tuple[Any, ...]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for i, cell in enumerate(row):
        key = _cell_str(cell).lower().replace(" ", "_")
        if key:
            mapping[key] = i
    return mapping


def _col(hm: dict[str, int], *names: str) -> int | None:
    for n in names:
        if n in hm:
            return hm[n]
    return None


async def apply_rows_to_exam(
    db: AsyncSession,
    exam: Exam,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """rows: question_number, variant, correct_answer, points, accepted_answers, tolerance."""
    expected = int(exam.question_count or 0)
    if expected < 1:
        raise HTTPException(status_code=400, detail="İmtahan üçün sual sayı təyin edilməyib")

    from app.services.blok_answer_scope import exam_uses_blok_scopes, normalize_block_scope

    blok = exam_uses_blok_scopes(exam)
    by_variant: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        var = str(r.get("variant") or "A").strip().upper()[:8] or "A"
        scope = normalize_block_scope(r.get("block_scope")) if blok else ""
        if blok and not scope:
            raise HTTPException(
                status_code=400,
                detail="BLOK Excel-də Blok sütunu lazımdır: I-RK, I-RI, II, III-DT, III-TC, III-DT+TC, IV",
            )
        by_variant.setdefault((var, scope), []).append(r)

    q_rows = list(
        (await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index.asc()))).all()
    )
    by_order = {int(q.order_index): q for q in q_rows}
    opts = int(exam.options_per_question or 4)
    from app.services.answer_key_validation import open_kind_map_for_exam

    open_kind_by_qn = await open_kind_map_for_exam(db, exam)
    saved = 0
    errors: list[str] = []

    for (variant_u, scope_u), vrows in by_variant.items():
        label = f"Variant {variant_u}" + (f" · {scope_u}" if scope_u else "")
        if len(vrows) != expected:
            errors.append(
                f"{label}: {len(vrows)} sətir, gözlənilən {expected}"
            )
            continue
        seen: set[int] = set()
        normalized: list[tuple[int, str, float, list[str] | None, float | None]] = []
        for r in vrows:
            qn = int(r["question_number"])
            if qn < 1 or qn > expected:
                errors.append(f"{label}: sual {qn} 1–{expected} aralığında deyil")
                continue
            if qn in seen:
                errors.append(f"{label}: təkrar sual {qn}")
                continue
            seen.add(qn)
            try:
                ca = validate_answer_key_item(
                    question_number=qn,
                    correct_answer=str(r.get("correct_answer") or ""),
                    points=float(r.get("points") or 1),
                    question=by_order.get(qn),
                    options_per_question=opts,
                    open_kind=open_kind_by_qn.get(qn),
                )
            except HTTPException as exc:
                errors.append(str(exc.detail))
                continue
            accepted = r.get("accepted_answers")
            if isinstance(accepted, str):
                accepted = _parse_accepted(accepted)
            tol = r.get("tolerance")
            if isinstance(tol, str):
                tol = _parse_tolerance(tol)
            normalized.append((qn, ca, float(r.get("points") or 1), accepted, tol))

        if len(normalized) != expected:
            if len(normalized) > 0:
                errors.append(f"{label}: yalnız {len(normalized)}/{expected} sətir keçdi")
            continue

        await db.execute(
            delete(AnswerKey).where(
                AnswerKey.exam_id == exam.id,
                AnswerKey.variant == variant_u,
                AnswerKey.block_scope == scope_u,
            )
        )
        for qn, ca, pts, accepted, tol in normalized:
            q_row = by_order.get(qn)
            db.add(
                AnswerKey(
                    exam_id=exam.id,
                    question_id=q_row.id if q_row is not None else None,
                    question_number=qn,
                    variant=variant_u,
                    block_scope=scope_u,
                    correct_answer=ca,
                    points=pts,
                    accepted_answers=accepted,
                    tolerance=tol,
                )
            )
        saved += len(normalized)

    if saved == 0:
        raise HTTPException(
            status_code=400,
            detail="; ".join(errors[:8])
            if errors
            else (
                "Heç bir açar idxal olunmadı. «Açar» vərəqində Cavab sütununu doldurub "
                "yenidən yükləyin."
            ),
        )
    await db.flush()
    return {"saved": saved, "errors": errors}


_SKIP_SHEETS = frozenset({"oxu", "readme", "read", "info", "təlimat", "telimat", "instruction"})
_PREFERRED_SHEETS = frozenset({"açar", "acar", "answer", "answers", "key", "cavab", "açarlar"})


def _sheet_candidates(sheetnames: list[str]) -> list[str]:
    preferred: list[str] = []
    other: list[str] = []
    for name in sheetnames:
        low = str(name).strip().lower()
        if low in _SKIP_SHEETS:
            continue
        if low in _PREFERRED_SHEETS:
            preferred.append(name)
        else:
            other.append(name)
    return preferred + other


def _parse_answer_sheet_rows(ws: Any) -> tuple[list[dict[str, Any]], int]:
    """Qaytarır: (dolu sətirlər, boş-cavab sayı)."""
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration as exc:
        raise HTTPException(status_code=400, detail="Excel boşdur") from exc
    hm = _header_map(tuple(header))
    c_sual = _col(hm, "sual", "№", "no", "number")
    c_var = _col(hm, "variant", "kitabça", "kitabca")
    c_blok = _col(hm, "blok", "block", "block_scope", "qrup")
    c_cavab = _col(hm, "cavab", "correct", "correct_answer", "answer")
    c_xal = _col(hm, "xal", "points", "bal")
    c_acc = _col(hm, "qəbul_olunan", "qebul_olunan", "accepted", "accepted_answers")
    c_tol = _col(hm, "tolerans", "tolerance")
    if c_sual is None or c_cavab is None:
        raise HTTPException(status_code=400, detail="Şablonda Sual və Cavab sütunları lazımdır")
    out: list[dict[str, Any]] = []
    blank_answers = 0
    for idx, row in enumerate(rows_iter, start=2):
        if not row or all(v is None or str(v).strip() == "" for v in row):
            continue
        qn_raw = _cell_str(row[c_sual] if c_sual < len(row) else "")
        if not qn_raw:
            continue
        try:
            qn = int(float(qn_raw))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Sətir {idx}: sual nömrəsi səhvdir") from exc
        cavab = _cell_str(row[c_cavab] if c_cavab < len(row) else "")
        if cavab in ("-", "—", "–", "?"):
            cavab = ""
        if not cavab:
            blank_answers += 1
            continue
        var = _cell_str(row[c_var] if c_var is not None and c_var < len(row) else "A") or "A"
        blok = _cell_str(row[c_blok] if c_blok is not None and c_blok < len(row) else "")
        xal_raw = _cell_str(row[c_xal] if c_xal is not None and c_xal < len(row) else "1") or "1"
        try:
            pts = float(xal_raw.replace(",", "."))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Sətir {idx}: xal səhvdir") from exc
        acc = _cell_str(row[c_acc] if c_acc is not None and c_acc < len(row) else "")
        tol = _cell_str(row[c_tol] if c_tol is not None and c_tol < len(row) else "")
        out.append(
            {
                "question_number": qn,
                "variant": var,
                "block_scope": blok,
                "correct_answer": cavab,
                "points": pts,
                "accepted_answers": _parse_accepted(acc),
                "tolerance": _parse_tolerance(tol) if tol else None,
            }
        )
    return out, blank_answers


def parse_single_workbook(data: bytes) -> list[dict[str, Any]]:
    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    candidates = _sheet_candidates(list(wb.sheetnames))
    if not candidates:
        raise HTTPException(
            status_code=400,
            detail="Excel-də «Açar» vərəqi tapılmadı. Şablonu endirib «Açar» vərəqində Cavab sütununu doldurun.",
        )

    best: list[dict[str, Any]] = []
    blank_total = 0
    header_errors = 0
    last_header_detail = "Şablonda Sual və Cavab sütunları lazımdır"
    for name in candidates:
        try:
            rows, blanks = _parse_answer_sheet_rows(wb[name])
        except HTTPException as exc:
            detail = str(exc.detail)
            if "Sual və Cavab" in detail or detail == "Excel boşdur":
                header_errors += 1
                last_header_detail = detail
                continue
            raise
        blank_total += blanks
        if len(rows) > len(best):
            best = rows
        # Bir vərəqdə dolu cavab tapıldısa onu götür
        if best:
            break

    if best:
        return best

    if blank_total > 0:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cavab sütunu boşdur ({blank_total} sual sətri). "
                "«Açar» vərəqində C sütununa (Cavab) hər sual üçün A/B/C/D/E yazın, "
                "faylı yadda saxlayıb yenidən yükləyin. Boş şablonu birbaşa yükləmək olmaz."
            ),
        )
    if header_errors:
        raise HTTPException(status_code=400, detail=last_header_detail)
    raise HTTPException(
        status_code=400,
        detail="Heç bir açar idxal olunmadı. «Açar» vərəqində Sual və Cavab sütunlarını yoxlayın.",
    )


def parse_bulk_workbook(data: bytes) -> dict[tuple[int, str], list[dict[str, Any]]]:
    """Qaytarır: (grade, lang) → rows. Həm «Açar» toplu, həm «5-az» vərəqləri."""
    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    grouped: dict[tuple[int, str], list[dict[str, Any]]] = {}

    if "Açar" in wb.sheetnames:
        ws = wb["Açar"]
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header = next(rows_iter)
        except StopIteration:
            header = None
        if header:
            hm = _header_map(tuple(header))
            c_sinif = _col(hm, "sinif", "grade", "grade_level")
            c_dil = _col(hm, "dil", "lang", "language", "language_section")
            c_sual = _col(hm, "sual", "№", "no")
            c_var = _col(hm, "variant")
            c_blok = _col(hm, "blok", "block", "block_scope", "qrup")
            c_cavab = _col(hm, "cavab", "correct", "correct_answer")
            c_xal = _col(hm, "xal", "points", "bal")
            c_acc = _col(hm, "qəbul_olunan", "qebul_olunan", "accepted")
            c_tol = _col(hm, "tolerans", "tolerance")
            if c_sinif is not None and c_dil is not None and c_sual is not None and c_cavab is not None:
                for idx, row in enumerate(rows_iter, start=2):
                    if not row or all(v is None or str(v).strip() == "" for v in row):
                        continue
                    try:
                        grade = int(float(_cell_str(row[c_sinif])))
                    except ValueError as exc:
                        raise HTTPException(status_code=400, detail=f"Sətir {idx}: sinif səhvdir") from exc
                    lang = _cell_str(row[c_dil]).lower()
                    if lang not in ("az", "rus"):
                        raise HTTPException(status_code=400, detail=f"Sətir {idx}: Dil az və ya rus olmalıdır")
                    qn = int(float(_cell_str(row[c_sual])))
                    cavab = _cell_str(row[c_cavab])
                    if cavab in ("-", "—"):
                        cavab = ""
                    var = _cell_str(row[c_var] if c_var is not None else "A") or "A"
                    blok = _cell_str(row[c_blok] if c_blok is not None and c_blok < len(row) else "")
                    xal_raw = _cell_str(row[c_xal] if c_xal is not None else "1") or "1"
                    pts = float(xal_raw.replace(",", "."))
                    acc = _cell_str(row[c_acc] if c_acc is not None else "")
                    tol = _cell_str(row[c_tol] if c_tol is not None else "")
                    key = (grade, lang)
                    grouped.setdefault(key, []).append(
                        {
                            "question_number": qn,
                            "variant": var,
                            "block_scope": blok,
                            "correct_answer": cavab,
                            "points": pts,
                            "accepted_answers": _parse_accepted(acc),
                            "tolerance": _parse_tolerance(tol) if tol else None,
                        }
                    )

    # Per-sheet format: "5-az"
    for name in wb.sheetnames:
        if name == "Açar":
            continue
        parts = name.strip().lower().split("-")
        if len(parts) != 2:
            continue
        try:
            grade = int(parts[0])
        except ValueError:
            continue
        lang = parts[1]
        if lang not in ("az", "rus"):
            continue
        # single-format sheet
        raw = BytesIO()
        # re-parse via temporary single — extract rows manually
        ws = wb[name]
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header = next(rows_iter)
        except StopIteration:
            continue
        hm = _header_map(tuple(header))
        c_sual = _col(hm, "sual", "№", "no")
        c_var = _col(hm, "variant")
        c_blok = _col(hm, "blok", "block", "block_scope", "qrup")
        c_cavab = _col(hm, "cavab", "correct", "correct_answer")
        c_xal = _col(hm, "xal", "points", "bal")
        c_acc = _col(hm, "qəbul_olunan", "qebul_olunan", "accepted")
        c_tol = _col(hm, "tolerans", "tolerance")
        if c_sual is None or c_cavab is None:
            continue
        sheet_rows: list[dict[str, Any]] = []
        for row in rows_iter:
            if not row or all(v is None or str(v).strip() == "" for v in row):
                continue
            qn = int(float(_cell_str(row[c_sual])))
            cavab = _cell_str(row[c_cavab])
            if cavab in ("-", "—"):
                cavab = ""
            var = _cell_str(row[c_var] if c_var is not None else "A") or "A"
            blok = _cell_str(row[c_blok] if c_blok is not None and c_blok < len(row) else "")
            xal_raw = _cell_str(row[c_xal] if c_xal is not None else "1") or "1"
            pts = float(xal_raw.replace(",", "."))
            acc = _cell_str(row[c_acc] if c_acc is not None else "")
            tol = _cell_str(row[c_tol] if c_tol is not None else "")
            sheet_rows.append(
                {
                    "question_number": qn,
                    "variant": var,
                    "block_scope": blok,
                    "correct_answer": cavab,
                    "points": pts,
                    "accepted_answers": _parse_accepted(acc),
                    "tolerance": _parse_tolerance(tol) if tol else None,
                }
            )
        if sheet_rows:
            grouped[(grade, lang)] = sheet_rows

    if not grouped:
        raise HTTPException(
            status_code=400,
            detail="Excel-də açar tapılmadı. «Açar» vərəqində Sinif/Dil sütunları və ya «5-az» vərəqləri lazımdır.",
        )
    return grouped
