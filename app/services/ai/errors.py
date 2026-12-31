"""
TalentForge AI — AI Provider Error Normalization Functions (Subphase 4.8)
==========================================================================
Re-exports the normalized provider error hierarchy from app.core.errors and provides
predicates and normalizers for HTTP/network provider failures.
"""

from __future__ import annotations

import logging
import re

import httpx

from app.core.errors import (
    AIAuthError,
    AIDimensionMismatchError,
    AIEndpointUnavailableError,
    AIEntitlementError,
    AIInvalidRequestError,
    AIModelUnavailableError,
    AIProviderError,
    AIQuotaExhaustedError,
    AIRateLimitError,
    AIResponseError,
    AITimeoutError,
    AITransientUpstreamError,
)

logger = logging.getLogger(__name__)


def _sanitize_error_text(text: str) -> str:
    """
    Sanitize error message to ensure zero credential or sensitive token leakage.
    Redacts Bearer tokens, API keys, Authorization headers, and secret parameters.
    """
    if not text:
        return ""
    # Redact Bearer tokens
    sanitized = re.sub(r"(?i)bearer\s+[a-zA-Z0-9_\-\.]+", "Bearer [REDACTED]", text)
    # Redact API keys and secrets
    sanitized = re.sub(
        r"(?i)(api[_-]?key|secret|token|password|auth)[\"']?\s*[:=]\s*[\"']?[a-zA-Z0-9_\-\.]+",
        r"\1=[REDACTED]",
        sanitized,
    )
    # Redact common provider key prefixes
    sanitized = re.sub(r"nvapi-[a-zA-Z0-9_\-]+", "nvapi-[REDACTED]", sanitized)
    sanitized = re.sub(r"sk-[a-zA-Z0-9_\-]+", "sk-[REDACTED]", sanitized)
    return sanitized[:200]


__all__ = [
    "AIProviderError",
    "AIAuthError",
    "AIEntitlementError",
    "AIModelUnavailableError",
    "AIEndpointUnavailableError",
    "AIInvalidRequestError",
    "AIRateLimitError",
    "AIQuotaExhaustedError",
    "AITimeoutError",
    "AITransientUpstreamError",
    "AIResponseError",
    "AIDimensionMismatchError",
    "is_transient_error",
    "normalize_provider_error",
]


def is_transient_error(exception: Exception) -> bool:
    """
    Predicate to determine if an exception is transient and eligible for bounded retry.
    Non-transient errors (401, 403, 404, 409, 410, entitlement failures, dimension mismatches)
    MUST return False to prevent retry loops.
    """
    if isinstance(exception, AIProviderError):
        return exception.is_transient

    if isinstance(exception, httpx.TimeoutException):
        return True

    if isinstance(
        exception,
        (httpx.ConnectError, httpx.ReadError, httpx.WriteError, httpx.NetworkError),
    ):
        return True

    if isinstance(exception, httpx.HTTPStatusError):
        status_code = exception.response.status_code
        # Non-transient codes: strictly return False
        if status_code in (400, 401, 403, 404, 409, 410, 422):
            return False
        # HTTP 408 Request Timeout is transient
        if status_code == 408:
            return True
        # 429 rate limit is retryable; quota exhaustion is not
        if status_code == 429:
            try:
                body = exception.response.text.lower()
                if any(k in body for k in ("quota", "credit", "billing", "exceeded")):
                    return False
            except Exception:
                pass
            return True
        # Upstream 5xx errors (500, 502, 503, 504) are transient
        if 500 <= status_code < 600:
            return True

    return False


