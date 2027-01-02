import json
import re
import uuid
import zipfile
from datetime import datetime
from io import BytesIO
from typing import Any

import httpx
from sqlalchemy import delete, func, select

from app.celery_worker import celery_app
from app.config import get_settings
from app.database_sync import SyncSessionLocal
from app.models.entities import (
    AnswerKey,
    AnswerSheetStock,
    AnswerSheetStockVariant,
    AnswerSheetTemplate,
    EssayGrade,
    Exam,
    ExamSession,
    ManualCorrection,
    Question,
    ResultStatus,
    ScanResult,
    ScanSession,
    ScanSessionCourse,
    SessionStatus,
)
from app.services.a3_fold_imposition import is_a3_duplex_fold, split_scan_face_to_panels
from app.services.course_wallet import (
    cents_to_amount,
    debit_scan_sheet_sync,
    get_scan_price_cents_sync,
    resolve_scan_price_cents_sync,
    has_sufficient_balance_sync,
)
from app.services.dim_sheet_layout import is_a4_duplex
from app.services.essay_crop import crop_essay_regions_for_scan, crop_essay_regions_from_image
from app.services.open_question_layout import compose_grid_in_from_detected
from app.services.pdf_generator import get_omr_template
from app.services.scan_reading_payload import (
    compose_card_identity,
    group_answer_keys_by_variant,
    select_answer_keys_for_scan,
)
from app.services.scan_qr import qr_meta_from_service_response
from app.services.answer_edits import key_overrides_for_result_sync
from app.services.scan_scoring import (
    essay_question_numbers_for_scan,
    essay_question_numbers_from_questions,
    merge_corrected_mcqs,
    question_types_from_questions,
    score_exam,
)
from app.services.student_resolve import (
    resolve_student_id_from_scan,
    template_expects_student_code,
)
from app.services.storage import StorageService
from app.worker.scan_session_lock import (
    acquire_scan_session_lock,
    clear_session_finalize_claim,
    decr_session_sheet_pending,
    extend_scan_session_lock,
    force_acquire_scan_session_lock,
    is_scan_session_locked,
    mark_scan_session_reprocess_pending,
    pop_scan_session_reprocess_pending,
    pop_session_correction_snapshot,
    pop_session_essay_snapshot,
    recover_stale_session_pending,
    release_scan_session_lock,
    set_session_sheet_pending,
    store_session_correction_snapshot,
    store_session_essay_snapshot,
    try_claim_session_finalize,
)

settings = get_settings()

QR_FALLBACK_NOTICE = (
    "QR oxunmadı — emal son təsdiqlənmiş cavab kartı şablonu ilə davam etdi "
    "(nəticə saxlanılıb; mümkün olsa aşağı sağ küncdə QR görünən tam səhifə skan yükləyin)."
)

MAX_ZIP_MEMBERS = 500
MAX_ZIP_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
MAX_ZIP_COMPRESSION_RATIO = 100

_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif")

_omr_http_client: httpx.Client | None = None


def _omr_http() -> httpx.Client:
    """Keep-alive HTTP client — hər vərəqdə yeni TCP açmamaq üçün."""
    global _omr_http_client
    if _omr_http_client is None:
        _omr_http_client = httpx.Client(
            timeout=httpx.Timeout(120.0, connect=10.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=32),
        )
    return _omr_http_client


def _normalize_image_bytes_for_omr(image_bytes: bytes) -> bytes:
    """Telefon şəkilləri (WebP, PNG, HEIC/HEIF, …) OMR üçün JPEG-ə çevirir."""
    from io import BytesIO

    from PIL import Image, UnidentifiedImageError

    try:
        import pillow_heif  # type: ignore[import-untyped]

        pillow_heif.register_heif_opener()
    except ImportError:
        pass

    try:
        im = Image.open(BytesIO(image_bytes))
    except (UnidentifiedImageError, OSError):
        return image_bytes
    try:
        if im.mode in ("RGBA", "P"):
            im = im.convert("RGB")
        elif im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        if im.mode == "L":
            im = im.convert("RGB")
        out = BytesIO()
        im.save(out, format="JPEG", quality=92)
        return out.getvalue()
    except Exception:  # noqa: BLE001
        return image_bytes


def _call_omr(
    image_bytes: bytes,
    template: dict[str, Any],
    *,
    skip_qr: bool = False,
    sheet_uuid_hint: str | None = None,
    exam_id_hint: int | None = None,
) -> dict[str, Any]:
    """
    OMR servisinə şəkli göndər.
    template — tam OMRChecker template (get_omr_template() vasitəsilə hazırlanmış).
    skip_qr: worker artıq QR oxuyubsa OMR içində təkrar skanı keç.
    """
    files = {"file": ("scan.jpg", image_bytes, "image/jpeg")}
    data: dict[str, str] = {"template_config": json.dumps(template)}
    if skip_qr:
        data["skip_qr"] = "1"
    if sheet_uuid_hint:
        data["sheet_uuid_hint"] = str(sheet_uuid_hint)
    if exam_id_hint is not None:
        data["exam_id_hint"] = str(int(exam_id_hint))
    r = _omr_http().post(f"{settings.omr_service_url}/process", files=files, data=data)
    r.raise_for_status()
    return r.json()


def _read_qr_from_omr_service(image_bytes: bytes) -> dict[str, Any]:
    try:
        r = _omr_http().post(
            f"{settings.omr_service_url}/qr",
            files={"file": ("scan.jpg", image_bytes, "image/jpeg")},
            timeout=30.0,
        )
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _invalidate_stale_omr_template_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    """Yalnız açıq stale flag olduqda saxlanmış OMR şablonunu sil (HTTP endpoint ilə eyni)."""
    if cfg.get("_omr_template_stale"):
        cfg.pop("omr_template", None)
        cfg.pop("_omr_template_stale", None)
    return cfg


def _natural_sort_key(name: str) -> list[Any]:
    parts = re.split(r"(\d+)", name.replace("\\", "/"))
    out: list[Any] = []
    for p in parts:
        if p.isdigit():
            out.append(int(p))
        elif p:
            out.append(p.lower())
    return out


def _stitch_group_base(name: str) -> str:
    lower = name.lower().replace("\\", "/")
    for token in (
        "page1",
        "page_1",
        "page-1",
        "p1",
        "səhifə1",
        "sheet1",
        "page2",
        "page_2",
        "page-2",
        "p2",
        "səhifə2",
        "sheet2",
    ):
        lower = lower.replace(token, "")
    return re.sub(r"[_\-.]+", "_", lower).strip("_")


def _pair_collected_for_stitch(
    collected: list[tuple[str, bytes]],
) -> list[tuple[str, bytes, str | None, bytes | None]]:
    """Səhifə ipucları + natural sort ilə 2-səhifəli cütlər."""
    by_group: dict[str, dict[int, tuple[str, bytes]]] = {}
    unhinted: list[tuple[str, bytes]] = []
    for name, data in collected:
        hint = _page_hint_from_filename(name)
        if hint in (1, 2):
            base = _stitch_group_base(name)
            by_group.setdefault(base, {})[hint] = (name, data)
        else:
            unhinted.append((name, data))

    pairs: list[tuple[str, bytes, str | None, bytes | None]] = []
    for base in sorted(by_group.keys(), key=_natural_sort_key):
        pages = by_group[base]
        if 1 in pages and 2 in pages:
            t1, b1 = pages[1]
            t2, b2 = pages[2]
            pairs.append((t1, b1, t2, b2))
        elif 1 in pages:
            t, b = pages[1]
            pairs.append((t, b, None, None))
        elif 2 in pages:
            t, b = pages[2]
            pairs.append((t, b, None, None))

    unhinted.sort(key=lambda x: _natural_sort_key(x[0]))
    i = 0
    while i < len(unhinted):
        if i + 1 < len(unhinted):
            n1, b1 = unhinted[i]
            n2, b2 = unhinted[i + 1]
            pairs.append((n1, b1, n2, b2))
            i += 2
        else:
            n, b = unhinted[i]
            pairs.append((n, b, None, None))
            i += 1
    return pairs


def _pair_collected_for_a3_fold(
    collected: list[tuple[str, bytes]],
) -> list[tuple[str, bytes, str | None, bytes | None]]:
    """
    A3 duplex: üz1 + üz2 cütləri.
    Hint: face1/face2 və ya page1/page2. Hintsiz ardıcıl cütləşmə.
    Qaytarır: (face1_name, face1_bytes, face2_name|None, face2_bytes|None)
    """
    by_group: dict[str, dict[int, tuple[str, bytes]]] = {}
    unhinted: list[tuple[str, bytes]] = []
    for name, data in collected:
        hint = _face_hint_from_filename(name)
        if hint in (1, 2):
            base = _stitch_group_base(name)
            by_group.setdefault(base, {})[hint] = (name, data)
        else:
            unhinted.append((name, data))

    pairs: list[tuple[str, bytes, str | None, bytes | None]] = []
    for base in sorted(by_group.keys(), key=_natural_sort_key):
        faces = by_group[base]
        if 1 in faces and 2 in faces:
            n1, b1 = faces[1]
            n2, b2 = faces[2]
            pairs.append((n1, b1, n2, b2))
        elif 1 in faces:
            n, b = faces[1]
            pairs.append((n, b, None, None))
        elif 2 in faces:
            n, b = faces[2]
            pairs.append((n, b, None, None))

    unhinted.sort(key=lambda x: _natural_sort_key(x[0]))
    i = 0
    while i < len(unhinted):
        if i + 1 < len(unhinted):
            n1, b1 = unhinted[i]
            n2, b2 = unhinted[i + 1]
            pairs.append((n1, b1, n2, b2))
            i += 2
        else:
            n, b = unhinted[i]
            pairs.append((n, b, None, None))
            i += 1
    return pairs


def _correction_restore_key(detected: dict[str, Any] | None, student_id: int | None) -> str:
    """Manual düzəliş bərpası — image_path deyil, sheet_uuid + şagird."""
    det = detected or {}
    su = str(det.get("__sheet_uuid__") or "").strip()
    if student_id is not None and su:
        return f"{su}|sid:{int(student_id)}"
    digits: list[str] = []
    for i in range(1, 7):
        v = det.get(f"id_student_code{i}")
        if v is not None and str(v).strip():
            digits.append(str(v).strip())
    code = "".join(digits)
    if su and code:
        return f"{su}|code:{code}"
    if su:
        return f"{su}|anon"
    return ""


