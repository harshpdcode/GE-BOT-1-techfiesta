"""Server-side configuration loaded from .env (never exposed to browser)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "KhetRaksha"
    app_env: str = "development"
    database_url: str = f"sqlite:///{(ROOT_DIR / 'khetraksha.db').as_posix()}"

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
    demo_mode: bool = True
    max_upload_mb: int = 8
    rate_limit_scan_per_min: int = 30
    rate_limit_chat_per_min: int = 20

    # Configurable knowledge / ML paths
    knowledge_dir: Path = ROOT_DIR / "knowledge"
    ml_dir: Path = ROOT_DIR / "ml"
    uploads_dir: Path = ROOT_DIR / "apps" / "api" / "uploads"
    feedback_dir: Path = ROOT_DIR / "ml" / "feedback"
    tts_cache_dir: Path = ROOT_DIR / "apps" / "api" / "tts_cache"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.feedback_dir.mkdir(parents=True, exist_ok=True)
    settings.tts_cache_dir.mkdir(parents=True, exist_ok=True)
    return settings
