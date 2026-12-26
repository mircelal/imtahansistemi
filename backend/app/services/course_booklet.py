"""Kurs kitabça qeydiyyatı — doğrulama, xülasə, A3 üzlük PDF."""

from __future__ import annotations

from io import BytesIO
from typing import Any, Sequence

from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, CourseBookletEntry
from app.schemas.courses import (
    CourseBookletEntryCreate,
    CourseBookletEntryOut,
    CourseBookletSummaryCell,
    CourseBookletSummaryOut,
)
from app.services.dim_identity import C_DIM_MAGENTA
from app.services.exam_types import get_exam_type_by_slug
from app.services.pdf_fonts import register_pdf_fonts

SECTION_ORDER = ("az", "rus")
SECTION_LABEL = {"az": "Azərbaycan", "rus": "Rus"}


def entry_out(row: CourseBookletEntry) -> CourseBookletEntryOut:
    return CourseBookletEntryOut(
        id=row.id,
        course_id=row.course_id,
        mode=row.mode,  # type: ignore[arg-type]
        grade_level=row.grade_level,
        language_section=row.language_section,  # type: ignore[arg-type]
        exam_type_slug=row.exam_type_slug,
        block_code=row.block_code,
        display_name=row.display_name,
        first_name=row.first_name,
        last_name=row.last_name,
        father_name=row.father_name,
        fin_code=row.fin_code,
        unit_price=float(row.unit_price or 0),
        created_at=row.created_at,
        created_by_id=row.created_by_id,
    )


async def validate_and_build_entry(
    db: AsyncSession,
    course: Course,
    payload: CourseBookletEntryCreate,
    *,
    created_by_id: int | None,
) -> CourseBookletEntry:
    course_mode = (getattr(course, "booklet_mode", None) or "anonymous").strip().lower()
    if course_mode not in ("named", "anonymous", "both"):
        course_mode = "anonymous"

    if course_mode == "both":
        if payload.mode in ("named", "anonymous"):
            mode = payload.mode
        elif any([payload.first_name, payload.last_name, payload.father_name, payload.fin_code]):
            mode = "named"
        else:
            mode = "anonymous"
    else:
        mode = course_mode

    et = await get_exam_type_by_slug(db, payload.exam_type_slug)
    if et is None or not et.is_active:
        raise HTTPException(status_code=400, detail="İmtahan növü tapılmadı və ya deaktivdir")

    slug = et.slug
    block = payload.block_code
    if slug == "blok":
        if not block:
            raise HTTPException(status_code=400, detail="Blok növü üçün alt-blok məcburidir")
    else:
        block = None

    if mode == "anonymous":
        if any(
            [
                payload.first_name,
                payload.last_name,
                payload.father_name,
                payload.fin_code,
            ]
        ):
            raise HTTPException(
                status_code=400,
                detail="Adsız rejimdə ad, soyad, ata adı və FİN qəbul olunmur",
            )
        return CourseBookletEntry(
            course_id=course.id,
            mode=mode,
            grade_level=payload.grade_level,
            language_section=payload.language_section,
            exam_type_slug=slug,
            block_code=block,
            display_name=payload.display_name,
            first_name=None,
            last_name=None,
            father_name=None,
            fin_code=None,
            unit_price=float(getattr(course, "booklet_unit_price", 0) or 0),
            created_by_id=created_by_id,
        )

    # named
    if not payload.first_name or not payload.last_name or not payload.father_name:
        raise HTTPException(status_code=400, detail="Adlı rejimdə ad, soyad və ata adı məcburidir")
    if not payload.fin_code:
        raise HTTPException(status_code=400, detail="Adlı rejimdə FİN məcburidir")
    return CourseBookletEntry(
        course_id=course.id,
        mode=mode,
        grade_level=payload.grade_level,
        language_section=payload.language_section,
        exam_type_slug=slug,
        block_code=block,
        display_name=None,
        first_name=payload.first_name,
        last_name=payload.last_name,
        father_name=payload.father_name,
        fin_code=payload.fin_code,
        unit_price=float(getattr(course, "booklet_unit_price", 0) or 0),
        created_by_id=created_by_id,
    )


def booklet_entries_query(
    course_id: int,
    *,
    grade: int | None = None,
    section: str | None = None,
) -> Select[Any]:
    q = select(CourseBookletEntry).where(CourseBookletEntry.course_id == course_id)
    if grade is not None:
        q = q.where(CourseBookletEntry.grade_level == grade)
    if section:
        q = q.where(CourseBookletEntry.language_section == section)
    return q


def sort_booklet_entries(rows: Sequence[CourseBookletEntry]) -> list[CourseBookletEntry]:
    def key(r: CourseBookletEntry) -> tuple:
        sec_idx = 0 if r.language_section == "az" else 1
        if r.mode == "named":
            name_key = (
                (r.last_name or "").casefold(),
                (r.first_name or "").casefold(),
                (r.father_name or "").casefold(),
            )
        else:
            name_key = (r.created_at.isoformat() if r.created_at else "", "", "")
        return (sec_idx, r.grade_level, name_key, r.id)

    return sorted(rows, key=key)


async def list_booklet_entries(
    db: AsyncSession,
    course_id: int,
    *,
    grade: int | None = None,
    section: str | None = None,
) -> list[CourseBookletEntryOut]:
    rows = (
        await db.scalars(booklet_entries_query(course_id, grade=grade, section=section))
    ).all()
    return [entry_out(r) for r in sort_booklet_entries(rows)]