def _save_stitched_image(storage: StorageService, bucket: str, session_id: int, merged: bytes) -> str:
    key = f"scans/{session_id}/stitched/{uuid.uuid4().hex}.jpg"
    storage.upload_bytes(bucket, key, merged, "image/jpeg")
    return key


def _page_hint_from_filename(name: str) -> int | None:
    lower = name.lower().replace("\\", "/")
    p2 = ("page2", "page_2", "p2", "səhifə2", "sheet2", "_2.", "-2.", "_2_", "-2-")
    p1 = ("page1", "page_1", "p1", "səhifə1", "sheet1", "_1.", "-1.", "_1_", "-1-")
    if any(t in lower for t in p2):
        return 2
    if any(t in lower for t in p1):
        return 1
    return None


def _scan_image_allowed_for_template(name: str, cfg: dict[str, Any]) -> bool:
    """İki səhifə + stitched deyil: yalnız MCQ (2-ci) səhifə şəkilləri."""
    if cfg.get("single_page_layout") is not False:
        return True
    if bool(cfg.get("omr_two_page_stitched")):
        return True
    hint = _page_hint_from_filename(name)
    if hint == 1:
        return False
    return True


def _stitch_images_vertical(top: bytes, bottom: bytes) -> bytes:
    from PIL import Image

    im1 = Image.open(BytesIO(top)).convert("RGB")
    im2 = Image.open(BytesIO(bottom)).convert("RGB")
    w = max(im1.width, im2.width)
    h = im1.height + im2.height
    out = Image.new("RGB", (w, h), (255, 255, 255))
    out.paste(im1, (0, 0))
    out.paste(im2, (0, im1.height))
    buf = BytesIO()
    out.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _face_hint_from_filename(name: str) -> int | None:
    """A3 duplex: üz 1 (ön) / üz 2 (arxa)."""
    lower = name.lower().replace("\\", "/")
    f2 = ("face2", "face_2", "side2", "back", "arxa", "uz2", "üz2", "_f2.", "-f2.")
    f1 = ("face1", "face_1", "side1", "front", "on", "ön", "uz1", "üz1", "_f1.", "-f1.")
    if any(t in lower for t in f2):
        return 2
    if any(t in lower for t in f1):
        return 1
    # page2 → üz 2 kimi qəbul (A3 fold cütü)
    ph = _page_hint_from_filename(name)
    return ph


def _crop_panel_jpeg(image_bytes: bytes, box: tuple[int, int, int, int]) -> bytes:
    from PIL import Image

    im = Image.open(BytesIO(image_bytes)).convert("RGB")
    crop = im.crop(box)
    buf = BytesIO()
    crop.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _run_a3_fold_face_omr(
    image_bytes: bytes,
    omr_tmpl: dict[str, Any],
    *,
    face: int,
    sheet_uuid_hint: str | None,
    exam_id_hint: int,
) -> tuple[dict[str, Any], float, str]:
    """
    A3 üz şəklini 2 panelə bölüb panel şablonları ilə OMR edir.
    Qaytarır: (merged_answers, min_confidence, detail)
    """
    from PIL import Image

    im = Image.open(BytesIO(image_bytes)).convert("RGB")
    panels = split_scan_face_to_panels(im.width, im.height, face)
    panel_tpls = omr_tmpl.get("fold_panel_templates") or {}
    merged: dict[str, Any] = {}
    confs: list[float] = []
    details: list[str] = []

    for panel_num, box in panels.items():
        pcfg = panel_tpls.get(str(panel_num))
        if not isinstance(pcfg, dict) or not pcfg:
            details.append(f"P{panel_num}:şablon yoxdur")
            continue
        panel_jpeg = _crop_panel_jpeg(image_bytes, box)
        omr = _call_omr(
            panel_jpeg,
            pcfg,
            skip_qr=True,
            sheet_uuid_hint=sheet_uuid_hint,
            exam_id_hint=exam_id_hint,
        )
        ans = omr.get("answers") or {}
        if isinstance(ans, dict):
            merged.update(ans)
        confs.append(float(omr.get("confidence") or 0.0))
        if omr.get("status") == "error":
            details.append(f"P{panel_num}:{omr.get('detail') or omr.get('error') or 'error'}")
        elif omr.get("detail"):
            details.append(str(omr.get("detail")))

    conf = min(confs) if confs else 0.0
    detail = "; ".join(details)
    return merged, conf, detail


def _run_a3_fold_both_faces_omr(
    face1_bytes: bytes,
    face2_bytes: bytes | None,
    omr_tmpl: dict[str, Any],
    *,
    sheet_uuid_hint: str | None,
    exam_id_hint: int,
) -> tuple[dict[str, Any], float, str]:
    """Üz 1 + üz 2 cavablarını birləşdir."""
    a1, c1, d1 = _run_a3_fold_face_omr(
        face1_bytes, omr_tmpl, face=1, sheet_uuid_hint=sheet_uuid_hint, exam_id_hint=exam_id_hint
    )
    merged = dict(a1)
    confs = [c1]
    details = [d1] if d1 else []
    if face2_bytes:
        a2, c2, d2 = _run_a3_fold_face_omr(
            face2_bytes, omr_tmpl, face=2, sheet_uuid_hint=sheet_uuid_hint, exam_id_hint=exam_id_hint
        )
        merged.update(a2)
        confs.append(c2)
        if d2:
            details.append(d2)
    return merged, min(confs) if confs else 0.0, "; ".join(details)


def _omr_template_from_sheet_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    """
    Çap olunmuş PDF ilə parity: stale deyilsə dondurulmuş omr_template.
    Yalnız stale / yoxdursa get_omr_template ilə yenidən hesabla.
    """
    cfg = _invalidate_stale_omr_template_cfg(dict(cfg))
    frozen = cfg.get("omr_template")
    if isinstance(frozen, dict) and frozen:
        return frozen
    return get_omr_template(cfg)


def _mcq_blank_ratio(answers: dict[str, Any], question_count: int) -> float:
    if question_count <= 0:
        return 0.0
    blank = 0
    for i in range(1, question_count + 1):
        v = answers.get(f"Q{i}") or answers.get(f"q{i}") or ""
        if not str(v).strip():
            blank += 1
    return blank / float(question_count)


def _append_err(err: str | None, hint: str) -> str:
    return f"{err}; {hint}" if err else hint


def _student_missing_hint(answers: dict[str, Any], st_reason: str | None) -> str:
    if st_reason == "student_code_incomplete":
        return "Şagird kodu kartda tam doldurulmayıb"
    if st_reason == "student_ambiguous_courses":
        return "İş nömrəsi bir neçə kursda tapıldı — şagirdi əl ilə təyin edin"
    card = compose_card_identity(answers)
    code = card.get("student_code") or ""
    if code:
        return (
            f"İş nömrəsi {code} bu kursda qeydiyyatda deyil — nəticə kartdakı məlumatlarla saxlanılıb."
        )
    return "İş nömrəsi kartda oxunmayıb"


def _template_for_sheet_row(row: AnswerSheetTemplate | None, db: Any, exam: Exam) -> dict[str, Any]:
    if row and row.template_config:
        return _omr_template_from_sheet_cfg(dict(row.template_config))
    return _get_omr_template_for_exam(db, exam)


def _get_omr_template_for_exam(db: Any, exam: Exam) -> dict[str, Any]:
    """
    Exam üçün OMR template-i qaytarır.
    Əgər AnswerSheetTemplate-də saxlanılmış omr_template varsa onu istifadə edir,
    yoxdursa exam konfiqurasiyasından hesablayır.
    """
    latest_sheet = db.scalar(
        select(AnswerSheetTemplate)
        .where(
            AnswerSheetTemplate.exam_id == exam.id,
            AnswerSheetTemplate.is_draft.is_(False),
            AnswerSheetTemplate.pdf_path.is_not(None),
        )
        .order_by(AnswerSheetTemplate.id.desc())
    )
    if latest_sheet and latest_sheet.template_config:
        return _omr_template_from_sheet_cfg(dict(latest_sheet.template_config))

    # Fallback: exam-dən əsas konfiqurasiya
    exam_cfg = {
        "question_count": exam.question_count,
        "options_per_question": exam.options_per_question,
        "columns_count": getattr(exam, "columns_count", 2),
        "paper_size": "A4",
    }
    return get_omr_template(exam_cfg)


def _latest_template_config_for_exam(db: Any, exam_id: int) -> dict[str, Any]:
    latest = db.scalar(
        select(AnswerSheetTemplate)
        .where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.is_draft.is_(False),
            AnswerSheetTemplate.pdf_path.is_not(None),
        )
        .order_by(AnswerSheetTemplate.id.desc())
    )
    if latest and latest.template_config:
        return dict(latest.template_config)
    # Universal (stok) kart: imtahan karta bağlıdırsa onun konfiqi (iki üzlü/stitched aşkarı üçün)
    exam = db.get(Exam, exam_id)
    stock_id = getattr(exam, "stock_sheet_id", None) if exam is not None else None
    if stock_id:
        stock = db.get(AnswerSheetStock, int(stock_id))
        if stock is not None and stock.template_config:
            return dict(stock.template_config)
    return {}


def _card_session_mismatch_notice(db: Any, exam: Any, card_session_id: Any) -> str | None:
    """Kart başqa sessiya üçün çap olunubsa xəbərdarlıq; sessiyasız kart hər yerdə keçərlidir."""
    if not card_session_id:
        return None
    if exam.session_id is not None and int(exam.session_id) == int(card_session_id):
        return None
    card_sess = db.get(ExamSession, int(card_session_id))
    label = f"«{card_sess.title}»" if card_sess else f"#{card_session_id}"
    return f"Kart {label} sessiyası üçün çap olunub, bu imtahan isə başqa sessiyadadır — yoxlayın."


