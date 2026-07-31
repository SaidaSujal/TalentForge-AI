"""
TalentForge AI — AI Model Router & Task Registry (Subphase 3.3)
================================================================
The model router is the single source of truth for task-to-model tier routing.
All client instantiation goes through the AIClientFactory to ensure decoupled
provider adapter selection.
"""

from __future__ import annotations

import logging
import warnings
from enum import Enum
from typing import Dict, Final, List, Tuple

from app.core.config import settings
from app.core.errors import AIConfigError, UnsupportedModelCapabilityError
from app.services.ai.adapters.mock import MockAIClient
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter
from app.services.ai.contracts import BaseAIClient, ProviderConfig
from app.services.ai.registry import ModelProviderRegistry

logger = logging.getLogger(__name__)


# ─── Model Aliases ────────────────────────────────────────────────────────────


class ModelAlias(str, Enum):
    """Logical model tiers. Use these instead of raw model IDs."""

    SMALL = "small"
    LARGE = "large"
    ADVANCED = "advanced"
    EMBEDDING = "embedding"


# ─── Task → Model Alias Routing Table ────────────────────────────────────────


ROUTING_TABLE: Final[Dict[str, ModelAlias]] = {
    # Approved Canonical Task Aliases (Subphase 3.3)
    "jd_generation": ModelAlias.SMALL,
    "resume_scoring": ModelAlias.LARGE,
    "policy_reasoning": ModelAlias.LARGE,
    "performance_review": ModelAlias.LARGE,
    "retention_strategy": ModelAlias.LARGE,
    "learning_path": ModelAlias.LARGE,
    "onboarding_plan": ModelAlias.SMALL,
    "interview_kit": ModelAlias.SMALL,
    "workforce_analysis": ModelAlias.ADVANCED,
    "embedding": ModelAlias.EMBEDDING,
    # Legacy Aliases (retained strictly for backward compatibility with Phase 1/2 tests)
    "jd_draft": ModelAlias.SMALL,
    "admin_insight": ModelAlias.ADVANCED,
}


def get_model_alias(task_type: str) -> ModelAlias:
    """
    Resolve a task type string to the appropriate model alias.
    Unknown task types raise AIConfigError.

    Args:
        task_type: One of the keys in ROUTING_TABLE.

    Returns:
        ModelAlias enum value.
    """
    alias = ROUTING_TABLE.get(task_type)
    if alias is None:
        raise AIConfigError(f"Unknown task_type '{task_type}' — routing failed.")

    # Track deprecation status of legacy alias
    if task_type in ("jd_draft", "admin_insight"):
        warnings.warn(
            f"Task alias '{task_type}' is deprecated. Use canonical aliases instead.",
            DeprecationWarning,
            stacklevel=2,
        )

    return alias


def get_model_id_for_alias(alias: ModelAlias) -> str:
    """
    Look up the configured model ID for a specific ModelAlias from Settings.
    Raises AIConfigError if the model configuration is missing or empty.
    """
    if alias == ModelAlias.SMALL:
        model_id = settings.nvidia_small_model
    elif alias == ModelAlias.LARGE:
        model_id = settings.nvidia_large_model
    elif alias == ModelAlias.ADVANCED:
        model_id = settings.nvidia_advanced_model
    elif alias == ModelAlias.EMBEDDING:
        model_id = settings.nvidia_embedding_model
    else:
        raise AIConfigError(f"Unsupported model alias '{alias}'")

    if not model_id or model_id.strip() == "":
        raise AIConfigError(f"Model ID for alias '{alias.value}' is not configured.")
    return model_id


def get_model_id(task_type: str) -> str:
    """
    Resolve a task type string to a concrete NVIDIA NIM model ID.

    Args:
        task_type: One of the keys in ROUTING_TABLE.

    Returns:
        The model ID string.
    """
    alias = get_model_alias(task_type)
    return get_model_id_for_alias(alias)


# ─── Model Router ─────────────────────────────────────────────────────────────


