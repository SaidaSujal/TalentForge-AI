"""
TalentForge AI — OpenAI-Compatible AI Client Adapter (Subphase 4.8)
====================================================================
Integrates with OpenAI-compatible endpoints (OpenAI, Groq, Together, Mistral,
OpenRouter, Ollama, vLLM, and NVIDIA NIM) using httpx.
Includes retries with exponential backoffs for transient errors only.
Enforces normalized errors, zero retry on non-transient status codes (401, 403, 404, 409, 410),
and strict 1024-dimension pgvector contract verification.
"""

from __future__ import annotations

import json
import logging
import math
import time
from typing import Any, Dict, Optional

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.core.errors import AIServiceError
from app.services.ai.contracts import (
    AICompletionResponse,
    AIEmbeddingResponse,
    BaseAIClient,
    ProviderConfig,
    ProviderStatus,
)
from app.services.ai.errors import (
    AIDimensionMismatchError,
    AIResponseError,
    _sanitize_error_text,
    is_transient_error,
    normalize_provider_error,
)

logger = logging.getLogger(__name__)


class OpenAICompatibleAdapter(BaseAIClient):
    """
    Adapter for connecting to OpenAI-compatible AI API services.
    Supports robust retry protocols, logging boundaries, timeout checks,
    and standardized error normalization.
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

    async def check_availability(self) -> ProviderStatus:
        """
        Probe provider endpoint availability using /models endpoint.
        Returns ProviderStatus without raising unhandled exceptions.
        """
        url = f"{self.config.base_url.rstrip('/')}/models"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
        }
        try:
            response = await self.client.get(url, headers=headers, timeout=5.0)
            if response.status_code == 200:
                return ProviderStatus(
                    is_available=True,
                    provider_name=self.config.provider_name,
                    status_code=200,
                    status_message="Provider endpoint reachable and authenticated.",
                )
            else:
                return ProviderStatus(
                    is_available=False,
                    provider_name=self.config.provider_name,
                    status_code=response.status_code,
                    status_message=f"Provider endpoint returned HTTP {response.status_code}.",
                    details={"response_snippet": _sanitize_error_text(response.text)},
                )
        except Exception as exc:
            norm_err = normalize_provider_error(exc, provider=self.config.provider_name)
            return ProviderStatus(
                is_available=False,
                provider_name=self.config.provider_name,
                status_code=norm_err.status_code,
                status_message=f"Provider unreachable: {type(norm_err).__name__}",
                details={"error": _sanitize_error_text(str(exc))},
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
        Executes completions via the provider's /chat/completions endpoint.
        Uses tenacity for dynamic retries strictly on transient errors.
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
        if (
            "chat_template_kwargs" in kwargs
            and kwargs["chat_template_kwargs"] is not None
        ):
            payload["chat_template_kwargs"] = kwargs["chat_template_kwargs"]
        elif model_id == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning":
            payload["chat_template_kwargs"] = {"enable_thinking": False}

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
                            "AI provider returned invalid JSON format.",
                            provider=self.config.provider_name,
                            model_id=model_id,
                        ) from e
        except Exception as exc:
            norm_err = normalize_provider_error(
                exc, provider=self.config.provider_name, model_id=model_id
            )
            logger.error(
                "AI completion call failed (%s): %s",
                type(norm_err).__name__,
                norm_err.message,
                exc_info=True,
            )
            raise norm_err from exc

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Parse response safely
        try:
            choices = response_json["choices"]
            msg = choices[0]["message"]
            completion_text = msg.get("content")
            used_reasoning_fallback = False
            if (
                completion_text is None
                or not isinstance(completion_text, str)
                or not completion_text.strip()
            ) and msg.get("reasoning_content"):
                completion_text = str(msg["reasoning_content"])
                used_reasoning_fallback = True
            if (
                completion_text is None
                or not isinstance(completion_text, str)
                or not completion_text.strip()
            ):
                raise AIResponseError(
                    "AI provider returned empty or null content.",
                    provider=self.config.provider_name,
                    model_id=model_id,
                )
        except (KeyError, IndexError, TypeError) as e:
            logger.error(
                "Failed to parse completion choices structure from response",
                exc_info=True,
            )
            raise AIResponseError(
                "Invalid response structure from AI completion service.",
                provider=self.config.provider_name,
                model_id=model_id,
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
            provider_name=self.config.provider_name,
            metadata={
                "status_code": 200,
                "reasoning_fallback": used_reasoning_fallback,
            },
        )

    async def generate_embeddings(
        self,
        model_id: str,
        text: str,
        **kwargs: Any,
    ) -> AIEmbeddingResponse:
        """
        Executes embeddings via the provider's /embeddings endpoint.
        Uses tenacity for dynamic retries strictly on transient errors.
        Enforces 1024-dimension pgvector contract.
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

        # Resolve expected dimension from kwargs, metadata, or fallback to settings (2048)
        expected_dim = int(
            kwargs.get("dimensions")
            or self.config.capability_metadata.get(model_id, {}).get(
                "embedding_dimensions",
                getattr(settings, "ai_embedding_dimensions", 2048),
            )
        )

        payload: Dict[str, Any] = {
            "model": model_id,
            "input": text,
        }

        # Include dimensions parameter if explicitly requested or supported by variable-dimension / Matryoshka models
        if "dimensions" in kwargs and kwargs["dimensions"] is not None:
            payload["dimensions"] = int(kwargs["dimensions"])
        elif (
            any(
                k in model_id.lower()
                for k in ("nemotron-3.5-embed", "text-embedding-3")
            )
            and expected_dim
        ):
            payload["dimensions"] = expected_dim

        # Include input_type parameter for models requiring query/passage specification
        if "input_type" in kwargs and kwargs["input_type"] is not None:
            payload["input_type"] = kwargs["input_type"]
        elif any(k in model_id.lower() for k in ("nvidia", "nemotron", "nv-embed")):
            payload["input_type"] = "query"

        # Pass any additional supported provider parameters safely
        for extra_key in ("encoding_format", "truncate"):
            if extra_key in kwargs and kwargs[extra_key] is not None:
                val = kwargs[extra_key]
                # nemotron-3.5-embed-1b only supports END | NONE (not START)
                if (
                    extra_key == "truncate"
                    and "nemotron-3.5-embed" in model_id.lower()
                    and str(val).upper() == "START"
                ):
                    val = "END"
                payload[extra_key] = val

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
                            "AI provider returned invalid JSON format.",
                            provider=self.config.provider_name,
                            model_id=model_id,
                        ) from e
        except Exception as exc:
            norm_err = normalize_provider_error(
                exc, provider=self.config.provider_name, model_id=model_id
            )
            logger.error(
                "AI embedding call failed (%s): %s",
                type(norm_err).__name__,
                norm_err.message,
                exc_info=True,
            )
            raise norm_err from exc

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
                "Invalid response structure from AI embedding service.",
                provider=self.config.provider_name,
                model_id=model_id,
            ) from e

        # Validate embedding details
        if not isinstance(embedding, list):
            raise AIResponseError(
                "Invalid embedding format: embedding data is not a list.",
                provider=self.config.provider_name,
                model_id=model_id,
            )
        if len(embedding) == 0:
            raise AIResponseError(
                "Invalid embedding format: embedding list is empty.",
                provider=self.config.provider_name,
                model_id=model_id,
            )
        if not all(
            not isinstance(v, bool)
            and isinstance(v, (int, float))
            and math.isfinite(float(v))
            for v in embedding
        ):
            raise AIResponseError(
                "Invalid embedding format: non-numeric or non-finite vector entries.",
                provider=self.config.provider_name,
                model_id=model_id,
            )

        # Check dimension length strictly against pgvector 1024 contract
        if len(embedding) != expected_dim:
            raise AIDimensionMismatchError(
                expected=expected_dim,
                got=len(embedding),
                provider=self.config.provider_name,
                model_id=model_id,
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
            provider_name=self.config.provider_name,
            metadata={"status_code": 200},
        )
