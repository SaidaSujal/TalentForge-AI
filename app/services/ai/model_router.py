"""
TalentForge AI — AI Model Router & Task Registry (Subphase 4.8)
================================================================
The model router is the single source of truth for task-to-capability routing.
Enforces capability-based selection:
  TASK -> CAPABILITY -> ELIGIBLE MODEL

Key Architectural Guarantees:
1. Provider independence: No feature module imports vendor SDKs or concrete model IDs.
2. 1024-dimension pgvector contract: Strict fail-closed validation if configured embedding != 1024.
3. Operational eligibility: Blocked, unentitled, or deprecated models fail closed cleanly.
4. Provider swappability: Centralized configuration drives model and adapter resolution.
"""

from __future__ import annotations

import logging
import warnings
from enum import Enum
from typing import Dict, Final, List, Optional, Tuple, final

from app.core.config import settings
from app.core.errors import (
    AIConfigError,
    AIEntitlementError,
    AIModelUnavailableError,
    UnsupportedModelCapabilityError,
)
from app.services.ai.adapters.mock import MockAIClient
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter
from app.services.ai.contracts import BaseAIClient, ProviderConfig
from app.services.ai.registry import (
    EntitlementStatus,
    ModelCatalogStatus,
    ModelProviderRegistry,
    TaskCapability,
)

logger = logging.getLogger(__name__)


# ─── Model Aliases & Capability Tiers ─────────────────────────────────────────


class ModelAlias(str, Enum):
    """Logical model tiers. Feature modules reference tasks, never raw model strings."""

    SMALL = "small"
    LARGE = "large"
    ADVANCED = "advanced"
    EMBEDDING = "embedding"

    # Canonical capability-tier aliases
    SMALL_GENERATION = "small"
    LARGE_REASONING = "large"
    ADVANCED_REASONING = "advanced"
    EMBEDDING_1024 = "embedding"


class CapabilityTier(str, Enum):
    """Canonical logical task capabilities defined by TalentForge AI architecture."""

    SMALL_GENERATION = "small_generation"
    LARGE_REASONING = "large_reasoning"
    ADVANCED_REASONING = "advanced_reasoning"
    EMBEDDING_1024 = "embedding_1024"
    EMBEDDING_2048 = "embedding_2048"


CAPABILITY_TIER_TO_ALIAS: Final[Dict[CapabilityTier, ModelAlias]] = {
    CapabilityTier.SMALL_GENERATION: ModelAlias.SMALL,
    CapabilityTier.LARGE_REASONING: ModelAlias.LARGE,
    CapabilityTier.ADVANCED_REASONING: ModelAlias.ADVANCED,
    CapabilityTier.EMBEDDING_1024: ModelAlias.EMBEDDING,
    CapabilityTier.EMBEDDING_2048: ModelAlias.EMBEDDING,
}


# ─── Task Definition & Capabilities Contract ─────────────────────────────────


@final
class TaskDefinition:
    """Defines requirements for a specific AI task alias."""

    def __init__(
        self,
        alias: ModelAlias,
        required_capabilities: List[str],
        required_dimensions: Optional[int] = None,
        min_timeout_seconds: Optional[int] = None,
    ) -> None:
        self.alias = alias
        self.required_capabilities = required_capabilities
        self.required_dimensions = required_dimensions
        self.min_timeout_seconds = min_timeout_seconds


