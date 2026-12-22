"""Centralized configuration for SENTINEL AI backend."""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_data_dir() -> Path:
    """Return platform-appropriate local application data directory."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "SENTINEL AI"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "SENTINEL AI"
    xdg = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return xdg / "sentinel-ai"


class Settings(BaseSettings):
    """Application settings loaded from environment variables (`SENTINEL_*`)."""

    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SENTINEL AI"
    app_version: str = "0.1.0"
    environment: str = "production"
    api_prefix: str = "/api/v1"

    # Network & sidecar security
    host: str = "127.0.0.1"
    port: int = 8765
    ipc_token: str | None = None
    require_ipc_token: bool = True
    cors_origins: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "tauri://localhost",
            "https://tauri.localhost",
        ]
    )

    # Storage & Database
    data_dir: Path = Field(default_factory=default_data_dir)
    database_url: str | None = None
    db_echo: bool = False

    # Cryptography & Authentication
    master_key: str | None = None
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # Privacy, Retention & Security Policy Defaults
    store_raw_prompts: bool = False
    default_retention_days: int = 90
    approval_ttl_minutes: int = 30
    demo_mode: bool = False

    # Rate Limiting
    rate_limit_requests: int = 240
    rate_limit_window_seconds: int = 60

    # Telemetry & Optional Integrations
    otel_enabled: bool = False
    otel_service_name: str = "sentinel-ai-backend"
    langfuse_enabled: bool = False
    langfuse_host: str | None = None

    @property
    def resolved_data_dir(self) -> Path:
        """Ensure and return the local data directory."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir

    @property
    def resolved_database_url(self) -> str:
        """Return async SQLAlchemy URL (SQLite default, PostgreSQL-compatible)."""
        if self.database_url:
            return self.database_url
        db_path = (self.resolved_data_dir / "sentinel.db").as_posix()
        return f"sqlite+aiosqlite:///{db_path}"

    @property
    def sync_database_url(self) -> str:
        """Return synchronous SQLAlchemy URL for Alembic migrations."""
        url = self.resolved_database_url
        if url.startswith("sqlite+aiosqlite://"):
            return url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        if url.startswith("postgresql+asyncpg://"):
            return url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        return url

    @property
    def backups_dir(self) -> Path:
        """Directory storing database backups."""
        path = self.resolved_data_dir / "backups"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def reports_dir(self) -> Path:
        """Directory storing generated PDF/CSV security reports."""
        path = self.resolved_data_dir / "reports"
        path.mkdir(parents=True, exist_ok=True)
        return path


_SETTINGS_OVERRIDE: Settings | None = None


def set_settings_override(settings: Settings | None) -> None:
    """Explicitly set or clear an override Settings instance (used in tests and custom runners)."""
    global _SETTINGS_OVERRIDE
    _SETTINGS_OVERRIDE = settings
    get_settings.cache_clear()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached or explicitly overridden settings instance."""
    if _SETTINGS_OVERRIDE is not None:
        return _SETTINGS_OVERRIDE
    return Settings()
