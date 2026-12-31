"""
TalentForge AI — Mock AI Client Adapter (Subphase 3.2)
======================================================
Deterministic local mock client used in testing and CI environments.
Guarantees zero network overhead.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, List, Optional

from app.core.errors import (
    AIAuthError,
    AIConfigError,
    AIRateLimitError,
    AIResponseError,
    AIServiceError,
    AITimeoutError,
)
from app.services.ai.contracts import (
    AICompletionResponse,
    AIEmbeddingResponse,
    BaseAIClient,
    ProviderConfig,
    ProviderStatus,
)


class MockAIClient(BaseAIClient):
    """
    Deterministic Mock AI Client for offline development and test execution.
    """

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self._is_available: bool = True

    def set_available(self, available: bool) -> None:
        """Dynamically toggle mock provider availability for testing."""
        self._is_available = available

    async def check_availability(self) -> ProviderStatus:
        """Return operational availability status of mock client."""
        if not self._is_available:
            return ProviderStatus(
                is_available=False,
                provider_name=self.config.provider_name,
                status_code=503,
                status_message="Mock provider marked unavailable.",
            )
        return ProviderStatus(
            is_available=True,
            provider_name=self.config.provider_name,
            status_code=200,
            status_message="OK",
        )

    async def generate_completion(
        self,
        model_id: str,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
        json_mode: bool = False,
        **kwargs: Any,
    ) -> AICompletionResponse:
        """
        Generates a deterministic completion response based on prompt contents.
        """
        start_time = time.perf_counter()

        if not self._is_available:
            raise AIServiceError("Mock AI provider is currently marked unavailable.")

        # Check for error/timeout commands in the prompt
        lower_prompt = prompt.lower()
        if re.search(r"\btimeout\b", lower_prompt):
            raise AITimeoutError("Mock AI client execution timed out.")
        if re.search(r"\b(?:auth|unauthorized)\b", lower_prompt):
            raise AIAuthError("Mock AI client authentication failed.")
        if re.search(r"\b(?:rate_limit|rate limit)\b", lower_prompt):
            raise AIRateLimitError("Mock AI client rate limit exceeded.")
        if re.search(r"\b(?:malformed|invalid)\b", lower_prompt):
            raise AIResponseError("Mock AI client returned invalid response format.")
        if re.search(r"\bconfig\b", lower_prompt):
            raise AIConfigError("Mock AI client configuration error.")
        if re.search(r"\b(?:fail|failure|error|errors)\b", lower_prompt):
            raise AIServiceError("Mock AI client encountered an error.")

        # Determine output text
        if "ping" in lower_prompt:
            text = "PONG"
        elif json_mode or "json" in lower_prompt:
            if (
                "checklist_30_days" in lower_prompt
                or "30-60-90 day onboarding" in lower_prompt
            ):
                text = json.dumps(
                    {
                        "checklist_30_days": ["Complete HR orientation"],
                        "checklist_60_days": ["Deliver first feature"],
                        "checklist_90_days": ["Lead sprint planning"],
                    }
                )
            elif "interview" in lower_prompt:
                text = json.dumps(
                    {
                        "questions": [
                            {
                                "question": "Explain async I/O in Python",
                                "target_skill": "Python",
                                "evaluation_rubric": "Demonstrates event loop understanding",
                            }
                        ],
                    }
                )
            elif (
                "job_description" in lower_prompt
                or "jd_generation" in lower_prompt
                or "job_title" in lower_prompt
                or "job title" in lower_prompt
                or "ats-friendly" in lower_prompt
            ):
                text = json.dumps(
                    {
                        "title": "Senior Software Engineer",
                        "department": "Engineering",
                        "summary": "Build high performance distributed services.",
                        "responsibilities": [
                            "Design clean APIs",
                            "Maintain unit test coverage",
                        ],
                        "requirements": ["Python 3.14", "FastAPI", "PostgreSQL"],
                    }
                )
            elif "resume" in lower_prompt or "scoring" in lower_prompt:
                text = json.dumps(
                    {
                        "score": 85.0,
                        "matched_skills": ["Python", "FastAPI"],
                        "missing_skills": [],
                        "strengths": ["Strong backend experience"],
                        "red_flags": [],
                        "recommendation": "shortlist",
                    }
                )
            elif "policy" in lower_prompt or "handbook" in lower_prompt:
                text = json.dumps(
                    {
                        "answer": "Standard company policy allows flexible working hours.",
                        "confidence_score": 0.95,
                        "citations": ["Employee Handbook Sec 2"],
                        "requires_hr_review": False,
                    }
                )
            elif "retention" in lower_prompt or "attrition" in lower_prompt:
                text = json.dumps(
                    {
                        "risk_level": "Medium",
                        "key_drivers": ["Market salary gap"],
                        "retention_actions": ["Adjust compensation tier"],
                    }
                )
            elif "learning" in lower_prompt or "suggested_courses" in lower_prompt:
                text = json.dumps(
                    {
                        "target_role": "Lead Architect",
                        "suggested_courses": ["Distributed Systems"],
                        "estimated_timeline_weeks": 8,
                    }
                )
            elif (
                "performance review" in lower_prompt or "review_summary" in lower_prompt
            ):
                text = json.dumps(
                    {
                        "achievements": ["Exceeded annual targets"],
                        "areas_for_improvement": ["Cross-team coordination"],
                        "review_summary": "Overall outstanding performance.",
                    }
                )
            elif "onboarding" in lower_prompt:
                text = json.dumps(
                    {
                        "checklist_30_days": ["Complete HR orientation"],
                        "checklist_60_days": ["Deliver first feature"],
                        "checklist_90_days": ["Lead sprint planning"],
                    }
                )
            elif "workforce" in lower_prompt or "trend" in lower_prompt:
                text = json.dumps(
                    {
                        "key_trends": ["Increased remote productivity"],
                        "areas_of_concern": ["Engineering turnover"],
                        "strategic_recommendations": ["Expand retention incentives"],
                    }
                )
            else:
                text = json.dumps({"success": True, "message": "Mock JSON response"})
        else:
            text = f"Mock completion response for: {prompt[:30]}..."

        # Calculate character-based token estimates
        prompt_len = len(prompt) + (len(system_prompt) if system_prompt else 0)
        prompt_tokens = max(1, prompt_len // 4)
        completion_tokens = max(1, len(text) // 4)
        total_tokens = prompt_tokens + completion_tokens

        latency_ms = (time.perf_counter() - start_time) * 1000.0 + 1.0  # At least 1ms

        return AICompletionResponse(
            text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            model_id=model_id,
            is_usage_estimated=True,
            provider_name=self.config.provider_name,
        )

    async def generate_embeddings(
        self,
        model_id: str,
        text: str,
        **kwargs: Any,
    ) -> AIEmbeddingResponse:
        """
        Generates a deterministic vector embedding based on input text hash.
        Supports dynamic expected dimension matching pgvector requirement.
        """
        start_time = time.perf_counter()

        if not self._is_available:
            raise AIServiceError("Mock AI provider is currently marked unavailable.")

        lower_text = text.lower()
        if re.search(r"\btimeout\b", lower_text):
            raise AITimeoutError("Mock AI client embedding execution timed out.")
        if re.search(r"\b(?:auth|unauthorized)\b", lower_text):
            raise AIAuthError("Mock AI client embedding authentication failed.")
        if re.search(r"\b(?:rate_limit|rate limit)\b", lower_text):
            raise AIRateLimitError("Mock AI client embedding rate limit exceeded.")
        if re.search(r"\b(?:malformed|invalid)\b", lower_text):
            raise AIResponseError("Mock AI client embedding returned invalid format.")
        if re.search(r"\bconfig\b", lower_text):
            raise AIConfigError("Mock AI client embedding configuration error.")
        if re.search(r"\b(?:fail|failure|error|errors)\b", lower_text):
            raise AIServiceError("Mock AI client embedding encountered an error.")

        # Resolve expected dimension from metadata or fallback to 1024
        expected_dim = int(
            kwargs.get("dimensions")
            or self.config.capability_metadata.get(model_id, {}).get(
                "embedding_dimensions", 1024
            )
        )

        # Generate a deterministic list of expected_dim floats using SHA-256
        hasher = hashlib.sha256(text.encode("utf-8"))
        digest = hasher.digest()

        embedding: List[float] = []
        i = 0
        while len(embedding) < expected_dim:
            # Shift digest bytes based on index i to get variation
            shifted = hashlib.sha256(digest + bytes([i])).digest()
            for b in shifted:
                # Convert byte to a float between -1.0 and 1.0
                embedding.append((float(b) / 127.5) - 1.0)
            i += 1

        embedding = embedding[:expected_dim]

        prompt_tokens = max(1, len(text) // 4)
        latency_ms = (time.perf_counter() - start_time) * 1000.0 + 1.0

        return AIEmbeddingResponse(
            embedding=embedding,
            prompt_tokens=prompt_tokens,
            total_tokens=prompt_tokens,
            latency_ms=latency_ms,
            model_id=model_id,
            is_usage_estimated=True,
            provider_name=self.config.provider_name,
        )