async def booklet_summary(db: AsyncSession, course: Course) -> CourseBookletSummaryOut:
    rows = (
        await db.execute(
            select(
                CourseBookletEntry.language_section,
                CourseBookletEntry.grade_level,
                CourseBookletEntry.exam_type_slug,
                CourseBookletEntry.block_code,
                func.count(CourseBookletEntry.id),
            )
            .where(CourseBookletEntry.course_id == course.id)
            .group_by(
                CourseBookletEntry.language_section,
                CourseBookletEntry.grade_level,
                CourseBookletEntry.exam_type_slug,
                CourseBookletEntry.block_code,
            )
        )
    ).all()

    cells: list[CourseBookletSummaryCell] = []
    total = 0
    for sec, grade, slug, block, cnt in rows:
        n = int(cnt or 0)
        total += n
        cells.append(
            CourseBookletSummaryCell(
                language_section=sec,
                grade_level=int(grade),
                exam_type_slug=str(slug),
                block_code=block,
                count=n,
            )
        )

    def cell_key(c: CourseBookletSummaryCell) -> tuple:
        sec_idx = 0 if c.language_section == "az" else 1
        return (sec_idx, c.grade_level, c.exam_type_slug, c.block_code or "")

    cells.sort(key=cell_key)
    return CourseBookletSummaryOut(
        course_id=course.id,
        booklet_mode=getattr(course, "booklet_mode", None) or "anonymous",
        booklet_unit_price=float(getattr(course, "booklet_unit_price", 0) or 0),
        total=total,
        cells=cells,
    )


def _wrap(c: canvas.Canvas, text: str, font: str, size: float, max_w: float, max_lines: int = 3) -> list[str]:
    words = (text or "").split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if c.stringWidth(trial, font, size) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if len(lines) < max_lines:
        lines.append(cur)
    elif c.stringWidth(cur, font, size) > max_w:
        lines[-1] = lines[-1][: max(1, len(lines[-1]) - 1)] + "…"
    return lines


def generate_student_booklet_covers_pdf(
    *,
    course_name: str,
    entries: Sequence[CourseBookletEntry],
    exam_type_labels: dict[str, str] | None = None,
) -> bytes:
    """Hər qeydiyyat üçün bir A3 üzlük səhifəsi; sıra çağıran tərəfindən verilir."""
    fn, fb = register_pdf_fonts()
    buf = BytesIO()
    pw, ph = A3
    c = canvas.Canvas(buf, pagesize=A3)
    labels = exam_type_labels or {}

    for row in entries:
        side = 18 * mm
        left = side
        right = pw - side
        content_w = right - left

        # Magenta header bar
        header_h = 22 * mm
        c.setFillColor(colors.Color(*C_DIM_MAGENTA))
        c.rect(0, ph - header_h, pw, header_h, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(fb, 16)
        c.drawString(left, ph - 10 * mm, "KİTABÇA ÜZLÜYÜ")
        c.setFont(fn, 10)
        c.drawRightString(right, ph - 10 * mm, (course_name or "")[:60])

        y = ph - header_h - 16 * mm
        c.setFillColorRGB(0.06, 0.09, 0.16)
        c.setFont(fb, 22)
        for ln in _wrap(c, course_name or "Kurs", fb, 22, content_w, 2):
            c.drawString(left, y, ln)
            y -= 9 * mm

        y -= 4 * mm
        c.setStrokeColor(colors.Color(*C_DIM_MAGENTA))
        c.setLineWidth(1.2)
        c.line(left, y, right, y)
        y -= 12 * mm

        sec_label = SECTION_LABEL.get(row.language_section, row.language_section)
        type_label = labels.get(row.exam_type_slug, row.exam_type_slug)
        if row.block_code:
            type_label = f"{type_label} — Blok {row.block_code}"

        meta_rows = [
            ("Sinif", str(row.grade_level)),
            ("Bölmə", sec_label),
            ("İmtahan növü", type_label),
        ]

        if row.mode == "named":
            full = " ".join(
                p for p in [row.last_name, row.first_name, row.father_name] if p
            ).strip()
            meta_rows.extend(
                [
                    ("Ad, soyad, ata adı", full or "—"),
                    ("FİN", row.fin_code or "—"),
                ]
            )
        else:
            meta_rows.append(("Şagird", row.display_name or "Adsız"))

        label_w = 48 * mm
        c.setFont(fn, 12)
        for label, value in meta_rows:
            c.setFillColorRGB(0.35, 0.37, 0.40)
            c.setFont(fn, 11)
            c.drawString(left, y, label)
            c.setFillColorRGB(0.06, 0.09, 0.16)
            c.setFont(fb, 13)
            val_x = left + label_w
            for i, ln in enumerate(_wrap(c, value, fb, 13, content_w - label_w, 2)):
                c.drawString(val_x, y - i * 6 * mm, ln)
            y -= 14 * mm if len(_wrap(c, value, fb, 13, content_w - label_w, 2)) > 1 else 10 * mm

        # Footer
        c.setFillColorRGB(0.45, 0.47, 0.50)
        c.setFont(fn, 9)
        mode_label = "Adlı" if row.mode == "named" else "Adsız"
        c.drawString(left, 14 * mm, f"Rejim: {mode_label}")
        c.drawRightString(right, 14 * mm, f"#{row.id}")

        c.showPage()

    c.save()
    return buf.getvalue()
