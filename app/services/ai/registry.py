"""
TalentForge AI — Model & Provider Registry (Subphase 3.3)
===========================================================
Defines the Pydantic schemas for capabilities metadata and stores the static
registry definitions for each model ID and model alias fallback.
"""

from __future__ import annotations

from typing import Dict, Optional

from pydantic import BaseModel


class ModelCapabilities(BaseModel):
    """
    Pydantic schema representing the static capability profile of a model.
    """

    chat_completion_supported: bool = False
    embeddings_supported: bool = False
    structured_output_supported: bool = False
    max_context_tokens: int = 4096
    max_output_tokens: int = 4096
    embedding_dimensions: Optional[int] = None
    streaming_supported: bool = False


# Centralized capability registry definitions.
# Volatile concrete model IDs and stable model aliases map to profiles here.
MODEL_CAPABILITIES_REGISTRY: Dict[str, ModelCapabilities] = {
    # ── Concrete Model IDs ──────────────────────────────────────────────────
    "meta/llama-3.1-8b-instruct": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "meta/llama-3.1-70b-instruct": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "nvidia/llama-3.3-nemotron-super-49b-v1.5": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "nvidia/nv-embed-v1": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    # ── Stable Model Aliases Fallbacks ──────────────────────────────────────
    "small": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "large": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "advanced": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "embedding": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
}


class ModelProviderRegistry:
    """
    Registry wrapper to retrieve model capability profiles.
    Allows decoupling model config swaps from architecture adjustments.
    """

    @staticmethod
    def get_capabilities(model_id_or_alias: str) -> Optional[ModelCapabilities]:
        """
        Lookup capabilities profile for a model ID or stable alias.
        """
        return MODEL_CAPABILITIES_REGISTRY.get(model_id_or_alias)