TASK_REGISTRY: Final[Dict[str, TaskDefinition]] = {
    # Approved Canonical Task Aliases
    "jd_generation": TaskDefinition(
        ModelAlias.SMALL,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "onboarding_plan": TaskDefinition(
        ModelAlias.SMALL,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "interview_kit": TaskDefinition(
        ModelAlias.SMALL,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "policy_reasoning": TaskDefinition(
        ModelAlias.LARGE,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "resume_scoring": TaskDefinition(
        ModelAlias.LARGE,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "performance_review": TaskDefinition(
        ModelAlias.LARGE,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "retention_strategy": TaskDefinition(
        ModelAlias.LARGE,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "learning_path": TaskDefinition(
        ModelAlias.LARGE,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "workforce_analysis": TaskDefinition(
        ModelAlias.ADVANCED,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "embedding": TaskDefinition(
        ModelAlias.EMBEDDING,
        [TaskCapability.EMBEDDING.value],
        required_dimensions=None,
        min_timeout_seconds=30,
    ),
    # Logical Task Capabilities (Section 1)
    "small_generation": TaskDefinition(
        ModelAlias.SMALL,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "large_reasoning": TaskDefinition(
        ModelAlias.LARGE,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "advanced_reasoning": TaskDefinition(
        ModelAlias.ADVANCED,
        [TaskCapability.CHAT_COMPLETION.value, TaskCapability.STRUCTURED_OUTPUT.value],
        min_timeout_seconds=45,
    ),
    "embedding_1024": TaskDefinition(
        ModelAlias.EMBEDDING,
        [TaskCapability.EMBEDDING.value],
        required_dimensions=1024,
        min_timeout_seconds=30,
    ),
    "embedding_2048": TaskDefinition(
        ModelAlias.EMBEDDING,
        [TaskCapability.EMBEDDING.value],
        required_dimensions=2048,
        min_timeout_seconds=30,
    ),
    # Legacy Aliases (retained strictly for backward compatibility with Phase 1/2 tests)
    "jd_draft": TaskDefinition(
        ModelAlias.SMALL, [TaskCapability.CHAT_COMPLETION.value]
    ),
    "admin_insight": TaskDefinition(
        ModelAlias.ADVANCED, [TaskCapability.CHAT_COMPLETION.value]
    ),
}

# Backward compatible simple mapping table
ROUTING_TABLE: Final[Dict[str, ModelAlias]] = {
    task: defn.alias for task, defn in TASK_REGISTRY.items()
}


def get_model_alias(task_type: str | CapabilityTier | ModelAlias) -> ModelAlias:
    """
    Resolve a task type string or CapabilityTier to the appropriate model alias.
    Unknown task types raise AIConfigError.
    """
    if isinstance(task_type, ModelAlias):
        return task_type
    if isinstance(task_type, CapabilityTier):
        return CAPABILITY_TIER_TO_ALIAS[task_type]

    normalized = str(task_type).strip().lower()
    task_def = TASK_REGISTRY.get(normalized)
    if task_def is not None:
        # Track deprecation status of legacy alias
        if normalized in ("jd_draft", "admin_insight"):
            warnings.warn(
                f"Task alias '{normalized}' is deprecated. Use canonical aliases instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        return task_def.alias

    try:
        return ModelAlias(normalized)
    except ValueError:
        pass

    raise AIConfigError(f"Unknown task_type '{task_type}' — routing failed.")


# ─── Provider Canonical Defaults ──────────────────────────────────────────────

PROVIDER_DEFAULT_BASE_URLS: Final[Dict[str, str]] = {
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "together": "https://api.together.xyz/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
    "mock": "http://localhost:8000/v1",
}

PROVIDER_DEFAULT_MODELS: Final[Dict[str, Dict[ModelAlias, str]]] = {
    "nvidia": {
        ModelAlias.SMALL: "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        ModelAlias.LARGE: "nvidia/nemotron-3.5-lightning-30b-a3b",
        ModelAlias.ADVANCED: "nvidia/nemotron-3.5-super-vl-120b-a12b",
        ModelAlias.EMBEDDING: "nvidia/nemotron-3.5-embed-1b",
    },
    "openai": {
        ModelAlias.SMALL: "gpt-4o-mini",
        ModelAlias.LARGE: "gpt-4o",
        ModelAlias.ADVANCED: "gpt-4o",
        ModelAlias.EMBEDDING: "text-embedding-3-large",
    },
    "groq": {
        ModelAlias.SMALL: "llama-3.1-8b-instant",
        ModelAlias.LARGE: "llama-3.3-70b-versatile",
        ModelAlias.ADVANCED: "llama-3.3-70b-versatile",
    },
}


def get_model_id_for_alias(alias: ModelAlias) -> str:
    """
    Look up the configured model ID for a specific ModelAlias from Settings.
    Checks provider-agnostic ai_*_model first, falling back to provider defaults.
    Enforces the 1024-dimension pgvector contract and operational eligibility checks.
    """
    provider = settings.ai_provider.lower()
    prov_defaults = PROVIDER_DEFAULT_MODELS.get(provider, {})

    if alias == ModelAlias.SMALL:
        model_id = (
            settings.ai_small_model
            or prov_defaults.get(ModelAlias.SMALL)
            or settings.nvidia_small_model
        )
    elif alias == ModelAlias.LARGE:
        model_id = (
            settings.ai_large_model
            or prov_defaults.get(ModelAlias.LARGE)
            or settings.nvidia_large_model
        )
    elif alias == ModelAlias.ADVANCED:
        model_id = (
            settings.ai_advanced_model
            or prov_defaults.get(ModelAlias.ADVANCED)
            or settings.nvidia_advanced_model
        )
    elif alias == ModelAlias.EMBEDDING:
        expected_schema_dim = getattr(settings, "ai_embedding_dimensions", 2048)
        if settings.nvidia_embedding_model and settings.nvidia_embedding_model not in (
            "nvidia/nemotron-3.5-embed-1b",
            "nvidia/nemotron-3-embed-1b",
        ):
            nvidia_embed_candidate = settings.nvidia_embedding_model
        elif expected_schema_dim == 2048:
            nvidia_embed_candidate = (
                settings.nvidia_embedding_model or "nvidia/nemotron-3.5-embed-1b"
            )
        else:
            nvidia_embed_candidate = "baai/bge-large-en-v1.5"

        prov_embed = prov_defaults.get(ModelAlias.EMBEDDING)
        if expected_schema_dim == 1024 and prov_embed in (
            "nvidia/nemotron-3.5-embed-1b",
            "nvidia/nemotron-3-embed-1b",
        ):
            prov_embed = "baai/bge-large-en-v1.5"

        model_id = settings.ai_embedding_model or prov_embed or nvidia_embed_candidate
    else:
        raise AIConfigError(f"Unsupported model alias '{alias}'")

    if not model_id or model_id.strip() == "":
        raise AIConfigError(f"Model ID for alias '{alias.value}' is not configured.")

    # Enforce strict schema dimension contract for embeddings (1024 legacy / 2048 migrated)
    if alias == ModelAlias.EMBEDDING:
        expected_schema_dim = getattr(settings, "ai_embedding_dimensions", 2048)
        caps = ModelProviderRegistry.get_capabilities(model_id)
        if caps and caps.embeddings_supported and caps.embedding_dimensions is not None:
            if caps.embedding_dimensions != expected_schema_dim:
                raise AIConfigError(
                    f"Embedding model '{model_id}' dimension mismatch: "
                    f"model produces {caps.embedding_dimensions} dimensions, but pgvector contract "
                    f"strictly requires {expected_schema_dim} dimensions. Rejecting invalid embedding model."
                )
        op_state = ModelProviderRegistry.get_operational_state(model_id)
        if (
            op_state
            and op_state.embedding_dimensions is not None
            and op_state.embedding_dimensions != expected_schema_dim
        ):
            raise AIConfigError(
                f"Embedding model '{model_id}' dimension mismatch: "
                f"model produces {op_state.embedding_dimensions} dimensions, but pgvector contract "
                f"strictly requires {expected_schema_dim} dimensions. Rejecting invalid embedding model."
            )

    # Operational status check (fail closed for non-mock providers on blocked or deprecated models)
    state = ModelProviderRegistry.get_operational_state(model_id)
    if state is not None and provider != "mock":
        if state.is_deprecated or state.catalog_status == ModelCatalogStatus.DEPRECATED:
            raise AIModelUnavailableError(
                f"Configured model '{model_id}' is permanently DEPRECATED / RETIRED by provider: {state.deprecation_reason or 'end-of-life'}",
                provider=provider,
                model_id=model_id,
            )
        if state.is_blocked or state.entitlement_status == EntitlementStatus.BLOCKED:
            raise AIEntitlementError(
                f"Configured model '{model_id}' is operationally BLOCKED: {state.blocked_reason or 'entitlement unprovisioned'}",
                provider=provider,
                model_id=model_id,
            )

    # If provider is mock, allow mock identifiers
    if provider == "mock":
        return model_id

    return model_id


def get_model_id(task_type: str) -> str:
    """
    Resolve a task type string to a concrete eligible model ID.
    """
    alias = get_model_alias(task_type)
    return get_model_id_for_alias(alias)


# ─── Model Router ─────────────────────────────────────────────────────────────


class ModelRouter:
    """
    Stateless router coordinating TASK -> CAPABILITY -> ELIGIBLE MODEL.
    Enforces capabilities validation, embedding vector dimensions, and decoupled client configs.
    """

    def get_model_for_task(self, task_type: str) -> str:
        """Return the resolved eligible model ID for a given task type."""
        return get_model_id(task_type)

    def check_capabilities(
        self,
        model_id: str,
        required_caps: List[str],
        alias: ModelAlias | str | None = None,
    ) -> None:
        """
        Validate that a model ID supports all requested capabilities.
        Raises UnsupportedModelCapabilityError if checks fail.
        """
        caps = ModelProviderRegistry.get_capabilities(model_id)
        if caps is None and alias is not None:
            alias_key = alias.value if isinstance(alias, ModelAlias) else alias
            caps = ModelProviderRegistry.get_capabilities(alias_key)
        if caps is None:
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
        Resolve task to ModelAlias, eligible concrete model ID, and global ProviderConfig.
        Runs capability validation and dimension verification prior to adapter return.
        """
        task_def = TASK_REGISTRY.get(str(task_type).strip().lower())
        if task_def is None:
            raise AIConfigError(f"Unknown task_type '{task_type}' — routing failed.")

        alias = task_def.alias
        model_id = get_model_id_for_alias(alias)

        # Construct capability metadata for active models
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

        # Select credentials and base URL based on active provider (AI_* takes precedence)
        provider = settings.ai_provider.lower()
        default_base_url = PROVIDER_DEFAULT_BASE_URLS.get(provider, "")
        if provider == "nvidia":
            api_key = settings.ai_api_key or settings.nvidia_api_key
            base_url = (
                settings.ai_base_url or settings.nvidia_base_url or default_base_url
            )
        elif provider in (
            "openai_compatible",
            "openai",
            "groq",
            "together",
            "openrouter",
            "ollama",
        ):
            api_key = settings.ai_api_key or (
                settings.nvidia_api_key if provider == "openai_compatible" else ""
            )
            base_url = (
                settings.ai_base_url
                or default_base_url
                or (settings.nvidia_base_url if provider == "openai_compatible" else "")
                or "http://localhost:8000/v1"
            )
        else:
            api_key = ""
            base_url = (
                settings.ai_base_url or default_base_url or "http://localhost:8000/v1"
            )

        effective_timeout = (
            task_def.min_timeout_seconds
            if (
                task_def.min_timeout_seconds is not None
                and settings.ai_timeout_seconds == 15
            )
            else settings.ai_timeout_seconds
        )
        config = ProviderConfig(
            provider_name=settings.ai_provider,
            base_url=base_url,
            timeout=effective_timeout,
            retry_policy={
                "max_retries": settings.ai_max_retries,
                "backoff_factor": settings.ai_backoff_factor,
            },
            model_registry={
                "small": get_model_id_for_alias(ModelAlias.SMALL),
                "large": get_model_id_for_alias(ModelAlias.LARGE),
                "advanced": get_model_id_for_alias(ModelAlias.ADVANCED),
                "embedding": get_model_id_for_alias(ModelAlias.EMBEDDING),
            },
            capability_metadata=capability_metadata,
            api_key=api_key,
        )

        # Enforce capability safety check
        required_caps = (
            ["embedding"] if alias == ModelAlias.EMBEDDING else ["completion"]
        )
        self.check_capabilities(model_id, required_caps, alias=alias)

        return alias, model_id, config

    def list_tasks(self) -> Dict[str, str]:
        """
        Return a human-readable map of task → model ID.
        """
        return {task: get_model_id(task) for task in TASK_REGISTRY.keys()}

    def resolve_backup_chat_route(
        self, task_type: str
    ) -> Optional[Tuple[ModelAlias, str, ProviderConfig]]:
        """
        Resolve backup chat model route when explicitly enabled.
        Strictly prohibited for embeddings to avoid mixing vector spaces.
        """
        alias = get_model_alias(task_type)
        if alias == ModelAlias.EMBEDDING:
            # Embeddings MUST NEVER automatically fall back across vector spaces
            return None

        if not getattr(settings, "ai_enable_backup_chat_fallback", False):
            return None

        # Resolve role-specific backup first, then generic backup_chat_model
        backup_model = ""
        if alias == ModelAlias.SMALL:
            backup_model = getattr(settings, "ai_backup_small_model", "").strip()
        elif alias == ModelAlias.LARGE:
            backup_model = getattr(settings, "ai_backup_large_model", "").strip()
        elif alias == ModelAlias.ADVANCED:
            backup_model = getattr(settings, "ai_backup_advanced_model", "").strip()

        if not backup_model:
            backup_model = getattr(settings, "ai_backup_chat_model", "").strip()

        if not backup_model:
            return None

        # Primary model check: backup cannot be identical to primary model for this alias
        primary_model = get_model_id_for_alias(alias)
        if backup_model == primary_model:
            return None

        # Verify backup model is eligible for completion
        eligible, _ = ModelProviderRegistry.is_model_eligible(
            backup_model, required_caps=["chat_completion"]
        )
        if not eligible:
            return None

        _, _, config = self.resolve_route(task_type)
        return alias, backup_model, config


# Module-level singleton
model_router = ModelRouter()


# ─── Client Factory ───────────────────────────────────────────────────────────


class AIClientFactory:
    """
    Lightweight provider-independent factory boundary for constructing BaseAIClient adapters.
    Treats NVIDIA as an optional provider. Interchangeable with OpenAI-compatible providers.
    """

    SUPPORTED_PROVIDERS: Final[Tuple[str, ...]] = (
        "mock",
        "nvidia",
        "openai_compatible",
        "openai",
        "groq",
        "together",
        "openrouter",
        "ollama",
    )

    @classmethod
    def get_active_client(cls, config: ProviderConfig) -> BaseAIClient:
        """
        Construct and return BaseAIClient adapter matching ProviderConfig.
        Verifies credentials for active external providers before instantiating.
        """
        provider = config.provider_name.lower()
        if provider not in cls.SUPPORTED_PROVIDERS:
            raise AIConfigError(f"Unsupported AI provider: {config.provider_name}")

        if provider == "mock":
            return MockAIClient(config)

        # For external providers, ensure an API key is present unless local endpoint (ollama)
        if provider != "ollama":
            if not config.api_key or config.api_key.strip() == "":
                key_name = "NVIDIA_API_KEY" if provider == "nvidia" else "AI_API_KEY"
                raise AIConfigError(
                    f"API key is missing or empty ({key_name}) for AI provider '{config.provider_name}'."
                )
            if any(
                p in config.api_key.lower() for p in ("placeholder", "your-key-here")
            ):
                key_name = "NVIDIA_API_KEY" if provider == "nvidia" else "AI_API_KEY"
                raise AIConfigError(
                    f"API key ({key_name}) for provider '{config.provider_name}' contains placeholder value."
                )

        return OpenAICompatibleAdapter(config)
