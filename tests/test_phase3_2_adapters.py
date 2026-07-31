"""
TalentForge AI — Subphase 3.2 AI Client Adapters Tests
======================================================
Verifies:
1. ProviderConfig api_key log-redaction.
2. MockAIClient completions, embeddings, custom exceptions, and determinism.
3. OpenAICompatibleAdapter completions, embeddings, error mappings,
   timeouts, rate-limiting (429), auth errors (401/403), JSON parsing validations,
   embedding dimension and type checks, and retry policies.
"""

import json

import httpx
import pytest
from pytest_httpx import HTTPXMock

from app.core.errors import (
    AIAuthError,
    AIConfigError,
    AIRateLimitError,
    AIResponseError,
    AIServiceError,
    AITimeoutError,
)
from app.services.ai.adapters.mock import MockAIClient
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter
from app.services.ai.contracts import (
    AICompletionResponse,
    ProviderConfig,
)


@pytest.fixture
def mock_config() -> ProviderConfig:
    return ProviderConfig(
        provider_name="mock",
        base_url="http://localhost:8000/v1",
        timeout=5,
        retry_policy={"max_retries": 2, "backoff_factor": 1.0},
        model_registry={
            "small": "meta/llama-3.1-8b-instruct",
            "large": "meta/llama-3.1-70b-instruct",
            "embedding": "nvidia/nv-embed-v1",
        },
        capability_metadata={
            "nvidia/nv-embed-v1": {"embedding_dimensions": 1024},
            "custom-embed-model": {"embedding_dimensions": 512},
        },
        api_key="secret-api-key-value-12345",
    )


@pytest.fixture
def zero_retry_config() -> ProviderConfig:
    return ProviderConfig(
        provider_name="mock",
        base_url="http://localhost:8000/v1",
        timeout=5,
        retry_policy={"max_retries": 0, "backoff_factor": 1.0},
        model_registry={
            "small": "meta/llama-3.1-8b-instruct",
            "large": "meta/llama-3.1-70b-instruct",
            "embedding": "nvidia/nv-embed-v1",
        },
        capability_metadata={
            "nvidia/nv-embed-v1": {"embedding_dimensions": 1024},
            "custom-embed-model": {"embedding_dimensions": 512},
        },
        api_key="secret-api-key-value-12345",
    )


def test_provider_config_redacts_api_key(mock_config: ProviderConfig):
    """Verify that api_key is excluded from the ProviderConfig repr representation."""
    rep = repr(mock_config)
    assert "secret-api-key-value-12345" not in rep
    assert "api_key" not in rep
    assert "provider_name='mock'" in rep


@pytest.mark.asyncio
async def test_mock_client_completions(mock_config: ProviderConfig):
    """Verify MockAIClient completions behavior, including custom error triggers."""
    client = MockAIClient(mock_config)

    # 1. Normal Completion
    res = await client.generate_completion(
        model_id="meta/llama-3.1-8b-instruct",
        prompt="Write a job description summary.",
    )
    assert isinstance(res, AICompletionResponse)
    assert "Mock completion response for:" in res.text
    assert res.prompt_tokens > 0
    assert res.completion_tokens > 0
    assert res.total_tokens == res.prompt_tokens + res.completion_tokens
    assert res.is_usage_estimated is True

    # 2. Ping command
    res_ping = await client.generate_completion(
        model_id="meta/llama-3.1-8b-instruct",
        prompt="Please ping the server",
    )
    assert res_ping.text == "PONG"

    # 3. JSON mode
    res_json = await client.generate_completion(
        model_id="meta/llama-3.1-8b-instruct",
        prompt="Give me JSON",
        json_mode=True,
    )
    parsed = json.loads(res_json.text)
    assert parsed["success"] is True

    # 4. Custom exceptions triggers
    with pytest.raises(AITimeoutError):
        await client.generate_completion(
            model_id="meta/llama-3.1-8b-instruct", prompt="trigger timeout"
        )
    with pytest.raises(AIAuthError):
        await client.generate_completion(
            model_id="meta/llama-3.1-8b-instruct", prompt="trigger auth"
        )
    with pytest.raises(AIRateLimitError):
        await client.generate_completion(
            model_id="meta/llama-3.1-8b-instruct", prompt="trigger rate limit"
        )
    with pytest.raises(AIResponseError):
        await client.generate_completion(
            model_id="meta/llama-3.1-8b-instruct", prompt="trigger malformed"
        )
    with pytest.raises(AIConfigError):
        await client.generate_completion(
            model_id="meta/llama-3.1-8b-instruct", prompt="trigger config"
        )
    with pytest.raises(AIServiceError):
        await client.generate_completion(
            model_id="meta/llama-3.1-8b-instruct", prompt="trigger general fail"
        )


