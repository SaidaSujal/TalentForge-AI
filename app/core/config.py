"""
TalentForge AI — Settings Management
=====================================
Reads all configuration from environment variables via Pydantic Settings.
Never hardcode secrets — every value must come from .env or the environment.

Usage:
    from app.core.config import settings
    db_url = settings.database_url
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application configuration loaded from environment variables.
    All fields are read-only after construction.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    app_name: str = "TalentForge AI"
    app_env: str = "development"  # development | staging | production
    secret_key: str  # Required — no default — must be in .env

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str  # Required — must be postgresql+psycopg://...

    # ── NVIDIA NIM ────────────────────────────────────────────────────────────
    nvidia_api_key: str = ""  # Can be empty during Phase 1 (no AI calls yet)
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_small_model: str = "meta/llama-3.1-8b-instruct"
    nvidia_large_model: str = "meta/llama-3.1-70b-instruct"
    nvidia_advanced_model: str = "nvidia/llama-3.3-nemotron-super-49b-v1.5"
    nvidia_embedding_model: str = "nvidia/nv-embed-v1"

    # ── Generic AI Settings ───────────────────────────────────────────────────
    ai_provider: str = "mock"
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_request_timeout_sec: int = 15
    ai_max_retries: int = 3
    ai_backoff_factor: float = 2.0
    ai_max_tokens_budget: int = 4096

    @model_validator(mode="after")
    def validate_ai_settings(self) -> Settings:
        allowed_providers = {"nvidia", "mock", "openai_compatible"}
        if self.ai_provider.lower() not in allowed_providers:
            raise ValueError(f"AI_PROVIDER must be one of {allowed_providers}")

        if not (1 <= self.ai_request_timeout_sec <= 60):
            raise ValueError("AI_REQUEST_TIMEOUT_SEC must be between 1 and 60")

        if not (0 <= self.ai_max_retries <= 5):
            raise ValueError("AI_MAX_RETRIES must be between 0 and 5")

        if not (1.0 <= self.ai_backoff_factor <= 5.0):
            raise ValueError("AI_BACKOFF_FACTOR must be between 1.0 and 5.0")

        if not (512 <= self.ai_max_tokens_budget <= 16384):
            raise ValueError("AI_MAX_TOKENS_BUDGET must be between 512 and 16384")

        if self.ai_provider.lower() == "nvidia":
            if not self.nvidia_api_key or self.nvidia_api_key.strip() == "":
                raise ValueError(
                    "NVIDIA_API_KEY must not be empty when AI_PROVIDER is 'nvidia'"
                )
            if any(
                p in self.nvidia_api_key.lower()
                for p in ["placeholder", "your-key-here"]
            ):
                raise ValueError(
                    "NVIDIA_API_KEY must not be a placeholder value when AI_PROVIDER is 'nvidia'"
                )

        if self.ai_provider.lower() == "openai_compatible":
            if not self.ai_api_key or self.ai_api_key.strip() == "":
                raise ValueError(
                    "AI_API_KEY must not be empty when AI_PROVIDER is 'openai_compatible'"
                )
            if any(
                p in self.ai_api_key.lower() for p in ["placeholder", "your-key-here"]
            ):
                raise ValueError(
                    "AI_API_KEY must not be a placeholder value when AI_PROVIDER is 'openai_compatible'"
                )

        return self

    # ── CORS ──────────────────────────────────────────────────────────────────
    # Comma-separated list parsed into a Python list
    allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # ── File Upload ───────────────────────────────────────────────────────────
    max_upload_size_mb: int = 10

    # ── AI Response Cache ─────────────────────────────────────────────────────
    cache_ttl_hours: int = 24

    # ── Rate Limiting ─────────────────────────────────────────────────────────
    rate_limit_public: str = "20/minute"
    rate_limit_ai: str = "10/minute"
    rate_limit_auth: str = "5/minute"

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: str = "INFO"

    # ── Demo / Multi-Tenant Placeholder ──────────────────────────────────────
    demo_company_id: str = "00000000-0000-0000-0000-000000000001"
    demo_user_id: str = "00000000-0000-0000-0000-000000000001"

    # ── Computed Properties ───────────────────────────────────────────────────

    @property
    def is_production(self) -> bool:
        """True when running in a production environment."""
        return self.app_env.lower() == "production"

    @property
    def is_development(self) -> bool:
        """True when running in a development environment."""
        return self.app_env.lower() == "development"

    @property
    def allowed_origins_list(self) -> List[str]:
        """Parse the comma-separated ALLOWED_ORIGINS string into a list."""
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def max_upload_size_bytes(self) -> int:
        """Convert the max upload size from MB to bytes."""
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the cached Settings singleton.
    Using lru_cache ensures .env is read once at startup, not on every import.
    """
    return Settings()


# Module-level singleton — import this throughout the application
settings: Settings = get_settings()
