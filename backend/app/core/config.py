from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))

# Safely resolve project root whether running from repo root (`smart-hrms/`)
# or from `backend/` deployed separately on Vercel (`/var/task/`).
_parents = Path(__file__).resolve().parents
if len(_parents) > 3 and (_parents[3] / "backend").exists():
    BASE_DIR = _parents[3]
else:
    BASE_DIR = _parents[2] if len(_parents) > 2 else _parents[-1]

_DEFAULT_UPLOAD_DIR = (
    "/tmp/smart_hrms_uploads/profiles"
    if IS_VERCEL
    else str(BASE_DIR / "backend" / "uploads" / "profiles")
)
_DEFAULT_DB_URL = (
    "sqlite:////tmp/smart_hrms.db"
    if IS_VERCEL
    else "mysql+pymysql://root:password@localhost:3306/smart_hrms?charset=utf8mb4"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Smart HRMS"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "dev-only-change-in-production-super-secret-key-at-least-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    ACTIVATION_TOKEN_EXPIRE_HOURS: int = 72
    RESET_TOKEN_EXPIRE_MINUTES: int = 30

    DATABASE_URL: str = _DEFAULT_DB_URL

    CORS_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000"

    # Exadel CompreFace Defaults (docker-compose.compreface.yml runs on :8001 to avoid colliding with API on :8000)
    COMPREFACE_BASE_URL: str = "http://localhost:8001"
    COMPREFACE_TIMEOUT_SECONDS: int = 15
    COMPREFACE_SIMILARITY_THRESHOLD: float = 0.80
    COMPREFACE_DET_PROB_THRESHOLD: float = 0.80
    COMPREFACE_FACE_PLUGINS: str = "landmarks"
    COMPREFACE_REQUIRE_API_KEY: bool = True

    # SMTP (optional; logs to backend/outbox.log when empty)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "no-reply@smarthrms.local"
    SMTP_USE_TLS: bool = True

    # Optional HTTPS Email API providers (recommended on serverless hosts like Vercel)
    BREVO_API_KEY: str = ""
    RESEND_API_KEY: str = ""

    FRONTEND_BASE_URL: str = "http://127.0.0.1:8000"
    SETTINGS_ENCRYPTION_KEY: str = "dev-only-settings-encryption-key-change-in-prod"

    MAX_UPLOAD_SIZE_MB: int = 5
    UPLOAD_DIR: str = _DEFAULT_UPLOAD_DIR

    RATE_LIMIT_AUTH_REQUESTS: int = 30
    RATE_LIMIT_AUTH_WINDOW_SECONDS: int = 60
    RATE_LIMIT_FACE_REQUESTS: int = 40
    RATE_LIMIT_FACE_WINDOW_SECONDS: int = 60

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        return origins or ["http://127.0.0.1:8000"]


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
