"""
TalentForge AI — Environment Validator Script
=============================================
Run this script before starting the application to verify all required
environment variables are set and have non-placeholder values.

Usage:
    python scripts/validate_env.py

Exit codes:
    0 — all checks passed
    1 — one or more checks failed
"""

from __future__ import annotations

import os
import sys
from typing import List

# Load .env file if it exists
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    print("[WARN] python-dotenv not installed — reading from system environment only")


# ─── Required Variables ───────────────────────────────────────────────────────

# Values that indicate the variable is still a placeholder
PLACEHOLDER_VALUES: frozenset[str] = frozenset(
    {
        "change-me-to-a-random-64-char-string",
        "changeme",
        "your-secret-key",
        "nvapi-your-key-here",
        "your-key-here",
        "postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require",
        "",
    }
)


def check_env() -> bool:
    """
    Check all required environment variables.
    Returns True if all checks pass, False if any fail.
    """
    errors: List[str] = []
    warnings: List[str] = []

    print("=" * 60)
    print("TalentForge AI — Environment Validation")
    print("=" * 60)

    # Determine AI provider
    ai_provider = os.environ.get("AI_PROVIDER", "mock").lower()

    # Core variables required in all configurations
    required_vars = [
        ("APP_NAME", "Application name"),
        ("APP_ENV", "Application environment (development/staging/production)"),
        ("SECRET_KEY", "Secret key for cryptographic operations"),
        ("DATABASE_URL", "Neon PostgreSQL connection URL"),
        ("ALLOWED_ORIGINS", "Comma-separated CORS allowed origins"),
        ("AI_PROVIDER", "AI Provider to load (mock/nvidia/openai_compatible)"),
    ]

    # Provider-specific checks
    if ai_provider == "nvidia":
        required_vars.append(("NVIDIA_API_KEY", "NVIDIA NIM API key"))
    elif ai_provider == "openai_compatible":
        required_vars.append(("AI_API_KEY", "Generic AI API Key"))
        required_vars.append(("AI_BASE_URL", "Generic AI Base URL"))
    elif ai_provider == "mock":
        # Log that NIM key is optional in mock mode
        print("  ℹ AI_PROVIDER is 'mock' — NVIDIA_API_KEY and AI_API_KEY are optional")

    for var_name, description in required_vars:
        value = os.environ.get(var_name, "")
        if not value:
            errors.append(f"  ✗ {var_name} — MISSING ({description})")
        elif value in PLACEHOLDER_VALUES:
            errors.append(
                f"  ✗ {var_name} — PLACEHOLDER VALUE (replace with real value)"
            )
        else:
            # Mask sensitive values in output
            if any(
                secret in var_name.lower()
                for secret in ("key", "password", "secret", "url")
            ):
                display = value[:6] + "..." + value[-4:] if len(value) > 12 else "***"
            else:
                display = value
            print(f"  ✓ {var_name} = {display}")

    # Log dynamic validation size
    global REQUIRED_VARS_COUNT
    REQUIRED_VARS_COUNT = len(required_vars)

    # Warn about development-only settings
    app_env = os.environ.get("APP_ENV", "development")
    if app_env == "production":
        secret_key = os.environ.get("SECRET_KEY", "")
        if len(secret_key) < 32:
            warnings.append(
                "  ⚠ SECRET_KEY should be at least 64 characters in production"
            )

    db_url = os.environ.get("DATABASE_URL", "")
    if db_url and "sslmode=require" not in db_url:
        warnings.append(
            "  ⚠ DATABASE_URL should include ?sslmode=require for Neon PostgreSQL"
        )

    # Print results
    print()
    if warnings:
        print("Warnings:")
        for w in warnings:
            print(w)
        print()

    if errors:
        print("Errors:")
        for e in errors:
            print(e)
        print()
        print(
            f"✗ {len(errors)} check(s) failed. Fix the above errors before starting the application."
        )
        return False

    print(f"✓ All {REQUIRED_VARS_COUNT} environment variable checks passed.")
    return True


if __name__ == "__main__":
    success = check_env()
    sys.exit(0 if success else 1)
