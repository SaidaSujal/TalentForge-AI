"""
TalentForge AI — Custom Exception Classes & FastAPI Exception Handlers
======================================================================
All custom exceptions are defined here. FastAPI exception handlers are also
registered here and imported in app/main.py.

Rules (from AGENT.md §15):
- Return generic, user-safe messages to clients.
- Log detailed error info server-side only.
- Never return stack traces, SQL errors, file paths, or secrets.
- Use standard success/error JSON envelope:
    Success: {"success": true, "data": {}, "message": "OK"}
    Error:   {"success": false, "error": "Safe user message"}
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


# ─── Base Exception ───────────────────────────────────────────────────────────


class TalentForgeError(Exception):
    """
    Base exception for all TalentForge-specific errors.
    Subclass this to create domain-specific errors.
    """

    def __init__(
        self,
        message: str,
        user_message: str = "An unexpected error occurred. Please try again.",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message  # Server-side detail (logged only)
        self.user_message = user_message  # Safe message returned to client
        self.status_code = status_code
        self.details = details or {}


# ─── Domain Exceptions ────────────────────────────────────────────────────────


class NotFoundError(TalentForgeError):
    """Resource was not found."""

    def __init__(self, resource: str, identifier: Any = None) -> None:
        cleaned = resource.strip()
        if cleaned.lower().endswith(("not found", "not found.")):
            base = cleaned.rstrip(".")
            detail = base
            user_msg = f"{base}."
        else:
            detail = f"{resource} not found"
            user_msg = f"{resource} not found."
        if identifier:
            detail += f" (id={identifier})"
        super().__init__(
            message=detail,
            user_message=user_msg,
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ValidationFailedError(TalentForgeError):
    """Input validation failed at the business logic layer."""

    def __init__(
        self, message: str, user_message: str = "Invalid input. Please check your data."
    ) -> None:
        super().__init__(
            message=message,
            user_message=user_message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class DatabaseError(TalentForgeError):
    """Database operation failed."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            user_message="A database error occurred. Please try again.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


class RecordAlreadyExistsError(DatabaseError):
    """Raised when a unique constraint or primary key conflict occurs."""

    def __init__(
        self,
        message: str = "Record already exists.",
        orig_exc: Optional[Exception] = None,
    ) -> None:
        super().__init__(message)
        self.user_message = "A record with these details already exists."
        self.status_code = 409  # HTTP Conflict
        self.orig_exc = orig_exc


class ForeignKeyViolationError(DatabaseError):
    """Raised when a foreign key relation check fails."""

    def __init__(
        self,
        message: str = "Invalid reference key.",
        orig_exc: Optional[Exception] = None,
    ) -> None:
        super().__init__(message)
        self.user_message = "The referenced resource is invalid."
        self.status_code = 400  # HTTP Bad Request
        self.orig_exc = orig_exc


class DatabaseConstraintError(DatabaseError):
    """Raised when a check constraint fails in the database."""

    def __init__(
        self,
        message: str = "Database constraint violation.",
        orig_exc: Optional[Exception] = None,
    ) -> None:
        super().__init__(message)
        self.user_message = "Provided values violate database constraint policies."
        self.status_code = 400  # HTTP Bad Request
        self.orig_exc = orig_exc


class WriteProtectedError(DatabaseError):
    """Raised when attempting to edit or delete append-only compliance logs."""

    def __init__(self, message: str = "This resource is write-protected.") -> None:
        super().__init__(message)
        self.user_message = (
            "This operation is not permitted. The record is write-protected."
        )
        self.status_code = 403  # HTTP Forbidden


class ConcurrencyError(DatabaseError):
    """Raised when a concurrent update conflict occurs."""

    def __init__(self, message: str = "Resource modified by another request.") -> None:
        super().__init__(message)
        self.user_message = (
            "The record was updated by another user. Please reload and try again."
        )
        self.status_code = 409  # HTTP Conflict


class AIServiceError(TalentForgeError):
    """AI model call failed or returned an invalid response."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            user_message="The AI service is temporarily unavailable. Please try again later.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class AIProviderError(AIServiceError):
    """
    Base class for all normalized AI provider errors.
    Inherits from AIServiceError for backward compatibility with FastAPI exception handlers.
    """

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
        user_message: str = "The AI service is temporarily unavailable. Please try again later.",
        is_transient: bool = False,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.model_id = model_id
        self.status_code = status_code
        self.user_message = user_message
        self.is_transient = is_transient
        self.details = details or {}


class AIAuthError(AIProviderError):
    """401 Authentication Failure: Missing, invalid, or expired API key."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_401_UNAUTHORIZED,
            user_message="AI service authentication failed. Please check provider credentials.",
            is_transient=False,
            details=details,
        )


class AIEntitlementError(AIProviderError):
    """403 / 404 NVCF: Account lacks authorization or provisioning for the model."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_403_FORBIDDEN,
            user_message="AI account lacks entitlement for the requested model or function.",
            is_transient=False,
            details=details,
        )


class AIModelUnavailableError(AIProviderError):
    """404 / 410: Model deprecated, retired, or missing from provider catalog."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_404_NOT_FOUND,
            user_message="The configured AI model is unavailable or has been deprecated by the provider.",
            is_transient=False,
            details=details,
        )


class AIEndpointUnavailableError(AIProviderError):
    """502: Provider endpoint unreachable (connection refused, DNS failure)."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_502_BAD_GATEWAY,
            user_message="The AI provider endpoint is unreachable. Please verify network or provider status.",
            is_transient=False,
            details=details,
        )


class AIInvalidRequestError(AIProviderError):
    """400 / 422: Invalid request parameters or prompt length exceeded."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_400_BAD_REQUEST,
            user_message="Invalid request sent to AI service. Please check parameters.",
            is_transient=False,
            details=details,
        )


