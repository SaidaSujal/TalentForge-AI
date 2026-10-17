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
from typing import List, Optional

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

    # ── AI Model Configuration (Canonical & Provider-Agnostic) ────────────────
    # Primary model IDs mapped by logical tier. Canonical AI_* settings take
    # strict precedence over any legacy provider-specific settings.
    ai_small_model: str = "meta/llama-3.2-11b-vision-instruct"
    ai_large_model: str = "openai/gpt-oss-20b"
    ai_advanced_model: str = "nvidia/nemotron-3-super-120b-a12b"
    ai_embedding_model: str = "nvidia/nemotron-3-embed-1b"
    ai_embedding_dimensions: int = (
        2048  # Database vector dimension: 2048 (post-migration 0008) or 1024 (legacy)
    )
    ai_backup_chat_model: str = (
        ""  # Configurable backup chat model (generic fallback across chat roles)
    )
    ai_backup_small_model: str = ""
    ai_backup_large_model: str = ""
    ai_backup_advanced_model: str = ""
    ai_enable_backup_chat_fallback: bool = (
        False  # Explicit opt-in only to prevent cost surprise
    )

    # ── Legacy Provider-Specific Settings (Deprecated) ────────────────────────
    # Retained strictly for backward compatibility with deterministic precedence.
    # Canonical AI_* configuration takes absolute precedence over NVIDIA_* settings.
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_small_model: str = "meta/llama-3.2-11b-vision-instruct"
    nvidia_large_model: str = "openai/gpt-oss-20b"
    nvidia_advanced_model: str = "nvidia/nemotron-3-super-120b-a12b"
    nvidia_embedding_model: str = "nvidia/nemotron-3-embed-1b"

    # ── Canonical AI Provider Infrastructure Settings ─────────────────────────
    ai_provider: str = "mock"
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_timeout_seconds: int = 15
    ai_request_timeout_sec: Optional[int] = (
        None  # Backward-compatible alias for ai_timeout_seconds
    )
    ai_max_retries: int = 0  # Release default: 0 retries to prevent quota exhaustion
    ai_backoff_factor: float = 2.0
    ai_max_tokens_budget: int = 4096
    ai_max_tokens_small: int = 1024
    ai_max_tokens_large: int = 2048
    ai_max_tokens_advanced: int = 4096

    @model_validator(mode="after")
    def validate_ai_settings(self) -> Settings:
        allowed_providers = {
            "mock",
            "nvidia",
            "openai_compatible",
            "openai",
            "groq",
            "together",
            "openrouter",
            "ollama",
        }
        provider = self.ai_provider.lower()
        if provider not in allowed_providers:
            raise ValueError(f"AI_PROVIDER must be one of {allowed_providers}")

        # Timeout consolidation: sync ai_request_timeout_sec and ai_timeout_seconds
        if self.ai_request_timeout_sec is not None:
            if not (1 <= self.ai_request_timeout_sec <= 60):
                raise ValueError("AI_REQUEST_TIMEOUT_SEC must be between 1 and 60")
            self.ai_timeout_seconds = self.ai_request_timeout_sec
        else:
            self.ai_request_timeout_sec = self.ai_timeout_seconds

        if not (1 <= self.ai_timeout_seconds <= 60):
            raise ValueError("AI_TIMEOUT_SECONDS must be between 1 and 60")

        if not (0 <= self.ai_max_retries <= 5):
            raise ValueError("AI_MAX_RETRIES must be between 0 and 5")

        if not (1.0 <= self.ai_backoff_factor <= 5.0):
            raise ValueError("AI_BACKOFF_FACTOR must be between 1.0 and 5.0")

        if not (512 <= self.ai_max_tokens_budget <= 16384):
            raise ValueError("AI_MAX_TOKENS_BUDGET must be between 512 and 16384")

        if not (128 <= self.ai_max_tokens_small <= 4096):
            raise ValueError("AI_MAX_TOKENS_SMALL must be between 128 and 4096")

        if not (256 <= self.ai_max_tokens_large <= 8192):
            raise ValueError("AI_MAX_TOKENS_LARGE must be between 256 and 8192")

        if not (512 <= self.ai_max_tokens_advanced <= 16384):
            raise ValueError("AI_MAX_TOKENS_ADVANCED must be between 512 and 16384")

        # Validate external provider keys if configured
        if provider == "nvidia":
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

        elif provider in (
            "openai_compatible",
            "openai",
            "groq",
            "together",
            "openrouter",
        ):
            key_to_check = self.ai_api_key or (
                self.nvidia_api_key if provider == "openai_compatible" else ""
            )
            if not key_to_check or key_to_check.strip() == "":
                raise ValueError(
                    f"AI_API_KEY must not be empty when AI_PROVIDER is '{self.ai_provider}'"
                )
            if any(p in key_to_check.lower() for p in ["placeholder", "your-key-here"]):
                raise ValueError(
                    f"AI_API_KEY must not be a placeholder value when AI_PROVIDER is '{self.ai_provider}'"
                )

        # ── Distinct Model Roles Validation ───────────────────────────────────
        # Enforce that all four model roles use distinct model IDs
        eff_small = (self.ai_small_model or self.nvidia_small_model).strip()
        eff_large = (self.ai_large_model or self.nvidia_large_model).strip()
        eff_adv = (self.ai_advanced_model or self.nvidia_advanced_model).strip()
        eff_emb = (self.ai_embedding_model or self.nvidia_embedding_model).strip()

        configured_roles = {
            "small": eff_small,
            "large": eff_large,
            "advanced": eff_adv,
            "embedding": eff_emb,
        }
        seen_models: dict[str, str] = {}
        for role, model_id in configured_roles.items():
            if not model_id:
                continue
            if model_id in seen_models:
                prev_role = seen_models[model_id]
                raise ValueError(
                    f"Duplicate model ID '{model_id}' assigned to both '{prev_role}' and '{role}' roles. "
                    f"The four model roles (small, large, advanced, embedding) must use four distinct model IDs."
                )
            seen_models[model_id] = role

        if self.ai_embedding_dimensions not in (1024, 2048):
            raise ValueError(
                f"AI_EMBEDDING_DIMENSIONS must be 1024 or 2048, got {self.ai_embedding_dimensions}"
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
