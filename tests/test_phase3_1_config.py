"""
TalentForge AI — Subphase 3.1 Configuration & Pricing Registry Tests
===================================================================
Verifies Pydantic settings parsing, range constraints, key validations,
and local cost estimation calculations under PricingRegistry.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.ai.pricing import (
    PricingRegistry,
    PricingResult,
    UnknownModelPriceError,
)


def test_settings_default_mock_provider(monkeypatch):
    """Verify that default settings configure the mock provider with safe defaults."""
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MAX_RETRIES", raising=False)
    settings = Settings(
        secret_key="test_secret_key",
        database_url="postgresql+psycopg://test:pass@localhost/db",
        ai_provider="mock",
        ai_max_retries=3,
    )
    assert settings.ai_provider == "mock"
    assert settings.ai_request_timeout_sec == 15
    assert settings.ai_max_retries == 3
    assert settings.ai_backoff_factor == 2.0
    assert settings.ai_max_tokens_budget == 4096


def test_settings_provider_validation():
    """Verify settings accepts allowed providers and rejects invalid ones."""
    # Allowed
    for provider in ["mock", "nvidia", "openai_compatible"]:
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider=provider,
            nvidia_api_key="real-key-mock-123" if provider == "nvidia" else "",
            ai_api_key="real-key-mock-123" if provider == "openai_compatible" else "",
        )

    # Disallowed
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="invalid_provider",
        )


def test_settings_timeout_range_constraints():
    """Verify timeout bounds (1 to 60) are enforced."""
    # Under boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_request_timeout_sec=0,
        )

    # Over boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_request_timeout_sec=61,
        )


def test_settings_retry_range_constraints():
    """Verify retry attempts bounds (0 to 5) are enforced."""
    # Under boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_max_retries=-1,
        )

    # Over boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_max_retries=6,
        )


def test_settings_backoff_range_constraints():
    """Verify backoff factor bounds (1.0 to 5.0) are enforced."""
    # Under boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_backoff_factor=0.9,
        )

    # Over boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_backoff_factor=5.1,
        )


def test_settings_tokens_budget_range_constraints():
    """Verify tokens budget bounds (512 to 16384) are enforced."""
    # Under boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_max_tokens_budget=511,
        )

    # Over boundary
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_max_tokens_budget=16385,
        )


def test_settings_nvidia_api_key_validation():
    """Verify NVIDIA_API_KEY cannot be empty or a placeholder when provider is nvidia."""
    # Empty key
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="nvidia",
            nvidia_api_key="",
        )

    # Whitespace key
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="nvidia",
            nvidia_api_key="   ",
        )

    # Placeholder key
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="nvidia",
            nvidia_api_key="nvapi-your-key-here",
        )


def test_settings_openai_api_key_validation():
    """Verify AI_API_KEY cannot be empty or a placeholder when provider is openai_compatible."""
    # Empty key
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="openai_compatible",
            ai_api_key="",
        )

    # Whitespace key
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="openai_compatible",
            ai_api_key="   ",
        )

    # Placeholder key
    with pytest.raises(ValidationError):
        Settings(
            secret_key="test_secret_key",
            database_url="postgresql+psycopg://test:pass@localhost/db",
            ai_provider="openai_compatible",
            ai_api_key="your-key-here",
        )


def test_pricing_registry_calculations():
    """Verify local pricing registry cost estimations for registered models."""
    # 1. Test registered model Llama 3.1 8B
    result_8b = PricingRegistry.get_cost_estimate(
        model_id="meta/llama-3.1-8b-instruct",
        prompt_tokens=1000,
        completion_tokens=2000,
    )
    # Expected: (1000 / 1000 * 0.000150) + (2000 / 1000 * 0.000150) = 0.000150 + 0.000300 = 0.000450
    assert isinstance(result_8b, PricingResult)
    assert result_8b.is_supported is True
    assert result_8b.is_estimate is True
    assert result_8b.cost == Decimal("0.000450")

    # 2. Test registered model Llama 3.1 70B
    result_70b = PricingRegistry.get_cost_estimate(
        model_id="meta/llama-3.1-70b-instruct",
        prompt_tokens=1500,
        completion_tokens=2500,
    )
    # Expected: (1.5 * 0.0007) + (2.5 * 0.0007) = 0.00105 + 0.00175 = 0.00280
    assert result_70b.is_supported is True
    assert result_70b.cost == Decimal("0.002800")

    # 3. Test embedding model NV-Embed
    result_embed = PricingRegistry.get_cost_estimate(
        model_id="nvidia/nv-embed-v1",
        prompt_tokens=5000,
        completion_tokens=0,
    )
    # Expected: (5.0 * 0.0001) + 0.0 = 0.00050
    assert result_embed.is_supported is True
    assert result_embed.cost == Decimal("0.000500")


def test_pricing_registry_unsupported_model(caplog):
    """Verify local pricing registry response when model is unregistered/unpriced."""
    result = PricingRegistry.get_cost_estimate(
        model_id="meta/llama-unregistered-model",
        prompt_tokens=1000,
        completion_tokens=2000,
    )
    assert isinstance(result, PricingResult)
    assert result.is_supported is False
    assert result.is_estimate is True
    assert result.cost == Decimal("0.000000")

    # Check safe warning logging without PII or credentials
    assert (
        "Unpriced or unregistered model ID 'meta/llama-unregistered-model' in PricingRegistry"
        in caplog.text
    )


def test_pricing_registry_raw_cost_safety():
    """Verify that calculate_raw_cost raises UnknownModelPriceError on unregistered models."""
    # 1. Registered model should return cost
    cost = PricingRegistry.calculate_raw_cost(
        model_id="meta/llama-3.1-8b-instruct",
        prompt_tokens=1000,
        completion_tokens=2000,
    )
    assert cost == Decimal("0.000450")

    # 2. Unregistered model should raise exception
    with pytest.raises(UnknownModelPriceError) as exc_info:
        PricingRegistry.calculate_raw_cost(
            model_id="meta/llama-unregistered-model",
            prompt_tokens=1000,
            completion_tokens=2000,
        )
    assert "meta/llama-unregistered-model" in str(exc_info.value)


def test_pricing_registry_edge_cases():
    """Verify pricing behavior under zero, large, and negative token counts."""
    # 1. Zero tokens
    result_zero = PricingRegistry.get_cost_estimate(
        model_id="meta/llama-3.1-8b-instruct",
        prompt_tokens=0,
        completion_tokens=0,
    )
    assert result_zero.cost == Decimal("0.000000")

    # 2. Large tokens
    result_large = PricingRegistry.get_cost_estimate(
        model_id="meta/llama-3.1-8b-instruct",
        prompt_tokens=1_000_000,
        completion_tokens=2_000_000,
    )
    # Expected: (1000 * 0.000150) + (2000 * 0.000150) = 0.150 + 0.300 = 0.450000 USD
    assert result_large.cost == Decimal("0.450000")

    # 3. Negative tokens safeguard
    result_neg = PricingRegistry.get_cost_estimate(
        model_id="meta/llama-3.1-8b-instruct",
        prompt_tokens=-500,
        completion_tokens=-1000,
    )
    assert result_neg.cost == Decimal("0.000000")
