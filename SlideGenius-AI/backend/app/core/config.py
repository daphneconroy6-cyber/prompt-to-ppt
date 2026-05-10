"""
Typed, validated configuration loaded from environment variables / .env file.

All secrets are read from the environment. No defaults that include keys.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Central settings for SlideGenius AI."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_name: str = Field(default="SlideGenius AI")
    app_env: str = Field(default="development")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000)
    app_reload: bool = Field(default=True)
    log_level: str = Field(default="INFO")

    # --- xAI / Grok ---
    xai_api_key: Optional[str] = Field(default=None)
    xai_base_url: str = Field(default="https://api.x.ai/v1")

    grok_planner_model: str = Field(default="grok-4.3")
    grok_research_model: str = Field(default="grok-4.3")
    grok_writer_model: str = Field(default="grok-4.3")
    grok_fast_model: str = Field(default="grok-4-fast-non-reasoning")
    grok_critic_model: str = Field(default="grok-4.3")
    grok_design_model: str = Field(default="grok-4.3")
    grok_json_repair_model: str = Field(default="grok-4-fast-non-reasoning")

    ai_timeout_seconds: int = Field(default=120)
    ai_max_retries: int = Field(default=3)
    ai_web_search_enabled: bool = Field(default=True)
    per_slide_research_enabled: bool = Field(default=True)

    # --- Image providers (all optional) ---
    unsplash_access_key: Optional[str] = Field(default=None)
    pexels_api_key: Optional[str] = Field(default=None)
    pixabay_api_key: Optional[str] = Field(default=None)
    openverse_client_id: Optional[str] = Field(default=None)
    openverse_client_secret: Optional[str] = Field(default=None)

    # --- Generation defaults ---
    default_slide_count: int = Field(default=12)
    min_slide_count: int = Field(default=6)
    max_slide_count: int = Field(default=30)
    default_language: str = Field(default="English")
    default_style: str = Field(default="liquid_glass")
    default_brand_name: str = Field(default="SlideGenius AI")

    # --- Directories (relative to project root) ---
    output_dir: str = Field(default="output")
    upload_dir: str = Field(default="uploads")
    temp_image_dir: str = Field(default="temp_images")
    cache_dir: str = Field(default="cache")

    # ----- Validators -----
    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        u = v.upper()
        if u not in valid:
            return "INFO"
        return u

    @field_validator("min_slide_count", "max_slide_count", "default_slide_count")
    @classmethod
    def _validate_slide_counts(cls, v: int) -> int:
        if v < 1:
            return 1
        if v > 100:
            return 100
        return v

    # ----- Convenience -----
    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT

    @property
    def output_path(self) -> Path:
        return (PROJECT_ROOT / self.output_dir).resolve()

    @property
    def upload_path(self) -> Path:
        return (PROJECT_ROOT / self.upload_dir).resolve()

    @property
    def temp_image_path(self) -> Path:
        return (PROJECT_ROOT / self.temp_image_dir).resolve()

    @property
    def cache_path(self) -> Path:
        return (PROJECT_ROOT / self.cache_dir).resolve()

    def required_directories(self) -> List[Path]:
        return [self.output_path, self.upload_path, self.temp_image_path, self.cache_path]

    def ensure_directories(self) -> None:
        for p in self.required_directories():
            p.mkdir(parents=True, exist_ok=True)

    def has_xai_key(self) -> bool:
        return bool(self.xai_api_key and self.xai_api_key.strip())

    def configured_image_providers(self) -> List[str]:
        providers: List[str] = []
        if self.unsplash_access_key:
            providers.append("unsplash")
        if self.pexels_api_key:
            providers.append("pexels")
        if self.pixabay_api_key:
            providers.append("pixabay")
        if self.openverse_client_id and self.openverse_client_secret:
            providers.append("openverse")
        # OpenVerse also works without auth (rate-limited), include it as fallback
        if "openverse" not in providers:
            providers.append("openverse")
        return providers


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Singleton accessor for application settings."""
    return Settings()
