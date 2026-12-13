from pathlib import Path
from urllib.parse import urlsplit
import os
import json
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[2]


def models_yaml_path() -> Path:
    primary = ROOT / "config/models.yaml"
    return primary if primary.is_file() else BACKEND_DIR / "bundled/models.yaml"


def alembic_ini_path() -> Path:
    primary = ROOT / "backend/alembic.ini"
    return primary if primary.is_file() else BACKEND_DIR / "alembic.ini"


def students_fixture_path() -> Path:
    primary = ROOT / "data/at_risk_fixture/students.json"
    return primary if primary.is_file() else BACKEND_DIR / "bundled/students.json"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)
    data_dir: Path = ROOT / ".runtime-v3"
    ollama_url: str = "http://127.0.0.1:11434"
    dev_mode: bool = False
    dev_token: SecretStr = SecretStr("")
    offline: bool = False
    cloud_enabled: bool = False
    free_confirmed: bool = False
    secure_cookie: bool = False
    session_hours: int = Field(default=12, ge=1, le=72)
    groq_key: SecretStr = SecretStr("")
    lease_seconds: int = Field(default=15, ge=3, le=300)
    poll_seconds: float = Field(default=0.25, ge=0.05, le=5)
    source_max_bytes: int = Field(default=10*1024*1024, ge=1024, le=10*1024*1024)
    source_max_pages: int = Field(default=30, ge=1, le=30)
    source_max_chars: int = Field(default=50000, ge=100, le=50000)
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:4173", "http://localhost:4173", "http://127.0.0.1:8765", "http://localhost:8765")
    allow_same_origin: bool = False
    inline_worker: bool = False

    @field_validator("data_dir")
    @classmethod
    def local_path(cls, value):
        if str(value).startswith(("\\\\", "//")):
            raise ValueError("Use a local disk, not a network share")
        return value.expanduser().resolve()

    @field_validator("ollama_url")
    @classmethod
    def loopback(cls, value):
        url = urlsplit(value)
        if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.username or url.password or url.query or url.fragment or url.path not in {"", "/"}:
            raise ValueError("Ollama must use a plain loopback HTTP endpoint")
        return value.rstrip("/")

    @property
    def db_path(self):
        return self.data_dir / "records.sqlite3"

    def operator_token(self):
        return self.dev_token.get_secret_value()


def load_settings():
    values = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
    names = {"data_dir": "PG_DATA_DIR", "ollama_url": "OLLAMA_BASE_URL", "dev_mode": "PG_DEV_MODE",
             "dev_token": "PG_DEV_TOKEN", "offline": "PG_OFFLINE", "cloud_enabled": "PG_CLOUD_ENABLED",
             "free_confirmed": "GROQ_FREE_PLAN_CONFIRMED", "groq_key": "GROQ_API_KEY",
             "secure_cookie": "PG_SECURE_COOKIE", "session_hours": "PG_SESSION_HOURS",
             "lease_seconds": "PG_LEASE_SECONDS", "poll_seconds": "PG_POLL_SECONDS",
             "source_max_bytes": "PG_SOURCE_MAX_BYTES", "source_max_pages": "PG_SOURCE_MAX_PAGES",
             "source_max_chars": "PG_SOURCE_MAX_CHARS"}
    try:
        settings = Settings(**{field: values[key] for field, key in names.items() if values.get(key) not in (None, "")})
    except ValidationError as exc:
        fields = ", ".join(str(item["loc"][0]) for item in exc.errors(include_input=False))
        raise ValueError("Invalid configuration fields: " + fields) from None
    credentials = settings.data_dir / "development.json"
    if settings.dev_mode and not settings.operator_token() and credentials.is_file():
        settings.dev_token = SecretStr(json.loads(credentials.read_text(encoding="utf-8"))["operator_token"])
    return settings