def _stock_row_for_uuid(db: Any, stock_uuid: str) -> tuple[AnswerSheetStock | None, dict[str, Any] | None]:
    """QR-dakı uuid: aktiv stok kart, ya da onun sual tiplərinə görə uyğunlaşdırılmış variantı.

    Variantda (ana kart, variantın şablonu) qaytarılır — imtahan bağlantısı ana kartla yoxlanır.
    """
    stock = db.scalar(
        select(AnswerSheetStock).where(
            AnswerSheetStock.stock_uuid == str(stock_uuid),
            AnswerSheetStock.is_active.is_(True),
        )
    )
    if stock is not None:
        return stock, None
    variant = db.scalar(
        select(AnswerSheetStockVariant).where(AnswerSheetStockVariant.variant_uuid == str(stock_uuid))
    )
    if variant is None or not variant.template_config:
        return None, None
    parent = db.get(AnswerSheetStock, int(variant.stock_id))
    if parent is None or not parent.is_active:
        return None, None
    return parent, dict(variant.template_config)


def _stock_template_config_for_uuid(db: Any, stock_uuid: str) -> dict[str, Any]:
    stock, variant_cfg = _stock_row_for_uuid(db, stock_uuid)
    if variant_cfg:
        return variant_cfg
    if stock is not None and stock.template_config:
        return dict(stock.template_config)
    return {}


def _latest_confirmed_sheet_row(db: Any, exam_id: int) -> AnswerSheetTemplate | None:
    return db.scalar(
        select(AnswerSheetTemplate)
        .where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.is_draft.is_(False),
            AnswerSheetTemplate.pdf_path.is_not(None),
        )
        .order_by(AnswerSheetTemplate.id.desc())
    )


def _try_autolink_stock(
    db: Any, exam: Exam, stock: AnswerSheetStock, *, cfg: dict[str, Any] | None = None
) -> bool:
    """Universal kart: bağlantısız imtahanı uyğun stok karta avtomatik bağla.

    Yalnız imtahanda stok bağlantısı və təsdiqlənmiş xüsusi kart olmadıqda, kart kursa/tutuma/variantlara
    uyğun gəldikdə işləyir. Əks halda False (əvvəlki «bağlı deyil» xətası qalır).
    """
    from app.models.entities import QuestionType
    from app.services.answer_sheet_stock import stock_incompat_reason

    if getattr(exam, "stock_sheet_id", None) is not None:
        return False
    if stock.course_id is not None and stock.course_id != exam.course_id:
        return False
    if _latest_confirmed_sheet_row(db, exam.id) is not None:
        return False
    needs_open = (
        db.scalar(
            select(Question.id)
            .where(Question.exam_id == exam.id, Question.qtype.in_((QuestionType.ESSAY, QuestionType.GRID_IN)))
            .limit(1)
        )
        is not None
    )
    from app.services.answer_sheet_stock import exam_question_slots_sync

    slots = exam_question_slots_sync(db, exam.id)
    if stock_incompat_reason(exam, stock, needs_open_zones=needs_open, slots=slots, cfg=cfg) is not None:
        return False
    exam.stock_sheet_id = stock.id
    db.commit()
    return True


def _template_config_for_sheet_uuid(db: Any, exam_id: int, sheet_uuid: str) -> dict[str, Any]:
    row = db.scalar(
        select(AnswerSheetTemplate).where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.sheet_uuid == str(sheet_uuid),
            AnswerSheetTemplate.is_draft.is_(False),
        )
    )
    if row and row.template_config:
        return dict(row.template_config)
    return {}


def _resolve_image_template_config(
    db: Any, exam_id: int, image_bytes: bytes, fallback: dict[str, Any]
) -> tuple[dict[str, Any], str | None]:
    """
    QR/sheet_uuid ilə şablon həll et.
    Qaytarır: (cfg, error_message). error_message dolu olanda fallback ilə OMR etmə.
    """
    normalized = _normalize_image_bytes_for_omr(image_bytes)
    qr_meta = _read_qr_from_omr_service(normalized)
    su = qr_meta.get("sheet_uuid")
    if not su:
        if fallback:
            return fallback, None
        return fallback, "QR oxunmadı — təsdiqlənmiş cavab kartı tapılmadı"
    cfg = _template_config_for_sheet_uuid(db, exam_id, str(su))
    if cfg:
        return cfg, None
    if qr_meta.get("format") == "omr:v2":
        cfg = _stock_template_config_for_uuid(db, str(qr_meta.get("stock_uuid") or su))
        if cfg:
            return cfg, None
    from app.services.card_registry import ticket_card_sync

    ticket_card = ticket_card_sync(db, exam_id, str(su))
    if ticket_card is not None:
        return ticket_card[0], None
    return fallback, f"Naməlum vərəq (sheet_uuid={su}) — şablon tapılmadı"


def _snapshot_session_corrections(db: Any, session_id: int) -> dict[str, list[dict[str, Any]]]:
    """sheet_uuid+şagird açarı → manual düzəlişlər (yenidən emalda bərpa üçün)."""
    rows = list(
        db.scalars(select(ScanResult).where(ScanResult.session_id == session_id).order_by(ScanResult.id)).all()
    )
    out: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        corrections = list(
            db.scalars(
                select(ManualCorrection)
                .where(ManualCorrection.scan_result_id == row.id)
                .order_by(ManualCorrection.id)
            ).all()
        )
        if not corrections:
            continue
        restore_key = _correction_restore_key(row.detected_answers or {}, row.student_id)
        if not restore_key:
            restore_key = row.image_path
        out[restore_key] = [
            {
                "corrected_answers": dict(c.corrected_answers or {}),
                "corrected_by": int(c.corrected_by),
            }
            for c in corrections
        ]
    return out


def _snapshot_session_essay_grades(db: Any, session_id: int) -> dict[str, list[dict[str, Any]]]:
    """sheet_uuid+şagird → essay grades (reprocess bərpası)."""
    rows = list(
        db.scalars(select(ScanResult).where(ScanResult.session_id == session_id).order_by(ScanResult.id)).all()
    )
    out: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grades = list(
            db.scalars(
                select(EssayGrade)
                .where(EssayGrade.scan_result_id == row.id)
                .order_by(EssayGrade.question_number)
            ).all()
        )
        if not grades:
            continue
        restore_key = _correction_restore_key(row.detected_answers or {}, row.student_id)
        if not restore_key:
            restore_key = row.image_path
        out[restore_key] = [
            {
                "question_number": int(g.question_number),
                "question_id": int(g.question_id) if g.question_id is not None else None,
                "awarded_points": float(g.awarded_points),
                "max_points": float(g.max_points),
                "notes": g.notes,
                "graded_by": int(g.graded_by),
            }
            for g in grades
        ]
    return out


def _essay_context_for_exam(db: Any, exam_id: int) -> tuple[set[int], dict[int, float], dict[int, str]]:
    q_rows = list(
        db.scalars(select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index)).all()
    )
    essay_qnums = essay_question_numbers_from_questions(q_rows)
    essay_max = {
        int(q.order_index): float(q.points or 1.0) for q in q_rows if int(q.order_index) in essay_qnums
    }
    return essay_qnums, essay_max, question_types_from_questions(q_rows)


def _keys_for_detected(
    exam: Exam,
    all_keys: list[AnswerKey],
    detected: dict[str, Any] | None,
) -> tuple[list[AnswerKey], str | None, str | None]:
    """Kart variantına görə açar seç. Returns (keys, variant, review_error_az)."""
    return select_answer_keys_for_scan(exam, all_keys, detected)

def _essay_grades_map_for_result(db: Any, result_id: int) -> dict[int, float]:
    grades = list(db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result_id)).all())
    out: dict[int, float] = {}
    for g in grades:
        # İnsan və ya AI confirmed
        if g.graded_by is not None or (g.ai_status or "").strip().lower() == "confirmed":
            out[int(g.question_number)] = float(g.awarded_points)
    return out


def _reapply_session_essay_grades(session_id: int, snapshot: dict[str, list[dict[str, Any]]]) -> None:
    if not snapshot:
        return
    with SyncSessionLocal() as db:
        results = list(
            db.scalars(select(ScanResult).where(ScanResult.session_id == session_id).order_by(ScanResult.id)).all()
        )
        exam_id = None
        session = db.get(ScanSession, session_id)
        if session:
            exam_id = session.exam_id
        exam = db.get(Exam, exam_id) if exam_id else None
        keys = []
        essay_qnums: set[int] = set()
        essay_max: dict[int, float] = {}
        qtypes: dict[int, str] = {}
        if exam:
            keys = list(
                db.scalars(
                    select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
                ).all()
            )
            essay_qnums, essay_max, qtypes = _essay_context_for_exam(db, exam.id)

        for row in results:
            restore_key = _correction_restore_key(row.detected_answers or {}, row.student_id) or row.image_path
            entries = snapshot.get(restore_key)
            if not entries:
                continue
            for entry in entries:
                db.add(
                    EssayGrade(
                        scan_result_id=row.id,
                        question_id=entry.get("question_id"),
                        question_number=int(entry["question_number"]),
                        awarded_points=float(entry.get("awarded_points") or 0),
                        max_points=float(entry.get("max_points") or 1),
                        notes=entry.get("notes"),
                        graded_by=int(entry["graded_by"]),
                    )
                )
            if exam and keys:
                eg_map = {
                    int(e["question_number"]): float(e.get("awarded_points") or 0) for e in entries
                }
                sheet_key = None
                su = (row.detected_answers or {}).get("__sheet_uuid__")
                if su:
                    sheet_row = db.scalar(
                        select(AnswerSheetTemplate).where(
                            AnswerSheetTemplate.exam_id == exam.id,
                            AnswerSheetTemplate.sheet_uuid == str(su),
                            AnswerSheetTemplate.is_draft.is_(False),
                        )
                    )
                    if sheet_row and sheet_row.template_config:
                        sk = sheet_row.template_config.get("sheet_answer_key")
                        sheet_key = sk if isinstance(sk, dict) else None
                score_v, max_v, breakdown = score_exam(
                    dict(row.detected_answers or {}),
                    _keys_for_detected(exam, keys, row.detected_answers)[0],
                    exam,
                    sheet_answer_key=sheet_key,
                    essay_grades=eg_map,
                    essay_question_numbers=essay_qnums,
                    essay_max_points=essay_max,
                    question_types=qtypes,
                    key_overrides=key_overrides_for_result_sync(db, exam.id, row.student_id) or None,
                )
                row.score = score_v
                row.max_score = max_v
                row.score_breakdown = breakdown or None
                if essay_qnums and (breakdown or {}).get("pending_manual_count", 0) > 0:
                    if row.status == ResultStatus.OK:
                        row.status = ResultStatus.MANUAL_REVIEW
        db.commit()


