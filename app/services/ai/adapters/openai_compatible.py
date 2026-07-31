"""
TalentForge AI — OpenAI-Compatible AI Client Adapter (Subphase 3.2)
====================================================================
Integrates with OpenAI-compatible endpoints (like NVIDIA NIM) using httpx.
Includes retries with exponential backoffs and custom exception mapping.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.core.errors import (
    AIAuthError,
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
)

logger = logging.getLogger(__name__)


def is_transient_error(exception: Exception) -> bool:
    """
    Predicate to determine if an HTTP exception is transient and retry-safe.
    Retryable: timeouts, network connection drops, HTTP 408 (timeout),
    HTTP 429 (rate-limit), and all HTTP 5xx codes.
    Non-retryable: HTTP 400, 401, 403, 404, etc.
    """
    if isinstance(exception, httpx.TimeoutException):
        return True
    if isinstance(
        exception,
        (httpx.NetworkError, httpx.ConnectError, httpx.ReadError, httpx.WriteError),
    ):
        return True
    if isinstance(exception, httpx.HTTPStatusError):
        status_code = exception.response.status_code
        if status_code in (408, 429) or (500 <= status_code < 600):
            return True
    return False


class OpenAICompatibleAdapter(BaseAIClient):
    """
    Adapter for connecting to OpenAI-compatible AI API services.
    Supports robust retry protocols, logging boundaries, and timeout checks.
    """

    def __init__(
        self, config: ProviderConfig, client: Optional[httpx.AsyncClient] = None
    ) -> None:
        self.config = config
        self._client = client
        self._owns_client = client is None

    @property
    def client(self) -> httpx.AsyncClient:
        """Lazily initialize the HTTPX client with configured timeout settings."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(float(self.config.timeout))
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTPX client session if owned by this adapter."""
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> OpenAICompatibleAdapter:
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.close()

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
        Executes completions via the provider's /chat/completions endpoint.
        Uses tenacity for dynamic retries with exponential backoffs.
        """
        if not model_id or not prompt:
            raise AIServiceError(
                "Invalid call options: model_id and prompt must not be empty."
            )

        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

        # Build payload
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        # Extract retry configuration
        max_retries = int(self.config.retry_policy.get("max_retries", 3))
        backoff_factor = float(self.config.retry_policy.get("backoff_factor", 2.0))

        start_time = time.perf_counter()
        response_json: Dict[str, Any] = {}

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(max_retries + 1),
                wait=wait_exponential(multiplier=backoff_factor, min=1.0, max=10.0),
                retry=retry_if_exception(is_transient_error),
                reraise=True,
            ):
                with attempt:
                    response = await self.client.post(
                        url, headers=headers, json=payload
                    )
                    response.raise_for_status()
                    try:
                        response_json = response.json()
                    except (json.JSONDecodeError, ValueError) as e:
                        raise AIResponseError(
                            "AI provider returned invalid JSON format."
                        ) from e
        except httpx.TimeoutException as e:
            logger.error("AI client completion call timed out", exc_info=True)
            raise AITimeoutError(f"AI client request timed out: {str(e)}") from e
        except httpx.HTTPStatusError as e:
            logger.error(
                "AI client completion HTTP status error: status=%d",
                e.response.status_code,
                exc_info=True,
            )
            # Map specific status codes
            if e.response.status_code in (401, 403):
                raise AIAuthError(f"AI service authentication failed: {str(e)}") from e
            if e.response.status_code == 429:
                raise AIRateLimitError(
                    f"AI service rate limit exceeded (429): {str(e)}"
                ) from e
            raise AIServiceError(
                f"AI service returned HTTP error {e.response.status_code}: {str(e)}"
            ) from e
        except (httpx.RequestError, httpx.NetworkError) as e:
            logger.error(
                "AI client completion network / connection error", exc_info=True
            )
            raise AIServiceError(f"AI service connection failed: {str(e)}") from e
        except (AIServiceError, AITimeoutError):
            raise
        except Exception as e:
            logger.error("Unexpected error in AI completion generation", exc_info=True)
            raise AIServiceError(
                f"AI service encountered an unexpected error: {str(e)}"
            ) from e

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Parse response safely
        try:
            choices = response_json["choices"]
            completion_text = choices[0]["message"]["content"]
            if completion_text is None or not isinstance(completion_text, str):
                raise AIResponseError("AI provider returned empty or null content.")
        except (KeyError, IndexError, TypeError) as e:
            logger.error(
                "Failed to parse completion choices structure from response",
                exc_info=True,
            )
            raise AIResponseError(
                "Invalid response structure from AI completion service."
            ) from e

        # Extract token counts or fall back to character-based estimates
        usage = response_json.get("usage")
        is_usage_estimated = usage is None or not isinstance(usage, dict)
        if is_usage_estimated:
            usage_dict: Dict[str, Any] = {}
        else:
            usage_dict = usage  # type: ignore

        prompt_tokens = usage_dict.get("prompt_tokens", len(prompt) // 4)
        completion_tokens = usage_dict.get(
            "completion_tokens", len(completion_text) // 4
        )
        total_tokens = usage_dict.get("total_tokens", prompt_tokens + completion_tokens)

        # Safe logging without credentials or full prompt text
        logger.info(
            "AI completion request succeeded",
            extra={
                "extra_fields": {
                    "provider": self.config.provider_name,
                    "model_id": model_id,
                    "latency_ms": latency_ms,
                    "request_chars": len(prompt)
                    + (len(system_prompt) if system_prompt else 0),
                    "response_chars": len(completion_text),
                    "total_tokens": total_tokens,
                }
            },
        )

        return AICompletionResponse(
            text=completion_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            model_id=model_id,
            is_usage_estimated=is_usage_estimated,
        )

    async def generate_embeddings(
        self,
        model_id: str,
        text: str,
        **kwargs: Any,
    ) -> AIEmbeddingResponse:
        """
        Executes embeddings via the provider's /embeddings endpoint.
        Uses tenacity for dynamic retries with exponential backoffs.
        """
        if not model_id or not text:
            raise AIServiceError(
                "Invalid call options: model_id and text must not be empty."
            )

        url = f"{self.config.base_url.rstrip('/')}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": model_id,
            "input": text,
        }

        max_retries = int(self.config.retry_policy.get("max_retries", 3))
        backoff_factor = float(self.config.retry_policy.get("backoff_factor", 2.0))

        start_time = time.perf_counter()
        response_json: Dict[str, Any] = {}

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(max_retries + 1),
                wait=wait_exponential(multiplier=backoff_factor, min=1.0, max=10.0),
                retry=retry_if_exception(is_transient_error),
                reraise=True,
            ):
                with attempt:
                    response = await self.client.post(
                        url, headers=headers, json=payload
                    )
                    response.raise_for_status()
                    try:
                        response_json = response.json()
                    except (json.JSONDecodeError, ValueError) as e:
                        raise AIResponseError(
                            "AI provider returned invalid JSON format."
                        ) from e
        except httpx.TimeoutException as e:
            logger.error("AI client embedding call timed out", exc_info=True)
            raise AITimeoutError(f"AI client request timed out: {str(e)}") from e
        except httpx.HTTPStatusError as e:
            logger.error(
                "AI client embedding HTTP status error: status=%d",
                e.response.status_code,
                exc_info=True,
            )
            if e.response.status_code in (401, 403):
                raise AIAuthError(f"AI service authentication failed: {str(e)}") from e
            if e.response.status_code == 429:
                raise AIRateLimitError(
                    f"AI service rate limit exceeded (429): {str(e)}"
                ) from e
            raise AIServiceError(
                f"AI service returned HTTP error {e.response.status_code}: {str(e)}"
            ) from e
        except (httpx.RequestError, httpx.NetworkError) as e:
            logger.error(
                "AI client embedding network / connection error", exc_info=True
            )
            raise AIServiceError(f"AI service connection failed: {str(e)}") from e
        except (AIServiceError, AITimeoutError):
            raise
        except Exception as e:
            logger.error("Unexpected error in AI embedding generation", exc_info=True)
            raise AIServiceError(
                f"AI service encountered an unexpected error: {str(e)}"
            ) from e

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Parse response safely
        try:
            data_list = response_json["data"]
            embedding = data_list[0]["embedding"]
        except (KeyError, IndexError, TypeError) as e:
            logger.error(
                "Failed to parse embedding data structure from response", exc_info=True
            )
            raise AIResponseError(
                "Invalid response structure from AI embedding service."
            ) from e

        # Validate embedding details
        if not isinstance(embedding, list):
            raise AIResponseError(
                "Invalid embedding format: embedding data is not a list."
            )
        if len(embedding) == 0:
            raise AIResponseError("Invalid embedding format: embedding list is empty.")
        if not all(isinstance(v, (int, float)) for v in embedding):
            raise AIResponseError(
                "Invalid embedding format: non-numeric vector entries."
            )

        # Check dimension length
        expected_dim = self.config.capability_metadata.get(model_id, {}).get(
            "embedding_dimensions", 1024
        )
        if len(embedding) != expected_dim:
            raise AIResponseError(
                f"Embedding dimension mismatch: expected {expected_dim}, got {len(embedding)}"
            )

        # Extract token counts
        usage = response_json.get("usage")
        is_usage_estimated = usage is None or not isinstance(usage, dict)
        if is_usage_estimated:
            usage_dict = {}
        else:
            usage_dict = usage  # type: ignore

        prompt_tokens = usage_dict.get("prompt_tokens", len(text) // 4)
        total_tokens = usage_dict.get("total_tokens", prompt_tokens)

        # Safe logging without credentials
        logger.info(
            "AI embedding request succeeded",
            extra={
                "extra_fields": {
                    "provider": self.config.provider_name,
                    "model_id": model_id,
                    "latency_ms": latency_ms,
                    "request_chars": len(text),
                    "embedding_dimensions": len(embedding),
                    "total_tokens": total_tokens,
                }
            },
        )

        return AIEmbeddingResponse(
            embedding=embedding,
            prompt_tokens=prompt_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            model_id=model_id,
            is_usage_estimated=is_usage_estimated,
        )
