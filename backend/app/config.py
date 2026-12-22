from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    project_name: str = "OMR Exam System"
    environment: str = "development"
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    cors_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = 120
    # Mobile deep link scheme for payment return
    mobile_app_scheme: str = "imtahansistemi"
    # Optional SİMA OAuth stub (Phase 3)
    sima_enabled: bool = False
    sima_client_id: str | None = None
    sima_auth_url: str | None = None

    # If set, POST /api/auth/bootstrap-admin requires matching X-Bootstrap-Token header or body setup_token
    bootstrap_setup_token: str | None = None

    database_url: str
    sync_database_url: str

    celery_broker_url: str
    celery_result_backend: str
    # 0 = os.cpu_count(); server resursuna görə miqyas
    celery_concurrency: int = 0

    minio_endpoint: str
    minio_root_user: str
    minio_root_password: str
    minio_secure: bool = False
    minio_bucket_uploads: str = "uploads"
    minio_bucket_reports: str = "reports"
    minio_bucket_sheets: str = "answer-sheets"
    # Disk həcmi üçün yol (Docker-də adətən /; host mount varsa məs. /data)
    storage_disk_path: str = "/"

    omr_service_url: str = "http://omr-service:8001"
    omr_confidence_threshold: float = 0.85
    # 0 = os.cpu_count()
    omr_uvicorn_workers: int = 0

    wallet_enabled: bool = False

    # Payriff Gateway API V3 — https://docs.payriff.com/
    payriff_merchant_id: str | None = None
    payriff_secret_key: str | None = None
    # Optional override; default https://api.payriff.com/api/v3
    payriff_checkout_base: str | None = None

    # ePoint.az
    epoint_public_key: str | None = None
    epoint_private_key: str | None = None

    # Kapital Bank HPP (Order_SMS)
    kapital_username: str | None = None
    kapital_password: str | None = None
    kapital_test_mode: bool = True

    # Public app base for absolute return URLs (e.g. https://bilik.sayt.cam)
    public_app_url: str | None = None
    # Cloudflare / ops alias — merged into public_app_url when that is empty
    public_url: str | None = None

    # Firebase Cloud Messaging (HTTP v1)
    push_enabled: bool = False
    firebase_project_id: str | None = None
    firebase_credentials_path: str | None = None

    # OpenAI — sual izahı AI chat
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    # Anthropic Claude — sual yaratma / yoxlama
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    ai_chat_enabled: bool = True
    ai_chat_max_history: int = 12

    # Telegram (açıq kanallardan dərslik/test idxalı) — my.telegram.org-dan alınır
    telegram_api_id: int | None = None
    telegram_api_hash: str | None = None

    # Kurs PDF kitabça satışı (Sessiya→növ→sinif). Son mərhələyə qədər OFF.
    booklet_course_sales_enabled: bool = False
    # M4: entitlement view token müddəti (dəqiqə)
    booklet_view_token_expire_minutes: int = 5
    # N0+: B2C kurs imtahan satışı. Default OFF; N1+ mərhələlərində açılacaq.
    course_exam_b2c_sales_enabled: bool = False

    @model_validator(mode="after")
    def _merge_public_url_alias(self) -> "Settings":
        if not (self.public_app_url or "").strip() and (self.public_url or "").strip():
            self.public_app_url = self.public_url.strip().rstrip("/")
        elif self.public_app_url:
            self.public_app_url = self.public_app_url.strip().rstrip("/")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


UserRole = Literal["admin", "manager", "operator", "teacher", "student"]
