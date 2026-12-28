"""Şagird kodu generasiyası və kurssuz qeydiyyat köməkçiləri."""

from __future__ import annotations

import random
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Student

_STUDENT_CODE_RE = re.compile(r"^\d{6}$")
_WORK_NUMBER_RE = re.compile(r"^\d{7}$")


def work_number_check_digit(base: str) -> str:
    """Luhn: kartda bir rəqəm səhv kodlansa və ya qonşu iki rəqəm yerini dəyişsə, nömrə etibarsız olur."""
    total = 0
    for i, ch in enumerate(reversed(base)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def is_valid_work_number(code: str | None) -> bool:
    s = (code or "").strip()
    return bool(_WORK_NUMBER_RE.match(s)) and work_number_check_digit(s[:6]) == s[6]


async def allocate_work_number(db: AsyncSession) -> str:
    """FIN-ə bağlı ömürlük iş nömrəsi: 6 təsadüfi rəqəm + 1 yoxlama rəqəmi, bütün sistemdə unikal."""
    for _ in range(40):
        base = f"{random.randint(100000, 999999)}"
        code = base + work_number_check_digit(base)
        if await db.scalar(select(Student.id).where(Student.student_number == code)) is None:
            return code
    raise RuntimeError("Unikal iş nömrəsi yaradıla bilmədi")


def normalize_student_number(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    if not _STUDENT_CODE_RE.match(s):
        raise ValueError("student_number must be exactly 6 digits")
    return s


async def allocate_platform_student_number(db: AsyncSession, preferred: str | None = None) -> str:
    """Kurssuz şagird üçün qlobal unikal 6 rəqəmli kod."""
    if preferred:
        code = normalize_student_number(preferred)
        assert code is not None
        exists = await db.scalar(
            select(Student.id).where(Student.course_id.is_(None), Student.student_number == code)
        )
        if exists is not None:
            raise ValueError("Bu kod artıq kurssuz şagird üçün istifadə olunur")
        # Also avoid colliding with any enrolled student using same number? Allow —
        # enrolled uniqueness is per-course. Platform codes are only unique among course_id IS NULL.
        return code

    for _ in range(40):
        code = f"{random.randint(0, 999999):06d}"
        exists = await db.scalar(
            select(Student.id).where(Student.course_id.is_(None), Student.student_number == code)
        )
        if exists is None:
            return code
    raise RuntimeError("Unikal şagird kodu yaradıla bilmədi")


async def allocate_course_student_number(
    db: AsyncSession, course_id: int, preferred: str | None = None
) -> str:
    """Kurs daxilində unikal 6 rəqəmli kod."""
    if preferred:
        code = normalize_student_number(preferred)
        assert code is not None
        exists = await db.scalar(
            select(Student.id).where(Student.course_id == course_id, Student.student_number == code)
        )
        if exists is not None:
            raise ValueError("Bu kursda eyni 6 rəqəmli kod artıq var")
        return code

    for _ in range(40):
        code = f"{random.randint(0, 999999):06d}"
        exists = await db.scalar(
            select(Student.id).where(Student.course_id == course_id, Student.student_number == code)
        )
        if exists is None:
            return code
    raise RuntimeError("Unikal şagird kodu yaradıla bilmədi")
