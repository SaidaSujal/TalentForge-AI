"""
TalentForge AI — AI Pricing Registry (Subphase 3.1)
===================================================
Provides deterministic cost estimations for model execution without querying external live pricing APIs.
All calculations are explicitly marked as estimates.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Dict, Final

logger = logging.getLogger(__name__)

# Model pricing structure (USD per 1,000 tokens)
# Source-of-truth metadata mapping input/output rates.
MODEL_PRICING_TABLE: Final[Dict[str, Dict[str, Decimal]]] = {
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000100"),
    },
    "poolside/laguna-xs-2.1": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000100"),
    },
    "nvidia/nemotron-3.5-bolt-e4b": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000100"),
    },
    "nvidia/nemotron-3.5-lightning-30b-a3b": {
        "input": Decimal("0.000150"),
        "output": Decimal("0.000150"),
    },
    "nvidia/nemotron-3.5-super-vl-120b-a12b": {
        "input": Decimal("0.000700"),
        "output": Decimal("0.000700"),
    },
    "nvidia/nemotron-3.5-embed-1b": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "nvidia/nemotron-3.5-embed-8b": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "meta/llama-3.2-11b-vision-instruct": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000100"),
    },
    "openai/gpt-oss-20b": {
        "input": Decimal("0.000150"),
        "output": Decimal("0.000150"),
    },
    "meta/llama-3.1-8b-instruct": {
        "input": Decimal("0.000150"),
        "output": Decimal("0.000150"),
    },
    "mistralai/mistral-7b-instruct-v0.3": {
        "input": Decimal("0.000150"),
        "output": Decimal("0.000150"),
    },
    "meta/llama-3.1-70b-instruct": {
        "input": Decimal("0.000700"),
        "output": Decimal("0.000700"),
    },
    "meta/llama-3.3-70b-instruct": {
        "input": Decimal("0.000700"),
        "output": Decimal("0.000700"),
    },
    "nvidia/llama-3.3-nemotron-super-49b-v1.5": {
        "input": Decimal("0.000500"),
        "output": Decimal("0.000500"),
    },
    "nvidia/nv-embed-v1": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "nvidia/nemotron-3-embed-1b": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "snowflake/snowflake-arctic-embed-l": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "snowflake/arctic-embed-l": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "nvidia/llama-3.1-nemotron-70b-instruct": {
        "input": Decimal("0.000700"),
        "output": Decimal("0.000700"),
    },
    "nvidia/nemotron-3-super-120b-a12b": {
        "input": Decimal("0.000700"),
        "output": Decimal("0.000700"),
    },
    "baai/bge-large-en-v1.5": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
    "text-embedding-3-large": {
        "input": Decimal("0.000130"),
        "output": Decimal("0.000000"),
    },
    "gpt-4o": {
        "input": Decimal("0.002500"),
        "output": Decimal("0.010000"),
    },
    "gpt-4o-mini": {
        "input": Decimal("0.000150"),
        "output": Decimal("0.000600"),
    },
    "nvidia/llama-nemotron-embed-1b-v2": {
        "input": Decimal("0.000100"),
        "output": Decimal("0.000000"),
    },
}


class UnknownModelPriceError(ValueError):
    """Raised when an operation requires an exact price for an unregistered model."""

    pass


class PricingResult:
    """
    Represents the result of a local pricing calculation.
    All cost estimations are explicitly marked as estimates.
    """

    def __init__(self, cost: Decimal, is_supported: bool, is_estimate: bool = True):
        self.cost = cost
        self.is_supported = is_supported
        self.is_estimate = is_estimate

    def __repr__(self) -> str:
        return (
            f"PricingResult(cost={self.cost}, is_supported={self.is_supported}, "
            f"is_estimate={self.is_estimate})"
        )


class PricingRegistry:
    """
    Decoupled model pricing registry.
    Calculates cost estimations locally based on stable rate definitions.
    """

    @staticmethod
    def get_cost_estimate(
        model_id: str, prompt_tokens: int, completion_tokens: int
    ) -> PricingResult:
        """
        Calculate and return the estimated USD cost of an LLM invocation.
        If the model is unknown, returns an unpriced result (cost=0, is_supported=False).
        """
        rates = MODEL_PRICING_TABLE.get(model_id)
        if not rates:
            try:
                from app.services.ai.registry import ModelProviderRegistry

                rates = ModelProviderRegistry.get_pricing(model_id)
            except Exception:
                rates = None
        if not rates:
            logger.warning(
                "Unpriced or unregistered model ID '%s' in PricingRegistry — cost estimate unavailable",
                model_id,
            )
            return PricingResult(
                cost=Decimal("0.000000"),
                is_supported=False,
                is_estimate=True,
            )

        # Token count protections
        safe_prompt_tokens = max(0, prompt_tokens)
        safe_completion_tokens = max(0, completion_tokens)

        input_cost = (Decimal(safe_prompt_tokens) / Decimal("1000")) * rates["input"]
        output_cost = (Decimal(safe_completion_tokens) / Decimal("1000")) * rates[
            "output"
        ]

        cost = max(Decimal("0.00"), input_cost + output_cost)
        return PricingResult(
            cost=cost.quantize(Decimal("0.000001")),
            is_supported=True,
            is_estimate=True,
        )

    @staticmethod
    def calculate_raw_cost(
        model_id: str, prompt_tokens: int, completion_tokens: int
    ) -> Decimal:
        """
        Calculates and returns the plain Decimal cost.
        Raises UnknownModelPriceError if the model ID is not registered,
        preventing any silent fallback or inaccurate cost representation.
        """
        rates = MODEL_PRICING_TABLE.get(model_id)
        if not rates:
            try:
                from app.services.ai.registry import ModelProviderRegistry

                rates = ModelProviderRegistry.get_pricing(model_id)
            except Exception:
                rates = None
        if not rates:
            raise UnknownModelPriceError(
                f"Model ID '{model_id}' is unregistered. Cannot calculate raw cost."
            )

        # Token count protections
        safe_prompt_tokens = max(0, prompt_tokens)
        safe_completion_tokens = max(0, completion_tokens)

        input_cost = (Decimal(safe_prompt_tokens) / Decimal("1000")) * rates["input"]
        output_cost = (Decimal(safe_completion_tokens) / Decimal("1000")) * rates[
            "output"
        ]

        cost = max(Decimal("0.00"), input_cost + output_cost)
        return cost.quantize(Decimal("0.000001"))


# Module-level singleton
pricing_registry = PricingRegistry()
