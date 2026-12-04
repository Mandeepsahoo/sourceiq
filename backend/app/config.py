import os
from pathlib import Path, PurePosixPath

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from app.datetime_utils import validate_business_timezone

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
VERCEL_TASK_ROOT = PurePosixPath("/var/task")
VERCEL_RUNTIME = os.name != "nt" and (
    bool(os.getenv("VERCEL"))
    or PurePosixPath(os.getcwd()).is_relative_to(VERCEL_TASK_ROOT)
)
DEFAULT_DATABASE_URL = (
    "sqlite:////tmp/sourceiq/data/sourceiq.db"
    if VERCEL_RUNTIME
    else "sqlite:///./data/sourceiq.db"
)
DEFAULT_SUPPLIER_STORAGE_DIR = (
    Path("/tmp/sourceiq/supplier-objects") if VERCEL_RUNTIME else None
)


def _relocate_vercel_sqlite_url(value: str, cwd: str | None = None, os_name: str | None = None) -> str:
    current_dir = cwd or os.getcwd()
    platform = os_name or os.name
    task_root = VERCEL_TASK_ROOT
    if platform == "nt" or not PurePosixPath(current_dir).is_relative_to(task_root):
        return value

    url = make_url(value)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return value

    configured_path = PurePosixPath(url.database)
    try:
        relative_path = configured_path.relative_to(task_root) if configured_path.is_absolute() else configured_path
    except ValueError:
        return value
    if not relative_path.parts or relative_path.parts[0] == "..":
        return value
    writable_path = PurePosixPath("/tmp/sourceiq") / relative_path
    return url.set(database=writable_path.as_posix()).render_as_string(hide_password=False)


def _relocate_vercel_storage_path(value: Path | str | None, cwd: str | None = None, os_name: str | None = None):
    if value is None:
        return value
    current_dir = cwd or os.getcwd()
    platform = os_name or os.name
    task_root = VERCEL_TASK_ROOT
    if platform == "nt" or not PurePosixPath(current_dir).is_relative_to(task_root):
        return value

    configured_path = PurePosixPath(str(value))
    try:
        relative_path = configured_path.relative_to(task_root) if configured_path.is_absolute() else configured_path
    except ValueError:
        return value
    if not relative_path.parts or relative_path.parts[0] == "..":
        return value
    return Path((PurePosixPath("/tmp/sourceiq") / relative_path).as_posix())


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

    @field_validator("database_url")
    @classmethod
    def use_writable_vercel_database_path(cls, value: str) -> str:
        return _relocate_vercel_sqlite_url(value)

    @field_validator("supplier_storage_dir", mode="before")
    @classmethod
    def use_writable_vercel_supplier_storage(cls, value: Path | str | None):
        return _relocate_vercel_storage_path(value)
