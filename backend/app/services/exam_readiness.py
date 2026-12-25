"""İmtahan hazırlıq vəziyyəti — skan qapısı, checklist UI və API üçün vahid mənbə."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, AnswerSheetStock, AnswerSheetTemplate, Exam, Question, Student
from app.services.booklet_layout_spec import resolve_booklet_config
from app.services.grading_config import validate_grading_config
from app.services.student_resolve import template_expects_student_code


def grading_config_is_valid(cfg: dict[str, Any] | None, question_count: int) -> bool:
    try:
        validate_grading_config(dict(cfg or {}), question_count)
        return True
    except HTTPException:
        return False


def exam_booklet_variants(exam: Exam) -> list[str]:
    gc = dict(exam.grading_config or {})
    raw_bc = gc.get("booklet_config")
    # AKO + variants təyin olunmayıbsa: tək A — Excel-də 4 variant məcburi olmasın
    ako = (getattr(exam, "content_mode", None) or "questions") == "answer_key_only"
    if ako and not (isinstance(raw_bc, dict) and isinstance(raw_bc.get("variants"), list) and raw_bc.get("variants")):
        return ["A"]
    bc = resolve_booklet_config(gc)
    raw = bc.get("variants") or ["A"]
    out: list[str] = []
    for v in raw:
        s = str(v).strip().upper()[:8]
        if s and s not in out:
            out.append(s)
    return out or ["A"]


async def _variant_answer_key_counts(db: AsyncSession, exam_id: int) -> dict[str, int]:
    rows = (
        await db.execute(
            select(AnswerKey.variant, AnswerKey.block_scope, func.count(AnswerKey.id))
            .where(AnswerKey.exam_id == exam_id)
            .group_by(AnswerKey.variant, AnswerKey.block_scope)
        )
    ).all()
    # Eyni variantda bir neçə blok ola bilər — variant sayı ən dolu siyahıya görə yox, cəmə görə şişməsin.
    out: dict[str, int] = {}
    for variant, _scope, count in rows:
        key = str(variant or "A").upper()
        out[key] = max(out.get(key, 0), int(count or 0))
    return out


async def answer_key_completeness(
    db: AsyncSession,
    exam: Exam,
    *,
    answer_key_only: bool,
    is_online: bool,
) -> tuple[bool, int, str | None]:
    """Return (complete, total_rows, detail)."""
    qc = int(exam.question_count or 0)
    from app.services.blok_answer_scope import BLOK_ANSWER_SCOPES, exam_uses_blok_scopes

    if exam_uses_blok_scopes(exam) and qc >= 1:
        rows = (
            await db.execute(
                select(AnswerKey.variant, AnswerKey.block_scope, func.count(AnswerKey.id))
                .where(AnswerKey.exam_id == exam.id)
                .group_by(AnswerKey.variant, AnswerKey.block_scope)
            )
        ).all()
        by_scope: dict[tuple[str, str], int] = {
            (str(v or "A").upper(), str(scope or "")): int(c or 0) for v, scope, c in rows
        }
        total = sum(by_scope.values())
        variants = exam_booklet_variants(exam)
        needed = variants if answer_key_only and not is_online and len(variants) > 1 else [variants[0] if variants else "A"]
        scoped_any = any(scope for _v, scope in by_scope)
        if not scoped_any:
            counts = await _variant_answer_key_counts(db, exam.id)
            primary = needed[0]
            primary_n = counts.get(primary, 0)
            return primary_n >= qc, total, f"{primary_n}/{qc} cavab sətiri (variant {primary})"
        missing = 0
        done = 0
        slots = len(needed) * len(BLOK_ANSWER_SCOPES)
        for variant in needed:
            for scope, _label in BLOK_ANSWER_SCOPES:
                if by_scope.get((variant, scope), 0) >= qc:
                    done += 1
                else:
                    missing += 1
        detail = f"{done}/{slots} blok açarı ({qc} sual)"
        return missing == 0, total, detail
    counts = await _variant_answer_key_counts(db, exam.id)
    total = sum(counts.values())
    if qc < 1:
        return False, total, None
    variants = exam_booklet_variants(exam)
    if answer_key_only and not is_online and len(variants) > 1:
        complete_n = sum(1 for v in variants if counts.get(v, 0) >= qc)
        detail = f"{complete_n}/{len(variants)} variant açarı ({qc} sual)"
        return complete_n == len(variants), total, detail
    # Suallar rejimi / tək variant / onlayn: kanonik A (və ya yeganə variant) kifayətdir
    primary = variants[0] if variants else "A"
    primary_n = counts.get(primary, 0)
    # Köhnə məlumat: yalnız bir variant qrupu varsa ümumi saydan istifadə et
    if primary_n < qc and total >= qc and len(counts) <= 1:
        primary_n = total
    return primary_n >= qc, total, f"{primary_n}/{qc} cavab sətiri (variant {primary})"


async def _latest_confirmed_sheet(db: AsyncSession, exam_id: int) -> AnswerSheetTemplate | None:
    return await db.scalar(
        select(AnswerSheetTemplate)
        .where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.is_draft.is_(False),
            AnswerSheetTemplate.pdf_path.is_not(None),
        )
        .order_by(AnswerSheetTemplate.id.desc())
    )


async def _active_stock_for_exam(db: AsyncSession, exam: Exam) -> AnswerSheetStock | None:
    sid = getattr(exam, "stock_sheet_id", None)
    if not sid:
        return None
    stock = await db.get(AnswerSheetStock, sid)
    if stock is None or not stock.is_active or not stock.pdf_path:
        return None
    return stock


async def compute_exam_readiness(db: AsyncSession, exam: Exam) -> dict[str, Any]:
    """Addım-addım hazırlıq statusu və skan / online üçün hazır olub-olmama."""
    qc = int(exam.question_count or 0)
    exam_id = exam.id
    mode = (exam.delivery_mode or "in_person").strip().lower()
    is_online = mode in ("online", "hybrid")
    pure_online = mode == "online"

    q_count = int(
        await db.scalar(select(func.count()).select_from(Question).where(Question.exam_id == exam_id)) or 0
    )
    answer_key_only = (getattr(exam, "content_mode", None) or "questions").strip().lower() == "answer_key_only"
    answer_key_complete, ak_count, ak_detail = await answer_key_completeness(
        db, exam, answer_key_only=answer_key_only, is_online=is_online
    )
    latest_sheet = await _latest_confirmed_sheet(db, exam_id)
    linked_stock = await _active_stock_for_exam(db, exam)

    student_count = 0
    if exam.course_id is not None:
        student_count = int(
            await db.scalar(select(func.count()).select_from(Student).where(Student.course_id == exam.course_id))
            or 0
        )

    sheet_has_student_code = False
    if linked_stock and linked_stock.template_config:
        sheet_has_student_code = template_expects_student_code(linked_stock.template_config)
    elif latest_sheet and latest_sheet.template_config:
        sheet_has_student_code = template_expects_student_code(latest_sheet.template_config)

    has_questions = qc > 0 and q_count >= qc
    # Yalnız cavab açarı: sual mətni tələb olunmur (OMR skan üçün kifayətdir)
    questions_step_ok = True if (answer_key_only and not is_online) else has_questions
    sheet_confirmed = latest_sheet is not None or linked_stock is not None
    has_course = exam.course_id is not None
    # Şagird kodu kartında olsa belə, yalnız kursa bağlı imtahanda kurs şagirdləri məcburidir.
    # Sessiya/ümumi imtahanlarda kod oxuna bilər, amma kurs kontingenti skan qapısı deyil.
    needs_students = sheet_has_student_code and has_course
    has_students = (not needs_students) or (student_count > 0)
    grading_valid = grading_config_is_valid(exam.grading_config, qc)
    # Online: cavab kartı lazım deyil; müddət mütləqdir
    duration_ok = (not is_online) or (exam.duration_minutes is not None and int(exam.duration_minutes) >= 1)
    sheet_ok = True if pure_online else sheet_confirmed
    students_ok = True if pure_online else has_students

    from app.services.essay_grading import (
        count_active_assignments,
        exam_has_essay_questions,
        sync_exam_essay_grading_status,
    )

    has_essay = await exam_has_essay_questions(db, exam_id)
    essay_status = await sync_exam_essay_grading_status(db, exam)
    graders_ok = (not has_essay) or (await count_active_assignments(db, exam_id) > 0)

    steps: list[dict[str, Any]] = [
        {
            "id": "questions",
            "label": "Suallar",
            "complete": questions_step_ok,
            "detail": (
                "Xarici sual kitabçası — sual mətni tələb olunmur"
                if answer_key_only and not is_online
                else (f"{q_count}/{qc} sual qeydiyyatda" if qc else "Sual sayı təyin edilməyib")
            ),
            "skipped": answer_key_only and not is_online,
        },
        {
            "id": "answer_key",
            "label": "Cavab açarı",
            "complete": answer_key_complete,
            "detail": ak_detail if qc else None,
        },
        {
            "id": "sheet_template",
            "label": "Cavab kartı şablonu",
            "complete": sheet_ok,
            "detail": (
                "Onlayn — cavab kartı tələb olunmur"
                if pure_online
                else (
                    "Stok kart bağlanıb"
                    if linked_stock and not latest_sheet
                    else (
                        "Təsdiqlənmiş PDF mövcuddur"
                        if latest_sheet
                        else ("Stok kart seçilməyib" if not linked_stock else "Stok kart bağlanıb")
                    )
                )
            ),
            "skipped": pure_online,
        },
        {
            "id": "students",
            "label": "Şagirdlər",
            "complete": students_ok,
            "detail": (
                "Onlayn — tətbiq qeydiyyatı"
                if pure_online
                else (
                    f"Kursda {student_count} şagird"
                    if needs_students and has_course
                    else (
                        "Sessiya/ümumi imtahan — kurs şagirdi tələb olunmur"
                        if sheet_has_student_code and not has_course
                        else ("Kurs tələb olunmur" if not needs_students else "Kurs seçilməyib")
                    )
                )
            ),
            "skipped": pure_online,
        },
        {
            "id": "grading",
            "label": "Fənn konfiqurasiyası",
            "complete": grading_valid,
            "detail": "grading_config etibarlıdır" if grading_valid else "Fənn/sual blokları yoxlanılmalıdır",
        },
    ]
    if has_essay:
        steps.append(
            {
                "id": "essay_graders",
                "label": "Yoxlayan müəllimlər",
                "complete": graders_ok,
                "detail": (
                    "Müəllim təyin olunub"
                    if graders_ok
                    else "Açıq suallar üçün müəllim təyin edilməyib"
                ),
            }
        )
    pool_size = getattr(exam, "question_pool_size", None)
    pool_ok = True
    pool_detail = "Bütün suallar"
    if pool_size is not None:
        ps = int(pool_size)
        pool_ok = ps >= 1 and (qc < 1 or ps <= qc)
        pool_detail = f"Hovuzdan {ps} sual" if pool_ok else f"Hovuz ölçüsü ({ps}) sual sayından böyükdür"

    if is_online:
        steps.append(
            {
                "id": "online_duration",
                "label": "Onlayn müddət",
                "complete": duration_ok,
                "detail": (
                    f"{exam.duration_minutes} dəqiqə"
                    if duration_ok
                    else "Müddət (dəqiqə) təyin edilməyib"
                ),
            }
        )
        steps.append(
            {
                "id": "online_pool",
                "label": "Sual hovuzu",
                "complete": pool_ok,
                "detail": pool_detail,
            }
        )

    scan_prerequisites = [
        questions_step_ok,
        answer_key_complete,
        sheet_confirmed,
        has_students,
        grading_valid,
        qc > 0,
    ]
    ready_for_scan = (not pure_online) and all(scan_prerequisites)
    ready_for_online = bool(
        is_online
        and has_questions
        and answer_key_complete
        and grading_valid
        and duration_ok
        and pool_ok
        and qc > 0
    )

    missing: list[str] = []
    if qc < 1:
        missing.append("Sual sayı təyin edilməyib")
    if not questions_step_ok:
        missing.append("Bütün suallar qeydiyyatda deyil")
    if not answer_key_complete:
        missing.append("Cavab açarı tam deyil")
    if not pure_online and not sheet_confirmed:
        missing.append("Təsdiqlənmiş cavab kartı PDF-i və ya stok kart bağlantısı yoxdur")
    if not pure_online and needs_students and not has_students:
        missing.append("Kursda şagird yoxdur (kart şagird kodu tələb edir)")
    if not grading_valid:
        missing.append("Fənn konfiqurasiyası (grading_config) etibarsızdır")
    if is_online and not duration_ok:
        missing.append("Onlayn imtahan müddəti təyin edilməyib")
    if is_online and not pool_ok:
        missing.append("Sual hovuzu ölçüsü sual sayından böyükdür")

    return {
        "exam_id": exam_id,
        "delivery_mode": mode,
        "content_mode": getattr(exam, "content_mode", None) or "questions",
        "ready_for_scan": ready_for_scan,
        "ready_for_online": ready_for_online,
        "ready_for_results": ready_for_scan or ready_for_online,
        "steps": steps,
        "missing": missing,
        "counts": {
            "questions_registered": q_count,
            "answer_key_rows": ak_count,
            "confirmed_sheet_templates": (1 if latest_sheet else 0) + (1 if linked_stock else 0),
            "stock_sheet_linked": linked_stock is not None,
            "course_students": student_count,
            "question_count": qc,
        },
    }


async def assert_exam_ready_for_scan(db: AsyncSession, exam: Exam) -> None:
    """Skan sessiyası/yükləmə üçün — hazır deyilsə 422 SCAN_NOT_READY."""
    readiness = await compute_exam_readiness(db, exam)
    if readiness["ready_for_scan"]:
        return
    raise HTTPException(
        status_code=422,
        detail={
            "code": "SCAN_NOT_READY",
            "message": "İmtahan skan üçün hazır deyil",
            "missing": readiness["missing"],
            "steps": readiness["steps"],
        },
    )


async def assert_answer_key_complete(db: AsyncSession, exam: Exam) -> None:
    """Cavab kartı PDF generasiyası üçün cavab açarı tam olmalıdır."""
    qc = int(exam.question_count or 0)
    if qc < 1:
        raise HTTPException(status_code=422, detail="İmtahan üçün sual sayı təyin edilməyib")
    mode = (exam.delivery_mode or "in_person").strip().lower()
    is_online = mode in ("online", "hybrid")
    answer_key_only = (getattr(exam, "content_mode", None) or "questions").strip().lower() == "answer_key_only"
    complete, ak_count, _detail = await answer_key_completeness(
        db, exam, answer_key_only=answer_key_only, is_online=is_online
    )
    if not complete:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "ANSWER_KEY_INCOMPLETE",
                "message": "Cavab açarı tam deyil — əvvəlcə bütün variantlar üçün düzgün cavabları saxlayın",
                "answer_key_rows": ak_count,
                "question_count": qc,
            },
        )