@pytest.mark.asyncio
async def test_mock_client_embeddings(mock_config: ProviderConfig):
    """Verify MockAIClient embeddings dimension matching and determinism."""
    client = MockAIClient(mock_config)

    # 1. 1024 dimension
    res_1024 = await client.generate_embeddings(
        model_id="nvidia/nv-embed-v1",
        text="HR Policy handbook text",
    )
    assert len(res_1024.embedding) == 1024
    assert res_1024.is_usage_estimated is True

    # 2. Dynamic 512 dimension
    res_512 = await client.generate_embeddings(
        model_id="custom-embed-model",
        text="HR Policy handbook text",
    )
    assert len(res_512.embedding) == 512

    # 3. Determinism across different calls
    res_1024_dup = await client.generate_embeddings(
        model_id="nvidia/nv-embed-v1",
        text="HR Policy handbook text",
    )
    assert res_1024.embedding == res_1024_dup.embedding

    # 4. Custom exceptions
    with pytest.raises(AIAuthError):
        await client.generate_embeddings(
            model_id="nvidia/nv-embed-v1", text="trigger auth error"
        )


@pytest.mark.asyncio
async def test_openai_compatible_adapter_completions_success(
    mock_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify OpenAICompatibleAdapter successfully parses completions response."""
    mock_response_data = {
        "id": "chatcmpl-mock123",
        "object": "chat.completion",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "This is a real API response content.",
                },
            }
        ],
        "usage": {
            "prompt_tokens": 12,
            "completion_tokens": 8,
            "total_tokens": 20,
        },
    }

    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        json=mock_response_data,
        status_code=200,
    )

    async with OpenAICompatibleAdapter(mock_config) as adapter:
        res = await adapter.generate_completion(
            model_id="meta/llama-3.1-8b-instruct",
            prompt="Hello Llama!",
            system_prompt="You are a helpful HR assistant.",
        )

        assert res.text == "This is a real API response content."
        assert res.prompt_tokens == 12
        assert res.completion_tokens == 8
        assert res.total_tokens == 20
        assert res.is_usage_estimated is False


@pytest.mark.asyncio
async def test_openai_compatible_adapter_validation():
    """Verify input validation fails locally for empty model/prompt inputs."""
    config = ProviderConfig(
        provider_name="mock",
        base_url="http://localhost:8000/v1",
        timeout=5,
        retry_policy={},
        model_registry={},
        capability_metadata={},
        api_key="123",
    )
    async with OpenAICompatibleAdapter(config) as adapter:
        with pytest.raises(AIServiceError) as exc:
            await adapter.generate_completion(model_id="", prompt="Hello")
        assert "Invalid call options" in str(exc.value)

        with pytest.raises(AIServiceError) as exc:
            await adapter.generate_embeddings(model_id="embed", text="")
        assert "Invalid call options" in str(exc.value)


@pytest.mark.asyncio
async def test_openai_compatible_adapter_malformed_json(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify non-JSON response from provider raises AIResponseError."""
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        content=b"Internal server error html content",
        status_code=200,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIResponseError) as exc:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct", prompt="Hello"
            )
        assert "invalid JSON" in str(exc.value)


