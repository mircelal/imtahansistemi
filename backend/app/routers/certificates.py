"""Sertifikatlar: proqramlar (sistem / kurs), verilmiş sertifikatlar, şagird kabineti, QR yoxlama."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_roles
from app.limiter import limiter
from app.models.entities import Certificate, CertificateProgram, Course, Student, SystemSetting, User, UserRole
from app.services import certificates as svc
from app.services.certificate_pdf import CertificateView, render_certificate_pdf
from app.services.course_menu import course_allows, staff_course_ids, staff_menu_course
from app.services.storage import StorageService

_settings = get_settings()
ALLOWED_BG_TYPES = {"image/png", "image/jpeg"}
MAX_BG_BYTES = 8 * 1024 * 1024
MENU_KEY = "certificates"

require_cert_staff = require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)

router = APIRouter(prefix="/api/certificates", tags=["certificates"])
student_router = APIRouter(prefix="/api/me/student/certificates", tags=["certificates"])
public_router = APIRouter(prefix="/api/public/certificates", tags=["certificates"])


class ProgramIn(BaseModel):
    course_id: int | None = None
    name: str = Field(min_length=1, max_length=255)
    is_active: bool = True
    rule_type: str = "percent"
    rule_value: float | None = Field(default=None, ge=0, le=100000)
    title: str = Field(default="SERTİFİKAT", min_length=1, max_length=120)
    subtitle: str | None = Field(default=None, max_length=255)
    body_text: str | None = Field(default=None, max_length=500)
    signer_name: str | None = Field(default=None, max_length=120)
    signer_title: str | None = Field(default=None, max_length=120)
    fields: list[str] = Field(default_factory=lambda: list(svc.FIELD_KEYS))

    @field_validator("rule_type")
    @classmethod
    def _rule(cls, v: str) -> str:
        if v not in svc.RULE_TYPES:
            raise ValueError("Naməlum qayda")
        return v


class ProgramOut(BaseModel):
    id: int
    course_id: int | None
    name: str
    is_active: bool
    rule_type: str
    rule_value: float | None
    title: str
    subtitle: str | None
    body_text: str | None
    signer_name: str | None
    signer_title: str | None
    fields: list[str]
    has_background: bool
    issued_count: int = 0


class ScopeOut(BaseModel):
    course_id: int | None
    name: str


class CertificateOut(BaseModel):
    id: int
    code: str
    program_id: int
    course_id: int | None
    student_id: int
    student_name: str
    grade_level: int | None
    exam_id: int
    exam_title: str
    score: float | None
    max_score: float | None
    percent: float | None
    rank: int | None
    participants: int | None
    tier: str | None
    is_auto: bool
    status: str
    revoked_reason: str | None
    issued_at: datetime
    verify_token: str
    program_name: str = ""
    issuer_name: str = ""


class PublicCertificateOut(BaseModel):
    code: str
    student_name: str
    grade_level: int | None
    exam_title: str
    score: float | None
    max_score: float | None
    percent: float | None
    rank: int | None
    participants: int | None
    tier: str | None
    status: str
    revoked_reason: str | None
    issued_at: datetime
    program_name: str
    issuer_name: str


class ExamOptionOut(BaseModel):
    id: int
    title: str
    participants: int


class CandidateOut(BaseModel):
    student_id: int
    student_name: str
    score: float
    max_score: float
    percent: float
    rank: int
    participants: int
    qualifies: bool
    certificate_id: int | None
    certificate_status: str | None


class IssueIn(BaseModel):
    program_id: int
    student_id: int
    exam_id: int


class RevokeIn(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


async def _setting(db: AsyncSession, key: str) -> str | None:
    row = await db.get(SystemSetting, key)
    return row.value if row and row.value else None


def _read_object(key: str | None) -> bytes | None:
    if not key:
        return None
    try:
        return StorageService().get_bytes(_settings.minio_bucket_uploads, key)
    except Exception:  # noqa: BLE001
        return None


async def _issuer(db: AsyncSession, course_id: int | None) -> tuple[str, str | None]:
    """(ad, loqo obyekti) — kurs proqramı üçün kursun, sistem üçün platformanın."""
    if course_id is not None:
        course = await db.get(Course, course_id)
        if course is not None:
            return course.name, course.logo_object_key
    return (await _setting(db, "system_name") or ""), await _setting(db, "logo_object_key")


async def _program_out(db: AsyncSession, p: CertificateProgram) -> ProgramOut:
    n = await db.scalar(
        select(func.count()).select_from(Certificate).where(
            Certificate.program_id == p.id, Certificate.status == svc.STATUS_ACTIVE
        )
    )
    return ProgramOut(
        id=p.id, course_id=p.course_id, name=p.name, is_active=p.is_active, rule_type=p.rule_type,
        rule_value=p.rule_value, title=p.title, subtitle=p.subtitle, body_text=p.body_text,
        signer_name=p.signer_name, signer_title=p.signer_title, fields=svc.normalize_fields(p.fields),
        has_background=bool(p.background_object), issued_count=int(n or 0),
    )


async def _cert_out(db: AsyncSession, c: Certificate, cache: dict | None = None) -> CertificateOut:
    cache = cache if cache is not None else {}
    if c.program_id not in cache:
        p = await db.get(CertificateProgram, c.program_id)
        cache[c.program_id] = (p.name if p else "", (await _issuer(db, c.course_id))[0])
    name, issuer = cache[c.program_id]
    out = CertificateOut.model_validate(c, from_attributes=True)
    out.program_name, out.issuer_name = name, issuer
    return out


def _verify_url(request: Request, token: str) -> str:
    from app.services.public_app_url import resolve_public_app_base

    try:
        base = resolve_public_app_base(request)
    except HTTPException:
        base = str(request.base_url).rstrip("/")
    return f"{base}/verify/{token}"


async def _pdf(db: AsyncSession, request: Request, c: Certificate, p: CertificateProgram) -> Response:
    background = _read_object(p.background_object)
    issuer, logo_key = await _issuer(db, p.course_id)
    view = CertificateView(
        code=c.code, student_name=c.student_name, grade_level=c.grade_level, exam_title=c.exam_title,
        score=c.score, max_score=c.max_score, percent=c.percent,
        issued_on=c.issued_at.strftime("%d.%m.%Y"), verify_url=_verify_url(request, c.verify_token),
        rank=c.rank, participants=c.participants, tier=c.tier, revoked=c.status != svc.STATUS_ACTIVE,
        title=p.title, subtitle=p.subtitle, body_text=p.body_text, signer_name=p.signer_name,
        signer_title=p.signer_title, fields=svc.normalize_fields(p.fields), issuer_name=issuer,
        logo=None if background else _read_object(logo_key), background=background,
    )
    return Response(
        content=render_certificate_pdf(view),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="sertifikat-{c.code}.pdf"'},
    )


async def _scope(db: AsyncSession, user: User, course_id: int | None) -> int | None:
    """Admin: course_id verilməyibsə sistem. Kurs heyəti: sertifikat menyusu açıq öz kursu."""
    if user.role == UserRole.ADMIN:
        if course_id is not None and await db.get(Course, course_id) is None:
            raise HTTPException(status_code=404, detail="Kurs tapılmadı")
        return course_id
    course = await staff_menu_course(db, user, MENU_KEY, course_id)
    return course.id if course else None


async def _program(db: AsyncSession, user: User, program_id: int) -> CertificateProgram:
    p = await db.get(CertificateProgram, program_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Sertifikat proqramı tapılmadı")
    if user.role != UserRole.ADMIN:
        if p.course_id is None:
            raise HTTPException(status_code=403, detail="Sistem sertifikatını yalnız administrator idarə edir")
        await staff_menu_course(db, user, MENU_KEY, p.course_id)
    return p


async def _placed_for_exam(db: AsyncSession, p: CertificateProgram, exam_id: int) -> list[svc.Placed]:
    best = await svc.best_results(db, exam_id=exam_id)
    sc = await svc._student_courses(db, {k[0] for k in best})
    return svc.placed_by_exam(p, best, sc).get(exam_id, [])


@router.get("/scopes", response_model=list[ScopeOut])
async def scopes(user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    if user.role == UserRole.ADMIN:
        courses = (await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.name))).all()
        return [ScopeOut(course_id=None, name="Sistem sertifikatları")] + [
            ScopeOut(course_id=c.id, name=c.name) for c in courses
        ]
    ids = await staff_course_ids(db, user)
    courses = (await db.scalars(select(Course).where(Course.id.in_(ids)).order_by(Course.name))).all() if ids else []
    return [ScopeOut(course_id=c.id, name=c.name) for c in courses if course_allows(c, MENU_KEY)]


@router.get("/programs", response_model=list[ProgramOut])
async def list_programs(
    course_id: int | None = None, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)
):
    cid = await _scope(db, user, course_id)
    stmt = select(CertificateProgram).order_by(CertificateProgram.id)
    stmt = stmt.where(CertificateProgram.course_id.is_(None) if cid is None else CertificateProgram.course_id == cid)
    return [await _program_out(db, p) for p in (await db.scalars(stmt)).all()]


def _apply_program(p: CertificateProgram, payload: ProgramIn) -> None:
    p.name = payload.name.strip()
    p.is_active = payload.is_active
    p.rule_type = payload.rule_type
    p.rule_value = payload.rule_value
    p.title = payload.title.strip()
    p.subtitle = (payload.subtitle or "").strip() or None
    p.body_text = (payload.body_text or "").strip() or None
    p.signer_name = (payload.signer_name or "").strip() or None
    p.signer_title = (payload.signer_title or "").strip() or None
    p.fields = svc.normalize_fields(payload.fields)


@router.post("/programs", response_model=ProgramOut)
async def create_program(payload: ProgramIn, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    cid = await _scope(db, user, payload.course_id)
    p = CertificateProgram(course_id=cid)
    _apply_program(p, payload)
    db.add(p)
    await db.commit()
    await svc.sync_certificates(db, program_id=p.id)
    return await _program_out(db, p)


@router.put("/programs/{program_id}", response_model=ProgramOut)
async def update_program(
    program_id: int, payload: ProgramIn, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)
):
    p = await _program(db, user, program_id)
    _apply_program(p, payload)
    await db.commit()
    await svc.sync_certificates(db, program_id=p.id)
    return await _program_out(db, p)


@router.delete("/programs/{program_id}")
async def delete_program(program_id: int, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    p = await _program(db, user, program_id)
    issued = await db.scalar(select(Certificate.id).where(Certificate.program_id == p.id).limit(1))
    if issued is not None:
        p.is_active = False
        await db.commit()
        return {"ok": True, "message": "Verilmiş sertifikatlar olduğu üçün proqram deaktiv edildi"}
    await db.delete(p)
    await db.commit()
    return {"ok": True, "message": "Proqram silindi"}


@router.post("/programs/{program_id}/background", response_model=ProgramOut)
async def upload_background(
    program_id: int,
    user: User = Depends(require_cert_staff),
    db: AsyncSession = Depends(get_db),
    file: UploadFile = File(...),
):
    p = await _program(db, user, program_id)
    if file.content_type not in ALLOWED_BG_TYPES:
        raise HTTPException(status_code=400, detail="Yalnız PNG və ya JPEG qəbul edilir")
    raw = await file.read()
    if len(raw) > MAX_BG_BYTES:
        raise HTTPException(status_code=400, detail="Şəkil çox böyükdür (max 8 MB)")
    ext = ".jpg" if file.content_type == "image/jpeg" else ".png"
    key = f"certificates/bg-{p.id}-{uuid.uuid4().hex}{ext}"
    StorageService().upload_bytes(_settings.minio_bucket_uploads, key, raw, file.content_type)
    p.background_object = key
    await db.commit()
    return await _program_out(db, p)


@router.delete("/programs/{program_id}/background", response_model=ProgramOut)
async def delete_background(program_id: int, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    p = await _program(db, user, program_id)
    p.background_object = None
    await db.commit()
    return await _program_out(db, p)


@router.get("/programs/{program_id}/preview.pdf")
async def preview_pdf(
    program_id: int, request: Request, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)
):
    p = await _program(db, user, program_id)
    tier = "gold" if p.rule_type == "medals" else None
    sample = Certificate(
        code="BIM-2026-00000", verify_token="numune", student_name="Nümunə Şagird Adı", grade_level=6,
        exam_title="Nümunə imtahan", score=72, max_score=100, percent=72.0, rank=1 if tier else 3,
        participants=120, tier=tier, status=svc.STATUS_ACTIVE, issued_at=datetime.utcnow(),
    )
    return await _pdf(db, request, sample, p)


@router.post("/programs/{program_id}/sync")
async def run_sync(program_id: int, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    p = await _program(db, user, program_id)
    return await svc.sync_certificates(db, program_id=p.id)


@router.get("/programs/{program_id}/exams", response_model=list[ExamOptionOut])
async def program_exams(program_id: int, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    p = await _program(db, user, program_id)
    best = await svc.best_results(db)
    sc = await svc._student_courses(db, {k[0] for k in best})
    groups = svc.placed_by_exam(p, best, sc)
    exams = {b.exam.id: b.exam for b in best.values()}
    rows = [ExamOptionOut(id=eid, title=exams[eid].title, participants=len(v)) for eid, v in groups.items()]
    return sorted(rows, key=lambda r: -r.id)


@router.get("/programs/{program_id}/candidates", response_model=list[CandidateOut])
async def candidates(
    program_id: int, exam_id: int = Query(...), user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)
):
    p = await _program(db, user, program_id)
    placed = await _placed_for_exam(db, p, exam_id)
    ids = [x.best.student_id for x in placed]
    names = dict((await db.execute(select(Student.id, Student.full_name).where(Student.id.in_(ids)))).all()) if ids else {}
    certs = {
        c.student_id: c
        for c in (await db.scalars(
            select(Certificate).where(Certificate.program_id == p.id, Certificate.exam_id == exam_id)
        )).all()
    }
    out = []
    for x in placed:
        c = certs.get(x.best.student_id)
        out.append(CandidateOut(
            student_id=x.best.student_id, student_name=names.get(x.best.student_id, "—"), score=x.best.score,
            max_score=x.best.max_score, percent=x.best.percent, rank=x.rank, participants=x.participants,
            qualifies=svc.qualifies(p.rule_type, p.rule_value, x)[0],
            certificate_id=c.id if c else None, certificate_status=c.status if c else None,
        ))
    return out


@router.post("/issue", response_model=CertificateOut)
async def issue(payload: IssueIn, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    p = await _program(db, user, payload.program_id)
    placed = next(
        (x for x in await _placed_for_exam(db, p, payload.exam_id) if x.best.student_id == payload.student_id), None
    )
    if placed is None:
        raise HTTPException(status_code=400, detail="Şagirdin bu imtahan üzrə nəticəsi bu proqramın əhatəsində deyil")
    student = await db.get(Student, payload.student_id)
    existing = await db.scalar(
        select(Certificate).where(
            Certificate.program_id == p.id,
            Certificate.student_id == payload.student_id,
            Certificate.exam_id == payload.exam_id,
        )
    )
    if existing is not None and existing.status == svc.STATUS_ACTIVE:
        raise HTTPException(status_code=409, detail="Bu şagirdə həmin imtahan üzrə bu sertifikat artıq verilib")
    tier = svc.TIERS.get(placed.rank) if p.rule_type == "medals" else None
    if existing is not None:
        svc._apply_numbers(existing, placed, tier)
        existing.status, existing.revoked_at, existing.revoked_reason, existing.revoked_by_id = (
            svc.STATUS_ACTIVE, None, None, None
        )
        existing.is_auto, existing.issued_by_id = False, user.id
        cert = existing
    else:
        cert = await svc.create_certificate(
            db, program=p, student=student, exam=placed.best.exam, placed=placed, tier=tier,
            is_auto=False, issued_by_id=user.id,
        )
    await db.commit()
    await db.refresh(cert)
    return await _cert_out(db, cert)


@router.get("/issued", response_model=list[CertificateOut])
async def list_issued(
    program_id: int = Query(...),
    q: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, pattern="^(active|revoked)$"),
    limit: int = Query(default=300, ge=1, le=2000),
    user: User = Depends(require_cert_staff),
    db: AsyncSession = Depends(get_db),
):
    p = await _program(db, user, program_id)
    stmt = select(Certificate).where(Certificate.program_id == p.id).order_by(Certificate.issued_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(Certificate.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Certificate.student_name.ilike(like), Certificate.code.ilike(like), Certificate.exam_title.ilike(like))
        )
    cache: dict = {}
    return [await _cert_out(db, c, cache) for c in (await db.scalars(stmt)).all()]


async def _owned_cert(db: AsyncSession, user: User, cert_id: int) -> tuple[Certificate, CertificateProgram]:
    c = await db.get(Certificate, cert_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Sertifikat tapılmadı")
    return c, await _program(db, user, c.program_id)


@router.post("/{cert_id}/revoke", response_model=CertificateOut)
async def revoke(
    cert_id: int, payload: RevokeIn, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)
):
    c, _ = await _owned_cert(db, user, cert_id)
    c.status = svc.STATUS_REVOKED
    c.revoked_at = datetime.utcnow()
    c.revoked_by_id = user.id
    c.revoked_reason = (payload.reason or "").strip() or "Sertifikatı verən tərəfindən ləğv edilib"
    await db.commit()
    await db.refresh(c)
    return await _cert_out(db, c)


@router.post("/{cert_id}/restore", response_model=CertificateOut)
async def restore(cert_id: int, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)):
    c, _ = await _owned_cert(db, user, cert_id)
    c.status, c.revoked_at, c.revoked_reason, c.revoked_by_id = svc.STATUS_ACTIVE, None, None, None
    c.is_auto = False
    await db.commit()
    await db.refresh(c)
    return await _cert_out(db, c)


@router.get("/{cert_id}/pdf")
async def staff_pdf(
    cert_id: int, request: Request, user: User = Depends(require_cert_staff), db: AsyncSession = Depends(get_db)
):
    c, p = await _owned_cert(db, user, cert_id)
    return await _pdf(db, request, c, p)


def _linked_student_id(user: User) -> int:
    if user.role != UserRole.STUDENT or user.linked_student_id is None:
        raise HTTPException(status_code=403, detail="Bu məlumat yalnız şagird hesabları üçündür")
    return int(user.linked_student_id)


@student_router.get("", response_model=list[CertificateOut])
async def my_certificates(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    sid = _linked_student_id(user)
    rows = await db.scalars(
        select(Certificate)
        .where(Certificate.student_id == sid, Certificate.status == svc.STATUS_ACTIVE)
        .order_by(Certificate.issued_at.desc())
    )
    cache: dict = {}
    return [await _cert_out(db, c, cache) for c in rows.all()]


@student_router.get("/{cert_id}/pdf")
async def my_certificate_pdf(
    cert_id: int, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    sid = _linked_student_id(user)
    c = await db.get(Certificate, cert_id)
    if c is None or c.student_id != sid or c.status != svc.STATUS_ACTIVE:
        raise HTTPException(status_code=404, detail="Sertifikat tapılmadı")
    p = await db.get(CertificateProgram, c.program_id)
    return await _pdf(db, request, c, p)


@public_router.get("/{token}", response_model=PublicCertificateOut)
@limiter.limit("30/minute")
async def verify_certificate(request: Request, token: str, db: AsyncSession = Depends(get_db)):
    c = await db.scalar(select(Certificate).where(Certificate.verify_token == token))
    if c is None:
        raise HTTPException(status_code=404, detail="Sertifikat tapılmadı")
    out = await _cert_out(db, c)
    return PublicCertificateOut.model_validate(out.model_dump())