class AIRateLimitError(AIProviderError):
    """429: Too Many Requests (rate limit exceeded)."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        retry_after: Optional[float] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            user_message="Too many requests to AI service. Please try again shortly.",
            is_transient=True,
            details=details,
        )
        self.retry_after = retry_after


class AIQuotaExhaustedError(AIProviderError):
    """402 Payment Required or 429 Quota/Credits Depleted."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            user_message="AI provider quota or credits have been exhausted. Please contact administrator.",
            is_transient=False,
            details=details,
        )


class AITimeoutError(AIProviderError):
    """504 / 408: AI model call timed out."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            user_message="The AI service request timed out. Please try again later.",
            is_transient=True,
            details=details,
        )


class AITransientUpstreamError(AIProviderError):
    """500 / 502 / 503: Upstream transient errors."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status_code,
            user_message="The AI service encountered a temporary error. Please try again.",
            is_transient=True,
            details=details,
        )


class AIResponseError(AIProviderError):
    """502: AI provider returned invalid or malformed response."""

    def __init__(
        self,
        message: str,
        provider: str = "",
        model_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            model_id=model_id,
            status_code=status.HTTP_502_BAD_GATEWAY,
            user_message="Received an invalid response from the AI service.",
            is_transient=False,
            details=details,
        )


class AIDimensionMismatchError(AIResponseError):
    """Vector dimension does not match configured pgvector schema."""

    def __init__(
        self,
        expected: int,
        got: int,
        provider: str = "",
        model_id: str = "",
    ) -> None:
        super().__init__(
            message=f"Embedding dimension mismatch: expected {expected}, got {got}.",
            provider=provider,
            model_id=model_id,
            details={"expected_dimensions": expected, "actual_dimensions": got},
        )
        self.expected = expected
        self.got = got


class AIConfigError(AIServiceError):
    """Raised when there is an AI configuration or routing issue."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = "AI service configuration error."
        self.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR


class UnsupportedModelCapabilityError(AIConfigError):
    """Raised when a model does not support a requested capability."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = "AI model capability not supported."
        self.status_code = status.HTTP_400_BAD_REQUEST


class FileValidationError(TalentForgeError):
    """Uploaded file failed validation checks."""

    def __init__(
        self, message: str, user_message: str = "File validation failed."
    ) -> None:
        super().__init__(
            message=message,
            user_message=user_message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class RateLimitError(TalentForgeError):
    """Rate limit exceeded."""

    def __init__(self, message: str = "Rate limit exceeded") -> None:
        super().__init__(
            message=message,
            user_message="Too many requests. Please wait a moment and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


class PermissionDeniedError(TalentForgeError):
    """Action not permitted for this user/company."""

    def __init__(self, message: str = "Permission denied") -> None:
        super().__init__(
            message=message,
            user_message="You do not have permission to perform this action.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class PromptInjectionError(TalentForgeError):
    """Potential prompt injection detected in user input."""

    def __init__(self, message: str = "Prompt injection attempt detected") -> None:
        super().__init__(
            message=message,
            user_message="Your input contains disallowed content. Please rephrase your request.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


class PromptInjectionViolationError(PromptInjectionError):
    """Raised when a potential prompt injection is detected in the input."""


# ─── Response Helpers ─────────────────────────────────────────────────────────


def success_response(data: Any = None, message: str = "OK") -> Dict[str, Any]:
    """Build a standard success envelope."""
    return {"success": True, "data": data or {}, "message": message}


def error_response(error: str = "An error occurred.") -> Dict[str, Any]:
    """Build a standard error envelope. Never include internal details."""
    return {"success": False, "error": error}


# ─── FastAPI Exception Handlers ───────────────────────────────────────────────


def register_exception_handlers(app: FastAPI) -> None:
    """
    Register all custom exception handlers on the FastAPI app.
    Call this inside create_app() in app/main.py.
    """

    @app.exception_handler(TalentForgeError)
    async def talentforge_error_handler(
        request: Request, exc: TalentForgeError
    ) -> JSONResponse:
        """Handle all TalentForge domain exceptions."""
        logger.error(
            "TalentForge domain error",
            extra={
                "extra_fields": {
                    "error_type": type(exc).__name__,
                    "detail": exc.message,
                    "path": str(request.url.path),
                    "method": request.method,
                }
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(exc.user_message),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        """Handle standard HTTP exceptions (404, 405, etc.)."""
        # Map status codes to safe user messages
        _safe_messages: Dict[int, str] = {
            404: "The requested resource was not found.",
            405: "Method not allowed.",
            401: "Authentication required.",
            403: "You do not have permission to access this resource.",
        }
        user_msg = _safe_messages.get(
            exc.status_code, "An error occurred. Please try again."
        )
        logger.warning(
            "HTTP exception",
            extra={
                "extra_fields": {
                    "status_code": exc.status_code,
                    "path": str(request.url.path),
                    "method": request.method,
                }
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(user_msg),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Handle Pydantic v2 request validation errors (HTTP 422)."""
        logger.warning(
            "Request validation error",
            extra={
                "extra_fields": {
                    "path": str(request.url.path),
                    "error_count": len(exc.errors()),
                }
            },
        )
        # Return a generic message — never expose field names or values to clients
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=error_response(
                "Request validation failed. Please check your input and try again."
            ),
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """Catch-all handler — ensures no raw exceptions reach the client."""
        logger.exception(
            "Unhandled exception",
            extra={
                "extra_fields": {
                    "path": str(request.url.path),
                    "method": request.method,
                    "exception_type": type(exc).__name__,
                }
            },
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_response("Something went wrong. Please try again."),
        )