def _reapply_session_corrections(session_id: int, snapshot: dict[str, list[dict[str, Any]]]) -> None:
    if not snapshot:
        return
    with SyncSessionLocal() as db:
        session = db.get(ScanSession, session_id)
        if session is None:
            return
        exam = db.get(Exam, session.exam_id)
        if exam is None:
            return
        keys = list(
            db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
            ).all()
        )
        essay_qnums, essay_max, qtypes = _essay_context_for_exam(db, exam.id)
        results = list(
            db.scalars(select(ScanResult).where(ScanResult.session_id == session_id).order_by(ScanResult.id)).all()
        )
        for row in results:
            merged_probe = dict(row.detected_answers or {})
            restore_key = _correction_restore_key(merged_probe, row.student_id) or row.image_path
            entries = snapshot.get(restore_key)
            if not entries:
                continue
            merged = dict(row.detected_answers or {})
            for entry in entries:
                merged = merge_corrected_mcqs(merged, entry.get("corrected_answers") or {})

            sheet_key = None
            tpl_cfg = None
            su = merged.get("__sheet_uuid__")
            if su:
                sheet_row = db.scalar(
                    select(AnswerSheetTemplate).where(
                        AnswerSheetTemplate.exam_id == exam.id,
                        AnswerSheetTemplate.sheet_uuid == str(su),
                        AnswerSheetTemplate.is_draft.is_(False),
                    )
                )
                if sheet_row and sheet_row.template_config:
                    tpl_cfg = dict(sheet_row.template_config)
                    sk = tpl_cfg.get("sheet_answer_key")
                    sheet_key = sk if isinstance(sk, dict) else None

            eg_map = _essay_grades_map_for_result(db, row.id)
            keys_for_score, scored_variant, variant_err = _keys_for_detected(exam, keys, merged)
            if scored_variant:
                merged["__booklet_variant__"] = scored_variant
            score_v, max_v, breakdown = score_exam(
                merged,
                keys_for_score,
                exam,
                sheet_answer_key=sheet_key,
                essay_grades=eg_map,
                essay_question_numbers=essay_qnums,
                essay_max_points=essay_max,
                question_types=qtypes,
                key_overrides=key_overrides_for_result_sync(db, exam.id, row.student_id) or None,
            )
            if max_v <= 0 and row.max_score is not None:
                max_v = float(row.max_score)

            sess_bill = db.get(ScanSession, row.session_id)
            bill_cid = _billing_course_for_session(db, exam, sess_bill)
            target_cids = [
                int(x)
                for x in db.scalars(
                    select(ScanSessionCourse.course_id).where(ScanSessionCourse.scan_session_id == row.session_id)
                ).all()
            ]
            new_sid, st_reason = resolve_student_id_from_scan(
                db, exam, merged, tpl_cfg, billing_course_id=bill_cid, target_course_ids=target_cids or None
            )
            if new_sid is None and row.student_id is not None:
                new_sid = row.student_id
            row.detected_answers = merged
            row.score = score_v
            row.max_score = max_v
            row.score_breakdown = breakdown or None
            row.student_id = new_sid
            if new_sid is None:
                row.status = ResultStatus.MANUAL_REVIEW
                if template_expects_student_code(tpl_cfg):
                    hint = _student_missing_hint(merged, st_reason)
                    prev = row.error_message or ""
                    row.error_message = f"{prev}; {hint}" if prev and hint not in prev else (prev or hint)
                else:
                    row.error_message = row.error_message or "Şagird təyin edilməyib"
            else:
                row.status = ResultStatus.OK
                row.error_message = None

            if variant_err:
                row.status = ResultStatus.MANUAL_REVIEW
                prev = row.error_message or ""
                row.error_message = f"{prev}; {variant_err}" if prev and variant_err not in prev else (prev or variant_err)

            for entry in entries:
                db.add(
                    ManualCorrection(
                        scan_result_id=row.id,
                        corrected_answers=entry.get("corrected_answers") or {},
                        corrected_by=int(entry["corrected_by"]),
                    )
                )
        db.commit()


def _sync_session_progress(
    session_id: int,
    processed: int,
    *,
    status: SessionStatus | None = None,
    total: int | None = None,
) -> None:
    """UI faizi — hər kart emal olunanda yenilənir (yalnız job sonunda deyil)."""
    with SyncSessionLocal() as db:
        s = db.get(ScanSession, session_id)
        if s is None:
            return
        s.processed_images = processed
        if total is not None:
            s.total_images = total
        if status is not None:
            s.status = status
        elif s.status == SessionStatus.PENDING:
            s.status = SessionStatus.PROCESSING
        db.commit()


def _max_score_for_exam(db: Any, exam_id: int) -> float:
    exam = db.get(Exam, exam_id)
    if exam is None:
        return 0.0
    keys = list(
        db.scalars(
            select(AnswerKey)
            .where(AnswerKey.exam_id == exam.id, AnswerKey.variant == "A")
            .order_by(AnswerKey.question_number)
        ).all()
    )
    if not keys:
        # Köhnə/tək-variant məlumat
        keys = list(
            db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
            ).all()
        )
        by_v = group_answer_keys_by_variant(keys)
        keys = by_v.get("A") or (by_v[sorted(by_v.keys())[0]] if by_v else [])
    from app.services.blok_answer_scope import key_scope

    scopes = sorted({key_scope(k) for k in keys if key_scope(k)})
    if scopes:
        keys = [k for k in keys if key_scope(k) == scopes[0]]
    seen: set[int] = set()
    total = 0.0
    for k in keys:
        qn = int(k.question_number)
        if qn in seen:
            continue
        seen.add(qn)
        total += float(k.points)
    return total


def _persist_notice_result(
    session_id: int,
    exam_id: int,
    logical_path: str,
    message: str,
    *,
    status: ResultStatus = ResultStatus.MANUAL_REVIEW,
) -> None:
    """Atılan səhifə, QR uyğunsuzluğu və s. üçün açıq ScanResult (səssiz itki yox)."""
    with SyncSessionLocal() as db:
        max_pts = _max_score_for_exam(db, exam_id)
        db.add(
            ScanResult(
                session_id=session_id,
                image_path=logical_path,
                detected_answers={},
                score=0.0,
                max_score=max_pts,
                status=status,
                error_message=message[:1024],
                processed_at=datetime.utcnow(),
            )
        )
        db.commit()


def _flag_duplicate_student_results(session_id: int) -> None:
    """Eyni sessiyada eyni şagird üçün təkrar nəticələri işarələ (hamısı, birinci daxil)."""
    with SyncSessionLocal() as db:
        rows = list(
            db.scalars(
                select(ScanResult)
                .where(ScanResult.session_id == session_id, ScanResult.student_id.is_not(None))
                .order_by(ScanResult.id.asc())
            ).all()
        )
        by_student: dict[int, list[ScanResult]] = {}
        for row in rows:
            sid = int(row.student_id)  # type: ignore[arg-type]
            by_student.setdefault(sid, []).append(row)
        changed = False
        dup_msg = "Eyni şagird üçün təkrar skan nəticəsi — manual yoxlama tələb olunur"
        for group in by_student.values():
            if len(group) <= 1:
                continue
            for row in group:
                if row.status == ResultStatus.OK:
                    row.status = ResultStatus.MANUAL_REVIEW
                    changed = True
                prev = row.error_message or ""
                if dup_msg not in prev:
                    row.error_message = f"{prev}; {dup_msg}" if prev else dup_msg
                    changed = True
        if changed:
            db.commit()


def _iter_zip_images(data: bytes) -> list[tuple[str, bytes]]:
    out: list[tuple[str, bytes]] = []
    with zipfile.ZipFile(BytesIO(data)) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_MEMBERS:
            raise ValueError(f"ZIP çox fayl ehtiva edir (>{MAX_ZIP_MEMBERS})")
        total = sum(i.file_size for i in infos)
        if total > MAX_ZIP_UNCOMPRESSED_BYTES:
            raise ValueError("ZIP çıxarılmış ölçü həddi keçir")
        compressed = sum(i.compress_size for i in infos)
        if compressed > 0 and total / compressed > MAX_ZIP_COMPRESSION_RATIO:
            raise ValueError("ZIP sıxılma nisbəti həddindən yüksəkdir (zip-bomb qorunması)")
        for info in infos:
            lower = info.filename.lower()
            if lower.endswith(_IMAGE_EXT):
                out.append((info.filename, zf.read(info.filename)))
    return out


def _billing_course_for_session(db, exam: Exam, session: ScanSession | None) -> int | None:
    from app.services.course_caps import resolve_billing_course_sync

    op_id = session.operator_id if session is not None else None
    return resolve_billing_course_sync(db, exam, op_id)


def _wallet_blocks_scan(db, exam: Exam, session: ScanSession | None = None) -> str | None:
    """Balans kifayət etmirsə xəta mesajı, əks halda None."""
    course_id = _billing_course_for_session(db, exam, session)
    if course_id is None:
        return None
    price, _src = resolve_scan_price_cents_sync(db, billing_course_id=course_id, exam_id=exam.id)
    if price <= 0:
        return None
    if has_sufficient_balance_sync(db, course_id, price):
        return None
    return (
        f"Balans kifayət etmir — hər kart {cents_to_amount(price):.2f} AZN. "
        "Administrator kurs balansını artırana qədər skan dayandırılıb."
    )


