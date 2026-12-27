"""Hibrid Səsli İdarəetmə və Ümumi Beyin alətləri (Web + gələcək WhatsApp üçün vahid mühərrik).

0 AZN lokal naviqasiya + rol/kurs izolyasiyalı canlı baza sorğuları:
- Şagirdin son N imtahan nəticəsi (Skan + Onlayn)
- Sinif / ümumi üzrə ən yüksək bal toplayan şagirdlər
- Kursun / sistemin bilet satışı və balansı
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Course,
    CourseOperator,
    Exam,
    ExamAttempt,
    ResultStatus,
    ScanResult,
    ScanSession,
    Student,
    SystemBrainMessage,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
    WalletTransaction,
)

MANAGER_DAILY_AI_LIMIT = 50


@dataclass
class BrainActionResult:
    answer: str
    spoken_text: str | None = None
    navigate_to: str | None = None
    navigate_label: str | None = None
    cards: list[dict[str, Any]] = field(default_factory=list)
    used_ai: bool = False


_AZ_MAP = str.maketrans({
    "ə": "e", "Ə": "e",
    "ı": "i", "İ": "i", "I": "i",
    "ö": "o", "Ö": "o",
    "ü": "u", "Ü": "u",
    "ş": "s", "Ş": "s",
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
})

_AZ_NUM_WORDS: dict[str, int] = {
    "bir": 1, "sonuncu": 1, "axirinci": 1,
    "iki": 2,
    "uc": 3,
    "dord": 4,
    "bes": 5,
    "alti": 6,
    "yeddi": 7,
    "sekkiz": 8,
    "doqquz": 9,
    "on": 10,
}

_POSSESSIVE_SUFFIXES = (
    "larinin", "lerinin", "larin", "lerin",
    "nin", "nun", "in", "un", "dan", "den", "da", "de",
    "ya", "ye", "a", "e", "ni", "nu", "si", "su",
)


def norm_az(text: str) -> str:
    s = (text or "").translate(_AZ_MAP).lower()
    s = re.sub(r"[^a-z0-9\s]+", " ", s)
    return " ".join(s.split())


def strip_az_suffix(word: str) -> str:
    w = word.strip()
    if len(w) <= 3:
        return w
    for suf in _POSSESSIVE_SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


async def scoped_course_ids(db: AsyncSession, user: User) -> list[int] | None:
    """Admin -> None (hamısı); Menecer/Operator -> yalnız öz kursları."""
    if user.role == UserRole.ADMIN:
        return None
    if user.role == UserRole.MANAGER:
        return [int(i) for i in (await db.scalars(select(Course.id).where(Course.manager_id == user.id))).all()]
    if user.role == UserRole.OPERATOR:
        return [
            int(i)
            for i in (
                await db.scalars(
                    select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
                )
            ).all()
        ]
    return []


async def get_ai_quota(db: AsyncSession, user: User) -> dict[str, int | None]:
    """Admin -> limitsiz; Menecer/Operator -> günə 50 AI sorğusu (lokal əmrlər sayılmır)."""
    if user.role == UserRole.ADMIN:
        return {"used": 0, "limit": None, "remaining": None}
    day_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    used = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(SystemBrainMessage)
                .where(
                    SystemBrainMessage.user_id == user.id,
                    SystemBrainMessage.role == "assistant",
                    SystemBrainMessage.created_at >= day_start,
                )
            )
        )
        or 0
    )
    limit = MANAGER_DAILY_AI_LIMIT
    return {"used": used, "limit": limit, "remaining": max(0, limit - used)}


# ----- 1) 0 AZN Naviqasiya -----

_NAV_RULES: list[tuple[tuple[str, ...], str, str, tuple[UserRole, ...]]] = [
    (("maliyye", "gelir", "budce"), "/admin/finance", "Maliyyə", (UserRole.ADMIN,)),
    (("istifadeciler", "userler"), "/admin/users", "İstifadəçilər", (UserRole.ADMIN,)),
    (("xeberler", "elanlar"), "/admin/content", "Xəbərlər və elanlar", (UserRole.ADMIN,)),
    (("bildiris", "push"), "/admin/notifications", "Push bildirişlər", (UserRole.ADMIN,)),
    (("ayarlar", "sistem ayarlari", "parametrler"), "/admin/settings", "Sistem ayarları", (UserRole.ADMIN,)),
    (("bilet satislari",), "/admin/ticket-sales", "Bilet satışları", (UserRole.ADMIN,)),
    (("satis", "tarif"), "/sales-tools", "Satış", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("movzu", "movzular", "imtahan movzu"), "/exam-topics", "İmtahan mövzuları", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("movzu", "movzular", "imtahan movzu"), "/movzular", "İmtahan mövzuları", (UserRole.STUDENT,)),
    (("sual bazasi", "suallar"), "/question-bank", "Sual bazası", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("skan", "oxut", "vereq oxut"), "/scan", "Skan", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("neticeler", "hesabat"), "/reports", "Nəticələr", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("bilet yoxla", "qr yoxla"), "/bilet-yoxla", "Bilet yoxla", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("aciq sual", "yoxlama", "esse"), "/yoxlama", "Açıq sual yoxlaması", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR, UserRole.TEACHER)),
    (("sertifikat",), "/certificates", "Sertifikatlar", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("sertifikat",), "/sertifikatlar", "Sertifikatlarım", (UserRole.STUDENT,)),
    (("hesablama", "bal dusturu"), "/scoring-profiles", "Hesablama", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("cavablar", "imtahanlar", "sessiyalar"), "/exams", "Cavablar", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("sagirder", "sagirdler", "telebeler"), "/students", "Şagirdlər", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("kurslar",), "/courses", "Kurslar", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)),
    (("idare paneli", "ana sehife", "kabinet"), "/", "İdarə paneli", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR, UserRole.STUDENT)),
]

_NAV_VERB_RE = re.compile(r"\b(ac|kec|get|goster|apar|bolmesine|sehifesine|menyusuna)\b")


async def _try_navigation(db: AsyncSession, user: User, norm: str) -> BrainActionResult | None:
    # Əgər sual statistikadır ("ne qeder", "nece", "son", "bal", "neticesi") -> naviqasiya deyil, məlumat sorğusudur
    if re.search(r"\b(ne qeder|nece|son|axirinci|bal|neticesi|neticelerini|en yuksek|top|kim|hansi)\b", norm):
        return None

    # "[Kurs adı] kursunu aç"
    m_course = re.search(r"^(.+?)\s+kurs\w*\s+(ac|goster|kec)$", norm)
    if m_course and user.role in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        q_name = m_course.group(1).strip()
        cids = await scoped_course_ids(db, user)
        stmt = select(Course)
        if cids is not None:
            if not cids:
                return None
            stmt = stmt.where(Course.id.in_(cids))
        courses = list((await db.scalars(stmt)).all())
        for c in courses:
            if q_name and q_name in norm_az(c.name):
                return BrainActionResult(
                    answer=f"«{c.name}» kursu açılır.",
                    spoken_text=f"{c.name} kursu açılır.",
                    navigate_to=f"/courses/{c.id}",
                    navigate_label=c.name,
                )

    words = norm.split()
    has_verb = bool(_NAV_VERB_RE.search(norm))
    if not has_verb and len(words) > 3:
        return None

    for keys, path, label, roles in _NAV_RULES:
        if user.role not in roles:
            continue
        for k in keys:
            if k in norm:
                return BrainActionResult(
                    answer=f"«{label}» bölməsi açılır.",
                    spoken_text=f"{label} bölməsi açılır.",
                    navigate_to=path,
                    navigate_label=label,
                )
    return None


# ----- 2) Canlı Baza Aləti: Şagirdin son N imtahan nəticəsi -----


def _parse_limit(norm: str, default: int = 2) -> int:
    m_num = re.search(r"\bson\s+(\d{1,2})\b", norm)
    if m_num:
        return max(1, min(10, int(m_num.group(1))))
    for w, n in _AZ_NUM_WORDS.items():
        if re.search(rf"\bson\s+{w}\b", norm) or re.search(rf"\b{w}\s+imtahan\b", norm):
            return n
    m_any = re.search(r"\b(\d{1,2})\s+imtahan\b", norm)
    if m_any:
        return max(1, min(10, int(m_any.group(1))))
    return default


def _extract_student_query(raw: str) -> str | None:
    norm = norm_az(raw)
    if not re.search(r"\b(netice\w*|bal\w*|imtahan\w*)\b", norm):
        return None
    # "Əli Vəliyevin son iki imtahan nəticəsini çıxar" -> "eli veliyev"
    stop_re = re.compile(
        r"\b(son|axirinci|imtahan\w*|netice\w*|bal\w*|cixar|goster|de|tap|ver|haqqinda|"
        r"sagird\w*|telebe\w*|bir|iki|uc|dord|bes|alti|yeddi|sekkiz|doqquz|on|\d+)\b"
    )
    # Ad əsasən əmrin əvvəlində gəlir
    before = re.split(r"\b(son|axirinci|imtahan\w*|netice\w*|bal\w*)\b", norm, maxsplit=1)[0].strip()
    tokens = [t for t in before.split() if t and not stop_re.fullmatch(t)]
    if not tokens:
        # "nəticəsini çıxar Əli Vəliyev" kimi tərs sıra
        tokens = [t for t in norm.split() if t and not stop_re.fullmatch(t)]
    cleaned = [strip_az_suffix(t) for t in tokens if len(t) >= 2]
    if not cleaned or len(cleaned) > 4:
        return None
    # Ümumi sorğuları şagird adı kimi səhv tutma ("bu ay", "kursun", "9 cu sinif")
    generic = {"bu", "ay", "gun", "il", "kurs", "sistem", "sinif", "en", "yuksek", "top", "bilet", "satis", "balans", "menim", "bizim", "butun"}
    if all(t in generic for t in cleaned):
        return None
    return " ".join(cleaned)


def _fuzzy_name(text: str) -> str:
    """Azərbaycan adlarında ə↔a↔e fərqini tolerant edir (məs. Ali ↔ Əli, Valiyev ↔ Vəliyev)."""
    return norm_az(text).replace("a", "e")


async def query_student_exam_results(
    db: AsyncSession,
    user: User,
    student_query: str,
    limit: int = 2,
) -> BrainActionResult | None:
    """Şagirdin son N imtahan nəticəsini (Skan + Onlayn) kurs izolyasiyası ilə qaytarır."""
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return None

    cids = await scoped_course_ids(db, user)
    stmt = select(Student)
    if cids is not None:
        if not cids:
            return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")
        stmt = stmt.where(Student.course_id.in_(cids))

    # Yalnız bu scope-dakı şagirdlər arasında fuzzy Azərbaycanca uyğunluq (ə/e/a, ı/i, ş/s...)
    students = list((await db.scalars(stmt.order_by(Student.id.desc()).limit(3000))).all())
    q_tokens = [_fuzzy_name(strip_az_suffix(t)) for t in norm_az(student_query).split() if len(t) >= 2]
    if not q_tokens:
        return None

    matches: list[Student] = []
    for st in students:
        hay = _fuzzy_name(f"{st.full_name} {st.student_number}")
        hay_words = hay.split()
        if all(any(hw.startswith(qt) or qt in hw for hw in hay_words) for qt in q_tokens):
            matches.append(st)

    if not matches:
        return None

    st = matches[0]
    course = await db.get(Course, st.course_id) if st.course_id else None

    # 1) Skan nəticələri
    scan_rows = (
        await db.execute(
            select(ScanResult, Exam)
            .join(ScanSession, ScanSession.id == ScanResult.session_id)
            .join(Exam, Exam.id == ScanSession.exam_id)
            .where(ScanResult.student_id == st.id, ScanResult.status == ResultStatus.OK)
            .order_by(desc(ScanResult.processed_at), desc(ScanResult.id))
            .limit(limit * 2)
        )
    ).all()

    # 2) Onlayn imtahan cəhdləri
    att_rows = (
        await db.execute(
            select(ExamAttempt, Exam)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .where(ExamAttempt.student_id == st.id, ExamAttempt.submitted_at.is_not(None))
            .order_by(desc(ExamAttempt.submitted_at), desc(ExamAttempt.id))
            .limit(limit * 2)
        )
    ).all()

    combined: list[dict[str, Any]] = []
    for sr, ex in scan_rows:
        score = float(sr.score or 0.0)
        max_s = float(sr.max_score or 0.0)
        pct = round((score / max_s) * 100, 1) if max_s > 0 else None
        combined.append({
            "exam_id": ex.id,
            "exam_title": ex.title,
            "mode": "Skan",
            "score": round(score, 2),
            "max_score": round(max_s, 2) if max_s > 0 else None,
            "percent": pct,
            "at": sr.processed_at,
        })
    for att, ex in att_rows:
        score = float(att.score or 0.0)
        max_s = float(att.max_score or 0.0)
        pct = round((score / max_s) * 100, 1) if max_s > 0 else None
        combined.append({
            "exam_id": ex.id,
            "exam_title": ex.title,
            "mode": "Onlayn",
            "score": round(score, 2),
            "max_score": round(max_s, 2) if max_s > 0 else None,
            "percent": pct,
            "at": att.submitted_at or att.created_at,
        })

    combined.sort(key=lambda x: x["at"] or datetime.min, reverse=True)
    top_items = combined[:limit]

    grade_str = f"{st.grade_level}-ci sinif" if st.grade_level else "sinif təyin edilməyib"
    course_str = f" · {course.name}" if course else ""

    if not top_items:
        msg = f"{st.full_name} ({grade_str}{course_str}) üçün hələ imtahan nəticəsi tapılmadı."
        return BrainActionResult(answer=msg, spoken_text=msg)

    lines = [f"**{st.full_name}** ({grade_str}{course_str}) — son {len(top_items)} imtahan nəticəsi:"]
    spoken_parts = [f"{st.full_name} üzrə son {len(top_items)} imtahan nəticəsi:"]
    cards: list[dict[str, Any]] = []
    for idx, it in enumerate(top_items, start=1):
        dt_str = it["at"].strftime("%d.%m.%Y") if it["at"] else "—"
        score_txt = (
            f"{it['score']} / {it['max_score']} bal ({it['percent']}%)"
            if it["max_score"]
            else f"{it['score']} bal"
        )
        lines.append(f"{idx}) {it['exam_title']} ({it['mode']}, {dt_str}) — {score_txt}")
        spoken_parts.append(f"{idx}-ci: {it['exam_title']}, {it['score']} bal.")
        cards.append({
            "kind": "student_result",
            "title": it["exam_title"],
            "subtitle": f"{st.full_name} · {it['mode']} · {dt_str}",
            "metric": score_txt,
            "to": f"/reports?exam_id={it['exam_id']}",
        })

    if len(matches) > 1:
        others = ", ".join(m.full_name for m in matches[1:4])
        lines.append(f"(Oxşar digər şagirdlər: {others})")

    return BrainActionResult(
        answer="\n".join(lines),
        spoken_text=" ".join(spoken_parts),
        cards=cards,
    )


# ----- 3) Canlı Baza Aləti: Top şagirdlər -----


async def query_top_students(
    db: AsyncSession,
    user: User,
    grade_level: int | None,
    limit: int = 5,
) -> BrainActionResult:
    cids = await scoped_course_ids(db, user)
    stmt = (
        select(Student.full_name, Student.grade_level, ScanResult.score, ScanResult.max_score, Exam.title, Exam.id)
        .join(Student, Student.id == ScanResult.student_id)
        .join(ScanSession, ScanSession.id == ScanResult.session_id)
        .join(Exam, Exam.id == ScanSession.exam_id)
        .where(ScanResult.status == ResultStatus.OK, ScanResult.score.is_not(None))
    )
    if cids is not None:
        if not cids:
            return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")
        stmt = stmt.where(Student.course_id.in_(cids))
    if grade_level is not None:
        stmt = stmt.where(Student.grade_level == grade_level)

    rows = (await db.execute(stmt.order_by(desc(ScanResult.score), desc(ScanResult.id)).limit(limit))).all()
    label = f"{grade_level}-ci sinif üzrə " if grade_level else ""
    if not rows:
        msg = f"{label}ən yüksək bal nəticəsi tapılmadı."
        return BrainActionResult(answer=msg, spoken_text=msg)

    lines = [f"{label}Ən yüksək bal toplayan {len(rows)} şagird:"]
    spoken = [f"{label}ən yüksək bal toplayan şagirdlər:"]
    cards: list[dict[str, Any]] = []
    for idx, (name, gr, score, max_s, ex_title, ex_id) in enumerate(rows, start=1):
        sc = round(float(score or 0.0), 2)
        ms = round(float(max_s or 0.0), 2) if max_s else None
        metric = f"{sc} / {ms} bal" if ms else f"{sc} bal"
        lines.append(f"{idx}) {name} ({gr or '—'}-ci sinif) — {metric} · {ex_title}")
        spoken.append(f"{idx}-ci {name}, {sc} bal.")
        cards.append({
            "kind": "top_student",
            "title": f"{idx}. {name}",
            "subtitle": f"{ex_title} · {gr or '—'}-ci sinif",
            "metric": metric,
            "to": f"/reports?exam_id={ex_id}",
        })
    return BrainActionResult(answer="\n".join(lines), spoken_text=" ".join(spoken), cards=cards)


# ----- 4) Canlı Baza Aləti: Satış və Balans -----


async def query_sales_and_balance(
    db: AsyncSession,
    user: User,
    days: int = 30,
    period_label: str = "son 30 gün",
) -> BrainActionResult:
    cids = await scoped_course_ids(db, user)
    since = datetime.utcnow() - timedelta(days=days)

    w_q = select(func.coalesce(func.sum(WalletTransaction.amount_cents), 0))
    t_cnt_q = select(func.count()).select_from(TicketOrder).where(
        TicketOrder.status == TicketOrderStatus.CONFIRMED,
        TicketOrder.created_at >= since,
    )
    t_sum_q = select(func.coalesce(func.sum(TicketOrder.total_amount), 0.0)).where(
        TicketOrder.status == TicketOrderStatus.CONFIRMED,
        TicketOrder.created_at >= since,
    )
    st_q = select(func.count()).select_from(Student)

    if cids is not None:
        if not cids:
            return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")
        w_q = w_q.where(WalletTransaction.course_id.in_(cids))
        t_cnt_q = t_cnt_q.where(TicketOrder.course_id.in_(cids))
        t_sum_q = t_sum_q.where(TicketOrder.course_id.in_(cids))
        st_q = st_q.where(Student.course_id.in_(cids))

    bal_azn = round(int(await db.scalar(w_q) or 0) / 100.0, 2)
    t_cnt = int(await db.scalar(t_cnt_q) or 0)
    t_sum = round(float(await db.scalar(t_sum_q) or 0.0), 2)
    st_cnt = int(await db.scalar(st_q) or 0)

    scope_txt = "Sistem üzrə" if cids is None else "Kursunuz üzrə"
    answer = (
        f"{scope_txt} ({period_label}):\n"
        f"- Təsdiqlənmiş bilet satışı: {t_cnt} sifariş ({t_sum:.2f} AZN)\n"
        f"- Cari balans: {bal_azn:.2f} AZN\n"
        f"- Qeydiyyatlı şagird sayı: {st_cnt}"
    )
    spoken = f"{scope_txt} {period_label} {t_cnt} bilet satılıb, məbləğ {t_sum:.2f} manat, cari balans {bal_azn:.2f} manatdır."
    cards = [
        {
            "kind": "stat",
            "title": f"Bilet satışı ({period_label})",
            "subtitle": f"{t_cnt} təsdiqlənmiş sifariş",
            "metric": f"{t_sum:.2f} AZN",
            "to": "/admin/finance" if user.role == UserRole.ADMIN else "/sales-tools",
        },
        {
            "kind": "stat",
            "title": "Cari balans",
            "subtitle": f"{st_cnt} şagird",
            "metric": f"{bal_azn:.2f} AZN",
            "to": "/admin/finance" if user.role == UserRole.ADMIN else "/courses",
        },
    ]
    return BrainActionResult(answer=answer, spoken_text=spoken, cards=cards)


# ----- Vahid 0-AZN Lokal Dispetçer -----


async def try_local_command(db: AsyncSession, user: User, raw_message: str) -> BrainActionResult | None:
    """0 AZN lokal komanda/alət dispetçeri. Uyğun gəlməzsə None qaytarır (AI-a ötürülür)."""
    norm = norm_az(raw_message)
    if not norm:
        return None

    # 1) Naviqasiya
    nav = await _try_navigation(db, user, norm)
    if nav is not None:
        return nav

    if user.role in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        # 2) Top / ən yüksək bal toplayan şagirdlər
        if re.search(r"\b(en yuksek|top|lider|birinci yer)\b", norm) and re.search(r"\b(sagird|bal|netice|sinif)\b", norm):
            m_g = re.search(r"\b([1-9]|1[01])\s*(ci|cu|uncu)?\s*sinif\b", norm)
            grade = int(m_g.group(1)) if m_g else None
            m_lim = re.search(r"\btop\s+(\d{1,2})\b|\b(\d{1,2})\s+sagird\b", norm)
            lim = int(m_lim.group(1) or m_lim.group(2)) if m_lim else 5
            return await query_top_students(db, user, grade, limit=max(1, min(15, lim)))

        # 3) Satış / balans / gəlir statistikası
        if re.search(r"\b(balans\w*|nece bilet|ne qeder bilet|satis\w*|gelir\w*)\b", norm) and re.search(
            r"\b(bu ay|bu gun|bu hefte|son|ne qeder|nece|balans\w*|var|satmis\w*|satilib)\b", norm
        ):
            if "bu gun" in norm:
                return await query_sales_and_balance(db, user, days=1, period_label="bu gün")
            if "bu hefte" in norm or "hefte" in norm:
                return await query_sales_and_balance(db, user, days=7, period_label="son 7 gün")
            return await query_sales_and_balance(db, user, days=30, period_label="son 30 gün")

        # 4) Konkret şagirdin son N imtahan nəticəsi
        st_q = _extract_student_query(raw_message)
        if st_q:
            lim = _parse_limit(norm, default=2)
            res = await query_student_exam_results(db, user, st_q, limit=lim)
            if res is not None:
                return res

    return None
