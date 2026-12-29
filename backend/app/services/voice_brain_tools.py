"""Hibrid Səsli İdarəetmə və Ümumi Beyin alətləri (Web + gələcək WhatsApp üçün vahid mühərrik).

0 AZN lokal kliklənən menyu/siyahı + rol/kurs izolyasiyalı canlı baza sorğuları:
- Menyular və bölmələr (bütün menyular və ya konkret bölmə)
- Kurslar, son imtahanlar, şagirdlər siyahısı
- Şagirdin son N imtahan nəticəsi (Skan + Onlayn)
- Sinif / ümumi üzrə ən yüksək bal toplayan şagirdlər (Skan + Onlayn)
- Kursun / sistemin bilet satışı və balansı
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import latest_course_id, result_of, students_of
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
from app.services.course_menu import effective_operator_menu, normalize_menu_permissions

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


def _fuzzy_name(text: str) -> str:
    """Azərbaycan adlarında ə↔a↔e fərqini tolerant edir (məs. Ali ↔ Əli, Valiyev ↔ Vəliyev)."""
    return norm_az(text).replace("a", "e")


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


# ----- 1) 0 AZN Menyular və Bölmələr (kliklənən kartlarla + kurs icazə filtri) -----

# (keys, path, label, description, roles, optional course menu_key)
_NAV_RULES: list[tuple[tuple[str, ...], str, str, str, tuple[UserRole, ...], str | None]] = [
    (("idare paneli", "ana sehife", "kabinet"), "/", "İdarə paneli", "Ümumi xülasə və göstəricilər", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR, UserRole.STUDENT), None),
    (("maliyye", "budce"), "/admin/finance", "Maliyyə", "Gəlir, balans və ödəniş hesabatı", (UserRole.ADMIN,), None),
    (("bilet satislari",), "/admin/ticket-sales", "Bilet satışları", "Bütün bilet sifarişləri", (UserRole.ADMIN,), None),
    (("satis", "tarif"), "/sales-tools", "Satış", "Kurs qiymətləri və satış ayarları", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "sales"),
    (("movzu", "movzular", "imtahan movzu"), "/exam-topics", "İmtahan mövzuları", "Mövzu paketləri və PNG afişalar", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), None),
    (("movzu", "movzular", "imtahan movzu"), "/movzular", "İmtahan mövzuları", "İmtahana düşən mövzular", (UserRole.STUDENT,), None),
    (("neticeler", "hesabat"), "/reports", "Nəticələr", "İmtahan nəticələri və reytinq", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "reports"),
    (("skan", "oxut", "vereq oxut"), "/scan", "Skan", "Cavab vərəqlərinin oxudulması", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "scan"),
    (("cavablar",), "/exams", "Cavablar və imtahanlar", "İmtahanlar və cavab açarları", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "answers"),
    (("sual bazasi", "suallar"), "/question-bank", "Sual bazası", "Fənn və mövzu üzrə suallar", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "question_bank"),
    (("kitabca", "sual kitabca"), "/question-booklets", "Sual kitabçaları", "Çap üçün kitabça hazırlığı", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "question_booklets"),
    (("dizayner", "cavab vereqi"), "/designer", "Cavab vərəqi", "Optik cavab vərəqi dizayneri", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "answer_sheet"),
    (("struktur", "imtahan strukturu"), "/exam-structure", "İmtahan strukturu", "Fənn və blok strukturları", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "exam_structure"),
    (("hesablama", "bal dusturu"), "/scoring-profiles", "Hesablama", "Bal hesablama profilləri", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "scoring"),
    (("bilet yoxla", "qr yoxla"), "/bilet-yoxla", "Bilet yoxla", "QR ilə bilet yoxlaması", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "ticket_check"),
    (("aciq sual", "yoxlama", "esse"), "/yoxlama", "Açıq sual yoxlaması", "Müəllim yoxlama paneli", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR, UserRole.TEACHER), "essay_grading"),
    (("sertifikat",), "/certificates", "Sertifikatlar", "Şagird sertifikatları", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "certificates"),
    (("sertifikat",), "/sertifikatlar", "Sertifikatlarım", "Qazandığınız sertifikatlar", (UserRole.STUDENT,), None),
    (("istifadeciler", "userler"), "/admin/users", "İstifadəçilər", "Admin, menecer və şagird hesabları", (UserRole.ADMIN,), None),
    (("operatorlar",), "/operators", "Operatorlar", "Kurs operatorlarının idarəsi", (UserRole.ADMIN, UserRole.MANAGER), None),
    (("xeberler", "elanlar"), "/admin/content", "Xəbərlər və elanlar", "Sayt elanları və xəbərləri", (UserRole.ADMIN,), None),
    (("bildiris", "push"), "/admin/notifications", "Push bildirişlər", "Mobil və web bildirişlər", (UserRole.ADMIN,), None),
    (("ayarlar", "sistem ayarlari", "parametrler"), "/admin/settings", "Sistem ayarları", "AI, ödəniş və sistem parametrləri", (UserRole.ADMIN,), None),
    (("sagirdler", "sagirder", "telebeler"), "/students", "Şagirdlər", "Şagird siyahısı və profilləri", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "students"),
    (("kurslar",), "/courses", "Kurslar", "Kurslar və tariflər", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR), "courses"),
    (("nece isleyir", "beledci", "telimat", "komek"), "/beledci", "Necə işləyir?", "Sizə açıq olan bölmələrin bələdçisi", (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR, UserRole.TEACHER, UserRole.STUDENT), None),
]

_NAV_VERB_RE = re.compile(r"\b(ac|kec|get|goster|apar|bolmesine|sehifesine|menyusuna|siyahisi|ver|cixar)\b")


async def allowed_menu_keys(db: AsyncSession, user: User) -> set[str] | None:
    """Admin/Şagird/Müəllim -> None (kurs menyu filtri yoxdur); Menecer/Operator -> kurslara açılmış menyular."""
    if user.role not in (UserRole.MANAGER, UserRole.OPERATOR):
        return None
    if db is None:
        return set()
    allowed: set[str] = set()
    if user.role == UserRole.MANAGER:
        courses = list((await db.scalars(select(Course).where(Course.manager_id == user.id))).all())
        for c in courses:
            allowed.update(normalize_menu_permissions(getattr(c, "menu_permissions", None)))
    else:
        rows = (
            await db.execute(
                select(Course, CourseOperator.menu_permissions)
                .join(CourseOperator, CourseOperator.course_id == Course.id)
                .where(CourseOperator.operator_user_id == user.id)
            )
        ).all()
        for c, op_perms in rows:
            allowed.update(effective_operator_menu(getattr(c, "menu_permissions", None), op_perms))
    return allowed


def _is_menu_allowed(user: User, roles: tuple[UserRole, ...], menu_key: str | None, allowed: set[str] | None) -> bool:
    if user.role not in roles:
        return False
    if allowed is not None and menu_key is not None and menu_key not in allowed:
        return False
    return True


def _all_menus_for_user(user: User, allowed: set[str] | None) -> BrainActionResult:
    cards: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for _keys, path, label, desc_txt, roles, menu_key in _NAV_RULES:
        if not _is_menu_allowed(user, roles, menu_key, allowed) or path in seen_paths:
            continue
        seen_paths.add(path)
        cards.append({
            "kind": "menu",
            "title": label,
            "subtitle": desc_txt,
            "metric": "Aç →",
            "to": path,
        })
    return BrainActionResult(
        answer=f"Sizə açıq olan {len(cards)} bölmə mövcuddur. İstədiyinizin üzərinə klikləyərək birbaşa aça bilərsiniz:",
        spoken_text="Sizə açıq olan bölmələr hazırdır, ekranda istədiyinizin üzərinə klikləyin.",
        cards=cards,
    )


async def _try_menu_or_course_nav(db: AsyncSession, user: User, norm: str) -> BrainActionResult | None:
    allowed = await allowed_menu_keys(db, user)

    # "Menyuları göstər", "bütün bölmələr", "səhifələr"
    if re.search(r"\b(menyu\w*|bolme\w*|sehife\w*)\b", norm) and not re.search(
        r"\b(maliyye|skan|satis|movzu|sual|sertifikat|ayar|bildiris|xeber|istifadeci)\b", norm
    ):
        return _all_menus_for_user(user, allowed)

    # Əgər sual statistikadır -> menyu deyil, canlı baza sorğusudur ("nece isleyir" istisnadır)
    if re.search(
        r"\b(ne qeder|nece(?!\s+isleyir)|son|axirinci|bal|netice\w*|en yuksek|yuksek|top|lider|kim|hansi)\b",
        norm,
    ):
        return None

    # "[Kurs adı] kursunu aç / göstər"
    m_course = re.search(r"^(.+?)\s+kurs\w*\s*(ac|goster|kec)?$", norm)
    if m_course and user.role in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        q_name = _fuzzy_name(m_course.group(1).strip())
        if q_name and q_name not in ("butun", "menim", "bizim", "butun"):
            cids = await scoped_course_ids(db, user)
            stmt = select(Course)
            if cids is not None:
                if not cids:
                    return None
                stmt = stmt.where(Course.id.in_(cids))
            courses = list((await db.scalars(stmt)).all())
            matched = [c for c in courses if q_name in _fuzzy_name(c.name)]
            if matched:
                cards = [
                    {
                        "kind": "course",
                        "title": c.name,
                        "subtitle": c.address or "Kurs paneli",
                        "metric": "Aç →",
                        "to": f"/courses/{c.id}",
                    }
                    for c in matched[:8]
                ]
                return BrainActionResult(
                    answer=f"Tapılan kurs ({len(cards)}). Açmaq üçün üzərinə klikləyin:",
                    spoken_text=f"{matched[0].name} kursu hazırdır, açmaq üçün üzərinə klikləyin.",
                    navigate_to=f"/courses/{matched[0].id}" if len(matched) == 1 else None,
                    navigate_label=matched[0].name if len(matched) == 1 else None,
                    cards=cards,
                )

    words = norm.split()
    has_verb = bool(_NAV_VERB_RE.search(norm))
    if not has_verb and len(words) > 3:
        return None

    # "kursları göstər", "şagirdləri göstər", "imtahanları göstər" kimi siyahı sorğularını aşağıdakı canlı siyahı alətlərinə burax
    if re.search(r"\b(kurslar\w*|sagirdler\w*|telebeler\w*|imtahanlar\w*)\b", norm) and re.search(
        r"\b(goster|siyahisi|ver|cixar|neler|var)\b", norm
    ):
        return None

    matched_cards: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for keys, path, label, desc_txt, roles, menu_key in _NAV_RULES:
        if not _is_menu_allowed(user, roles, menu_key, allowed) or path in seen_paths:
            continue
        if any(k in norm for k in keys):
            seen_paths.add(path)
            matched_cards.append({
                "kind": "menu",
                "title": label,
                "subtitle": desc_txt,
                "metric": "Aç →",
                "to": path,
            })

    if matched_cards:
        first = matched_cards[0]
        return BrainActionResult(
            answer=f"«{first['title']}» bölməsi hazırdır — keçmək üçün aşağıdakı karta klikləyin:"
            if len(matched_cards) == 1
            else "Uyğun bölmələr — açmaq üçün üzərinə klikləyin:",
            spoken_text=f"{first['title']} bölməsi ekrandadır, üzərinə klikləyib aça bilərsiniz.",
            navigate_to=first["to"] if len(matched_cards) == 1 else None,
            navigate_label=first["title"] if len(matched_cards) == 1 else None,
            cards=matched_cards,
        )
    return None


# ----- 2) Canlı Siyahılar: Kurslar, İmtahanlar, Şagirdlər (kliklənən kartlar) -----


async def query_courses_list(db: AsyncSession, user: User) -> BrainActionResult:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).order_by(Course.id.desc()).limit(12)
    if cids is not None:
        if not cids:
            return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")
        stmt = stmt.where(Course.id.in_(cids))
    courses = list((await db.scalars(stmt)).all())
    if not courses:
        return BrainActionResult(answer="Heç bir kurs tapılmadı.")

    cards: list[dict[str, Any]] = []
    for c in courses:
        st_cnt = int(
            await db.scalar(select(func.count()).select_from(Student).where(students_of(c.id))) or 0
        )
        cards.append({
            "kind": "course",
            "title": c.name,
            "subtitle": f"{st_cnt} şagird" + (f" · {c.address}" if c.address else ""),
            "metric": "Kursa keç →",
            "to": f"/courses/{c.id}",
        })
    cards.append({
        "kind": "menu",
        "title": "Bütün kurslar səhifəsi",
        "subtitle": "Tam siyahı və yeni kurs yaratmaq",
        "metric": "Aç →",
        "to": "/courses",
    })
    return BrainActionResult(
        answer=f"Sistemdə {len(courses)} kurs tapıldı. İstədiyinizin üzərinə klikləyib aça bilərsiniz:",
        spoken_text=f"{len(courses)} kurs tapıldı, açmaq üçün üzərinə klikləyin.",
        cards=cards,
    )


async def query_exams_list(db: AsyncSession, user: User, limit: int = 10) -> BrainActionResult:
    cids = await scoped_course_ids(db, user)
    stmt = select(Exam).order_by(Exam.id.desc()).limit(limit)
    if cids is not None:
        if not cids:
            return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")
        stmt = stmt.where(Exam.course_id.in_(cids))
    exams = list((await db.scalars(stmt)).all())
    if not exams:
        return BrainActionResult(answer="İmtahan tapılmadı.")

    cards: list[dict[str, Any]] = []
    for ex in exams:
        dt_str = ex.scheduled_at.strftime("%d.%m.%Y") if ex.scheduled_at else "tarix təyin edilməyib"
        cards.append({
            "kind": "exam",
            "title": ex.title,
            "subtitle": f"{ex.question_count} sual · {dt_str}",
            "metric": "Aç →",
            "to": f"/exams/{ex.id}/dashboard",
        })
    cards.append({
        "kind": "menu",
        "title": "Bütün imtahanlar və cavablar",
        "subtitle": "Tam siyahı",
        "metric": "Aç →",
        "to": "/exams",
    })
    return BrainActionResult(
        answer=f"Son {len(exams)} imtahan — istədiyinin üzərinə klikləyib panelini aça bilərsiniz:",
        spoken_text=f"Son {len(exams)} imtahan ekranda göstərildi.",
        cards=cards,
    )


async def query_students_list(
    db: AsyncSession,
    user: User,
    grade_level: int | None = None,
    limit: int = 10,
) -> BrainActionResult:
    cids = await scoped_course_ids(db, user)
    stmt = select(Student).order_by(Student.id.desc()).limit(limit)
    if cids is not None:
        if not cids:
            return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")
        stmt = stmt.where(students_of(cids))
    if grade_level is not None:
        stmt = stmt.where(Student.grade_level == grade_level)

    students = list((await db.scalars(stmt)).all())
    label = f"{grade_level}-ci sinif üzrə " if grade_level else ""
    if not students:
        return BrainActionResult(answer=f"{label}şagird tapılmadı.")

    cards: list[dict[str, Any]] = []
    for st in students:
        gr = f"{st.grade_level}-ci sinif" if st.grade_level else "sinif yoxdur"
        cards.append({
            "kind": "student",
            "title": st.full_name,
            "subtitle": f"{gr} · № {st.student_number}",
            "metric": "Profil →",
            "to": f"/students?student={st.id}",
        })
    cards.append({
        "kind": "menu",
        "title": "Bütün şagirdlər səhifəsi",
        "subtitle": "Axtarış və filtr",
        "metric": "Aç →",
        "to": "/students",
    })
    return BrainActionResult(
        answer=f"{label}{len(students)} şagird göstərilir — profilini açmaq üçün üzərinə klikləyin:",
        spoken_text=f"{label}{len(students)} şagird ekranda göstərildi.",
        cards=cards,
    )


# ----- 3) Canlı Baza Aləti: Şagirdin son N imtahan nəticəsi -----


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
    if not re.search(r"\b(netice\w*|bal\w*|imtahan\w*|profil\w*)\b", norm):
        return None
    stop_re = re.compile(
        r"\b(son|axirinci|imtahan\w*|netice\w*|bal\w*|profil\w*|cixar|goster|de|tap|ver|haqqinda|"
        r"sagird\w*|telebe\w*|bir|iki|uc|dord|bes|alti|yeddi|sekkiz|doqquz|on|\d+)\b"
    )
    before = re.split(r"\b(son|axirinci|imtahan\w*|netice\w*|bal\w*|profil\w*)\b", norm, maxsplit=1)[0].strip()
    tokens = [t for t in before.split() if t and not stop_re.fullmatch(t)]
    if not tokens:
        tokens = [t for t in norm.split() if t and not stop_re.fullmatch(t)]
    cleaned = [strip_az_suffix(t) for t in tokens if len(t) >= 2]
    if not cleaned or len(cleaned) > 4:
        return None
    generic = {
        "bu", "ay", "gun", "il", "kurs", "sistem", "sinif", "en", "yuksek", "asagi",
        "top", "bilet", "satis", "balans", "menim", "bizim", "butun", "hansi", "kim", "toplayib", "yigib",
    }
    if all(t in generic for t in cleaned):
        return None
    return " ".join(cleaned)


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
        stmt = stmt.where(students_of(cids))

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
    course = await db.scalar(select(Course).where(Course.id == latest_course_id(st.id, cids)))

    scan_rows = (
        await db.execute(
            select(ScanResult, Exam)
            .join(ScanSession, ScanSession.id == ScanResult.session_id)
            .join(Exam, Exam.id == ScanSession.exam_id)
            .where(ScanResult.student_id == st.id, ScanResult.status == ResultStatus.OK)
            .where(*([result_of(cids, ScanResult.student_id, Exam.id)] if cids is not None else []))
            .order_by(desc(ScanResult.processed_at), desc(ScanResult.id))
            .limit(limit * 2)
        )
    ).all()

    att_rows = (
        await db.execute(
            select(ExamAttempt, Exam)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .where(ExamAttempt.student_id == st.id, ExamAttempt.submitted_at.is_not(None))
            .where(*([result_of(cids, ExamAttempt.student_id, Exam.id)] if cids is not None else []))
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

    profile_card = {
        "kind": "student",
        "title": st.full_name,
        "subtitle": f"{grade_str}{course_str} · № {st.student_number}",
        "metric": "Profil →",
        "to": f"/students?student={st.id}",
    }

    if not top_items:
        msg = f"{st.full_name} ({grade_str}{course_str}) üçün hələ imtahan nəticəsi tapılmadı."
        return BrainActionResult(answer=msg, spoken_text=msg, cards=[profile_card])

    lines = [f"**{st.full_name}** ({grade_str}{course_str}) — son {len(top_items)} imtahan nəticəsi:"]
    spoken_parts = [f"{st.full_name} üzrə son {len(top_items)} imtahan nəticəsi:"]
    cards: list[dict[str, Any]] = [profile_card]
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
            "to": f"/reports?exam={it['exam_id']}",
        })

    if len(matches) > 1:
        others = ", ".join(m.full_name for m in matches[1:4])
        lines.append(f"(Oxşar digər şagirdlər: {others})")

    return BrainActionResult(
        answer="\n".join(lines),
        spoken_text=" ".join(spoken_parts),
        cards=cards,
    )


# ----- 4) Canlı Baza Aləti: Top / Yüksək bal toplayan şagirdlər (Skan + Onlayn) -----


async def query_top_students(
    db: AsyncSession,
    user: User,
    grade_level: int | None,
    limit: int = 5,
) -> BrainActionResult:
    cids = await scoped_course_ids(db, user)
    if cids is not None and not cids:
        return BrainActionResult(answer="Hesabınıza bağlı kurs tapılmadı.")

    # 1) Skan nəticələri
    scan_stmt = (
        select(
            Student.id,
            Student.full_name,
            Student.grade_level,
            ScanResult.score,
            ScanResult.max_score,
            Exam.title,
            Exam.id,
        )
        .join(Student, Student.id == ScanResult.student_id)
        .join(ScanSession, ScanSession.id == ScanResult.session_id)
        .join(Exam, Exam.id == ScanSession.exam_id)
        .where(ScanResult.status == ResultStatus.OK, ScanResult.score.is_not(None))
    )
    # 2) Onlayn nəticələr
    att_stmt = (
        select(
            Student.id,
            Student.full_name,
            Student.grade_level,
            ExamAttempt.score,
            ExamAttempt.max_score,
            Exam.title,
            Exam.id,
        )
        .join(Student, Student.id == ExamAttempt.student_id)
        .join(Exam, Exam.id == ExamAttempt.exam_id)
        .where(ExamAttempt.submitted_at.is_not(None), ExamAttempt.score.is_not(None))
    )

    if cids is not None:
        scan_stmt = scan_stmt.where(result_of(cids, ScanResult.student_id, Exam.id))
        att_stmt = att_stmt.where(result_of(cids, ExamAttempt.student_id, Exam.id))
    if grade_level is not None:
        scan_stmt = scan_stmt.where(Student.grade_level == grade_level)
        att_stmt = att_stmt.where(Student.grade_level == grade_level)

    scan_rows = (await db.execute(scan_stmt.order_by(desc(ScanResult.score), desc(ScanResult.id)).limit(limit * 2))).all()
    att_rows = (await db.execute(att_stmt.order_by(desc(ExamAttempt.score), desc(ExamAttempt.id)).limit(limit * 2))).all()

    merged: list[tuple[int, str, int | None, float, float | None, str, int, str]] = []
    for st_id, name, gr, sc, ms, ex_title, ex_id in scan_rows:
        merged.append((int(st_id), name, gr, float(sc or 0.0), float(ms) if ms else None, ex_title, int(ex_id), "Skan"))
    for st_id, name, gr, sc, ms, ex_title, ex_id in att_rows:
        merged.append((int(st_id), name, gr, float(sc or 0.0), float(ms) if ms else None, ex_title, int(ex_id), "Onlayn"))

    merged.sort(key=lambda r: r[3], reverse=True)
    top_rows = merged[:limit]

    label = f"{grade_level}-ci sinif üzrə " if grade_level else ""
    if not top_rows:
        msg = f"{label}hələ imtahan balı qeydə alınmış şagird tapılmadı."
        return BrainActionResult(
            answer=msg,
            spoken_text=msg,
            cards=[
                {
                    "kind": "menu",
                    "title": "Nəticələr bölməsi",
                    "subtitle": "İmtahan nəticələrinə bax",
                    "metric": "Aç →",
                    "to": "/reports",
                }
            ],
        )

    lines = [f"{label}Ən yüksək nəticə toplayan {len(top_rows)} şagird (profil üçün klikləyin):"]
    spoken = [f"{label}ən yüksək bal toplayan şagirdlər:"]
    cards: list[dict[str, Any]] = []
    for idx, (st_id, name, gr, sc, ms, ex_title, ex_id, mode) in enumerate(top_rows, start=1):
        sc_r = round(sc, 2)
        ms_r = round(ms, 2) if ms else None
        metric = f"{sc_r} / {ms_r} bal" if ms_r else f"{sc_r} bal"
        lines.append(f"{idx}) {name} ({gr or '—'}-ci sinif) — {metric} · {ex_title} ({mode})")
        spoken.append(f"{idx}-ci {name}, {sc_r} bal.")
        cards.append({
            "kind": "top_student",
            "title": f"{idx}. {name}",
            "subtitle": f"{ex_title} ({mode}) · {gr or '—'}-ci sinif",
            "metric": metric,
            "to": f"/students?student={st_id}",
        })
    cards.append({
        "kind": "menu",
        "title": "Tam reytinq və nəticələr",
        "subtitle": "Bütün imtahan hesabatları",
        "metric": "Aç →",
        "to": f"/reports?exam={top_rows[0][6]}",
    })
    return BrainActionResult(answer="\n".join(lines), spoken_text=" ".join(spoken), cards=cards)


# ----- 5) Canlı Baza Aləti: Satış və Balans -----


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
        st_q = st_q.where(students_of(cids))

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

    # 1) Menyular / konkret bölmə / konkret kurs kartı
    nav = await _try_menu_or_course_nav(db, user, norm)
    if nav is not None:
        return nav

    if user.role in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        # 2) Top / yüksək bal toplayan şagirdlər ("hansı şagird yüksək nəticə toplayıb?", "ən yüksək bal", "top 5")
        if re.search(
            r"\b(en yuksek|yuksek|top|lider|birinci yer|en yaxsi|en cox|cox bal|rekord)\b", norm
        ) and re.search(r"\b(sagird\w*|telebe\w*|bal\w*|netice\w*|sinif\w*|toplay\w*|yig\w*|kim\w*)\b", norm):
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

        # 4) Kurslar siyahısı ("kursları göstər", "hansı kurslar var")
        if re.search(r"\b(kurslar\w*|hansi kurs\w*)\b", norm) and re.search(
            r"\b(goster|siyahisi|ver|cixar|var|hansi|nece)\b", norm
        ):
            return await query_courses_list(db, user)

        # 5) İmtahanlar siyahısı ("imtahanları göstər", "son imtahanlar", "hansı imtahanlar var")
        if re.search(r"\b(imtahanlar\w*|hansi imtahan\w*)\b", norm) and re.search(
            r"\b(goster|siyahisi|ver|cixar|var|hansi|son)\b", norm
        ):
            return await query_exams_list(db, user)

        # 6) Şagirdlər siyahısı ("şagirdləri göstər", "9-cu sinif şagirdləri")
        if re.search(r"\b(sagirdler\w*|telebeler\w*)\b", norm) and re.search(
            r"\b(goster|siyahisi|ver|cixar|var|hansi|son|sinif)\b", norm
        ):
            m_g = re.search(r"\b([1-9]|1[01])\s*(ci|cu|uncu)?\s*sinif\b", norm)
            grade = int(m_g.group(1)) if m_g else None
            return await query_students_list(db, user, grade_level=grade)

        # 7) Konkret şagirdin son N imtahan nəticəsi
        st_q = _extract_student_query(raw_message)
        if st_q:
            lim = _parse_limit(norm, default=2)
            res = await query_student_exam_results(db, user, st_q, limit=lim)
            if res is not None:
                return res

    return None