def _debit_after_scan_result(db, exam: Exam, result: ScanResult, session: ScanSession | None = None) -> bool:
    """Uğurlu (ERROR olmayan) nəticə üçün debit. False = balans bitdi."""
    from app.models.entities import WalletTransaction, WalletTransactionType

    if result.status == ResultStatus.ERROR:
        return True
    if session is None:
        session = db.get(ScanSession, result.session_id)
    course_id = _billing_course_for_session(db, exam, session)
    if course_id is None:
        return True
    price, src = resolve_scan_price_cents_sync(db, billing_course_id=course_id, exam_id=exam.id)
    if price <= 0:
        return True
    already = db.scalar(
        select(func.count())
        .select_from(WalletTransaction)
        .where(
            WalletTransaction.course_id == course_id,
            WalletTransaction.ref_type == "scan_result",
            WalletTransaction.ref_id == result.id,
            WalletTransaction.tx_type == WalletTransactionType.SCAN_DEBIT.value,
        )
    )
    if int(already or 0) > 0:
        return True
    tx = debit_scan_sheet_sync(
        db,
        course_id=course_id,
        scan_result_id=result.id,
        amount_cents=price,
        note=f"Cavab kartı yoxlaması — imtahan #{exam.id} ({src})",
    )
    return tx is not None


