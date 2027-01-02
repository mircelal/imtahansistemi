from datetime import datetime
from enum import Enum

from sqlalchemy import JSON, Boolean, DateTime, Enum as SqlEnum, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class UserRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    OPERATOR = "operator"
    TEACHER = "teacher"
    STUDENT = "student"


class SessionStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


class ResultStatus(str, Enum):
    OK = "ok"
    MANUAL_REVIEW = "manual_review"
    ERROR = "error"


class QuestionType(str, Enum):
    MCQ = "mcq"
    TF = "tf"
    GRID_IN = "grid_in"
    ESSAY = "essay"


class QuestionDifficulty(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class TicketOrderStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class ExamDeliveryMode(str, Enum):
    IN_PERSON = "in_person"
    ONLINE = "online"
    HYBRID = "hybrid"


class ExamAttemptStatus(str, Enum):
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    AUTO_SUBMITTED = "auto_submitted"


class OnlineEnrollmentStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class ExamCategory(str, Enum):
    """İmtahan növü — buraxılış, blok, sinif, qəbul və ya sərbəst."""

    BURAXILIS = "buraxilis"
    BLOK = "blok"
    SINIF = "sinif"
    QEBUL = "qebul"
    CUSTOM = "custom"


class WalletTransactionType(str, Enum):
    DEPOSIT = "deposit"
    TICKET_DEBIT = "ticket_debit"
    REFUND = "refund"
    ADJUSTMENT = "adjustment"
    SCAN_DEBIT = "scan_debit"
    # Kurs PDF kitabça satışı (v1 wallet)
    BOOKLET_DEBIT = "booklet_debit"
    BOOKLET_REFUND = "booklet_refund"


class BookletOrderStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class BookletPaymentMethod(str, Enum):
    WALLET = "wallet"
    FREE = "free"
    ADMIN_GRANT = "admin_grant"


class BonusRewardType(str, Enum):
    CERTIFICATE = "certificate"
    FREE_TICKET = "free_ticket"
    FREE_BOOK = "free_book"
    FREE_PDF = "free_pdf"
    PRIVILEGE = "privilege"
    OTHER = "other"


class BonusTriggerType(str, Enum):
    EXAM_SCORE = "exam_score"
    SUBJECT_SCORE = "subject_score"
    ATTEMPT_COUNT = "attempt_count"
    PERFORMANCE_BAND = "performance_band"


class BonusAwardSource(str, Enum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"


class BonusAwardStatus(str, Enum):
    AWARDED = "awarded"
    CLAIMED = "claimed"
    DELIVERED = "delivered"
    REVOKED = "revoked"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(SqlEnum(UserRole), index=True)
    fin_code: Mapped[str | None] = mapped_column(String(7), unique=True, nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preferred_region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    preferred_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    avatar_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bio: Mapped[str | None] = mapped_column(String(512), nullable=True)
    school_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grade_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    linked_student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"), nullable=True, unique=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Region(Base):
    __tablename__ = "regions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Area(Base):
    __tablename__ = "areas"
    __table_args__ = (UniqueConstraint("region_id", "slug", name="uq_areas_region_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    slug: Mapped[str] = mapped_column(String(64))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExamVenue(Base):
    __tablename__ = "exam_venues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(String(512), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)


class StudentDevice(Base):
    __tablename__ = "student_devices"
    __table_args__ = (UniqueConstraint("user_id", "push_token", name="uq_student_devices_user_token"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(16))
    push_token: Mapped[str] = mapped_column(String(512))
    app_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class SystemSetting(Base):
    """Açar-dəyər sistem parametrləri (məs. sistem adı, logo obyekti)."""

    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    logo_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    logo_content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Kitabça üzlüyünün A3 fonu (PNG/JPEG); boşdursa standart fon
    booklet_bg_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Admin icazələri: kurs öz imtahanını / yoxlamanı / dizaynı edə bilər
    can_create_own_exams: Mapped[bool] = mapped_column(Boolean, default=True)
    can_check_answers: Mapped[bool] = mapped_column(Boolean, default=True)
    can_design_sheets: Mapped[bool] = mapped_column(Boolean, default=True)
    # Menecer/operatora açıq menyu açarları (app.services.course_menu.MENU_KEYS)
    menu_permissions: Mapped[list] = mapped_column(JSON, default=list)
    # Boşdursa qlobal scan.price_per_sheet_cents; doludursa kursun öz tarifi (qəpik)
    scan_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Menecerin verə biləcəyi ödənişsiz bilet sayı. 0 = icazə yoxdur.
    free_ticket_quota: Mapped[int] = mapped_column(Integer, default=0)
    # Kitabça qeydiyyatı: named | anonymous — eyni anda yalnız biri
    booklet_mode: Mapped[str] = mapped_column(String(16), default="anonymous")
    booklet_unit_price: Mapped[float] = mapped_column(Float, default=0.0)
    address: Mapped[str | None] = mapped_column(String(512), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    map_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # N0: yerləşmə — mövcud kurslarda NULL; avtomatik təxmin yoxdur.
    region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Xəritədəki dəqiq yer; ikisi birlikdə dolu və ya boş olur
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)


class CourseOperator(Base):
    """Kurs meneceri/administrator tərəfindən təyin olunan operator — yalnız bu kurs üzrə icazələr."""

    __tablename__ = "course_operators"

    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    operator_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    menu_permissions: Mapped[list[str] | None] = mapped_column(JSON, nullable=True, default=None)


class CourseExamGrant(Base):
    """Admin platform imtahanı üçün kursa yoxlama icazəsi və fərdi tarif verir."""

    __tablename__ = "course_exam_grants"
    __table_args__ = (UniqueConstraint("course_id", "exam_id", name="uq_course_exam_grants_course_exam"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    can_check: Mapped[bool] = mapped_column(Boolean, default=False)
    scan_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CourseSheetAssignment(Base):
    """Admin kursa hazır cavab kartı (preset və ya stock) təyin edir — dizayn etmədən çap."""

    __tablename__ = "course_sheet_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    preset_id: Mapped[int | None] = mapped_column(
        ForeignKey("answer_sheet_layout_presets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    stock_id: Mapped[int | None] = mapped_column(
        ForeignKey("answer_sheet_stocks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    exam_id: Mapped[int | None] = mapped_column(
        ForeignKey("exams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CourseBookletEntry(Base):
    """Kurs kitabça qeydiyyatı — adlı və ya adsız (Student cədvəlinə qarışmır)."""

    __tablename__ = "course_booklet_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(16))  # named | anonymous
    grade_level: Mapped[int] = mapped_column(Integer, index=True)
    language_section: Mapped[str] = mapped_column(String(8), index=True)  # az | rus
    exam_type_slug: Mapped[str] = mapped_column(String(32), index=True)
    block_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    father_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    fin_code: Mapped[str | None] = mapped_column(String(7), nullable=True, index=True)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class BookletCatalogItem(Base):
    """Sessiya → imtahan növü → sinif → PDF kataloq indeksi (satış üçün)."""

    __tablename__ = "booklet_catalog_items"
    __table_args__ = (UniqueConstraint("exam_id", name="uq_booklet_catalog_items_exam_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"), index=True
    )
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    exam_type_slug: Mapped[str] = mapped_column(String(32), index=True)
    grade_level: Mapped[int] = mapped_column(Integer, index=True)
    language_section: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    object_key: Mapped[str] = mapped_column(String(512))
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class BookletCourseOffer(Base):
    """Eyni PDF-in kursa görə satış qiyməti."""

    __tablename__ = "booklet_course_offers"
    __table_args__ = (
        UniqueConstraint("catalog_item_id", "course_id", name="uq_booklet_course_offers_item_course"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_item_id: Mapped[int] = mapped_column(
        ForeignKey("booklet_catalog_items.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class BookletOrder(Base):
    """Kurs PDF sifarişi — ticket_orders-dan ayrı."""

    __tablename__ = "booklet_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    catalog_item_id: Mapped[int] = mapped_column(
        ForeignKey("booklet_catalog_items.id", ondelete="RESTRICT"), index=True
    )
    offer_id: Mapped[int | None] = mapped_column(
        ForeignKey("booklet_course_offers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    unit_price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    status: Mapped[str] = mapped_column(
        String(16), default=BookletOrderStatus.PENDING.value, index=True
    )
    payment_method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    payment_intent_id: Mapped[int | None] = mapped_column(
        ForeignKey("payment_intents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class BookletCourseEntitlement(Base):
    """Kursun əldə etdiyi PDF hüququ."""

    __tablename__ = "booklet_course_entitlements"
    __table_args__ = (
        UniqueConstraint(
            "course_id", "catalog_item_id", name="uq_booklet_course_entitlements_course_item"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    catalog_item_id: Mapped[int] = mapped_column(
        ForeignKey("booklet_catalog_items.id", ondelete="CASCADE"), index=True
    )
    order_id: Mapped[int] = mapped_column(
        ForeignKey("booklet_orders.id", ondelete="RESTRICT"), index=True
    )
    acquired_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CourseExamListing(Base):
    """N1: kursun entitlement etdiyi PDF imtahanının B2C listing-i."""

    __tablename__ = "course_exam_listings"
    __table_args__ = (
        UniqueConstraint(
            "course_id", "exam_id", name="uq_course_exam_listings_course_exam"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="RESTRICT"), index=True)
    catalog_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("booklet_catalog_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"), index=True
    )
    exam_type_slug: Mapped[str] = mapped_column(String(32), index=True)
    default_price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class StudentSelfCheck(Base):
    """Şagirdin öz kitabçasına görə yoxlaması; rəsmi nəticə deyil."""

    __tablename__ = "student_self_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"))
    variant: Mapped[str | None] = mapped_column(String(8), nullable=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    essay_ai_used: Mapped[bool] = mapped_column(Boolean, default=False)
    essay_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    max_score: Mapped[float] = mapped_column(Float, default=0.0)
    breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExamB2cSaleCourse(Base):
    """Satışa yayımlanan imtahanın seçilmiş kursları. all_courses olanda boş qalır."""

    __tablename__ = "exam_b2c_sale_courses"

    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class CourseExamListingGradePrice(Base):
    """Listing üçün sinif üzrə fərdi qiymət; ümumi qiyməti əvəz edir."""

    __tablename__ = "course_exam_listing_grade_prices"
    __table_args__ = (
        UniqueConstraint(
            "listing_id",
            "grade_level",
            name="uq_course_exam_listing_grade_prices_listing_grade",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("course_exam_listings.id", ondelete="CASCADE"), index=True
    )
    grade_level: Mapped[int] = mapped_column(Integer, index=True)
    price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class ExamSaleApplicationStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ExamSaleApplication(Base):
    """N2: şagirdin B2C listing müraciəti. Qiymət/ad/sinif snapshot."""

    __tablename__ = "exam_sale_applications"
    __table_args__ = (
        Index(
            "uq_exam_sale_applications_active_student_course_exam",
            "student_id",
            "course_id",
            "exam_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'confirmed')"),
        ),
        Index(
            "uq_exam_sale_applications_confirmed_student_exam",
            "student_id",
            "exam_id",
            unique=True,
            postgresql_where=text("status = 'confirmed'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("course_exam_listings.id", ondelete="RESTRICT"), index=True
    )
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    catalog_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("booklet_catalog_items.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    student_full_name: Mapped[str] = mapped_column(String(255))
    fin_code: Mapped[str | None] = mapped_column(String(7), nullable=True, index=True)
    grade_level: Mapped[int] = mapped_column(Integer, index=True)
    price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    status: Mapped[str] = mapped_column(
        String(16), default=ExamSaleApplicationStatus.PENDING.value, index=True
    )
    reject_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ticket_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_tickets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ticket_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("ticket_orders.id", ondelete="SET NULL"), nullable=True, unique=True, index=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    confirmed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejected_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancelled_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class ExamScoringProfile(Base):
    """Yenidən istifadə olunan bal hesablama profili (DİM qrupları, buraxılış və s.)."""

    __tablename__ = "exam_scoring_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(32), index=True, default=ExamCategory.CUSTOM.value)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    formula_config: Mapped[dict] = mapped_column(JSON, default=dict)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class ExamType(Base):
    """İdarə olunan imtahan növü — slug, Exam.exam_category / profil.category ilə uyğunlaşır."""

    __tablename__ = "exam_types"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    label: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    default_scoring_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_scoring_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ScoringFormulaPreset(Base):
    """Adlı formula şablonu — mühərrik (raw_sum/weighted_linear) + default əmsallar."""

    __tablename__ = "scoring_formula_presets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    label: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    engine: Mapped[str] = mapped_column(String(32), default="raw_sum", index=True)
    default_params: Mapped[dict] = mapped_column(JSON, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class ExamSession(Base):
    """Ana imtahan sessiyası (məs. Payız) — daxilində sinif/bölmə uşaq-imtahanları."""

    __tablename__ = "exam_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), index=True, nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True
    )
    area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id", ondelete="SET NULL"), nullable=True
    )
    venue_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_venues.id", ondelete="SET NULL"), nullable=True
    )
    exam_category: Mapped[str] = mapped_column(
        String(32), default=ExamCategory.CUSTOM.value, index=True
    )
    delivery_mode: Mapped[str] = mapped_column(String(16), default=ExamDeliveryMode.IN_PERSON.value)
    list_price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    list_price_currency: Mapped[str] = mapped_column(String(8), default="AZN")
    resale_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    capacity_matrix: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExamSessionCourse(Base):
    """Sessiyanı sata bilən kurs və onun fərdi tarifi; sessiyada sətir yoxdursa hamı ümumi tariflə satır."""

    __tablename__ = "exam_session_courses"

    session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    per_ticket_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    per_scan_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), index=True, nullable=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="SET NULL"), index=True, nullable=True
    )
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    language_section: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_count: Mapped[int] = mapped_column(Integer)
    options_per_question: Mapped[int] = mapped_column(Integer)
    columns_count: Mapped[int] = mapped_column(Integer)
    negative_marking: Mapped[bool] = mapped_column(Boolean, default=False)
    negative_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    grading_config: Mapped[dict] = mapped_column(JSON, default=dict)
    grading_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    exam_category: Mapped[str] = mapped_column(
        String(32), default=ExamCategory.CUSTOM.value, index=True
    )
    scoring_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_scoring_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    seat_quota: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resale_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    b2c_sale_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    b2c_sale_all_courses: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    delivery_mode: Mapped[str] = mapped_column(String(16), default=ExamDeliveryMode.IN_PERSON.value)
    venue: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    region_id: Mapped[int | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    venue_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_venues.id", ondelete="SET NULL"), nullable=True, index=True
    )
    list_price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    list_price_currency: Mapped[str] = mapped_column(String(8), default="AZN")
    # Online imtahan müddəti (dəqiqə); sync start = scheduled_at, deadline = min(start+duration, ends_at)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Online anti-cheat: tətbiqi tərk etmə limiti (None/0 = limitsiz, yalnız log)
    max_leave_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Online qaydalar: sync | flexible
    timing_mode: Mapped[str] = mapped_column(String(16), default="sync")
    max_attempts: Mapped[int] = mapped_column(Integer, default=1)
    shuffle_questions: Mapped[bool] = mapped_column(Boolean, default=False)
    shuffle_options: Mapped[bool] = mapped_column(Boolean, default=False)
    # free | no_back
    navigation_mode: Mapped[str] = mapped_column(String(16), default="free")
    # immediate | after_close | manual
    results_policy: Mapped[str] = mapped_column(String(16), default="immediate")
    results_published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # None = bütün suallar; N = hovuzdan təsadüfi N sual
    question_pool_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # questions | answer_key_only — sual mətni olmadan yalnız cavab açarı
    content_mode: Mapped[str] = mapped_column(String(32), default="questions")
    # Ümumi imtahan planı: {"5": {"az": 30, "rus": 12}, ...}
    capacity_matrix: Mapped[dict] = mapped_column(JSON, default=dict)
    # Xaricdə hazırlanmış sual kitabçası PDF (MinIO object key)
    external_booklet_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # not_required | awaiting_assignment | in_review | submitted
    essay_grading_status: Mapped[str] = mapped_column(String(32), default="not_required", index=True)
    essay_results_submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    essay_results_submitted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    answer_sheet_preset_id: Mapped[int | None] = mapped_column(
        ForeignKey("answer_sheet_layout_presets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    stock_sheet_id: Mapped[int | None] = mapped_column(
        ForeignKey("answer_sheet_stocks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class ExamGradingAssignment(Base):
    """Açıq sual yoxlaması üçün imtahana təyin olunmuş müəllim."""

    __tablename__ = "exam_grading_assignments"
    __table_args__ = (UniqueConstraint("exam_id", "teacher_id", name="uq_exam_grading_exam_teacher"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    assigned_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    unassigned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class OnlineExamEnrollment(Base):
    """Online imtahana ödənişli/ödənişsiz qeydiyyat (bilet əvəzinə və ya əlavə)."""

    __tablename__ = "online_exam_enrollments"
    __table_args__ = (UniqueConstraint("exam_id", "user_id", name="uq_online_enroll_exam_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[OnlineEnrollmentStatus] = mapped_column(
        SqlEnum(
            OnlineEnrollmentStatus,
            name="onlineenrollmentstatus",
            values_callable=lambda enum: [e.value for e in enum],
        ),
        default=OnlineEnrollmentStatus.PENDING,
        index=True,
    )
    amount_cents: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    payment_intent_id: Mapped[int | None] = mapped_column(
        ForeignKey("payment_intents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ExamAttempt(Base):
    """Online imtahan cəhdi — cavablar, vaxt, proktorinq (app tərk etmə)."""

    __tablename__ = "exam_attempts"
    __table_args__ = (
        UniqueConstraint("exam_id", "user_id", "attempt_no", name="uq_exam_attempts_exam_user_attempt_no"),
        Index("ix_exam_attempts_exam_user", "exam_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True
    )
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[ExamAttemptStatus] = mapped_column(
        SqlEnum(
            ExamAttemptStatus,
            name="examattemptstatus",
            values_callable=lambda enum: [e.value for e in enum],
        ),
        default=ExamAttemptStatus.IN_PROGRESS,
        index=True,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    deadline_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Servis olunan sual id-ləri (sıra ilə); boş = bütün suallar order_index ilə
    question_order: Mapped[list] = mapped_column(JSON, default=list)
    # {str(qid): ["C","A","D","B"]} — MCQ variant sırası
    option_order: Mapped[dict] = mapped_column(JSON, default=dict)
    # {str(question_id): {"value": "A"|text, "updated_at": iso}}
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    # [{event, at, meta?}]
    proctor_events: Mapped[list] = mapped_column(JSON, default=list)
    leave_count: Mapped[int] = mapped_column(Integer, default=0)
    leave_seconds_total: Mapped[int] = mapped_column(Integer, default=0)
    # timeout | leave_limit | manual
    close_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # {auto_score, essay_pending, essay_score, by_question: {...}}
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class OnlineEssayGrade(Base):
    """Online imtahan açıq sualı üçün admin / AI balı."""

    __tablename__ = "online_essay_grades"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_online_essay_attempt_question"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    question_number: Mapped[int] = mapped_column(Integer)
    awarded_points: Mapped[float] = mapped_column(Float, default=0.0)
    max_points: Mapped[float] = mapped_column(Float, default=1.0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    graded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    graded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # confirmed | doubtful | mismatch | pending | error
    ai_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ai_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_suggested_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)


class BankSubject(Base):
    """Sual bazası üçün fənlər (riyaziyyat, fizika və s.)."""

    __tablename__ = "bank_subjects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    short_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    bank_questions: Mapped[list["BankQuestion"]] = relationship(back_populates="subject_ref")


class BankQuestion(Base):
    """Mərkəzi sual bazası — imtahan sualları buradan kopiyalanır və ya yaradılarkən avtomatik əlavə olunur."""

    __tablename__ = "bank_questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_subjects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    difficulty: Mapped[str] = mapped_column(String(16), default=QuestionDifficulty.MEDIUM.value, index=True)
    qtype: Mapped[QuestionType] = mapped_column(SqlEnum(QuestionType), default=QuestionType.MCQ)
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    points: Mapped[float] = mapped_column(Float, default=1.0)
    explanation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_audio_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    explanation_video_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    subject_ref: Mapped[BankSubject | None] = relationship(back_populates="bank_questions")
    exam_questions: Mapped[list["Question"]] = relationship(back_populates="bank_question")


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    bank_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, index=True)
    qtype: Mapped[QuestionType] = mapped_column(SqlEnum(QuestionType), default=QuestionType.MCQ)
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    points: Mapped[float] = mapped_column(Float, default=1.0)
    explanation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_audio_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    explanation_video_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    bank_question: Mapped[BankQuestion | None] = relationship(back_populates="exam_questions")


class AnswerKey(Base):
    __tablename__ = "answer_keys"
    __table_args__ = (
        UniqueConstraint(
            "exam_id",
            "variant",
            "block_scope",
            "question_number",
            name="uq_answer_keys_exam_variant_scope_question",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id"), nullable=True, index=True)
    question_number: Mapped[int] = mapped_column(Integer)
    # Kitabça / kart variantı (A–D); köhnə imtahanlar üçün default A
    variant: Mapped[str] = mapped_column(String(8), default="A", index=True)
    # BLOK: I-RK, I-RI, II, III-DT, III-TC, III-DT+TC, IV. Digər imtahanlarda boş.
    block_scope: Mapped[str] = mapped_column(String(16), default="", index=True)
    # MCQ: "A"–"E"; grid_in: çoxsimvollu (məs. "042"); essay: boş ("") — əl ilə qiymətləndirilir
    correct_answer: Mapped[str] = mapped_column(String(64))
    points: Mapped[float] = mapped_column(Float, default=1.0)
    # grid_in: əlavə qəbul edilən cavablar (məs. ["1/2", "0.5"])
    accepted_answers: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # grid_in: ədədi tolerans (None = dəqiq uyğunluq)
    tolerance: Mapped[float | None] = mapped_column(Float, nullable=True)


class AnswerSheetLayoutPreset(Base):
    """Yenidən istifadə olunan cavab kartı dizaynı (layout + parametrlər); imtahanlar seçə bilər."""

    __tablename__ = "answer_sheet_layout_presets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    template_config: Mapped[dict] = mapped_column(JSON)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AnswerSheetStock(Base):
    """Bir dəfə çap olunub müxtəlif imtahanlarda istifadə olunan universal cavab kartı."""

    __tablename__ = "answer_sheet_stocks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stock_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    layout_preset_id: Mapped[int | None] = mapped_column(
        ForeignKey("answer_sheet_layout_presets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    template_config: Mapped[dict] = mapped_column(JSON)
    pdf_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    max_question_count: Mapped[int] = mapped_column(Integer)
    options_per_question: Mapped[int] = mapped_column(Integer)
    columns_count: Mapped[int] = mapped_column(Integer, default=2)
    paper_size: Mapped[str] = mapped_column(String(16), default="A4")
    sheet_format: Mapped[str] = mapped_column(String(32), default="standard")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    published_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AnswerSheetStockVariant(Base):
    """Stok kartın sual tiplərinə görə uyğunlaşdırılmış forması: çap olunan QR bu variant_uuid-i daşıyır."""

    __tablename__ = "answer_sheet_stock_variants"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stock_id: Mapped[int] = mapped_column(
        ForeignKey("answer_sheet_stocks.id", ondelete="CASCADE"), index=True
    )
    variant_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    template_config: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AnswerSheetTemplate(Base):
    __tablename__ = "answer_sheet_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), index=True)
    sheet_uuid: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    template_config: Mapped[dict] = mapped_column(JSON)
    pdf_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    layout_preset_id: Mapped[int | None] = mapped_column(
        ForeignKey("answer_sheet_layout_presets.id", ondelete="SET NULL"), nullable=True, index=True
    )


class Student(Base):
    __tablename__ = "students"
    # Unique (course_id, student_number) when enrolled; unique student_number when course_id IS NULL
    # — see migration 20260718_0025 partial indexes.

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), index=True, nullable=True)
    student_number: Mapped[str] = mapped_column(String(64), index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    # 1–11 sinif; None = təyin edilməyib
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # az | rus
    language_section: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    # ingilis | alman | fransiz | rus
    foreign_language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExamTicket(Base):
    __tablename__ = "exam_tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    exam_id: Mapped[int | None] = mapped_column(ForeignKey("exams.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    quota: Mapped[int | None] = mapped_column(Integer, nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Kursun keçirilmə vaxtı/məkanı (platform məhsulunu satanda)
    event_starts_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    event_venue: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TicketOrder(Base):
    __tablename__ = "ticket_orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("exam_tickets.id"), index=True)
    buyer_name: Mapped[str] = mapped_column(String(255))
    buyer_email: Mapped[str] = mapped_column(String(255), index=True)
    buyer_phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[TicketOrderStatus] = mapped_column(SqlEnum(TicketOrderStatus), default=TicketOrderStatus.PENDING)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True
    )
    payment_method: Mapped[str] = mapped_column(String(32), default="fiscal")
    cashier_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cashier_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    payment_intent_id: Mapped[int | None] = mapped_column(
        ForeignKey("payment_intents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    checked_in_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    unit_price_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    list_price_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    platform_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    course_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    language_section: Mapped[str | None] = mapped_column(String(8), nullable=True)
    foreign_language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sale_exam_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sale_block: Mapped[str | None] = mapped_column(String(8), nullable=True)
    sale_subblock: Mapped[str | None] = mapped_column(String(32), nullable=True)


class CourseRoom(Base):
    """Kursun imtahan otağı."""

    __tablename__ = "course_rooms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(32))
    capacity: Mapped[int] = mapped_column(Integer)


class TicketSeat(Base):
    """Biletin otağı və yeri. scope_key = sessiya (s:ID) və ya tək imtahan (e:ID)."""

    __tablename__ = "ticket_seats"
    __table_args__ = (UniqueConstraint("room_id", "scope_key", "seat_number", name="uq_ticket_seats_room_scope_seat"),)
    order_id: Mapped[int] = mapped_column(ForeignKey("ticket_orders.id", ondelete="CASCADE"), primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("course_rooms.id", ondelete="CASCADE"), index=True)
    scope_key: Mapped[str] = mapped_column(String(32))
    seat_number: Mapped[int] = mapped_column(Integer)


class PaymentIntent(Base):
    """Online ödəniş — wallet top-up və ya bilet sifarişi."""

    __tablename__ = "payment_intents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    purpose: Mapped[str] = mapped_column(String(32), index=True)  # wallet_topup | ticket_order
    amount_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    driver: Mapped[str] = mapped_column(String(32), index=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    checkout_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ticket_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("ticket_orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    buyer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CourseWallet(Base):
    """Kurs balansı — bilet gəliri və online top-up."""

    __tablename__ = "course_wallets"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    balance_cents: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="AZN")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    tx_type: Mapped[str] = mapped_column(String(32))
    ref_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ScanSession(Base):
    __tablename__ = "scan_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    operator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[SessionStatus] = mapped_column(SqlEnum(SessionStatus), default=SessionStatus.PENDING)
    total_images: Mapped[int] = mapped_column(Integer, default=0)
    processed_images: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ScanSessionCourse(Base):
    """Skan partiyasının nəticələri hansı kurs(lar)ın menecer profilinə göndərilir."""

    __tablename__ = "scan_session_courses"
    scan_session_id: Mapped[int] = mapped_column(
        ForeignKey("scan_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ScanResult(Base):
    __tablename__ = "scan_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("scan_sessions.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    image_path: Mapped[str] = mapped_column(String(512))
    detected_answers: Mapped[dict] = mapped_column(JSON, default=dict)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[ResultStatus] = mapped_column(SqlEnum(ResultStatus), default=ResultStatus.OK)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # question_number (str) -> relative image path for essay crop
    essay_crops: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class AnswerKeyOverride(Base):
    """Fərdi və ya kurs üzrə cavab açarı. scope: student | course."""

    __tablename__ = "answer_key_overrides"
    __table_args__ = (
        UniqueConstraint("exam_id", "scope", "scope_id", "question_number", name="uq_answer_key_override_scope_q"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    scope: Mapped[str] = mapped_column(String(16), index=True)
    scope_id: Mapped[int] = mapped_column(Integer, index=True)
    question_number: Mapped[int] = mapped_column(Integer)
    correct_answer: Mapped[str] = mapped_column(String(64), default="")
    accepted_answers: Mapped[list | None] = mapped_column(JSON, nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ManualCorrection(Base):
    __tablename__ = "manual_corrections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_result_id: Mapped[int] = mapped_column(ForeignKey("scan_results.id"), index=True)
    corrected_answers: Mapped[dict] = mapped_column(JSON, default=dict)
    corrected_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    corrected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class EssayGrade(Base):
    """Sərbəst mətn (essay) sualı üçün əl / AI balı."""

    __tablename__ = "essay_grades"
    __table_args__ = (
        UniqueConstraint("scan_result_id", "question_number", name="uq_essay_grades_result_qnum"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_result_id: Mapped[int] = mapped_column(ForeignKey("scan_results.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id", ondelete="SET NULL"), nullable=True, index=True)
    question_number: Mapped[int] = mapped_column(Integer)
    awarded_points: Mapped[float] = mapped_column(Float, default=0.0)
    max_points: Mapped[float] = mapped_column(Float, default=1.0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    graded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    graded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ai_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ai_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_suggested_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)


class ContentKind(str, Enum):
    """App ana səhifə feed: xəbər / elan / reklam."""

    BLOG = "blog"  # UI-də «Xəbər»
    ANNOUNCEMENT = "announcement"
    PROMO = "promo"


class ContentPost(Base):
    """Admin-dən yazılan xəbər, elan və reklam — şagird app-də görünür."""

    __tablename__ = "content_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), index=True, default=ContentKind.BLOG.value)
    title: Mapped[str] = mapped_column(String(255))
    summary: Mapped[str | None] = mapped_column(String(512), nullable=True)
    body: Mapped[str] = mapped_column(Text, default="")
    cover_image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    cta_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cta_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    badge: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ContentPostLike(Base):
    __tablename__ = "content_post_likes"
    __table_args__ = (UniqueConstraint("post_id", "user_id", name="uq_content_post_like"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("content_posts.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ContentPostComment(Base):
    __tablename__ = "content_post_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("content_posts.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("content_post_comments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class StudentNotificationPrefs(Base):
    """Şagird push / in-app bildiriş tercihləri (bir sətir / user)."""

    __tablename__ = "student_notification_prefs"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    results: Mapped[bool] = mapped_column(Boolean, default=True)
    news: Mapped[bool] = mapped_column(Boolean, default=True)
    promos: Mapped[bool] = mapped_column(Boolean, default=False)
    broadcast: Mapped[bool] = mapped_column(Boolean, default=True)
    tickets: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class StudentNotification(Base):
    """In-app bildiriş mərkəzi."""

    __tablename__ = "student_notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_student_notifications_user_dedupe"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class PushCampaign(Base):
    """Admin ümumi push elanı / kampaniya jurnalı."""

    __tablename__ = "push_campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(32), default="broadcast", index=True)
    audience: Mapped[str] = mapped_column(String(32), default="pref_filter")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    targeted_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class BonusReward(Base):
    """Admin tərəfindən yaradılan mükafat kataloqu (sertifikat, bilet, PDF və s.)."""

    __tablename__ = "bonus_rewards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reward_type: Mapped[str] = mapped_column(String(32), index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    stock_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    rules: Mapped[list["BonusRule"]] = relationship(back_populates="reward")
    awards: Mapped[list["StudentBonusAward"]] = relationship(back_populates="reward")


class BonusRule(Base):
    """Avtomatik mükafat qaydası — bal/fənn/cəhd/band hədlərinə görə."""

    __tablename__ = "bonus_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reward_id: Mapped[int] = mapped_column(ForeignKey("bonus_rewards.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    trigger_type: Mapped[str] = mapped_column(String(32), index=True)
    conditions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    reward: Mapped[BonusReward] = relationship(back_populates="rules")
    awards: Mapped[list["StudentBonusAward"]] = relationship(back_populates="rule")


class StudentBonusAward(Base):
    """Şagirdə verilmiş mükafat (manual və ya avtomatik)."""

    __tablename__ = "student_bonus_awards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    reward_id: Mapped[int] = mapped_column(ForeignKey("bonus_rewards.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("bonus_rules.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default=BonusAwardStatus.AWARDED.value, index=True)
    awarded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    fulfillment_json: Mapped[dict] = mapped_column(JSON, default=dict)
    exam_id: Mapped[int | None] = mapped_column(
        ForeignKey("exams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    reward: Mapped[BonusReward] = relationship(back_populates="awards")
    rule: Mapped[BonusRule | None] = relationship(back_populates="awards")


class CertificateProgram(Base):
    """Sertifikat şablonu + vermə qaydası. course_id NULL = sistem (admin), əks halda kursun öz proqramı."""

    __tablename__ = "certificate_programs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    # percent | top_percent | top_n | medals | participation | manual
    rule_type: Mapped[str] = mapped_column(String(16), default="percent")
    rule_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    title: Mapped[str] = mapped_column(String(120), default="SERTİFİKAT")
    subtitle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    signer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    signer_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Sertifikatda göstəriləcək sahələr (certificates.FIELD_KEYS)
    fields: Mapped[list] = mapped_column(JSON, default=list)
    background_object: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Certificate(Base):
    """Verilmiş sertifikat — proqram × şagird × imtahan üzrə bir ədəd; QR ilə açıq yoxlanılır."""

    __tablename__ = "certificates"
    __table_args__ = (
        UniqueConstraint("program_id", "student_id", "exam_id", name="uq_certificates_program_student_exam"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    verify_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("certificate_programs.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    participants: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # gold | silver | bronze (medals qaydası)
    tier: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # scan | online | manual
    source: Mapped[str] = mapped_column(String(16), default="scan")
    student_name: Mapped[str] = mapped_column(String(255))
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exam_title: Mapped[str] = mapped_column(String(255))
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_auto: Mapped[bool] = mapped_column(Boolean, default=True)
    # active | revoked
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    issued_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class QuestionAIMessage(Base):
    """Şagirdin sual üzrə AI söhbət tarixçəsi."""

    __tablename__ = "question_ai_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainTopic(Base):
    """AI Beyni mövzular: növ → sinif → fənn → mövzu → alt mövzu."""

    __tablename__ = "ai_brain_topics"
    __table_args__ = (
        Index("ix_ai_brain_topics_kind_grade_subject", "exam_kind", "grade_level", "subject_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_kind: Mapped[str] = mapped_column(String(32), index=True)
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    subject_name: Mapped[str] = mapped_column(String(128), index=True)
    topic_title: Mapped[str] = mapped_column(String(512))
    subtopic_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str | None] = mapped_column(String(32), nullable=True)  # manual | excel | pdf | docx
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class AiBrainMaterial(Base):
    """AI Beyni — imtahan növünə bağlı materiallar (bilik bazası mənbəyi)."""

    __tablename__ = "ai_brain_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # sessionExamKinds ilə eyni: buraxilis_9, blok, monitorinq_4, serbest_1, …
    exam_kind: Mapped[str] = mapped_column(String(32), index=True)
    # monitorinq üçün həmişə arti (IV/VI); digərlərdə null
    monitor_variant: Mapped[str | None] = mapped_column(String(16), nullable=True)
    title: Mapped[str] = mapped_column(String(255))
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    subject_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    material_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_filename: Mapped[str] = mapped_column(String(512))
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    object_key: Mapped[str] = mapped_column(String(512))
    # pending | processing | ready | error
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class AiBrainBook(Base):
    """AI Beyni dərslik: bölmə + fənn + sinif; mətn səhifə-səhifə oxunur."""

    __tablename__ = "ai_brain_books"
    __table_args__ = (Index("ix_ai_brain_books_scope", "sector", "subject", "grade_level"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    sector: Mapped[str] = mapped_column(String(8), default="az")
    subject: Mapped[str] = mapped_column(String(32))
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="upload")
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    pages_done: Mapped[int] = mapped_column(Integer, default=0)
    # queued | downloading | processing | ready | partial | error
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    n_text: Mapped[int] = mapped_column(Integer, default=0)
    n_tesseract: Mapped[int] = mapped_column(Integer, default=0)
    n_claude: Mapped[int] = mapped_column(Integer, default=0)
    n_empty: Mapped[int] = mapped_column(Integer, default=0)
    n_failed: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # pending | processing | ready | error — oxunma bitəndən sonra mövzular çıxarılır
    topics_status: Mapped[str] = mapped_column(String(16), default="pending")
    topics_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # pending | processing | ready | error — mövzulardan sonra çətinlik analizi
    analysis_status: Mapped[str] = mapped_column(String(16), default="pending")
    analysis_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    difficulty: Mapped[float | None] = mapped_column(Float, nullable=True)
    analysis_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # pending | processing | ready | error — mövzulardan sonra şəkillər və oxu mətnləri
    assets_status: Mapped[str] = mapped_column(String(16), default="pending")
    assets_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class AiBrainBookTopic(Base):
    """Dərslik mövzusu: bölmə → mövzu, PDF səhifə aralığı ilə."""

    __tablename__ = "ai_brain_book_topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("ai_brain_books.id", ondelete="CASCADE"), index=True)
    order_no: Mapped[int] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(255), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    printed_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # toc | ai | manual
    source: Mapped[str] = mapped_column(String(16), default="toc")
    # 0–100; None = hələ analiz olunmayıb
    difficulty: Mapped[float | None] = mapped_column(Float, nullable=True)
    metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class AiBrainBookPage(Base):
    """Dərslik səhifəsinin oxunmuş mətni — bilik bazasının vahidi."""

    __tablename__ = "ai_brain_book_pages"
    __table_args__ = (UniqueConstraint("book_id", "page_no", name="uq_ai_brain_book_pages_book_page"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("ai_brain_books.id", ondelete="CASCADE"), index=True)
    page_no: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text, default="")
    # text | tesseract | claude | empty | failed
    method: Mapped[str] = mapped_column(String(16))
    quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    weak: Mapped[bool] = mapped_column(Boolean, default=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainAsset(Base):
    """Dərslik materialı: kəsilmiş şəkil/sxem və ya oxu mətni — mövzuya və səhifəyə bağlı."""

    __tablename__ = "ai_brain_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Dərslikdən (book_id) və ya köhnə testdən (test_id) — biri dolu olur.
    book_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_books.id", ondelete="CASCADE"), index=True, nullable=True)
    test_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_tests.id", ondelete="CASCADE"), index=True, nullable=True)
    subject: Mapped[str | None] = mapped_column(String(32), nullable=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_book_topics.id", ondelete="SET NULL"), nullable=True)
    # image | passage
    kind: Mapped[str] = mapped_column(String(16))
    page_no: Mapped[int] = mapped_column(Integer)
    object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # photo | illustration | diagram | chart | map | table | text | decoration | other; passage üçün janr
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainSet(Base):
    """Formata uyğun sual dəsti: hər nömrə üçün plan (mövzu, çətinlik, mənbə) və yaradılmış sual."""

    __tablename__ = "ai_brain_sets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    format: Mapped[str] = mapped_column(String(32))
    sector: Mapped[str] = mapped_column(String(8))
    grade_level: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # queued | processing | ready | error
    status: Mapped[str] = mapped_column(String(16), default="queued")
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    n_items: Mapped[int] = mapped_column(Integer, default=0)
    n_done: Mapped[int] = mapped_column(Integer, default=0)
    n_flagged: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AiBrainSetItem(Base):
    __tablename__ = "ai_brain_set_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    set_id: Mapped[int] = mapped_column(ForeignKey("ai_brain_sets.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(64))
    subject: Mapped[str | None] = mapped_column(String(32), nullable=True)
    qtype: Mapped[str] = mapped_column(String(16))
    multi: Mapped[bool] = mapped_column(Boolean, default=False)
    # easy | medium | hard
    target: Mapped[str] = mapped_column(String(8))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_book_topics.id", ondelete="SET NULL"), nullable=True)
    topic_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # bank | variant | ai
    origin: Mapped[str] = mapped_column(String(16), default="ai")
    group_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_brain_test_questions.id", ondelete="SET NULL"), nullable=True
    )
    # «Kitab» mənbəli bank/variant: başqa dəstin təsdiqlənmiş sualı.
    source_item_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_set_items.id", ondelete="SET NULL"), nullable=True)
    # «AI» mənbəyi: sual bankındakı AI sualı.
    source_bank_id: Mapped[int | None] = mapped_column(ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_assets.id", ondelete="SET NULL"), nullable=True)
    want_image: Mapped[bool] = mapped_column(Boolean, default=False)
    passage: Mapped[str | None] = mapped_column(Text, nullable=True)
    stem: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    options: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    answer_1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    answer_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    bloom: Mapped[int | None] = mapped_column(Integer, nullable=True)
    steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difficulty: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # pending | draft | flagged | approved | rejected | error
    status: Mapped[str] = mapped_column(String(16), default="pending")
    flag_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_question_id: Mapped[int | None] = mapped_column(ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True)


class AiBrainMemory(Base):
    """Yazılmış və yoxlanmış sual: növbəti generasiya buradan yeni sual düzəldir."""

    __tablename__ = "ai_brain_memory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("ai_brain_set_items.id", ondelete="SET NULL"), unique=True, nullable=True)
    sector: Mapped[str] = mapped_column(String(8), index=True)
    grade_level: Mapped[int] = mapped_column(Integer, index=True)
    subject: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    topic_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    qtype: Mapped[str] = mapped_column(String(16))
    multi: Mapped[bool] = mapped_column(Boolean, default=False)
    target: Mapped[str] = mapped_column(String(8), default="medium")
    stem: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    choices: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainTest(Base):
    """Köhnə test sənədi (Word/PDF): suallara bölünür, AI iki dəfə həll edir, mövzu və çətinlik təyin olunur."""

    __tablename__ = "ai_brain_tests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    sector: Mapped[str] = mapped_column(String(8), default="az")
    subject: Mapped[str] = mapped_column(String(32))
    # Bir neçə fənli test (buraxılış, blok): hər sualın fənni ayrıca yazılır; subject — birinci fənn.
    subjects: Mapped[list | None] = mapped_column(JSON, nullable=True)
    format: Mapped[str | None] = mapped_column(String(32), nullable=True)
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_filename: Mapped[str] = mapped_column(String(512))
    object_key: Mapped[str] = mapped_column(String(512))
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # queued | processing | ready | error
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    n_questions: Mapped[int] = mapped_column(Integer, default=0)
    n_flagged: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    page_texts: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Şəkil və oxu mətni çıxarma: None | queued | processing | ready | error
    assets_status: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    assets_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    assets_lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AiBrainTestQuestion(Base):
    """Köhnə testdən çıxarılan sual — yoxlamadan sonra banka yazılır."""

    __tablename__ = "ai_brain_test_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("ai_brain_tests.id", ondelete="CASCADE"), index=True)
    order_no: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    qtype: Mapped[str] = mapped_column(String(16), default="mcq")
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    answer_1: Mapped[str | None] = mapped_column(String(64), nullable=True)
    answer_2: Mapped[str | None] = mapped_column(String(64), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_brain_book_topics.id", ondelete="SET NULL"), nullable=True
    )
    topic_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bloom: Mapped[int | None] = mapped_column(Integer, nullable=True)
    steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    difficulty: Mapped[float | None] = mapped_column(Float, nullable=True)
    has_image: Mapped[bool] = mapped_column(Boolean, default=False)
    # draft | flagged | approved | rejected | duplicate
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    flag_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stem_hash: Mapped[str] = mapped_column(String(40), index=True)
    bank_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_questions.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainSource(Base):
    """Dərslik idxalı mənbəyi — admin linki (sayt kataloqu, PDF-li səhifə və ya birbaşa PDF)."""

    __tablename__ = "ai_brain_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(1024), unique=True)
    # trims | page | pdf
    kind: Mapped[str] = mapped_column(String(16))
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainSourceItem(Base):
    """Mənbədə tapılan kitab; idxal olunanda AiBrainBook.source_ref = ref."""

    __tablename__ = "ai_brain_source_items"
    __table_args__ = (UniqueConstraint("source_id", "ref", name="uq_ai_brain_source_items_source_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("ai_brain_sources.id", ondelete="CASCADE"), index=True)
    ref: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(String(1024))
    title: Mapped[str] = mapped_column(String(512))
    sector: Mapped[str | None] = mapped_column(String(8), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(32), nullable=True)
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    part: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Telegram faylının adı (mənbə Telegramdırsa); idxalda dərslik/test seçimini müəyyən edir
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainSample(Base):
    """Format nümunəsi: rəsmi/nümunə imtahan PDF-i; hər nömrənin forması sual yaradanda AI-yə göstərilir."""

    __tablename__ = "ai_brain_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    format: Mapped[str] = mapped_column(String(32), index=True)
    subjects: Mapped[list | None] = mapped_column(JSON, nullable=True)
    sector: Mapped[str] = mapped_column(String(8), default="az")
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_filename: Mapped[str] = mapped_column(String(512))
    object_key: Mapped[str] = mapped_column(String(512))
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    # queued | processing | ready | error
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    n_questions: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiBrainSampleQuestion(Base):
    """Nümunədəki bir nömrə: mətni və hansı səhifə(lər)də olduğu."""

    __tablename__ = "ai_brain_sample_questions"
    __table_args__ = (UniqueConstraint("sample_id", "number", name="uq_ai_brain_sample_questions_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("ai_brain_samples.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    text: Mapped[str] = mapped_column(Text, default="")
    pages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class AiBrainTelegramAuth(Base):
    """Telegram hesabının girişi — bir sətir (id=1). Sessiya və gözləyən giriş şifrələnmiş saxlanır."""

    __tablename__ = "ai_brain_telegram_auth"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # none | code | password | ready
    status: Mapped[str] = mapped_column(String(16), default="none")
    phone_masked: Mapped[str | None] = mapped_column(String(32), nullable=True)
    account_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    session_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AiBrainChunk(Base):
    """AI Beyni bilik bazası parçaları — imtahan növünə görə ayrılır."""

    __tablename__ = "ai_brain_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    material_id: Mapped[int] = mapped_column(
        ForeignKey("ai_brain_materials.id", ondelete="CASCADE"), index=True
    )
    exam_kind: Mapped[str] = mapped_column(String(32), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SystemBrainMessage(Base):
    """Ümumi beyin söhbəti — hər istifadəçinin öz yazışması."""

    __tablename__ = "system_brain_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SystemBrainNote(Base):
    """Ümumi beyin yaddaşı — proses və istifadəçi vərdişi."""

    __tablename__ = "system_brain_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarkerProfile(Base):
    """Açıq sual yoxlayan marker müəllim profili, ixtisasları və sual başına ödəniş tarifi."""

    __tablename__ = "marker_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    subjects_json: Mapped[list] = mapped_column(JSON, default=list)
    grades_json: Mapped[list] = mapped_column(JSON, default=list)
    default_rate_azn: Mapped[float] = mapped_column(Float, default=0.03)
    subject_rates_json: Mapped[dict] = mapped_column(JSON, default=dict)
    daily_limit: Mapped[int] = mapped_column(Integer, default=200)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class EssayOperatorPermission(Base):
    """Açıq sual yoxlama modulunun operator səlahiyyətləri."""

    __tablename__ = "essay_operator_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    course_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    subjects_json: Mapped[list] = mapped_column(JSON, default=list)
    can_view_courses: Mapped[bool] = mapped_column(Boolean, default=True)
    can_assign_tasks: Mapped[bool] = mapped_column(Boolean, default=True)
    can_manage_markers: Mapped[bool] = mapped_column(Boolean, default=False)
    can_approve_results: Mapped[bool] = mapped_column(Boolean, default=False)
    can_view_finance: Mapped[bool] = mapped_column(Boolean, default=False)
    can_pay_markers: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class EssayTaskAssignment(Base):
    """Açıq sual tapşırığı: sual-səviyyəli bölgü, yoxlama üsulu və mərkəzi təsdiq statusu."""

    __tablename__ = "essay_task_assignments"
    __table_args__ = (UniqueConstraint("exam_id", "item_id", name="uq_essay_task_exam_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    item_id: Mapped[str] = mapped_column(String(128), index=True)
    subject_name: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    question_number: Mapped[int] = mapped_column(Integer, default=1)
    grading_mode: Mapped[str] = mapped_column(String(24), default="marker", index=True)
    distribution_mode: Mapped[str] = mapped_column(String(24), default="manual")
    marker_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    rate_azn: Mapped[float] = mapped_column(Float, default=0.03)
    marker_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    approved_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class MarkerWalletTransaction(Base):
    """Marker müəllim balans əməliyyatları (gözləyən qazanc, təsdiqlənmiş qazanc, ödəniş)."""

    __tablename__ = "marker_wallet_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    marker_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tx_type: Mapped[str] = mapped_column(String(24), index=True)
    amount_azn: Mapped[float] = mapped_column(Float, default=0.0)
    task_assignment_id: Mapped[int | None] = mapped_column(
        ForeignKey("essay_task_assignments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    exam_id: Mapped[int | None] = mapped_column(
        ForeignKey("exams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subject_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    question_count: Mapped[int] = mapped_column(Integer, default=1)
    rate_azn: Mapped[float] = mapped_column(Float, default=0.0)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class MarkerNotification(Base):
    """Marker müəllimlər üçün daxili bildirişlər (yeni tapşırıq, düzəlişə qaytarma, ödəniş)."""

    __tablename__ = "marker_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    marker_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(600))
    exam_id: Mapped[int | None] = mapped_column(
        ForeignKey("exams.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("essay_task_assignments.id", ondelete="SET NULL"), nullable=True
    )
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class ExamTopicPack(Base):
    """Admin tərəfindən hazırlanan imtahan mövzu paketi (Admin → Menecer → Şagird)."""

    __tablename__ = "exam_topic_packs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    subtitle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    grade_level: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    exam_date_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    structured_json: Mapped[dict] = mapped_column(JSON, default=dict)
    default_theme: Mapped[str] = mapped_column(String(32), default="emerald_gold")
    target_all_courses: Mapped[bool] = mapped_column(Boolean, default=True)
    is_published_to_courses: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class ExamTopicCourseShare(Base):
    """Hər kurs üzrə mövzu paketinin paylaşım statusu, poster teması və şagirdlərə açıqlığı."""

    __tablename__ = "exam_topic_course_shares"
    __table_args__ = (
        UniqueConstraint("pack_id", "course_id", name="uq_exam_topic_course_shares_pack_course"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pack_id: Mapped[int] = mapped_column(
        ForeignKey("exam_topic_packs.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    is_enabled_for_course: Mapped[bool] = mapped_column(Boolean, default=True)
    is_open_to_students: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    poster_theme: Mapped[str | None] = mapped_column(String(32), nullable=True)
    custom_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class StudentTopicProgress(Base):
    """Şagirdin imtahan mövzuları üzrə hazırlıq yoxlama siyahısı (checklist)."""

    __tablename__ = "student_topic_progress"
    __table_args__ = (
        UniqueConstraint("student_id", "pack_id", name="uq_student_topic_progress_student_pack"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    pack_id: Mapped[int] = mapped_column(
        ForeignKey("exam_topic_packs.id", ondelete="CASCADE"), index=True
    )
    checked_keys: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
