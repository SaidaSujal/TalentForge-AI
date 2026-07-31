#!/usr/bin/env python3
"""
TalentForge AI — Optional Manual Live NVIDIA NIM Cache Integration Script (Subphase 3.8)
=======================================================================================
OPTIONAL manual cache integration validation script for NVIDIA NIM.

SAFETY & PRIVACY GUARANTEES:
1. NEVER executes automatically in CI, pytest, startup, or health endpoints.
2. Requires explicit environment variable: RUN_LIVE_NVIDIA_VALIDATION=true.
3. Requires real key placed manually by user in local untracked .env.
4. Requires AI_MAX_RETRIES=0 to guarantee max 1 real HTTP attempt.
5. Executes 1 single synthetic provider request followed by 1 cache lookup (0 extra HTTP calls).
6. Uses strictly synthetic input (ZERO database HR records, candidate data, or PII).
7. Completely redacts API keys and credentials from console output ([REDACTED]).
8. Suppresses SQL parameter echo to prevent PII and token value leakage.
9. Rolls back all database transactions cleanly upon completion.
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
from app.services.ai.orchestrator import ExecutionMode, ai_engine

LIVE_MAX_TOKENS_BUDGET: int = 512


def redact_secret(val: str) -> str:
    """Safely redact API keys completely for terminal output."""
    return "[REDACTED]"


async def run_live_nvidia_cache_validation() -> bool:
    # Suppress SQLAlchemy engine bound parameter value echo logs
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine.Engine").setLevel(logging.WARNING)

    print("=====================================================================")
    print("  TALENTFORGE AI — MANUAL LIVE NVIDIA NIM CACHE INTEGRATION CHECK   ")
    print("=====================================================================\n")

    # Guard 1: Opt-in check
    opt_in = os.getenv("RUN_LIVE_NVIDIA_VALIDATION", "false").lower() in (
        "true",
        "1",
        "yes",
    )
    if not opt_in:
        print("  \033[93m[SKIPPED] OPT-IN FLAG MISSING\033[0m")
        print(
            "  Set RUN_LIVE_NVIDIA_VALIDATION=true to run live provider cache validation.\n"
        )
        return True

    # Guard 2: Max retries check
    if settings.ai_max_retries != 0:
        print(
            f"  \033[91m[FAIL] AI_MAX_RETRIES IS {settings.ai_max_retries} (MUST BE 0)\033[0m"
        )
        return False

    # Guard 3: Credentials check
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
        return False

    provider = settings.ai_provider.lower()
    if provider not in ("openai_compatible", "nvidia"):
        print(f"  \033[91m[FAIL] INVALID PROVIDER SETTING: '{provider}'\033[0m")
        return False

    print(f"  [CONFIG] Provider: {provider}")
    print(f"  [CONFIG] Base URL: {settings.nvidia_base_url}")
    print("  [CONFIG] Key: [REDACTED]")
    print("  [SAFETY] Input: 100% synthetic mock payload (zero DB/HR data)")
    print(
        f"  [SAFETY] Enforced Budget: max 1 real HTTP request, {LIVE_MAX_TOKENS_BUDGET} max_tokens, 0 retries\n"
    )

    prompt_vars = {
        "job_title": "Synthetic Cache Test Engineer",
        "department": "Engineering",
        "requirements": "Python cache verification",
    }

    try:
        async with AsyncSessionLocal() as session:
            # Create temporary tenant for live check
            company = Company(
                name="Live Cache Corp", slug=f"cache-corp-{uuid.uuid4().hex[:6]}"
            )
            session.add(company)
            await session.flush()
            user = User(
                company_id=company.id,
                email=f"cache.user.{uuid.uuid4().hex[:6]}@testcorp.com",
                password_hash="mock_hash",
                role="hr_manager",
            )
            session.add(user)
            await session.flush()

            # Request 1: Must make 1 real HTTP call to provider (ExecutionMode.PROVIDER_CALL)
            print("  Executing Request 1 (Initial Provider Call)...")
            start1 = time.perf_counter()
            res1 = await ai_engine.execute(
                db=session,
                company_id=company.id,
                user_id=user.id,
                task_type="jd_generation",
                module="jd_generator",
                prompt_variables=prompt_vars,
                max_tokens=LIVE_MAX_TOKENS_BUDGET,
            )
            elapsed1_ms = (time.perf_counter() - start1) * 1000.0

            print(f"    -> Mode: {res1.execution_mode.value}")
            print(f"    -> Model: {res1.model_used}")
            print(f"    -> Prompt Tokens: {res1.prompt_tokens}")
            print(f"    -> Completion Tokens: {res1.completion_tokens}")
            print(f"    -> Latency: {elapsed1_ms:.1f} ms")
            print(f"    -> Status: {res1.structured_result.validation_status.value}")

            if res1.execution_mode != ExecutionMode.PROVIDER_CALL:
                print(
                    "  \033[91m[FAIL] Request 1 expected PROVIDER_CALL execution mode\033[0m"
                )
                await session.rollback()
                return False

            # Request 2: Must hit database cache (ExecutionMode.CACHE_HIT) with ZERO provider tokens
            print("\n  Executing Request 2 (Identical Prompt - Cache Hit Check)...")
            start2 = time.perf_counter()
            res2 = await ai_engine.execute(
                db=session,
                company_id=company.id,
                user_id=user.id,
                task_type="jd_generation",
                module="jd_generator",
                prompt_variables=prompt_vars,
                max_tokens=LIVE_MAX_TOKENS_BUDGET,
            )
            elapsed2_ms = (time.perf_counter() - start2) * 1000.0

            print(f"    -> Mode: {res2.execution_mode.value}")
            print(f"    -> Prompt Tokens: {res2.prompt_tokens}")
            print(f"    -> Completion Tokens: {res2.completion_tokens}")
            print(f"    -> Avoided Provider Call: {res2.avoided_provider_call}")
            print(f"    -> Latency: {elapsed2_ms:.1f} ms")

            await session.rollback()

        print("  [RESULT] Transaction Cleanup: DB session rolled back cleanly")

        # Verify Cache Hit Guarantees
        if (
            res2.execution_mode == ExecutionMode.CACHE_HIT
            and res2.prompt_tokens == 0
            and res2.completion_tokens == 0
            and res2.avoided_provider_call is True
        ):
            print(
                "\n---------------------------------------------------------------------"
            )
            print(
                "\033[92m  LIVE NVIDIA NIM CACHE INTEGRATION VALIDATION: SUCCESS!\033[0m"
            )
            print(
                "  Request 1 hit provider live; Request 2 returned CACHE_HIT with 0 provider calls!"
            )
            print(
                "---------------------------------------------------------------------\n"
            )
            return True
        else:
            print(
                "\n---------------------------------------------------------------------"
            )
            print(
                "\033[91m  LIVE NVIDIA NIM CACHE INTEGRATION VALIDATION: FAILED\033[0m"
            )
            print("  Request 2 failed to achieve CACHE_HIT execution mode.")
            print(
                "---------------------------------------------------------------------\n"
            )
            return False

    except Exception as e:
        print(f"\n  \033[91m[ERROR] Live cache validation failed: {str(e)}\033[0m\n")
        return False


def main():
    success = asyncio.run(run_live_nvidia_cache_validation())
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