class ModelRouter:
    """
    Stateless helper class wrapping the routing and capability checks.
    Does not build prompts, perform cache checks, or query database tables.
    """

    def get_model_for_task(self, task_type: str) -> str:
        """Return the resolved model ID for a given task type."""
        return get_model_id(task_type)

    def check_capabilities(self, model_id: str, required_caps: List[str]) -> None:
        """
        Validate that a model ID supports all requested capabilities.
        Raises UnsupportedModelCapabilityError if checks fail.
        """
        caps = ModelProviderRegistry.get_capabilities(model_id)
        if caps is None:
            # Fallback: check if it's a stable alias string directly
            caps = ModelProviderRegistry.get_capabilities(model_id)
            if caps is None:
                raise UnsupportedModelCapabilityError(
                    f"Model ID '{model_id}' is unregistered. Cannot verify capabilities."
                )

        for cap in required_caps:
            if cap in ("completion", "chat_completion"):
                if not caps.chat_completion_supported:
                    raise UnsupportedModelCapabilityError(
                        f"Model '{model_id}' does not support completion capability."
                    )
            elif cap in ("embedding", "embeddings"):
                if not caps.embeddings_supported:
                    raise UnsupportedModelCapabilityError(
                        f"Model '{model_id}' does not support embedding capability."
                    )
            elif cap == "structured_output":
                if not caps.structured_output_supported:
                    raise UnsupportedModelCapabilityError(
                        f"Model '{model_id}' does not support structured output capability."
                    )
            elif cap == "streaming":
                if not caps.streaming_supported:
                    raise UnsupportedModelCapabilityError(
                        f"Model '{model_id}' does not support streaming capability."
                    )
            else:
                raise UnsupportedModelCapabilityError(
                    f"Capability '{cap}' is unknown or not supported."
                )

    def resolve_route(self, task_type: str) -> Tuple[ModelAlias, str, ProviderConfig]:
        """
        Resolve task to ModelAlias, concrete model ID, and global ProviderConfig.
        Runs capability validation checks prior to adapter return.
        """
        alias = get_model_alias(task_type)
        model_id = get_model_id_for_alias(alias)

        # Construct global capability metadata for active models
        capability_metadata = {}
        for a in ModelAlias:
            try:
                m_id = get_model_id_for_alias(a)
                caps = ModelProviderRegistry.get_capabilities(
                    m_id
                ) or ModelProviderRegistry.get_capabilities(a.value)
                if caps:
                    capability_metadata[m_id] = caps.model_dump()
            except AIConfigError:
                pass

        # Select credentials and base URL based on active provider
        provider = settings.ai_provider.lower()
        if provider == "nvidia":
            api_key = settings.nvidia_api_key
            base_url = settings.ai_base_url or settings.nvidia_base_url
        elif provider == "openai_compatible":
            api_key = settings.ai_api_key
            base_url = settings.ai_base_url
        else:
            api_key = ""
            base_url = settings.ai_base_url or "http://localhost:8000/v1"

        config = ProviderConfig(
            provider_name=settings.ai_provider,
            base_url=base_url,
            timeout=settings.ai_request_timeout_sec,
            retry_policy={
                "max_retries": settings.ai_max_retries,
                "backoff_factor": settings.ai_backoff_factor,
            },
            model_registry={
                "small": settings.nvidia_small_model,
                "large": settings.nvidia_large_model,
                "advanced": settings.nvidia_advanced_model,
                "embedding": settings.nvidia_embedding_model,
            },
            capability_metadata=capability_metadata,
            api_key=api_key,
        )

        # Enforce capability safety check
        required_caps = (
            ["embedding"] if alias == ModelAlias.EMBEDDING else ["completion"]
        )
        self.check_capabilities(model_id, required_caps)

        return alias, model_id, config

    def list_tasks(self) -> Dict[str, str]:
        """
        Return a human-readable map of task → model ID.
        """
        return {task: get_model_id(task) for task in ROUTING_TABLE.keys()}


# Module-level singleton
model_router = ModelRouter()


# ─── Client Factory ───────────────────────────────────────────────────────────


class AIClientFactory:
    """
    Lightweight provider-independent factory boundary for constructing BaseAIClient adapters.
    """

    @staticmethod
    def get_active_client(config: ProviderConfig) -> BaseAIClient:
        """
        Construct and return BaseAIClient adapter matching ProviderConfig.
        Verifies credentials for active providers before instantiating.
        """
        provider = config.provider_name.lower()
        if provider not in ("mock", "nvidia", "openai_compatible"):
            raise AIConfigError(f"Unsupported AI provider: {config.provider_name}")

        # Enforce key validations
        if provider == "nvidia":
            if not config.api_key or config.api_key.strip() == "":
                raise AIConfigError("NVIDIA_API_KEY is missing or empty.")
            if any(
                p in config.api_key.lower() for p in ("placeholder", "your-key-here")
            ):
                raise AIConfigError(
                    "NVIDIA_API_KEY must not contain placeholder value."
                )
        elif provider == "openai_compatible":
            if not config.api_key or config.api_key.strip() == "":
                raise AIConfigError(
                    "AI_API_KEY must not be empty for openai_compatible provider."
                )
            if any(
                p in config.api_key.lower() for p in ("placeholder", "your-key-here")
            ):
                raise AIConfigError("AI_API_KEY must not be placeholder value.")

        if provider == "mock":
            return MockAIClient(config)
        else:
            return OpenAICompatibleAdapter(config)