def _persist_result(
    session_id: int,
    exam_id: int,
    image_bytes: bytes,
    logical_path: str,
    *,
    face2_bytes: bytes | None = None,
) -> None:
    with SyncSessionLocal() as db:
        exam = db.get(Exam, exam_id)
        if exam is None:
            return
        sess_for_bill = db.get(ScanSession, session_id)
        block_msg = _wallet_blocks_scan(db, exam, sess_for_bill)
        if block_msg:
            _persist_notice_result(
                session_id,
                exam_id,
                logical_path,
                block_msg,
                status=ResultStatus.ERROR,
            )
            sess = db.get(ScanSession, session_id)
            if sess and sess.status == SessionStatus.PROCESSING:
                sess.status = SessionStatus.ERROR
                sess.finished_at = datetime.utcnow()
                db.commit()
            return
        keys = list(
            db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
            ).all()
        )
        max_pts = sum(float(k.points) for k in keys) if keys else 0.0

        image_bytes = _normalize_image_bytes_for_omr(image_bytes)
        qr_meta = qr_meta_from_service_response(_read_qr_from_omr_service(image_bytes))
        qr_format = qr_meta.get("format")
        qr_exam_id = qr_meta.get("exam_id")
        stock_row: AnswerSheetStock | None = None
        variant_cfg: dict[str, Any] | None = None
        sheet_row: AnswerSheetTemplate | None = None
        su_pre: str | None = None
        qr_fallback = False
        from app.services.card_registry import card_mismatch, ticket_card_sync
        from app.services.course_sale_access import sale_access_sync, ticket_holders_q

        ticket_card = ticket_card_sync(db, exam.id, str(qr_meta["sheet_uuid"])) if qr_meta.get("sheet_uuid") else None
        scan_cid = _billing_course_for_session(db, exam, sess_for_bill) if exam.course_id is None else None
        sale = sale_access_sync(db, exam, scan_cid) if scan_cid is not None else None
        need_ticket = sale is not None and sale.ticket_required

        if ticket_card is not None:
            t_cfg, t_order, t_cid = ticket_card
            if scan_cid is not None and t_cid != scan_cid:
                _persist_notice_result(session_id, exam_id, logical_path, "Bu cavab kartı başqa kursun biletinə aiddir")
                return
            if need_ticket and getattr(t_order.status, "value", t_order.status) != "confirmed":
                _persist_notice_result(session_id, exam_id, logical_path, "Bu kartın bileti təsdiqlənməyib və ya ləğv olunub")
                return
            variant_cfg = t_cfg
            su_pre = str(qr_meta["sheet_uuid"])
        elif qr_format == "omr:v2":
            stock_uuid = qr_meta.get("stock_uuid") or qr_meta.get("sheet_uuid")
            if not stock_uuid:
                _persist_notice_result(
                    session_id,
                    exam_id,
                    logical_path,
                    "Stok kart QR formatı etibarsızdır",
                    status=ResultStatus.MANUAL_REVIEW,
                )
                return
            stock_row, variant_cfg = _stock_row_for_uuid(db, str(stock_uuid))
            if stock_row is None:
                _persist_notice_result(
                    session_id,
                    exam_id,
                    logical_path,
                    f"Naməlum stok kart (stock_uuid={stock_uuid})",
                )
                return
            # Stok kart imtahana əvvəlcədən bağlanmır — QR şablonu, yoxlama isə seçilmiş imtahan açarıdır.
            su_pre = str(stock_uuid) if variant_cfg else stock_row.stock_uuid
            if getattr(exam, "stock_sheet_id", None) != stock_row.id:
                why = card_mismatch(exam, dict(variant_cfg or stock_row.template_config or {}))
                if why:
                    _persist_notice_result(
                        session_id, exam_id, logical_path,
                        f"Cavab kartı seçilmiş imtahana uyğun deyil: {why}. Düzgün imtahanı seçin.",
                    )
                    return
        elif qr_exam_id is not None:
            try:
                if int(qr_exam_id) != int(exam.id):
                    _persist_notice_result(
                        session_id,
                        exam_id,
                        logical_path,
                        "Vərəq başqa imtahana aiddir (QR exam_id uyğunsuzluğu)",
                        status=ResultStatus.MANUAL_REVIEW,
                    )
                    return
            except (TypeError, ValueError):
                _persist_notice_result(
                    session_id,
                    exam_id,
                    logical_path,
                    "QR exam_id formatı etibarsızdır",
                    status=ResultStatus.MANUAL_REVIEW,
                )
                return

            su_pre = qr_meta.get("sheet_uuid")
            if su_pre:
                sheet_row = db.scalar(
                    select(AnswerSheetTemplate).where(
                        AnswerSheetTemplate.exam_id == exam.id,
                        AnswerSheetTemplate.sheet_uuid == str(su_pre),
                        AnswerSheetTemplate.is_draft.is_(False),
                    )
                )
                if sheet_row is None:
                    _persist_notice_result(
                        session_id,
                        exam_id,
                        logical_path,
                        f"Naməlum vərəq (sheet_uuid={su_pre}) — şablon tapılmadı",
                    )
                    return
        else:
            linked_stock_id = getattr(exam, "stock_sheet_id", None)
            confirmed_count = int(
                db.scalar(
                    select(func.count())
                    .select_from(AnswerSheetTemplate)
                    .where(
                        AnswerSheetTemplate.exam_id == exam.id,
                        AnswerSheetTemplate.is_draft.is_(False),
                    )
                )
                or 0
            )
            if linked_stock_id:
                if confirmed_count > 0:
                    _persist_notice_result(
                        session_id,
                        exam_id,
                        logical_path,
                        "QR oxunmadı — imtahanda həm stok, həm xüsusi kart var; QR görünən tam səhifə yükləyin.",
                        status=ResultStatus.MANUAL_REVIEW,
                    )
                    return
                stock_row = db.get(AnswerSheetStock, int(linked_stock_id))
                if stock_row is None or not stock_row.is_active or not stock_row.pdf_path:
                    _persist_notice_result(
                        session_id,
                        exam_id,
                        logical_path,
                        "Stok kart tapılmadı və ya aktiv deyil",
                    )
                    return
                su_pre = stock_row.stock_uuid
                qr_fallback = True
            else:
                sheet_row = _latest_confirmed_sheet_row(db, exam.id)
                if sheet_row is None:
                    _persist_notice_result(
                        session_id,
                        exam_id,
                        logical_path,
                        "QR oxunmadı — təsdiqlənmiş cavab kartı yoxdur. İmtahanda kartı PDF endirib çap/skan edin.",
                    )
                    return
                if confirmed_count > 1:
                    _persist_notice_result(
                        session_id,
                        exam_id,
                        logical_path,
                        "QR oxunmadı — imtahanda bir neçə cavab kartı variantı var; düzgün açarı seçmək mümkün deyil. "
                        "QR görünən tam səhifə skan yükləyin.",
                        status=ResultStatus.MANUAL_REVIEW,
                    )
                    return
                qr_fallback = True
                su_pre = sheet_row.sheet_uuid

        if ticket_card is not None:
            active_tpl_cfg = dict(variant_cfg or {})
            omr_tmpl = _omr_template_from_sheet_cfg(active_tpl_cfg)
        elif stock_row is not None:
            active_tpl_cfg = dict(variant_cfg or stock_row.template_config or {})
            omr_tmpl = _omr_template_from_sheet_cfg(active_tpl_cfg)
        else:
            omr_tmpl = _template_for_sheet_row(sheet_row, db, exam)
            active_tpl_cfg = dict(sheet_row.template_config) if sheet_row and sheet_row.template_config else {}

        student_id: int | None = None
        breakdown: dict[str, Any] = {}
        essay_crop_paths: dict[str, str] | None = None

        try:
            tpl_cfg_probe = active_tpl_cfg
            use_a3_fold = bool(
                omr_tmpl.get("a3_duplex_fold")
                or is_a3_duplex_fold(tpl_cfg_probe)
            )
            if use_a3_fold:
                if face2_bytes is not None:
                    # face1 = image_bytes (üz 1), face2 = arxa
                    face1_b = image_bytes
                    # Əgər tək fayl üz2 ipucu ilə gəlibsə, yalnız o üz
                    fh = _face_hint_from_filename(logical_path)
                    if fh == 2 and face2_bytes is None:
                        answers, conf_fold, detail_fold = _run_a3_fold_face_omr(
                            image_bytes,
                            omr_tmpl,
                            face=2,
                            sheet_uuid_hint=str(su_pre) if su_pre else None,
                            exam_id_hint=int(exam.id),
                        )
                    else:
                        answers, conf_fold, detail_fold = _run_a3_fold_both_faces_omr(
                            face1_b,
                            face2_bytes,
                            omr_tmpl,
                            sheet_uuid_hint=str(su_pre) if su_pre else None,
                            exam_id_hint=int(exam.id),
                        )
                else:
                    face = _face_hint_from_filename(logical_path) or 1
                    answers, conf_fold, detail_fold = _run_a3_fold_face_omr(
                        image_bytes,
                        omr_tmpl,
                        face=face,
                        sheet_uuid_hint=str(su_pre) if su_pre else None,
                        exam_id_hint=int(exam.id),
                    )
                omr_status = "ok"
                detail_l = (detail_fold or "").lower()
                if "şablon yoxdur" in detail_l or detail_l.startswith("p") and ":error" in detail_l.replace(" ", ""):
                    omr_status = "error"
                if any(x in detail_l for x in ("omr emal", "traceback", "exception")):
                    omr_status = "error"
                omr = {
                    "answers": answers,
                    "confidence": conf_fold,
                    "status": omr_status,
                    "detail": detail_fold,
                    "sheet_uuid": su_pre,
                }
            elif is_a4_duplex(tpl_cfg_probe) and face2_bytes is not None:
                # İkiüzlü A4/A3L: hər üz ayrı OMR, cavablar birləşir
                omr1 = _call_omr(
                    image_bytes,
                    omr_tmpl,
                    skip_qr=True,
                    sheet_uuid_hint=str(su_pre) if su_pre else None,
                    exam_id_hint=int(exam.id),
                )
                omr2 = _call_omr(
                    face2_bytes,
                    omr_tmpl,
                    skip_qr=True,
                    sheet_uuid_hint=str(su_pre) if su_pre else None,
                    exam_id_hint=int(exam.id),
                )
                a1 = omr1.get("answers") if isinstance(omr1.get("answers"), dict) else {}
                a2 = omr2.get("answers") if isinstance(omr2.get("answers"), dict) else {}
                merged_ans = {**a1, **a2}
                codes: list[str] = []
                for src in (omr1, omr2):
                    raw = src.get("review_codes")
                    if isinstance(raw, list):
                        codes.extend(str(c) for c in raw if c)
                conf = min(float(omr1.get("confidence") or 0), float(omr2.get("confidence") or 0))
                st_omr = "ok"
                if omr1.get("status") == "error" or omr2.get("status") == "error":
                    st_omr = "error"
                elif omr1.get("status") == "manual_review" or omr2.get("status") == "manual_review":
                    st_omr = "manual_review"
                detail_bits = [str(x) for x in (omr1.get("detail"), omr2.get("detail")) if x]
                omr = {
                    "answers": merged_ans,
                    "confidence": conf,
                    "status": st_omr,
                    "detail": "; ".join(detail_bits),
                    "review_codes": list(dict.fromkeys(codes)),
                    "sheet_uuid": omr1.get("sheet_uuid") or omr2.get("sheet_uuid") or su_pre,
                    "multi_marked": int(omr1.get("multi_marked") or 0)
                    + int(omr2.get("multi_marked") or 0),
                }
            else:
                # Worker artıq /qr çağırıb — OMR-də təkrar QR skanını keç
                omr = _call_omr(
                    image_bytes,
                    omr_tmpl,
                    skip_qr=True,
                    sheet_uuid_hint=str(su_pre) if su_pre else None,
                    exam_id_hint=int(exam.id),
                )
            answers = omr.get("answers") or {}
            if not isinstance(answers, dict):
                answers = {}

            # Grid-in sütunlarını Q{n} çoxsimvollu cavaba birləşdir
            tpl_cfg_early = active_tpl_cfg
            answers = compose_grid_in_from_detected(answers, tpl_cfg_early)

            # QR kodu ilə müəyyən edilmiş sheet_uuid metadata kimi əlavə et
            sheet_uuid_detected = omr.get("sheet_uuid") or su_pre
            if sheet_uuid_detected:
                answers["__sheet_uuid__"] = sheet_uuid_detected
            qr_txt = qr_meta.get("qr_raw") if isinstance(qr_meta.get("qr_raw"), str) else None
            if qr_txt and str(qr_txt).strip():
                answers["__qr_raw__"] = str(qr_txt).strip()

            sheet_key = active_tpl_cfg.get("sheet_answer_key")
            if not sheet_key and sheet_row and sheet_uuid_detected:
                row2 = db.scalar(
                    select(AnswerSheetTemplate).where(
                        AnswerSheetTemplate.exam_id == exam.id,
                        AnswerSheetTemplate.sheet_uuid == str(sheet_uuid_detected),
                        AnswerSheetTemplate.is_draft.is_(False),
                    )
                )
                if row2 and row2.template_config:
                    sheet_key = row2.template_config.get("sheet_answer_key")

            q_rows = list(
                db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index)).all()
            )
            tpl_src = sheet_row
            if not tpl_src and sheet_uuid_detected:
                tpl_src = db.scalar(
                    select(AnswerSheetTemplate).where(
                        AnswerSheetTemplate.exam_id == exam.id,
                        AnswerSheetTemplate.sheet_uuid == str(sheet_uuid_detected),
                        AnswerSheetTemplate.is_draft.is_(False),
                    )
                )
            tpl_cfg = dict(tpl_src.template_config) if tpl_src and tpl_src.template_config else None
            if not tpl_cfg and active_tpl_cfg:
                tpl_cfg = dict(active_tpl_cfg)

            essay_qnums = essay_question_numbers_for_scan(q_rows, tpl_cfg)
            essay_max = {
                int(q.order_index): float(q.points or 1.0) for q in q_rows if int(q.order_index) in essay_qnums
            }
            for k in keys:
                qn = int(k.question_number)
                if qn in essay_qnums and qn not in essay_max:
                    essay_max[qn] = float(k.points or 1.0)

            keys_for_score, scored_variant, variant_err = _keys_for_detected(exam, keys, answers)
            if scored_variant:
                answers["__booklet_variant__"] = scored_variant

            score, max_score, breakdown = score_exam(
                answers,
                keys_for_score,
                exam,
                sheet_answer_key=sheet_key if isinstance(sheet_key, dict) else None,
                essay_question_numbers=essay_qnums,
                essay_max_points=essay_max,
                question_types=question_types_from_questions(q_rows),
            )
            sess_bill = db.get(ScanSession, session_id)
            bill_cid = _billing_course_for_session(db, exam, sess_bill)
            target_cids = [
                int(x)
                for x in db.scalars(
                    select(ScanSessionCourse.course_id).where(ScanSessionCourse.scan_session_id == session_id)
                ).all()
            ]
            student_id, st_reason = resolve_student_id_from_scan(
                db, exam, answers, tpl_cfg, billing_course_id=bill_cid, target_course_ids=target_cids or None
            )
            if ticket_card is not None and ticket_card[1].student_id:
                student_id, st_reason = int(ticket_card[1].student_id), None
            if student_id:
                ov = key_overrides_for_result_sync(db, exam.id, student_id)
                if ov:
                    score, max_score, breakdown = score_exam(
                        answers,
                        keys_for_score,
                        exam,
                        sheet_answer_key=sheet_key if isinstance(sheet_key, dict) else None,
                        essay_question_numbers=essay_qnums,
                        essay_max_points=essay_max,
                        question_types=question_types_from_questions(q_rows),
                        key_overrides=ov,
                    )
            if need_ticket and omr.get("status") != "error":
                if student_id is None or int(student_id) not in set(db.scalars(ticket_holders_q(exam.id, scan_cid)).all()):
                    _persist_notice_result(
                        session_id, exam_id, logical_path,
                        "Bilet tapılmadı: biletə görə satışda yalnız bu imtahana bilet almış şagirdin kartı yoxlanılır. "
                        "Şagirdin adına çıxarılmış kartı istifadə edin.",
                    )
                    return
            conf = float(omr.get("confidence") or 0.0)
            st = ResultStatus.OK
            err = None
            q_count = int(exam.question_count or 0)
            blank_ratio = _mcq_blank_ratio(answers if isinstance(answers, dict) else {}, q_count)
            omr_detail_s = str(omr.get("detail") or "")
            review_codes: list[str] = []
            raw_codes = omr.get("review_codes")
            if isinstance(raw_codes, list):
                review_codes = [str(c) for c in raw_codes if c]
            if omr.get("status") == "error":
                st = ResultStatus.ERROR
                omr_detail = str(omr.get("detail") or omr.get("error") or "OMR emal uğursuz")
                err = f"OMR emal xətası — {omr_detail[:900]}"
                if "markers_not_found" not in review_codes:
                    review_codes.append("markers_not_found")
            elif conf < settings.omr_confidence_threshold or omr.get("status") == "manual_review":
                st = ResultStatus.MANUAL_REVIEW
                if omr_detail_s == "omrchecker_alignment_failed":
                    err = _append_err(err, "Marker / hizalama — tam səhifə skan edin")
                    if "alignment_failed" not in review_codes:
                        review_codes.append("alignment_failed")
                elif omr_detail_s == "omrchecker_multi_marked" or int(omr.get("multi_marked") or 0) > 0:
                    err = _append_err(err, "Çoxlu işarə — yoxlayın")
                    if "multi_marked" not in review_codes:
                        review_codes.append("multi_marked")
                elif "low_confidence" not in review_codes:
                    review_codes.append("low_confidence")
            if essay_qnums and (breakdown or {}).get("pending_manual_count", 0) > 0 and st != ResultStatus.ERROR:
                st = ResultStatus.MANUAL_REVIEW
                err = _append_err(err, "Açıq cavab — AI/müəllim")
                if "open_answers_pending" not in review_codes:
                    review_codes.append("open_answers_pending")

            if variant_err and st != ResultStatus.ERROR:
                st = ResultStatus.MANUAL_REVIEW
                err = _append_err(err, variant_err)
                if "variant_ambiguous" not in review_codes:
                    review_codes.append("variant_ambiguous")
            doubtful_qs = [int(x) for x in (omr.get("doubtful_questions") or []) if str(x).isdigit()]
            if isinstance(breakdown, dict):
                breakdown = {**breakdown, "review_codes": review_codes}
                if doubtful_qs:
                    breakdown["doubtful_questions"] = doubtful_qs
            elif review_codes or doubtful_qs:
                breakdown = {"review_codes": review_codes}
                if doubtful_qs:
                    breakdown["doubtful_questions"] = doubtful_qs

            # Essay crop-lar (open_blocks; A4 duplex üz1/üz2 səhifə filtrli)
            essay_crop_paths: dict[str, str] | None = None
            if tpl_cfg and essay_qnums:
                try:
                    storage = StorageService()
                    bucket = settings.minio_bucket_uploads
                    essay_crop_paths = {}
                    duplex = is_a4_duplex(tpl_cfg)
                    if use_a3_fold and face2_bytes is not None:
                        for face_n, face_b in ((1, image_bytes), (2, face2_bytes)):
                            crops = crop_essay_regions_for_scan(face_b, tpl_cfg, face=face_n)
                            for qn_s, jpeg in (crops or {}).items():
                                key = f"{logical_path.rsplit('/', 1)[0]}/essay_q{qn_s}_{uuid.uuid4().hex[:8]}.jpg"
                                storage.upload_bytes(bucket, key, jpeg, "image/jpeg")
                                essay_crop_paths[qn_s] = key
                    elif duplex and face2_bytes is not None:
                        for face_b, page in ((image_bytes, 1), (face2_bytes, 2)):
                            crops = crop_essay_regions_from_image(
                                face_b, tpl_cfg, page_filter=page
                            )
                            for qn_s, jpeg in (crops or {}).items():
                                key = f"{logical_path.rsplit('/', 1)[0]}/essay_q{qn_s}_{uuid.uuid4().hex[:8]}.jpg"
                                storage.upload_bytes(bucket, key, jpeg, "image/jpeg")
                                essay_crop_paths[qn_s] = key
                    else:
                        face_for_crop = (_face_hint_from_filename(logical_path) or 1) if use_a3_fold else None
                        page_hint = _face_hint_from_filename(logical_path) if duplex else None
                        if duplex and page_hint:
                            crops = crop_essay_regions_from_image(
                                image_bytes, tpl_cfg, page_filter=int(page_hint)
                            )
                        else:
                            crops = crop_essay_regions_for_scan(
                                image_bytes,
                                tpl_cfg,
                                face=face_for_crop,
                            )
                        if crops:
                            for qn_s, jpeg in crops.items():
                                key = f"{logical_path.rsplit('/', 1)[0]}/essay_q{qn_s}_{uuid.uuid4().hex[:8]}.jpg"
                                storage.upload_bytes(bucket, key, jpeg, "image/jpeg")
                                essay_crop_paths[qn_s] = key
                    if not essay_crop_paths:
                        essay_crop_paths = None
                except Exception:
                    essay_crop_paths = None
            filled_n = 0
            if isinstance(answers, dict) and q_count > 0:
                filled_n = sum(
                    1
                    for i in range(1, q_count + 1)
                    if str(answers.get(f"Q{i}") or answers.get(f"q{i}") or "").strip()
                )
            # Yalnız heç bir cavab oxunmayıbsa boş kart sayılır. Az işarə (məs. 6/70) xəta deyil.
            if filled_n <= 0 and blank_ratio >= 0.9 and q_count > 0 and st != ResultStatus.ERROR:
                st = ResultStatus.MANUAL_REVIEW
                if "blank_sheet" not in review_codes:
                    review_codes.append("blank_sheet")
                if omr_detail_s == "omrchecker_alignment_failed":
                    err = _append_err(err, "Cavablar oxunmadı — yenidən skan")
                else:
                    err = _append_err(err, "Cavablar oxunmadı — kart boş/oxunmayıb")
                if isinstance(breakdown, dict):
                    breakdown = {**breakdown, "review_codes": review_codes}
            if template_expects_student_code(tpl_cfg) and student_id is None and st != ResultStatus.ERROR:
                st = ResultStatus.MANUAL_REVIEW
                err = _append_err(err, _student_missing_hint(answers if isinstance(answers, dict) else {}, st_reason))
            session_notice = _card_session_mismatch_notice(db, exam, qr_meta.get("session_id"))
            if session_notice:
                err = _append_err(err, session_notice)
            if qr_fallback:
                # Uğurlu oxunuşda yalnız yumşaq qeyd — statusu “OK”dan zorla düşürmə
                err = _append_err(err, QR_FALLBACK_NOTICE)
                if st == ResultStatus.OK and blank_ratio >= 0.5:
                    st = ResultStatus.MANUAL_REVIEW
        except Exception as e:  # noqa: BLE001
            answers = {}
            score, max_score, breakdown = 0.0, max_pts, {}
            st = ResultStatus.ERROR
            err = str(e)[:1024]
            student_id = None
            essay_crop_paths = None
        row = ScanResult(
            session_id=session_id,
            student_id=student_id,
            image_path=logical_path,
            detected_answers=answers if isinstance(answers, dict) else {},
            score=score,
            max_score=max_score,
            score_breakdown=breakdown if isinstance(breakdown, dict) and breakdown else None,
            status=st,
            error_message=err,
            processed_at=datetime.utcnow(),
            essay_crops=essay_crop_paths,
        )
        db.add(row)
        db.flush()
        if st != ResultStatus.ERROR:
            ok = _debit_after_scan_result(db, exam, row, db.get(ScanSession, session_id))
            if not ok:
                row.status = ResultStatus.ERROR
                row.error_message = _append_err(
                    row.error_message,
                    "Balans kifayət etmir — kart emal edildi, lakin ödəniş tutulmadı; skan dayandırıldı",
                )
                sess = db.get(ScanSession, session_id)
                if sess and sess.status == SessionStatus.PROCESSING:
                    sess.status = SessionStatus.ERROR
                    sess.finished_at = datetime.utcnow()
            elif student_id and exam is not None:
                try:
                    from app.services.bonus_awards_sync import evaluate_automatic_bonuses_sync

                    evaluate_automatic_bonuses_sync(
                        db, student_id=int(student_id), exam=exam, scan_result=row
                    )
                except Exception:
                    pass
        db.commit()
        if st != ResultStatus.ERROR and essay_crop_paths and exam is not None:
            try:
                from app.services.essay_ai_grading import run_paper_essay_ai_sync

                run_paper_essay_ai_sync(int(row.id), int(exam.id))
            except Exception:
                pass


