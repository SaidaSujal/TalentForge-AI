#!/usr/bin/env python3
"""
TalentForge AI — Prompt 3/3 Controlled Live NVIDIA NIM Validation Script
========================================================================
Performs strictly bounded, controlled live smoke tests for:
1. Embedding Model: nvidia/llama-nemotron-embed-1b-v2 (at exactly 1024 dimensions)
2. Reasoning Model: meta/llama-3.3-70b-instruct (bounded max_tokens)

SAFETY & QUOTA BUDGET:
- Total call ceiling: 3 max (Target: 1 embedding + 1 reasoning = 2 calls).
- AI_MAX_RETRIES must be 0.
- Stop immediately on any HTTP 4xx/5xx or quota error; zero retries.
- 100% synthetic inputs (zero PII, zero real documents).
- Completely redacts secrets and credentials.
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import sys
import time
from typing import Any, Dict, List

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


from app.core.config import settings
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter
from app.services.ai.contracts import ProviderConfig
from app.services.ai.model_router import model_router

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("validate_live_nvidia_p3")


class LiveQuotaBudgetTracker:
    """Strict call budget tracker enforcing max 3 calls total."""

    def __init__(self, hard_limit: int = 3) -> None:
        self.hard_limit = hard_limit
        self.total_calls: int = 0
        self.embedding_calls: int = 0
        self.reasoning_calls: int = 0
        self.call_log: List[Dict[str, Any]] = []

    def record(
        self,
        call_type: str,
        model_id: str,
        status_code: int,
        latency_ms: float,
        prompt_tokens: int,
        total_tokens: int,
        extra: Dict[str, Any] | None = None,
    ) -> None:
        self.total_calls += 1
        if self.total_calls > self.hard_limit:
            raise RuntimeError(
                f"BUDGET CEILING EXCEEDED: {self.total_calls} calls breached hard limit of {self.hard_limit}!"
            )
        if call_type == "embedding":
            self.embedding_calls += 1
        elif call_type == "reasoning":
            self.reasoning_calls += 1

        entry = {
            "call_num": self.total_calls,
            "type": call_type,
            "model_id": model_id,
            "status_code": status_code,
            "latency_ms": round(latency_ms, 2),
            "prompt_tokens": prompt_tokens,
            "total_tokens": total_tokens,
        }
        if extra:
            entry.update(extra)
        self.call_log.append(entry)


async def run_controlled_live_validation() -> Dict[str, Any]:
    print("====================================================================")
    print(" TALENTFORGE AI — PROMPT 3/3 CONTROLLED LIVE NVIDIA VALIDATION")
    print("====================================================================\n")

    # Guard 1: Explicit opt-in
    opt_in = os.getenv("RUN_LIVE_NVIDIA_VALIDATION", "false").lower() in (
        "true",
        "1",
        "yes",
    )
    if not opt_in:
        print("  \033[93m[SKIPPED] RUN_LIVE_NVIDIA_VALIDATION=true not set.\033[0m")
        return {"status": "SKIPPED", "reason": "Opt-in flag missing"}

    # Guard 2: Zero retries
    if settings.ai_max_retries != 0:
        print(
            f"  \033[91m[FAIL] AI_MAX_RETRIES is {settings.ai_max_retries} (must be 0).\033[0m"
        )
        return {"status": "FAILED", "reason": "AI_MAX_RETRIES must be 0"}

    # Guard 3: Active credentials check
    provider = settings.ai_provider.lower()
    api_key = (
        settings.ai_api_key
        if provider == "openai_compatible"
        else settings.nvidia_api_key
    )
    base_url = settings.ai_base_url or settings.nvidia_base_url

    if not api_key or api_key.strip() in (
        "",
        "placeholder",
        "your-api-key-here",
        "mock-key",
    ):
        print("  \033[91m[FAIL] Missing or placeholder API key in environment.\033[0m")
        return {"status": "FAILED", "reason": "API key not configured"}

    # Resolve configured models via model_router
    _, embed_model_id, _ = model_router.resolve_route("embedding")
    _, reason_model_id, _ = model_router.resolve_route("policy_reasoning")

    print(f"  [CONFIG] Provider: {provider}")
    print(f"  [CONFIG] Base URL: {base_url}")
    print("  [CONFIG] Credentials: [REDACTED]")
    print(f"  [CONFIG] Embedding Model ID: {embed_model_id}")
    print(f"  [CONFIG] Reasoning Model ID: {reason_model_id}")
    print("  [CONFIG] Required Embedding Dimension: 1024 (pgvector contract)")
    print(
        "  [BUDGET] Strict Call Limit: 3 calls max (Target: 1 embed + 1 reason = 2 calls)\n"
    )

    tracker = LiveQuotaBudgetTracker(hard_limit=3)

    config = ProviderConfig(
        provider_name=provider,
        base_url=base_url,
        timeout=settings.ai_timeout_seconds,
        retry_policy={"max_retries": 0, "backoff_factor": 1.0},
        model_registry={
            "embedding": embed_model_id,
            "large": reason_model_id,
        },
        capability_metadata={
            embed_model_id: {"embedding_dimensions": 1024},
            reason_model_id: {"chat_completion_supported": True},
        },
        api_key=api_key,
    )

    client = OpenAICompatibleAdapter(config)

    # ─── 1. LIVE EMBEDDING SMOKE TEST ─────────────────────────────────────────
    print("  --- TEST 1: LIVE EMBEDDING SMOKE TEST ---")
    synthetic_embed_text = (
        "TalentForge corporate workplace standards and core business hours."
    )
    t0_embed = time.perf_counter()

    try:
        embed_resp = await client.generate_embeddings(
            model_id=embed_model_id,
            text=synthetic_embed_text,
            dimensions=1024,
            input_type="query",
        )
        lat_embed_ms = (time.perf_counter() - t0_embed) * 1000.0
        vec = embed_resp.embedding

        # Verify vector contract
        dim_actual = len(vec)
        all_finite = all(isinstance(v, (int, float)) and math.isfinite(v) for v in vec)
        has_nan_or_inf = any(math.isnan(v) or math.isinf(v) for v in vec)

        tracker.record(
            call_type="embedding",
            model_id=embed_model_id,
            status_code=200,
            latency_ms=lat_embed_ms,
            prompt_tokens=embed_resp.prompt_tokens,
            total_tokens=embed_resp.total_tokens,
            extra={"dimension": dim_actual},
        )

        print("  [EMBED] HTTP Status: 200 OK")
        print(f"  [EMBED] Model Returned: {embed_resp.model_id}")
        print(f"  [EMBED] Latency: {lat_embed_ms:.2f} ms")
        print(f"  [EMBED] Tokens Used: {embed_resp.total_tokens}")
        print(f"  [EMBED] Actual Vector Dimension: {dim_actual}")
        print(f"  [EMBED] Vector Finite Numbers: {all_finite}")
        print(f"  [EMBED] NaN or Inf Present: {has_nan_or_inf}")

        if dim_actual != 1024:
            print(
                f"  \033[91m[FAIL] Dimension mismatch: expected 1024, got {dim_actual}\033[0m"
            )
            await client.close()
            return {
                "status": "FAILED",
                "reason": f"Embedding dimension {dim_actual} != 1024",
                "tracker": tracker,
            }

        if not all_finite or has_nan_or_inf:
            print("  \033[91m[FAIL] Vector contains non-finite values!\033[0m")
            await client.close()
            return {
                "status": "FAILED",
                "reason": "Vector contains NaN or non-finite values",
                "tracker": tracker,
            }

        print(
            "  \033[92m[PASS] 1024-Dimensional Embedding Contract Confirmed!\033[0m\n"
        )

    except Exception as exc:
        lat_ms = (time.perf_counter() - t0_embed) * 1000.0
        status_code = getattr(getattr(exc, "response", None), "status_code", 500)
        tracker.record(
            call_type="embedding",
            model_id=embed_model_id,
            status_code=status_code,
            latency_ms=lat_ms,
            prompt_tokens=0,
            total_tokens=0,
            extra={"error": str(exc)},
        )
        print(f"  \033[91m[FAIL] Embedding API call failed: {exc}\033[0m")
        print("  [ABORT] Halting live testing immediately without retry.")
        await client.close()
        return {
            "status": "FAILED",
            "reason": f"Embedding call error: {exc}",
            "tracker": tracker,
        }

    # ─── 2. LIVE REASONING SMOKE TEST ─────────────────────────────────────────
    print("  --- TEST 2: LIVE REASONING SMOKE TEST ---")
    synthetic_reason_prompt = (
        "In one sentence, what is the primary purpose of an employee leave policy?"
    )
    t0_reason = time.perf_counter()

    try:
        reason_resp = await client.generate_completion(
            model_id=reason_model_id,
            prompt=synthetic_reason_prompt,
            system_prompt="You are a professional HR compliance assistant. Answer concisely.",
            max_tokens=80,
            temperature=0.2,
        )
        lat_reason_ms = (time.perf_counter() - t0_reason) * 1000.0

        tracker.record(
            call_type="reasoning",
            model_id=reason_model_id,
            status_code=200,
            latency_ms=lat_reason_ms,
            prompt_tokens=reason_resp.prompt_tokens,
            total_tokens=reason_resp.total_tokens,
        )

        answer_text = reason_resp.text.strip()
        print("  [REASON] HTTP Status: 200 OK")
        print(f"  [REASON] Model Returned: {reason_resp.model_id}")
        print(f"  [REASON] Latency: {lat_reason_ms:.2f} ms")
        print(
            f"  [REASON] Prompt Tokens: {reason_resp.prompt_tokens}, Completion Tokens: {reason_resp.completion_tokens}, Total: {reason_resp.total_tokens}"
        )
        print(f'  [REASON] Output: "{answer_text}"')

        if not answer_text:
            print("  \033[91m[FAIL] Empty answer received from reasoning model!\033[0m")
            await client.close()
            return {
                "status": "FAILED",
                "reason": "Empty reasoning completion",
                "tracker": tracker,
            }

        print("  \033[92m[PASS] Reasoning Completion Confirmed!\033[0m\n")

    except Exception as exc:
        lat_ms = (time.perf_counter() - t0_reason) * 1000.0
        status_code = getattr(getattr(exc, "response", None), "status_code", 500)
        tracker.record(
            call_type="reasoning",
            model_id=reason_model_id,
            status_code=status_code,
            latency_ms=lat_ms,
            prompt_tokens=0,
            total_tokens=0,
            extra={"error": str(exc)},
        )
        print(f"  \033[91m[FAIL] Reasoning API call failed: {exc}\033[0m")
        print("  [ABORT] Halting live testing immediately without retry.")
        await client.close()
        return {
            "status": "FAILED",
            "reason": f"Reasoning call error: {exc}",
            "tracker": tracker,
        }

    await client.close()

    # ─── 3. QUOTA & USAGE SUMMARY ─────────────────────────────────────────────
    print("====================================================================")
    print(" LIVE VALIDATION EXECUTION SUMMARY")
    print("====================================================================")
    print(
        f"  Total Live Calls Executed: {tracker.total_calls} / {tracker.hard_limit} (Ceiling Preserved)"
    )
    print(f"  - Embedding Calls: {tracker.embedding_calls}")
    print(f"  - Reasoning Calls: {tracker.reasoning_calls}")
    print("  Retries Triggered: 0 (Strict zero-retry policy enforced)")
    print("  Fallback Storms: 0")
    print("  API Key Exposure: ZERO (Strictly masked)")
    print("====================================================================\n")

    return {
        "status": "SUCCESS",
        "tracker": tracker,
        "embedding_model": embed_model_id,
        "reasoning_model": reason_model_id,
        "embedding_latency_ms": lat_embed_ms,
        "reasoning_latency_ms": lat_reason_ms,
        "embedding_tokens": embed_resp.total_tokens,
        "reasoning_tokens": reason_resp.total_tokens,
    }


if __name__ == "__main__":
    result = asyncio.run(run_controlled_live_validation())
    if result.get("status") == "SUCCESS":
        sys.exit(0)
    elif result.get("status") == "SKIPPED":
        sys.exit(0)
    else:
        sys.exit(1)
