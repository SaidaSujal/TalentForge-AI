#!/usr/bin/env python3
"""
TalentForge AI — Optional Manual Live NVIDIA NIM Validation Script (Subphase 3.8)
===================================================================================
OPTIONAL manual connectivity and live response validation script for NVIDIA NIM.

SAFETY & PRIVACY GUARANTEES:
1. NEVER executes automatically in CI, pytest, startup, or health endpoints.
2. Requires explicit environment variable: RUN_LIVE_NVIDIA_VALIDATION=true.
3. Requires real key placed manually by user in local untracked .env.
4. Requires AI_MAX_RETRIES=0 to guarantee exactly one HTTP attempt.
5. Uses 1 single low-cost synthetic completion request (task: jd_generation).
6. Uses strictly synthetic input (ZERO database HR records, candidate data, or PII).
7. Completely redacts API keys and credentials from console output ([REDACTED]).
8. Suppresses SQL parameter echo to prevent PII and token value leakage.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
import uuid

from app.core.config import settings
from app.db.models import Company, User
from app.db.session import AsyncSessionLocal
from app.services.ai.orchestrator import ai_engine
from app.services.ai.validation.contracts import ValidationStatus

# Live request max completion tokens budget limit
LIVE_MAX_TOKENS_BUDGET: int = 512


def redact_secret(val: str) -> str:
    """Safely redact API keys completely for terminal output."""
    return "[REDACTED]"


async def run_live_nvidia_validation() -> bool:
    # Suppress SQLAlchemy engine bound parameter value echo logs
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine.Engine").setLevel(logging.WARNING)

    print("=====================================================================")
    print("  TALENTFORGE AI — MANUAL LIVE NVIDIA NIM CONNECTIVITY VALIDATION   ")
    print("=====================================================================\n")

    # Guard 1: Check explicit opt-in flag
    opt_in = os.getenv("RUN_LIVE_NVIDIA_VALIDATION", "false").lower() in (
        "true",
        "1",
        "yes",
    )
    if not opt_in:
        print("  \033[93m[SKIPPED] OPT-IN FLAG MISSING\033[0m")
        print("  Set RUN_LIVE_NVIDIA_VALIDATION=true to run live provider validation.")
        print("  This tool will not execute automatically.\n")
        return True  # Exit cleanly without failure when opt-in is absent

    # Guard 2: Verify AI_MAX_RETRIES is set to 0 for exactly 1 HTTP attempt
    if settings.ai_max_retries != 0:
        print(
            f"  \033[91m[FAIL] AI_MAX_RETRIES IS {settings.ai_max_retries} (MUST BE 0)\033[0m"
        )
        print(
            "  Live validation requires AI_MAX_RETRIES=0 in .env to enforce exactly one HTTP attempt."
        )
        return False

    # Guard 3: Verify non-placeholder NVIDIA API key in central Settings
    key = (
        settings.nvidia_api_key
        if settings.ai_provider.lower() == "nvidia"
        else settings.ai_api_key
    )
    if not key or key.strip() in (
        "",
        "your-api-key-here",
        "nvapi-placeholder",
        "mock-key",
    ):
        print("  \033[91m[FAIL] INVALID OR MISSING CREDENTIALS\033[0m")
        print(
            "  Please place a valid NVIDIA API key in your untracked local .env file."
        )
        return False

    # Guard 4: Verify provider configuration
    provider = settings.ai_provider.lower()
    if provider not in ("openai_compatible", "nvidia"):
        print(f"  \033[91m[FAIL] INVALID PROVIDER SETTING: '{provider}'\033[0m")
        print(
            "  Set AI_PROVIDER=openai_compatible in local .env to route to NVIDIA NIM."
        )
        return False

    print(f"  [CONFIG] Provider: {provider}")
    print(f"  [CONFIG] Base URL: {settings.nvidia_base_url}")
    print("  [CONFIG] Key: [REDACTED]")
    print("  [SAFETY] Input: 100% synthetic mock payload (zero DB/HR data)")
    print(
        f"  [SAFETY] Enforced Budget: max 1 request, {LIVE_MAX_TOKENS_BUDGET} max_tokens, 0 retries\n"
    )

    start_time = time.perf_counter()

    try:
        async with AsyncSessionLocal() as session:
            # Create temporary tenant for live check
            company = Company(
                name="Live Check Corp", slug=f"live-corp-{uuid.uuid4().hex[:6]}"
            )
            session.add(company)
            await session.flush()
            user = User(
                company_id=company.id,
                email=f"live.user.{uuid.uuid4().hex[:6]}@testcorp.com",
                password_hash="mock_hash",
                role="hr_manager",
            )
            session.add(user)
            await session.flush()

            # Single synthetic request through real AIEngine path with max_tokens budget
            result = await ai_engine.execute(
                db=session,
                company_id=company.id,
                user_id=user.id,
                task_type="jd_generation",
                module="jd_generator",
                prompt_variables={
                    "job_title": "Synthetic QA Engineer",
                    "department": "Engineering",
                    "requirements": "Python testing",
                },
                bypass_cache=True,
                max_tokens=LIVE_MAX_TOKENS_BUDGET,
            )
            await session.rollback()

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        print(f"  [RESULT] Execution Mode: {result.execution_mode.value}")
        print(f"  [RESULT] Routed Model: {result.model_used}")
        print(f"  [RESULT] Prompt Tokens: {result.prompt_tokens}")
        print(f"  [RESULT] Completion Tokens: {result.completion_tokens}")
        print(f"  [RESULT] Latency: {elapsed_ms:.1f} ms")
        print(f"  [RESULT] Estimated Cost: ${result.estimated_cost:.6f}")
        print(
            f"  [RESULT] Validation Status: {result.structured_result.validation_status.value}"
        )
        print("  [RESULT] Transaction Cleanup: DB session rolled back cleanly")

        # Verify completion token budget enforcement
        if result.completion_tokens > LIVE_MAX_TOKENS_BUDGET:
            print(
                f"\n  \033[91m[FAIL] Completion tokens ({result.completion_tokens}) exceeded budget ({LIVE_MAX_TOKENS_BUDGET})\033[0m\n"
            )
            return False

        if result.structured_result.validation_status in (
            ValidationStatus.VALID,
            ValidationStatus.DETERMINISTIC_REPAIRED,
        ):
            print(
                "\n---------------------------------------------------------------------"
            )
            print("\033[92m  LIVE NVIDIA NIM CONNECTIVITY VALIDATION: SUCCESS!\033[0m")
            print(
                "  Provider adapter, routing, API key, and response parsing verified live!"
            )
            print(
                "---------------------------------------------------------------------\n"
            )
            return True
        else:
            print(
                "\n---------------------------------------------------------------------"
            )
            print("\033[91m  LIVE NVIDIA NIM CONNECTIVITY VALIDATION: FAILED\033[0m")
            print("  Structured output validation failed for live provider response.")
            print(
                "---------------------------------------------------------------------\n"
            )
            return False

    except Exception as e:
        print(f"\n  \033[91m[ERROR] Live validation failed: {str(e)}\033[0m\n")
        return False


def main():
    success = asyncio.run(run_live_nvidia_validation())
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