def _persist_zip_error(session_id: int, exam_id: int, logical_path: str, message: str) -> None:
    with SyncSessionLocal() as db:
        exam = db.get(Exam, exam_id)
        keys = (
            list(
                db.scalars(
                    select(AnswerKey).where(AnswerKey.exam_id == exam_id).order_by(AnswerKey.question_number)
                ).all()
            )
            if exam
            else []
        )
        max_pts = sum(float(k.points) for k in keys) if keys else 0.0
        db.add(
            ScanResult(
                session_id=session_id,
                image_path=logical_path,
                detected_answers={},
                score=0.0,
                max_score=max_pts,
                status=ResultStatus.ERROR,
                error_message=message[:1024],
                processed_at=datetime.utcnow(),
            )
        )
        db.commit()


def _save_work_image(storage: StorageService, bucket: str, session_id: int, image_bytes: bytes) -> str:
    key = f"scans/{session_id}/work/{uuid.uuid4().hex}.jpg"
    storage.upload_bytes(bucket, key, image_bytes, "image/jpeg")
    return key


def _bump_session_processed(session_id: int) -> int:
    """processed_images += 1 (atomik) — fan-out sheet task-larından."""
    with SyncSessionLocal() as db:
        s = db.get(ScanSession, session_id)
        if s is None:
            return 0
        s.processed_images = int(s.processed_images or 0) + 1
        n = int(s.processed_images)
        db.commit()
        return n


def _finalize_scan_session(session_id: int, lock_token: str | None) -> dict[str, Any]:
    snapshot = pop_session_correction_snapshot(session_id)
    essay_snap = pop_session_essay_snapshot(session_id)
    _reapply_session_corrections(session_id, snapshot)
    _reapply_session_essay_grades(session_id, essay_snap)
    _flag_duplicate_student_results(session_id)
    with SyncSessionLocal() as db:
        s = db.get(ScanSession, session_id)
        processed = 0
        if s:
            processed = int(s.processed_images or 0)
            s.status = SessionStatus.DONE
            s.finished_at = datetime.utcnow()
            db.commit()
    requeue = pop_scan_session_reprocess_pending(session_id)
    release_scan_session_lock(session_id, lock_token)
    clear_session_finalize_claim(session_id)
    if requeue:
        process_scan_session.delay(session_id)
        return {"session_id": session_id, "processed": processed, "requeued": True}
    try:
        from app.services.notify import enqueue_session_results_ready

        enqueue_session_results_ready(session_id)
    except Exception:  # noqa: BLE001
        pass
    return {"session_id": session_id, "processed": processed, "done": True}


@celery_app.task(
    bind=True,
    name="scan.process_sheet",
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
)
def process_scan_sheet(
    self,
    session_id: int,
    exam_id: int,
    storage_key: str,
    logical_path: str,
    lock_token: str | None = None,
    face2_storage_key: str | None = None,
) -> dict[str, Any]:
    """Bir cavab kartı — paralel fan-out üçün. A3 fold: face2_storage_key opsional."""
    storage = StorageService()
    bucket = settings.minio_bucket_uploads
    extend_scan_session_lock(session_id, lock_token)

    def _complete() -> None:
        _bump_session_processed(session_id)
        left = decr_session_sheet_pending(session_id)
        # Yalnız 1→0 keçidində və SETNX claim alan worker finalize edir
        if left == 0 and try_claim_session_finalize(session_id):
            _finalize_scan_session(session_id, lock_token)

    try:
        image_bytes = storage.get_bytes(bucket, storage_key)
        face2_bytes = None
        if face2_storage_key:
            try:
                face2_bytes = storage.get_bytes(bucket, face2_storage_key)
            except Exception:  # noqa: BLE001
                face2_bytes = None
        _persist_result(
            session_id,
            exam_id,
            image_bytes,
            logical_path,
            face2_bytes=face2_bytes,
        )
        _complete()
        return {"session_id": session_id, "logical_path": logical_path}
    except httpx.HTTPError as e:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e)
        _persist_notice_result(
            session_id,
            exam_id,
            logical_path,
            f"OMR/HTTP xətası: {str(e)[:400]}",
            status=ResultStatus.ERROR,
        )
        _complete()
        return {"session_id": session_id, "logical_path": logical_path, "error": True}
    except Exception as e:  # noqa: BLE001
        _persist_notice_result(
            session_id,
            exam_id,
            logical_path,
            f"Emal xətası: {str(e)[:400]}",
            status=ResultStatus.ERROR,
        )
        _complete()
        return {"session_id": session_id, "logical_path": logical_path, "error": True}