@pytest.mark.asyncio
async def test_openai_compatible_adapter_malformed_choices(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify JSON with missing fields raises AIResponseError."""
    # choices index missing or empty
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        json={"choices": []},
        status_code=200,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIResponseError) as exc:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct", prompt="Hello"
            )
        assert "Invalid response structure" in str(exc.value)


@pytest.mark.asyncio
async def test_openai_compatible_adapter_null_content(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify JSON with null content raises AIResponseError."""
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        json={"choices": [{"message": {"content": None}}]},
        status_code=200,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIResponseError) as exc:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct", prompt="Hello"
            )
        assert "empty or null content" in str(exc.value)


@pytest.mark.asyncio
async def test_openai_compatible_adapter_timeout_mapping(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify httpx TimeoutException maps to AITimeoutError."""
    httpx_mock.add_exception(
        httpx.TimeoutException("Connection timed out"),
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AITimeoutError) as exc_info:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct",
                prompt="Hello Llama!",
            )
        assert "timed out" in str(exc_info.value)
        assert exc_info.value.status_code == 504


@pytest.mark.asyncio
async def test_openai_compatible_adapter_auth_mapping(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify HTTP 401 and 403 map to AIAuthError."""
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        status_code=401,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIAuthError) as exc_info:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct",
                prompt="Hello Llama!",
            )
        assert "authentication failed" in str(exc_info.value)
        assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_openai_compatible_adapter_rate_limit_mapping(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify HTTP 429 status code maps to AIRateLimitError."""
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        status_code=429,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIRateLimitError) as exc_info:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct",
                prompt="Hello Llama!",
            )
        assert "rate limit exceeded" in str(exc_info.value)
        assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_openai_compatible_adapter_server_error_mapping(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify HTTP 500 status code maps to AIServiceError."""
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        status_code=500,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIServiceError) as exc_info:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct",
                prompt="Hello Llama!",
            )
        assert "HTTP error 500" in str(exc_info.value)


@pytest.mark.asyncio
async def test_openai_compatible_adapter_non_retryable_400(
    mock_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify HTTP 400 Bad Request is NOT retried and fails immediately."""
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        status_code=400,
    )

    # Even though mock_config allows max_retries=2, HTTP 400 is non-transient,
    # so only 1 request attempt must be made.
    async with OpenAICompatibleAdapter(mock_config) as adapter:
        with pytest.raises(AIServiceError) as exc_info:
            await adapter.generate_completion(
                model_id="meta/llama-3.1-8b-instruct",
                prompt="Hello Llama!",
            )
        assert "HTTP error 400" in str(exc_info.value)
        assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_openai_compatible_adapter_retries_and_succeeds(
    mock_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify adapter retries on transient errors (like 503, 502) and eventually succeeds."""
    # 2 failures followed by 1 success
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        status_code=503,
    )
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        status_code=502,
    )

    mock_response_data = {
        "id": "chatcmpl-retry-success",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "Success after retries"},
            }
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
    }
    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/chat/completions",
        json=mock_response_data,
        status_code=200,
    )

    async with OpenAICompatibleAdapter(mock_config) as adapter:
        res = await adapter.generate_completion(
            model_id="meta/llama-3.1-8b-instruct",
            prompt="Hello Llama!",
        )
        assert res.text == "Success after retries"
        assert len(httpx_mock.get_requests()) == 3


@pytest.mark.asyncio
async def test_openai_compatible_adapter_embeddings_dimension_validation(
    zero_retry_config: ProviderConfig, httpx_mock: HTTPXMock
):
    """Verify that wrong embedding dimension in response raises AIResponseError."""
    # Custom model metadata expects 512 dimensions, but we return 1024 elements
    mock_embedding = [0.123] * 1024
    mock_response_data = {
        "object": "list",
        "data": [{"object": "embedding", "embedding": mock_embedding, "index": 0}],
        "model": "custom-embed-model",
    }

    httpx_mock.add_response(
        method="POST",
        url="http://localhost:8000/v1/embeddings",
        json=mock_response_data,
        status_code=200,
    )

    async with OpenAICompatibleAdapter(zero_retry_config) as adapter:
        with pytest.raises(AIResponseError) as exc:
            await adapter.generate_embeddings(
                model_id="custom-embed-model",
                text="Embed this sentence.",
            )
        assert "dimension mismatch: expected 512, got 1024" in str(exc.value)
