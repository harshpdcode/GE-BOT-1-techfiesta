"""Server-side configuration loaded from .env (never exposed to browser)."""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
RUNTIME_DATA_DIR = Path(os.environ.get("VERCEL_RUNTIME_DATA_DIR", "/tmp/ge-bot-1")) if os.environ.get("VERCEL") else ROOT_DIR / "apps" / "api"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "GE-BOT-1"
    app_env: str = "development"
    database_url: str = f"sqlite:///{(ROOT_DIR / 'ge-bot-1.db').as_posix()}"

    # Gemini (server-side only)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    gemini_tts_model: str = ""

    # Open-Meteo
    open_meteo_base_url: str = "https://api.open-meteo.com/v1"
    weather_cache_ttl_seconds: int = 3600

    # Community outbreak alerts (N confirmed reports within X km in Y days)
    outbreak_min_cases: int = 3
    outbreak_radius_km: float = 10.0
    outbreak_window_days: int = 14

    # Security & upload limits
    jwt_secret: str = "dev-local-secret-change-in-production"
    access_token_minutes: int = 20
    refresh_token_days: int = 14
    cookie_secure: bool = False
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000"
    demo_mode: bool = True
    allow_simulator: bool = True
    max_upload_mb: int = 8
    rate_limit_login_per_min: int = 15
    rate_limit_scan_per_min: int = 30
    rate_limit_chat_per_min: int = 20
    rate_limit_robot_per_min: int = 120

    # GIS & Zone Defaults
    default_cell_size_m: float = 10.0
    zone_freshness_days: int = 7
    leaf_scan_window_days: int = 14
    robot_offline_minutes: int = 10

    # Configurable knowledge / ML paths
    knowledge_dir: Path = ROOT_DIR / "knowledge"
    ml_dir: Path = ROOT_DIR / "ml"
    uploads_dir: Path = RUNTIME_DATA_DIR / "uploads"
    reports_dir: Path = RUNTIME_DATA_DIR / "reports_out"
    feedback_dir: Path = (RUNTIME_DATA_DIR / "feedback") if os.environ.get("VERCEL") else ROOT_DIR / "ml" / "feedback"
    tts_cache_dir: Path = RUNTIME_DATA_DIR / "tts_cache"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    settings.feedback_dir.mkdir(parents=True, exist_ok=True)
    settings.tts_cache_dir.mkdir(parents=True, exist_ok=True)
    return settings