@celery_app.task(
    bind=True,
    name="scan.process_session",
    max_retries=2,
    autoretry_for=(httpx.HTTPError,),
    retry_backoff=True,
    retry_backoff_max=120,
)
def process_scan_session(self, session_id: int) -> dict[str, Any]:
    lock_token = acquire_scan_session_lock(session_id)
    if lock_token is None:
        with SyncSessionLocal() as db:
            sess = db.get(ScanSession, session_id)
            stale_processing = (
                sess is not None
                and sess.status == SessionStatus.PROCESSING
                and not is_scan_session_locked(session_id)
            )
        if stale_processing:
            recover_stale_session_pending(session_id)
            lock_token = force_acquire_scan_session_lock(session_id)
        else:
            mark_scan_session_reprocess_pending(session_id)
            return {"error": "session already processing", "session_id": session_id, "requeue": True}

    storage = StorageService()
    bucket = settings.minio_bucket_uploads
    storage.ensure_bucket(bucket)
    queued_async = False

    try:
        with SyncSessionLocal() as db:
            sess = db.get(ScanSession, session_id)
            if sess is None:
                return {"error": "session not found"}
            exam_id = sess.exam_id
            correction_snapshot = _snapshot_session_corrections(db, session_id)
            essay_snapshot = _snapshot_session_essay_grades(db, session_id)
            subq = select(ScanResult.id).where(ScanResult.session_id == session_id)
            db.execute(delete(ManualCorrection).where(ManualCorrection.scan_result_id.in_(subq)))
            db.execute(delete(ScanResult).where(ScanResult.session_id == session_id))
            sess.status = SessionStatus.PROCESSING
            sess.processed_images = 0
            sess.finished_at = None
            db.commit()

            exam = db.get(Exam, exam_id)
            if exam is None:
                with SyncSessionLocal() as db_err:
                    s = db_err.get(ScanSession, session_id)
                    if s:
                        s.status = SessionStatus.ERROR
                        db_err.commit()
                return {"error": "exam not found"}

        store_session_correction_snapshot(session_id, correction_snapshot)
        store_session_essay_snapshot(session_id, essay_snapshot)

        prefix = f"scans/{session_id}/"
        try:
            names = storage.list_object_names(bucket, prefix)
        except Exception as e:  # noqa: BLE001
            with SyncSessionLocal() as db2:
                s = db2.get(ScanSession, session_id)
                if s:
                    s.status = SessionStatus.ERROR
                    db2.commit()
            return {"error": str(e)}

        # Köhnə work/ fayllarını siyahıdan çıxar (yenidən emal)
        names = [n for n in names if "/work/" not in n.replace("\\", "/")]

        collected: list[tuple[str, bytes]] = []
        inline_errors = 0
        for name in sorted(names, key=_natural_sort_key):
            if name.endswith("/"):
                continue
            lower = name.lower()
            try:
                data = storage.get_bytes(bucket, name)
            except Exception as e:  # noqa: BLE001
                _persist_notice_result(
                    session_id,
                    exam_id,
                    name,
                    f"Fayl oxunmadı: {str(e)[:200]}",
                    status=ResultStatus.ERROR,
                )
                inline_errors += 1
                continue
            if lower.endswith(".zip"):
                try:
                    items = _iter_zip_images(data)
                except ValueError as e:
                    _persist_zip_error(session_id, exam_id, f"{name}:zip", str(e))
                    inline_errors += 1
                    continue
                for fname, img in items:
                    collected.append((f"{name}:{fname}", img))
            elif lower.endswith(_IMAGE_EXT):
                collected.append((name, data))

        with SyncSessionLocal() as db:
            default_tpl_cfg = _latest_template_config_for_exam(db, exam_id)

        a3_fold_mode = is_a3_duplex_fold(default_tpl_cfg or {})
        a4_duplex_mode = is_a4_duplex(default_tpl_cfg or {})
        if len(collected) >= 2:
            with SyncSessionLocal() as db:
                first_cfg, _ = _resolve_image_template_config(
                    db, exam_id, collected[0][1], default_tpl_cfg
                )
                a3_fold_mode = a3_fold_mode or is_a3_duplex_fold(first_cfg or {})
                a4_duplex_mode = a4_duplex_mode or is_a4_duplex(first_cfg or {})
                two_page_stitched = (
                    not a3_fold_mode
                    and not a4_duplex_mode
                    and first_cfg.get("single_page_layout") is False
                    and bool(first_cfg.get("omr_two_page_stitched"))
                )
        else:
            two_page_stitched = False

        # (storage_key, logical_path, face2_storage_key|None)
        jobs: list[tuple[str, str, str | None]] = []

        if a3_fold_mode or a4_duplex_mode:
            a3_pairs = _pair_collected_for_a3_fold(collected)
            for f1_name, f1_b, f2_name, f2_b in a3_pairs:
                extend_scan_session_lock(session_id, lock_token)
                if f1_name.startswith("scans/") and ":" not in f1_name and f1_name.lower().endswith(_IMAGE_EXT):
                    key1 = f1_name
                else:
                    key1 = _save_work_image(storage, bucket, session_id, f1_b)
                key2 = None
                if f2_name and f2_b:
                    if f2_name.startswith("scans/") and ":" not in f2_name and f2_name.lower().endswith(_IMAGE_EXT):
                        key2 = f2_name
                    else:
                        key2 = _save_work_image(storage, bucket, session_id, f2_b)
                jobs.append((key1, f1_name, key2))
        elif two_page_stitched:
            stitch_pairs = _pair_collected_for_stitch(collected)
            for top_name, top_b, bot_name, bot_b in stitch_pairs:
                extend_scan_session_lock(session_id, lock_token)
                if bot_name and bot_b:
                    merged = _stitch_images_vertical(top_b, bot_b)
                    storage_key = _save_stitched_image(storage, bucket, session_id, merged)
                    jobs.append((storage_key, storage_key, None))
                elif top_name.startswith("scans/") and ":" not in top_name:
                    jobs.append((top_name, top_name, None))
                else:
                    key = _save_work_image(storage, bucket, session_id, top_b)
                    jobs.append((key, top_name, None))
        else:
            with SyncSessionLocal() as db:
                for fname, img in collected:
                    extend_scan_session_lock(session_id, lock_token)
                    cfg, tpl_err = _resolve_image_template_config(db, exam_id, img, default_tpl_cfg)
                    if tpl_err:
                        _persist_notice_result(session_id, exam_id, fname, tpl_err)
                        inline_errors += 1
                        continue
                    if not _scan_image_allowed_for_template(fname, cfg):
                        _persist_notice_result(
                            session_id,
                            exam_id,
                            fname,
                            "İki səhifəli kart: 1-ci səhifə skan edilmir (yalnız MCQ səhifəsi gözlənilir)",
                        )
                        inline_errors += 1
                        continue
                    if fname.startswith("scans/") and ":" not in fname and fname.lower().endswith(_IMAGE_EXT):
                        jobs.append((fname, fname, None))
                    else:
                        key = _save_work_image(storage, bucket, session_id, img)
                        jobs.append((key, fname, None))

        # Fan-out öncəsi: kurs balansı bütün kartlar üçün kifayət etməlidir
        with SyncSessionLocal() as db:
            exam_row = db.get(Exam, exam_id)
            sess_row = db.get(ScanSession, session_id)
            bill_cid = _billing_course_for_session(db, exam_row, sess_row) if exam_row else None
            if exam_row and bill_cid is not None and jobs:
                price, _src = resolve_scan_price_cents_sync(
                    db, billing_course_id=bill_cid, exam_id=exam_row.id
                )
                needed = price * len(jobs)
                if price > 0 and not has_sufficient_balance_sync(db, bill_cid, needed):
                    for _sk, logical, _f2 in jobs:
                        _persist_notice_result(
                            session_id,
                            exam_id,
                            logical,
                            (
                                f"Balans kifayət etmir — {len(jobs)} kart × "
                                f"{cents_to_amount(price):.2f} AZN. Skan dayandırıldı."
                            ),
                            status=ResultStatus.ERROR,
                        )
                        inline_errors += 1
                    jobs = []
                    s = db.get(ScanSession, session_id)
                    if s:
                        s.status = SessionStatus.ERROR
                        s.finished_at = datetime.utcnow()
                        s.processed_images = inline_errors
                        db.commit()

        total = len(jobs) + inline_errors
        _sync_session_progress(
            session_id,
            inline_errors,
            status=SessionStatus.PROCESSING if jobs else SessionStatus.ERROR,
            total=total,
        )

        if not jobs:
            with SyncSessionLocal() as db:
                s = db.get(ScanSession, session_id)
                if s:
                    s.processed_images = inline_errors
                    if s.status == SessionStatus.PROCESSING:
                        s.status = SessionStatus.DONE
                    s.finished_at = datetime.utcnow()
                    db.commit()
            if pop_scan_session_reprocess_pending(session_id):
                process_scan_session.delay(session_id)
            return {"session_id": session_id, "processed": inline_errors, "queued": 0}

        set_session_sheet_pending(session_id, len(jobs))
        for storage_key, logical, face2_key in jobs:
            process_scan_sheet.delay(
                session_id, exam_id, storage_key, logical, lock_token, face2_key
            )
        queued_async = True
        return {"session_id": session_id, "queued": len(jobs), "inline_errors": inline_errors}
    except httpx.HTTPError:
        with SyncSessionLocal() as db_fail:
            s = db_fail.get(ScanSession, session_id)
            if s and s.status == SessionStatus.PROCESSING:
                s.status = SessionStatus.ERROR
                db_fail.commit()
        raise
    except Exception as e:  # noqa: BLE001
        with SyncSessionLocal() as db_fail:
            s = db_fail.get(ScanSession, session_id)
            if s:
                s.status = SessionStatus.ERROR
                db_fail.commit()
        return {"error": str(e)[:512], "session_id": session_id}
    finally:
        if not queued_async:
            release_scan_session_lock(session_id, lock_token)


@celery_app.task(name="scan.requeue_stuck_sessions")
def requeue_stuck_sessions() -> dict[str, Any]:
    """PROCESSING qalıb Redis kilidi düşmüş skan sessiyalarını yenidən növbəyə qoy."""
    from app.worker.scan_session_lock import is_scan_session_locked

    stuck_ids: list[int] = []
    with SyncSessionLocal() as db:
        rows = list(
            db.scalars(
                select(ScanSession.id).where(ScanSession.status == SessionStatus.PROCESSING)
            ).all()
        )
        stuck_ids = [int(i) for i in rows if not is_scan_session_locked(int(i))]
    requeued: list[int] = []
    for sid in stuck_ids:
        process_scan_session.delay(sid)
        requeued.append(sid)
    return {"requeued": requeued}
