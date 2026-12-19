from pydantic import BaseModel, Field


DEFAULT_ABOUT_TEXT = (
    "Bilik — imtahan, bilet və nəticə analitikasını bir yerdə toplayan təhsil platformasıdır.\n\n"
    "Şagirdlər imtahan seçir, onlayn ödəniş edir, QR bilet alır və nəticələrini izləyir. "
    "Kurslar və operatorlar skan, qiymətləndirmə və hesabatı idarə edir.\n\n"
    "Suallarınız üçün sistem administratoru ilə əlaqə saxlayın."
)


class PublicSettingsOut(BaseModel):
    system_name: str
    has_logo: bool
    about_text: str = ""
    booklet_course_sales_enabled: bool = False
    course_exam_b2c_sales_enabled: bool = False


class AdminSettingsOut(BaseModel):
    system_name: str
    has_logo: bool
    about_text: str = ""
    scan_price_per_sheet: float = 0.0
    booklet_course_sales_enabled: bool = False
    course_exam_b2c_sales_enabled: bool = False


class SettingsUpdate(BaseModel):
    system_name: str = Field(..., min_length=1, max_length=255)
    about_text: str | None = Field(default=None, max_length=8000)
    scan_price_per_sheet: float | None = Field(
        default=None, ge=0, description="Hər yoxlanan cavab kartı üçün qiymət (AZN)"
    )
