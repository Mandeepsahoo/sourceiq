import os
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.datetime_utils import validate_business_timezone

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
VERCEL_RUNTIME = bool(os.getenv("VERCEL")) and os.name != "nt"
DEFAULT_DATABASE_URL = (
    "sqlite:////tmp/sourceiq/data/sourceiq.db"
    if VERCEL_RUNTIME
    else "sqlite:///./data/sourceiq.db"
)
DEFAULT_SUPPLIER_STORAGE_DIR = (
    Path("/tmp/sourceiq/supplier-objects") if VERCEL_RUNTIME else None
)


class Settings(BaseSettings):
    app_name: str = "SourceIQ API"
    database_url: str = DEFAULT_DATABASE_URL
    cors_origins: list[str] = ["http://localhost:5173"]
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    extraction_openai_model: str | None = None
    rfx_business_timezone: str = "Asia/Kolkata"
    rfx_date_only_deadline_hour: int = Field(default=17, ge=0, le=23)
    supplier_storage_dir: Path | None = DEFAULT_SUPPLIER_STORAGE_DIR

    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("rfx_business_timezone")
    @classmethod
    def validate_rfx_business_timezone(cls, value: str) -> str:
        return validate_business_timezone(value)