def normalize_provider_error(
    exc: Exception,
    provider: str = "",
    model_id: str = "",
) -> AIProviderError:
    """
    Transform any lower-level HTTPX, connection, or service exception into a normalized
    AIProviderError with accurate categorization, status codes, and transient flags.
    Safely redacts credentials, distinguishes NVCF vs endpoint vs catalog failures on 404,
    and isolates retired models on 410 with zero retry allowance.
    """
    if isinstance(exc, AIProviderError):
        return exc

    if isinstance(exc, httpx.TimeoutException):
        return AITimeoutError(
            message=f"AI client request timed out: {_sanitize_error_text(str(exc))}",
            provider=provider,
            model_id=model_id,
        )

    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        raw_text = ""
        try:
            raw_text = exc.response.text
        except Exception:
            pass

        safe_text = _sanitize_error_text(raw_text)
        raw_lower = raw_text.lower()

        # 401 Authentication Failure
        if status_code == 401:
            return AIAuthError(
                message=f"AI provider authentication failed (401): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": 401},
            )

        # 403 Authorization or Entitlement Failure
        if status_code == 403:
            return AIEntitlementError(
                message=f"AI provider authorization / entitlement failed (403): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": 403},
            )

        # 404 Model, NVCF Function, or Endpoint Route Not Found
        if status_code == 404:
            # 1. Distinguish NVIDIA NVCF function unprovisioned or stale function reference
            if any(
                p in raw_lower
                for p in ("nvcf", "function", "not found for account", "provision")
            ):
                return AIEntitlementError(
                    message=f"AI provider backend function not provisioned or function reference stale for account (404 NVCF): {safe_text}",
                    provider=provider,
                    model_id=model_id,
                    details={
                        "status_code": 404,
                        "nvcf_blocked": True,
                        "sub_category": "unprovisioned_nvcf_function",
                    },
                )

            # 2. Distinguish route path / base URL not found
            if any(
                p in raw_lower
                for p in (
                    "route not found",
                    "cannot post",
                    "cannot get",
                    "invalid path",
                    "404 page not found",
                )
            ):
                return AIEndpointUnavailableError(
                    message=f"AI provider endpoint URL or route path not found (404): verify base URL and route for provider '{provider}': {safe_text}",
                    provider=provider,
                    model_id=model_id,
                    details={
                        "status_code": 404,
                        "sub_category": "invalid_endpoint_url",
                    },
                )

            # 3. Model not found in catalog or endpoint not hosted
            return AIModelUnavailableError(
                message=f"AI model '{model_id}' or endpoint not found on provider (404): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": 404, "sub_category": "model_not_found"},
            )

        # 410 Model Deprecated / EOL
        if status_code == 410:
            return AIModelUnavailableError(
                message=f"AI model '{model_id}' is permanently deprecated / retired by provider (410): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={
                    "status_code": 410,
                    "deprecated": True,
                    "sub_category": "model_retired",
                },
            )

        # 400 / 422 Invalid Request (or 400 NVCF degraded function)
        if status_code in (400, 422):
            if (
                status_code == 400
                and "degraded" in raw_lower
                and "function" in raw_lower
            ):
                err = AIModelUnavailableError(
                    message=f"AI provider backend function degraded / unavailable (400 NVCF): {safe_text}",
                    provider=provider,
                    model_id=model_id,
                    details={
                        "status_code": 400,
                        "degraded": True,
                        "sub_category": "degraded_nvcf_function",
                    },
                )
                err.status_code = 503
                return err
            return AIInvalidRequestError(
                message=f"AI provider rejected request as invalid (HTTP error {status_code}): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": status_code},
            )

        # 402 Payment Required or 429 Rate Limit vs Quota
        if status_code == 402:
            return AIQuotaExhaustedError(
                message=f"AI provider quota exhausted (402): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": 402},
            )

        if status_code == 429:
            if any(k in raw_lower for k in ("quota", "credit", "billing", "exceeded")):
                return AIQuotaExhaustedError(
                    message=f"AI provider quota depleted (429): {safe_text}",
                    provider=provider,
                    model_id=model_id,
                    details={"status_code": 429},
                )
            return AIRateLimitError(
                message=f"AI provider rate limit exceeded (429): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": 429},
            )

        # 408 / 504 Timeouts
        if status_code in (408, 504):
            return AITimeoutError(
                message=f"AI provider request timed out ({status_code}): {safe_text}",
                provider=provider,
                model_id=model_id,
                details={"status_code": status_code},
            )

        # Upstream 5xx Errors
        if 500 <= status_code < 600:
            return AITransientUpstreamError(
                message=f"AI provider upstream error (HTTP error {status_code}): {safe_text}",
                provider=provider,
                model_id=model_id,
                status_code=status_code,
                details={"status_code": status_code},
            )

        return AIProviderError(
            message=f"AI provider returned HTTP status {status_code}: {safe_text}",
            provider=provider,
            model_id=model_id,
            status_code=status_code,
            is_transient=False,
            details={"status_code": status_code},
        )

    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError)):
        return AIEndpointUnavailableError(
            message=f"AI provider connection failed: {_sanitize_error_text(str(exc))}",
            provider=provider,
            model_id=model_id,
        )

    # General fallback
    return AIProviderError(
        message=f"AI provider error: {_sanitize_error_text(str(exc))}",
        provider=provider,
        model_id=model_id,
        is_transient=False,
    )
