"""
TalentForge AI — Model & Provider Operational Registry (Subphase 4.8)
=====================================================================
Single source of truth for model capability profiles, provider operational states,
catalog availability, endpoint compatibility, account entitlement, and live validation status.

Key Architectural Principles:
1. Model strings are NOT treated as proof of usability.
2. Operational state is tracked separately (catalog, entitlement, validation, deprecation, blockage).
3. Embedding models strictly enforce the 1024-dimension pgvector contract.
4. ModelRouter selects: TASK -> CAPABILITY -> ELIGIBLE MODEL.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel


class TaskCapability(str, Enum):
    """Normalized AI capability types."""

    COMPLETION = "completion"
    CHAT_COMPLETION = "chat_completion"
    EMBEDDING = "embedding"
    STRUCTURED_OUTPUT = "structured_output"
    STREAMING = "streaming"


class ModelCatalogStatus(str, Enum):
    """Catalog visibility and lifecycle status."""

    AVAILABLE = "available"
    UNVERIFIED = "unverified"
    DEPRECATED = "deprecated"
    NOT_FOUND = "not_found"


class ModelLifecycleState(str, Enum):
    """Lifecycle state for model swappability and health monitoring."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    BLOCKED = "blocked"
    UNVERIFIED = "unverified"


class EndpointCompatibility(str, Enum):
    """Protocol and endpoint schema compatibility."""

    OPENAI_COMPATIBLE = "openai_compatible"
    NATIVE_HTTP = "native_http"
    MOCK = "mock"
    UNSUPPORTED = "unsupported"


class EntitlementStatus(str, Enum):
    """Account entitlement and provisioning status."""

    ENTITLED = "entitled"
    BLOCKED = "blocked"
    PENDING_VERIFICATION = "pending_verification"
    UNENTITLED = "unentitled"


class LiveValidationStatus(str, Enum):
    """Empirical live test validation status."""

    VALIDATED = "validated"
    FAILED = "failed"
    UNTESTED = "untested"
    DISABLED = "disabled"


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


@dataclass
class ModelOperationalState:
    """
    Complete operational state profile for a model.
    Tracks whether a model is not only capable in theory, but actually usable in practice.
    """

    provider: str
    model_id: str
    capabilities: ModelCapabilities
    embedding_dimensions: Optional[int] = None
    catalog_status: ModelCatalogStatus = ModelCatalogStatus.AVAILABLE
    endpoint_compatibility: EndpointCompatibility = (
        EndpointCompatibility.OPENAI_COMPATIBLE
    )
    entitlement_status: EntitlementStatus = EntitlementStatus.ENTITLED
    live_validation_status: LiveValidationStatus = LiveValidationStatus.UNTESTED
    lifecycle_state: ModelLifecycleState = ModelLifecycleState.ACTIVE
    compatible_vector_schema: Optional[str] = None
    last_verified_at: Optional[datetime] = None
    last_verified_latency_ms: Optional[float] = None
    last_verification_error: Optional[str] = None
    is_deprecated: bool = False
    is_blocked: bool = False
    deprecation_reason: Optional[str] = None
    blocked_reason: Optional[str] = None

    @property
    def is_catalog_visible(self) -> bool:
        """True if model is recognized in provider catalog."""
        return self.catalog_status in (
            ModelCatalogStatus.AVAILABLE,
            ModelCatalogStatus.UNVERIFIED,
        )

    @property
    def is_endpoint_usable(self) -> bool:
        """True if protocol and endpoint schema are compatible."""
        return self.endpoint_compatibility in (
            EndpointCompatibility.OPENAI_COMPATIBLE,
            EndpointCompatibility.NATIVE_HTTP,
            EndpointCompatibility.MOCK,
        )

    @property
    def is_account_entitled(self) -> bool:
        """True if account has active entitlement/provisioning."""
        return self.entitlement_status == EntitlementStatus.ENTITLED

    @property
    def is_live_validated(self) -> bool:
        """True if empirically validated via real live network call."""
        return self.live_validation_status == LiveValidationStatus.VALIDATED

    def is_eligible(
        self,
        required_capabilities: Optional[List[str]] = None,
        required_dimensions: Optional[int] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if this model is operationally eligible for routing and execution.
        """
        if self.is_blocked:
            return (
                False,
                f"Model '{self.model_id}' is marked BLOCKED: {self.blocked_reason or 'entitlement blocked'}",
            )
        if self.is_deprecated:
            return (
                False,
                f"Model '{self.model_id}' is marked DEPRECATED: {self.deprecation_reason or 'end-of-life'}",
            )
        if self.entitlement_status == EntitlementStatus.BLOCKED:
            return (
                False,
                f"Model '{self.model_id}' lacks account entitlement / provisioning: {self.blocked_reason or 'unentitled'}",
            )

        if required_capabilities:
            for cap in required_capabilities:
                if (
                    cap in ("completion", "chat_completion")
                    and not self.capabilities.chat_completion_supported
                ):
                    return (
                        False,
                        f"Model '{self.model_id}' does not support completion capability",
                    )
                if (
                    cap in ("embedding", "embeddings")
                    and not self.capabilities.embeddings_supported
                ):
                    return (
                        False,
                        f"Model '{self.model_id}' does not support embedding capability",
                    )
                if (
                    cap == "structured_output"
                    and not self.capabilities.structured_output_supported
                ):
                    return (
                        False,
                        f"Model '{self.model_id}' does not support structured output capability",
                    )
                if cap == "streaming" and not self.capabilities.streaming_supported:
                    return (
                        False,
                        f"Model '{self.model_id}' does not support streaming capability",
                    )

        if required_dimensions is not None and (
            self.capabilities.embeddings_supported
            or (
                required_capabilities
                and any("embed" in c for c in required_capabilities)
            )
        ):
            dim = self.embedding_dimensions or self.capabilities.embedding_dimensions
            if dim != required_dimensions:
                return (
                    False,
                    f"Model '{self.model_id}' vector dimension mismatch: "
                    f"requires exactly {required_dimensions} dimensions, but model produces {dim}",
                )

        return True, None


@dataclass
class UnifiedModelSpec:
    """
    Central authoritative specification for an AI model.
    Consolidates task capabilities, context limits, embedding dimensions,
    lifecycle eligibility, operational status, and pricing rates into a single object.
    Enables single-file model configuration and swapping without touching feature modules.
    """

    model_id: str
    provider: str = "openai_compatible"
    capabilities: Optional[ModelCapabilities] = None
    embedding_dimensions: Optional[int] = None
    max_context_tokens: int = 4096
    max_output_tokens: int = 4096
    chat_completion_supported: bool = False
    embeddings_supported: bool = False
    structured_output_supported: bool = False
    streaming_supported: bool = False
    catalog_status: ModelCatalogStatus = ModelCatalogStatus.AVAILABLE
    endpoint_compatibility: EndpointCompatibility = (
        EndpointCompatibility.OPENAI_COMPATIBLE
    )
    entitlement_status: EntitlementStatus = EntitlementStatus.ENTITLED
    live_validation_status: LiveValidationStatus = LiveValidationStatus.UNTESTED
    is_deprecated: bool = False
    is_blocked: bool = False
    deprecation_reason: Optional[str] = None
    blocked_reason: Optional[str] = None
    input_price_per_1k: Optional[Decimal] = None
    output_price_per_1k: Optional[Decimal] = None

    def to_capabilities(self) -> ModelCapabilities:
        """Convert specification to ModelCapabilities."""
        if self.capabilities is not None:
            return self.capabilities
        return ModelCapabilities(
            chat_completion_supported=self.chat_completion_supported,
            embeddings_supported=self.embeddings_supported,
            structured_output_supported=self.structured_output_supported,
            max_context_tokens=self.max_context_tokens,
            max_output_tokens=self.max_output_tokens,
            embedding_dimensions=self.embedding_dimensions,
            streaming_supported=self.streaming_supported,
        )

    def to_operational_state(self) -> ModelOperationalState:
        """Convert specification to ModelOperationalState."""
        return ModelOperationalState(
            provider=self.provider,
            model_id=self.model_id,
            capabilities=self.to_capabilities(),
            embedding_dimensions=self.embedding_dimensions,
            catalog_status=self.catalog_status,
            endpoint_compatibility=self.endpoint_compatibility,
            entitlement_status=self.entitlement_status,
            live_validation_status=self.live_validation_status,
            is_deprecated=self.is_deprecated,
            is_blocked=self.is_blocked,
            deprecation_reason=self.deprecation_reason,
            blocked_reason=self.blocked_reason,
        )


# ─── Static Capability Profiles ────────────────────────────────────────────────

MODEL_CAPABILITIES_REGISTRY: Dict[str, ModelCapabilities] = {
    # ── Active Verified NVIDIA NIM Models (2026-12-27) ──────────────────────
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=262144,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "poolside/laguna-xs-2.1": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=262144,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "nvidia/nemotron-3.5-bolt-e4b": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=65536,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "nvidia/nemotron-3.5-lightning-30b-a3b": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=1048576,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "nvidia/nemotron-3.5-super-vl-120b-a12b": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=262144,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "nvidia/nemotron-3.5-embed-1b": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=2048,
        max_context_tokens=10240,
    ),
    "nvidia/nemotron-3.5-embed-8b": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=2048,
        max_context_tokens=8192,
    ),
    # ── Retired / Historical Strategy Model IDs (410 Gone) ───────────────────
    "meta/llama-3.2-11b-vision-instruct": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "openai/gpt-oss-20b": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    "mistralai/mistral-7b-instruct-v0.3": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=32768,
        max_output_tokens=4096,
    ),
    "meta/llama-3.1-8b-instruct": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "meta/llama-3.3-70b-instruct": ModelCapabilities(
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
    "snowflake/snowflake-arctic-embed-l": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    "snowflake/arctic-embed-l": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    "nvidia/llama-3.1-nemotron-70b-instruct": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "nvidia/nemotron-3-super-120b-a12b": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=1048576,
        max_output_tokens=4096,
        streaming_supported=True,
    ),
    # ── Additional Viable Provider-Agnostic Models (OpenAI-Compatible) ───────
    "baai/bge-large-en-v1.5": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    "baai/bge-m3": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    "nvidia/nv-embedqa-e5-v5": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=512,
    ),
    "text-embedding-3-large": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    "gpt-4o": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=128000,
        max_output_tokens=4096,
    ),
    "gpt-4o-mini": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=128000,
        max_output_tokens=4096,
    ),
    "text-embedding-3-small": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    "llama-3.3-70b-versatile": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    "llama-3.1-8b-instant": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
    ),
    # ── Incompatible Dimensional Models (Rejected by pgvector 1024 Contract) ─
    "nvidia/nemotron-3-embed-1b": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=2048,
        max_context_tokens=8192,
    ),
    "nvidia/nv-embedqa-mistral-7b-v2": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=4096,
        max_context_tokens=8192,
    ),
    "nvidia/embed-qa-4": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=4096,
        max_context_tokens=8192,
    ),
    # ── Mock Provider Models ────────────────────────────────────────────────
    "mock-small": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=8192,
        max_output_tokens=4096,
    ),
    "mock-large": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=8192,
        max_output_tokens=4096,
    ),
    "mock-advanced": ModelCapabilities(
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=8192,
        max_output_tokens=4096,
    ),
    "mock-embed": ModelCapabilities(
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
    ),
    # ── Deprecated / EOL Model IDs ──────────────────────────────────────────
    "meta/llama-3.1-70b-instruct": ModelCapabilities(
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
    "nvidia/llama-nemotron-embed-1b-v2": ModelCapabilities(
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


# ─── Operational State Registry ───────────────────────────────────────────────

MODEL_OPERATIONAL_REGISTRY: Dict[str, ModelOperationalState] = {
    # ── Provider-Agnostic / OpenAI-Compatible Embeddings (1024-dim native) ────
    "snowflake/snowflake-arctic-embed-l": ModelOperationalState(
        provider="openai_compatible",
        model_id="snowflake/snowflake-arctic-embed-l",
        capabilities=MODEL_CAPABILITIES_REGISTRY["snowflake/snowflake-arctic-embed-l"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.UNTESTED,
    ),
    "snowflake/arctic-embed-l": ModelOperationalState(
        provider="nvidia",
        model_id="snowflake/arctic-embed-l",
        capabilities=MODEL_CAPABILITIES_REGISTRY["snowflake/arctic-embed-l"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_blocked=True,
        blocked_reason="Upstream NVCF function unprovisioned for account (HTTP 404): Function '1528a0ad-205a-46ac-a783-94e2372586a9' not found for account 'ClA20DSOxiIWLKXeNSkRrtq4LodIx-Yz0oCbdBIwOWc'.",
    ),
    "baai/bge-large-en-v1.5": ModelOperationalState(
        provider="openai_compatible",
        model_id="baai/bge-large-en-v1.5",
        capabilities=MODEL_CAPABILITIES_REGISTRY["baai/bge-large-en-v1.5"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.UNTESTED,
    ),
    "baai/bge-m3": ModelOperationalState(
        provider="openai_compatible",
        model_id="baai/bge-m3",
        capabilities=MODEL_CAPABILITIES_REGISTRY["baai/bge-m3"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.UNTESTED,
    ),
    "nvidia/nv-embedqa-e5-v5": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nv-embedqa-e5-v5",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nv-embedqa-e5-v5"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        is_deprecated=True,
        is_blocked=True,
        deprecation_reason="Upstream HTTP 410 Gone: The model 'nvidia/nv-embedqa-e5-v5' has reached its end of life on 2026-08-25T09:00:00Z and is no longer available.",
        blocked_reason="Upstream HTTP 410 Gone: Permanently retired on NVIDIA NIM endpoints.",
    ),
    "text-embedding-3-large": ModelOperationalState(
        provider="openai_compatible",
        model_id="text-embedding-3-large",
        capabilities=MODEL_CAPABILITIES_REGISTRY["text-embedding-3-large"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.UNTESTED,
    ),
    "text-embedding-3-small": ModelOperationalState(
        provider="openai_compatible",
        model_id="text-embedding-3-small",
        capabilities=MODEL_CAPABILITIES_REGISTRY["text-embedding-3-small"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.UNTESTED,
    ),
    # ── Active NVIDIA NIM 2048-Dim Target Embedding Model ────────────────────
    "nvidia/nemotron-3.5-embed-1b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3.5-embed-1b",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nemotron-3.5-embed-1b"],
        embedding_dimensions=2048,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.ACTIVE,
        compatible_vector_schema="vector(2048)",
        last_verified_latency_ms=450.4,
        last_verification_error="2026-12-27T09:22:34Z: Upstream HTTP 400 NVCF 'Function id df5396b2-ecdb-45f0-9a79-d1cc9a18d769: DEGRADED function cannot be invoked' (x-request-id=0d37f886-ad7e-4ad3-bc46-425168d75683).",
        is_blocked=False,
        blocked_reason=None,
    ),
    "nvidia/nemotron-3.5-embed-8b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3.5-embed-8b",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nemotron-3.5-embed-8b"],
        embedding_dimensions=2048,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.ACTIVE,
        compatible_vector_schema="vector(2048)",
        last_verified_latency_ms=194.4,
        last_verification_error="2026-12-27T09:22:35Z: HTTP 400 NVCF DEGRADED function cannot be invoked (Function id 74e6ba8f-affb-4847-80e5-1d0a79d3b834, x-request-id=7a028009-6277-4c24-ab07-03fe1a255e9c); Matryoshka 4096 native configured 2048-compatible via dimensions=2048.",
        is_blocked=False,
        blocked_reason=None,
    ),
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        capabilities=MODEL_CAPABILITIES_REGISTRY[
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
        ],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
        lifecycle_state=ModelLifecycleState.ACTIVE,
        last_verified_latency_ms=1642.0,
        is_blocked=False,
        blocked_reason=None,
    ),
    "poolside/laguna-xs-2.1": ModelOperationalState(
        provider="poolside",
        model_id="poolside/laguna-xs-2.1",
        capabilities=MODEL_CAPABILITIES_REGISTRY["poolside/laguna-xs-2.1"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        live_validation_status=LiveValidationStatus.DISABLED,
        lifecycle_state=ModelLifecycleState.BLOCKED,
        last_verified_latency_ms=11914.85,
        is_blocked=True,
        blocked_reason="Non-NVIDIA model deactivated; replaced as active small default by nvidia/nemotron-3-nano-omni-30b-a3b-reasoning.",
    ),
    "nvidia/nemotron-3.5-bolt-e4b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3.5-bolt-e4b",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nemotron-3.5-bolt-e4b"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.ACTIVE,
        last_verified_latency_ms=45331.1,
        last_verification_error="2026-12-27T09:22:34Z: Upstream ReadTimeout (>45s across default, enable_thinking=False, reasoning_budget=0/64) on POST /v1/chat/completions; replaced as active small default by nvidia/nemotron-3-nano-omni-30b-a3b-reasoning.",
        is_blocked=False,
        blocked_reason=None,
    ),
    "nvidia/nemotron-3.5-lightning-30b-a3b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3.5-lightning-30b-a3b",
        capabilities=MODEL_CAPABILITIES_REGISTRY[
            "nvidia/nemotron-3.5-lightning-30b-a3b"
        ],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
        lifecycle_state=ModelLifecycleState.ACTIVE,
        is_blocked=False,
        blocked_reason=None,
    ),
    "nvidia/nemotron-3.5-super-vl-120b-a12b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3.5-super-vl-120b-a12b",
        capabilities=MODEL_CAPABILITIES_REGISTRY[
            "nvidia/nemotron-3.5-super-vl-120b-a12b"
        ],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
        lifecycle_state=ModelLifecycleState.ACTIVE,
        last_verified_latency_ms=473.2,
        is_blocked=False,
        blocked_reason=None,
    ),
    # ── Retired NVIDIA NIM 2048-Dimension Embedding Model (410 Gone) ─────────
    "nvidia/nemotron-3-embed-1b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3-embed-1b",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nemotron-3-embed-1b"],
        embedding_dimensions=2048,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        compatible_vector_schema="vector(2048)",
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-11-23T09:00:00Z. Replaced by nvidia/nemotron-3.5-embed-1b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
    ),
    # ── Incompatible Models (Operationally Blocked due to 4096-dim dimension) ────
    "nvidia/nv-embedqa-mistral-7b-v2": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nv-embedqa-mistral-7b-v2",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nv-embedqa-mistral-7b-v2"],
        embedding_dimensions=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.DISABLED,
        is_blocked=True,
        blocked_reason="Incompatible vector dimension: produces 4096 dimensions, violating pgvector schema contract.",
    ),
    "nvidia/embed-qa-4": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/embed-qa-4",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/embed-qa-4"],
        embedding_dimensions=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.DISABLED,
        is_blocked=True,
        blocked_reason="Incompatible vector dimension: produces 4096 dimensions, violating pgvector schema contract.",
    ),
    # ── Provider-Agnostic Chat & Reasoning Models ─────────────────────────────
    "gpt-4o": ModelOperationalState(
        provider="openai_compatible",
        model_id="gpt-4o",
        capabilities=MODEL_CAPABILITIES_REGISTRY["gpt-4o"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
    ),
    "gpt-4o-mini": ModelOperationalState(
        provider="openai_compatible",
        model_id="gpt-4o-mini",
        capabilities=MODEL_CAPABILITIES_REGISTRY["gpt-4o-mini"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
    ),
    "meta/llama-3.2-11b-vision-instruct": ModelOperationalState(
        provider="nvidia",
        model_id="meta/llama-3.2-11b-vision-instruct",
        capabilities=MODEL_CAPABILITIES_REGISTRY["meta/llama-3.2-11b-vision-instruct"],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-11-05T09:00:00Z. Replaced by nvidia/nemotron-3.5-bolt-e4b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
    ),
    "openai/gpt-oss-20b": ModelOperationalState(
        provider="nvidia",
        model_id="openai/gpt-oss-20b",
        capabilities=MODEL_CAPABILITIES_REGISTRY["openai/gpt-oss-20b"],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-11-18T08:00:00Z. Replaced by nvidia/nemotron-3.5-lightning-30b-a3b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
    ),
    "mistralai/mistral-7b-instruct-v0.3": ModelOperationalState(
        provider="nvidia",
        model_id="mistralai/mistral-7b-instruct-v0.3",
        capabilities=MODEL_CAPABILITIES_REGISTRY["mistralai/mistral-7b-instruct-v0.3"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.UNTESTED,
    ),
    "meta/llama-3.1-8b-instruct": ModelOperationalState(
        provider="nvidia",
        model_id="meta/llama-3.1-8b-instruct",
        capabilities=MODEL_CAPABILITIES_REGISTRY["meta/llama-3.1-8b-instruct"],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Retired on NVIDIA hosted NIM endpoints. Replaced by mistralai/mistral-7b-instruct-v0.3.",
    ),
    "meta/llama-3.3-70b-instruct": ModelOperationalState(
        provider="nvidia",
        model_id="meta/llama-3.3-70b-instruct",
        capabilities=MODEL_CAPABILITIES_REGISTRY["meta/llama-3.3-70b-instruct"],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        is_deprecated=True,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        deprecation_reason="Upstream HTTP 410 Gone: Reached end of life on 2026-08-26T09:00:00Z and is no longer available on NVIDIA NIM.",
    ),
    "nvidia/llama-3.3-nemotron-super-49b-v1.5": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/llama-3.3-nemotron-super-49b-v1.5",
        capabilities=MODEL_CAPABILITIES_REGISTRY[
            "nvidia/llama-3.3-nemotron-super-49b-v1.5"
        ],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        is_deprecated=True,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        deprecation_reason="Upstream HTTP 410 Gone: Reached end of life on 2026-08-26T09:00:00Z and is no longer available on NVIDIA NIM.",
    ),
    "nvidia/llama-3.1-nemotron-70b-instruct": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/llama-3.1-nemotron-70b-instruct",
        capabilities=MODEL_CAPABILITIES_REGISTRY[
            "nvidia/llama-3.1-nemotron-70b-instruct"
        ],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.UNENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.BLOCKED,
        is_blocked=True,
        blocked_reason="Upstream HTTP 404: Function '9b96341b-9791-4db9-a00d-4e43aa192a39' not found / unprovisioned for standard developer account keys (NVCF 404).",
    ),
    "nvidia/nemotron-3-super-120b-a12b": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nemotron-3-super-120b-a12b",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nemotron-3-super-120b-a12b"],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        lifecycle_state=ModelLifecycleState.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-10-03T09:00:00Z. Replaced by nvidia/nemotron-3.5-super-vl-120b-a12b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
    ),
    # ── NVIDIA Hosted Endpoint State (Documenting External Blockage Constraint)
    "nvidia/nv-embed-v1": ModelOperationalState(
        provider="nvidia",
        model_id="nvidia/nv-embed-v1",
        capabilities=MODEL_CAPABILITIES_REGISTRY["nvidia/nv-embed-v1"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Permanently retired by NVIDIA.",
    ),
    "meta/llama-3.1-70b-instruct": ModelOperationalState(
        provider="nvidia",
        model_id="meta/llama-3.1-70b-instruct",
        capabilities=MODEL_CAPABILITIES_REGISTRY["meta/llama-3.1-70b-instruct"],
        catalog_status=ModelCatalogStatus.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Replaced by meta/llama-3.3-70b-instruct.",
    ),
    # ── Mock Operational Models ─────────────────────────────────────────────
    "mock-small": ModelOperationalState(
        provider="mock",
        model_id="mock-small",
        capabilities=MODEL_CAPABILITIES_REGISTRY["mock-small"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
    ),
    "mock-large": ModelOperationalState(
        provider="mock",
        model_id="mock-large",
        capabilities=MODEL_CAPABILITIES_REGISTRY["mock-large"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
    ),
    "mock-advanced": ModelOperationalState(
        provider="mock",
        model_id="mock-advanced",
        capabilities=MODEL_CAPABILITIES_REGISTRY["mock-advanced"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
    ),
    "mock-embed": ModelOperationalState(
        provider="mock",
        model_id="mock-embed",
        capabilities=MODEL_CAPABILITIES_REGISTRY["mock-embed"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
    ),
    # ── Stable Aliases ──────────────────────────────────────────────────────
    "small": ModelOperationalState(
        provider="mock",
        model_id="small",
        capabilities=MODEL_CAPABILITIES_REGISTRY["small"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
    ),
    "large": ModelOperationalState(
        provider="mock",
        model_id="large",
        capabilities=MODEL_CAPABILITIES_REGISTRY["large"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
    ),
    "advanced": ModelOperationalState(
        provider="mock",
        model_id="advanced",
        capabilities=MODEL_CAPABILITIES_REGISTRY["advanced"],
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
    ),
    "embedding": ModelOperationalState(
        provider="mock",
        model_id="embedding",
        capabilities=MODEL_CAPABILITIES_REGISTRY["embedding"],
        embedding_dimensions=1024,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        entitlement_status=EntitlementStatus.ENTITLED,
    ),
}


# ─── Unified Model Specifications ─────────────────────────────────────────────

UNIFIED_MODEL_SPECS: Dict[str, UnifiedModelSpec] = {
    "meta/llama-3.2-11b-vision-instruct": UnifiedModelSpec(
        model_id="meta/llama-3.2-11b-vision-instruct",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-11-05T09:00:00Z. Replaced by nvidia/nemotron-3.5-bolt-e4b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000100"),
    ),
    "openai/gpt-oss-20b": UnifiedModelSpec(
        model_id="openai/gpt-oss-20b",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-11-18T08:00:00Z. Replaced by nvidia/nemotron-3.5-lightning-30b-a3b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
        input_price_per_1k=Decimal("0.000150"),
        output_price_per_1k=Decimal("0.000150"),
    ),
    "mistralai/mistral-7b-instruct-v0.3": UnifiedModelSpec(
        model_id="mistralai/mistral-7b-instruct-v0.3",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=32768,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        input_price_per_1k=Decimal("0.000150"),
        output_price_per_1k=Decimal("0.000150"),
    ),
    "meta/llama-3.1-8b-instruct": UnifiedModelSpec(
        model_id="meta/llama-3.1-8b-instruct",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Retired on NVIDIA hosted NIM endpoints. Replaced by mistralai/mistral-7b-instruct-v0.3.",
        input_price_per_1k=Decimal("0.000150"),
        output_price_per_1k=Decimal("0.000150"),
    ),
    "meta/llama-3.3-70b-instruct": UnifiedModelSpec(
        model_id="meta/llama-3.3-70b-instruct",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Reached end of life on 2026-08-26T09:00:00Z and is no longer available on NVIDIA NIM.",
        input_price_per_1k=Decimal("0.000700"),
        output_price_per_1k=Decimal("0.000700"),
    ),
    "nvidia/llama-3.3-nemotron-super-49b-v1.5": UnifiedModelSpec(
        model_id="nvidia/llama-3.3-nemotron-super-49b-v1.5",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Reached end of life on 2026-08-26T09:00:00Z and is no longer available on NVIDIA NIM.",
        input_price_per_1k=Decimal("0.000500"),
        output_price_per_1k=Decimal("0.000500"),
    ),
    "nvidia/llama-3.1-nemotron-70b-instruct": UnifiedModelSpec(
        model_id="nvidia/llama-3.1-nemotron-70b-instruct",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.UNENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_blocked=True,
        blocked_reason="Upstream HTTP 404: Function '9b96341b-9791-4db9-a00d-4e43aa192a39' not found / unprovisioned for standard developer account keys (NVCF 404).",
        input_price_per_1k=Decimal("0.000700"),
        output_price_per_1k=Decimal("0.000700"),
    ),
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning": UnifiedModelSpec(
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=262144,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000100"),
    ),
    "poolside/laguna-xs-2.1": UnifiedModelSpec(
        model_id="poolside/laguna-xs-2.1",
        provider="poolside",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=262144,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        live_validation_status=LiveValidationStatus.DISABLED,
        is_blocked=True,
        blocked_reason="Non-NVIDIA model deactivated; replaced as active small default by nvidia/nemotron-3-nano-omni-30b-a3b-reasoning.",
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000100"),
    ),
    "nvidia/nemotron-3.5-bolt-e4b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3.5-bolt-e4b",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=65536,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000100"),
    ),
    "nvidia/nemotron-3.5-lightning-30b-a3b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3.5-lightning-30b-a3b",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=1048576,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000150"),
        output_price_per_1k=Decimal("0.000150"),
    ),
    "nvidia/nemotron-3.5-super-vl-120b-a12b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3.5-super-vl-120b-a12b",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=262144,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000700"),
        output_price_per_1k=Decimal("0.000700"),
    ),
    "nvidia/nemotron-3.5-embed-1b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3.5-embed-1b",
        provider="nvidia",
        embeddings_supported=True,
        embedding_dimensions=2048,
        max_context_tokens=10240,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "nvidia/nemotron-3.5-embed-8b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3.5-embed-8b",
        provider="nvidia",
        embeddings_supported=True,
        embedding_dimensions=2048,
        max_context_tokens=8192,
        catalog_status=ModelCatalogStatus.AVAILABLE,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "nvidia/nemotron-3-super-120b-a12b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3-super-120b-a12b",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        streaming_supported=True,
        max_context_tokens=1048576,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-10-03T09:00:00Z. Replaced by nvidia/nemotron-3.5-super-vl-120b-a12b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
        input_price_per_1k=Decimal("0.000700"),
        output_price_per_1k=Decimal("0.000700"),
    ),
    "nvidia/nemotron-3-embed-1b": UnifiedModelSpec(
        model_id="nvidia/nemotron-3-embed-1b",
        provider="nvidia",
        embeddings_supported=True,
        embedding_dimensions=2048,
        max_context_tokens=8192,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.ENTITLED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_deprecated=True,
        deprecation_reason="HTTP 410 Gone: reached EOL on 2026-11-23T09:00:00Z. Replaced by nvidia/nemotron-3.5-embed-1b.",
        is_blocked=True,
        blocked_reason="Retired model (HTTP 410 Gone).",
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "snowflake/snowflake-arctic-embed-l": UnifiedModelSpec(
        model_id="snowflake/snowflake-arctic-embed-l",
        provider="openai_compatible",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "snowflake/arctic-embed-l": UnifiedModelSpec(
        model_id="snowflake/arctic-embed-l",
        provider="nvidia",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
        entitlement_status=EntitlementStatus.BLOCKED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_blocked=True,
        blocked_reason="Upstream NVCF function unprovisioned for account (HTTP 404): Function '1528a0ad-205a-46ac-a783-94e2372586a9' not found.",
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "baai/bge-large-en-v1.5": UnifiedModelSpec(
        model_id="baai/bge-large-en-v1.5",
        provider="openai_compatible",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "nvidia/nv-embedqa-e5-v5": UnifiedModelSpec(
        model_id="nvidia/nv-embedqa-e5-v5",
        provider="nvidia",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=512,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        endpoint_compatibility=EndpointCompatibility.OPENAI_COMPATIBLE,
        entitlement_status=EntitlementStatus.BLOCKED,
        live_validation_status=LiveValidationStatus.FAILED,
        is_deprecated=True,
        is_blocked=True,
        deprecation_reason="Upstream HTTP 410 Gone: The model 'nvidia/nv-embedqa-e5-v5' has reached its end of life on 2026-08-25T09:00:00Z and is no longer available.",
        blocked_reason="Upstream HTTP 410 Gone: Permanently retired on NVIDIA NIM endpoints.",
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "text-embedding-3-large": UnifiedModelSpec(
        model_id="text-embedding-3-large",
        provider="openai_compatible",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
        input_price_per_1k=Decimal("0.000130"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "gpt-4o": UnifiedModelSpec(
        model_id="gpt-4o",
        provider="openai_compatible",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=128000,
        max_output_tokens=4096,
        input_price_per_1k=Decimal("0.002500"),
        output_price_per_1k=Decimal("0.010000"),
    ),
    "gpt-4o-mini": UnifiedModelSpec(
        model_id="gpt-4o-mini",
        provider="openai_compatible",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=128000,
        max_output_tokens=4096,
        input_price_per_1k=Decimal("0.000150"),
        output_price_per_1k=Decimal("0.000600"),
    ),
    "meta/llama-3.1-70b-instruct": UnifiedModelSpec(
        model_id="meta/llama-3.1-70b-instruct",
        provider="nvidia",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=131072,
        max_output_tokens=4096,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Replaced by meta/llama-3.3-70b-instruct.",
        input_price_per_1k=Decimal("0.000700"),
        output_price_per_1k=Decimal("0.000700"),
    ),
    "nvidia/nv-embed-v1": UnifiedModelSpec(
        model_id="nvidia/nv-embed-v1",
        provider="nvidia",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
        catalog_status=ModelCatalogStatus.DEPRECATED,
        is_deprecated=True,
        deprecation_reason="Upstream HTTP 410 Gone: Permanently retired by NVIDIA.",
        input_price_per_1k=Decimal("0.000100"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "mock-small": UnifiedModelSpec(
        model_id="mock-small",
        provider="mock",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=8192,
        max_output_tokens=4096,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000000"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "mock-large": UnifiedModelSpec(
        model_id="mock-large",
        provider="mock",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=8192,
        max_output_tokens=4096,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000000"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "mock-advanced": UnifiedModelSpec(
        model_id="mock-advanced",
        provider="mock",
        chat_completion_supported=True,
        structured_output_supported=True,
        max_context_tokens=8192,
        max_output_tokens=4096,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000000"),
        output_price_per_1k=Decimal("0.000000"),
    ),
    "mock-embed": UnifiedModelSpec(
        model_id="mock-embed",
        provider="mock",
        embeddings_supported=True,
        embedding_dimensions=1024,
        max_context_tokens=8192,
        endpoint_compatibility=EndpointCompatibility.MOCK,
        live_validation_status=LiveValidationStatus.VALIDATED,
        input_price_per_1k=Decimal("0.000000"),
        output_price_per_1k=Decimal("0.000000"),
    ),
}


class ModelProviderRegistry:
    """
    Registry wrapper to retrieve model capability profiles and operational state.
    Allows decoupling model configuration swaps from architecture adjustments.
    """

    @staticmethod
    def get_capabilities(model_id_or_alias: str) -> Optional[ModelCapabilities]:
        """
        Lookup capabilities profile for a model ID or stable alias.
        Maintains backward compatibility with Subphase 3.3.
        """
        return MODEL_CAPABILITIES_REGISTRY.get(model_id_or_alias)

    @staticmethod
    def get_operational_state(
        model_id_or_alias: str,
    ) -> Optional[ModelOperationalState]:
        """
        Lookup operational state profile for a model ID or stable alias.
        """
        return MODEL_OPERATIONAL_REGISTRY.get(model_id_or_alias)

    @staticmethod
    def register_operational_state(model_id: str, state: ModelOperationalState) -> None:
        """
        Register or update a model's operational state dynamically.
        """
        MODEL_OPERATIONAL_REGISTRY[model_id] = state
        if model_id not in MODEL_CAPABILITIES_REGISTRY:
            MODEL_CAPABILITIES_REGISTRY[model_id] = state.capabilities

    @staticmethod
    def get_spec(model_id_or_alias: str) -> Optional[UnifiedModelSpec]:
        """
        Lookup unified model specification for a model ID or stable alias.
        """
        return UNIFIED_MODEL_SPECS.get(model_id_or_alias)

    @staticmethod
    def register_spec(spec: UnifiedModelSpec) -> None:
        """
        Centrally register or update a model specification.
        Propagates to operational registry, capabilities registry, and pricing registry.
        """
        UNIFIED_MODEL_SPECS[spec.model_id] = spec
        MODEL_OPERATIONAL_REGISTRY[spec.model_id] = spec.to_operational_state()
        MODEL_CAPABILITIES_REGISTRY[spec.model_id] = spec.to_capabilities()
        if spec.input_price_per_1k is not None:
            try:
                from app.services.ai.pricing import MODEL_PRICING_TABLE

                MODEL_PRICING_TABLE[spec.model_id] = {
                    "input": spec.input_price_per_1k,
                    "output": spec.output_price_per_1k or Decimal("0.000000"),
                }
            except Exception:
                pass

    @staticmethod
    def get_pricing(model_id: str) -> Optional[Dict[str, Decimal]]:
        """
        Lookup pricing rates for model ID from unified specs.
        """
        spec = UNIFIED_MODEL_SPECS.get(model_id)
        if spec and spec.input_price_per_1k is not None:
            return {
                "input": spec.input_price_per_1k,
                "output": spec.output_price_per_1k or Decimal("0.000000"),
            }
        return None

    @staticmethod
    def is_model_eligible(
        model_id_or_alias: str,
        required_caps: Optional[List[str]] = None,
        required_dimensions: Optional[int] = 2048,
    ) -> Tuple[bool, Optional[str]]:
        """
        Verify that a configured model is operationally eligible.
        Returns (is_eligible, error_message_if_not).
        """
        state = ModelProviderRegistry.get_operational_state(model_id_or_alias)
        if state is not None:
            return state.is_eligible(
                required_capabilities=required_caps,
                required_dimensions=required_dimensions,
            )

        # Fallback to static capabilities if operational state not explicitly defined
        caps = ModelProviderRegistry.get_capabilities(model_id_or_alias)
        if caps is None:
            return (
                False,
                f"Model '{model_id_or_alias}' is not registered in capability registry.",
            )

        if required_caps:
            for cap in required_caps:
                if (
                    cap in ("completion", "chat_completion")
                    and not caps.chat_completion_supported
                ):
                    return (
                        False,
                        f"Model '{model_id_or_alias}' does not support completion.",
                    )
                if cap in ("embedding", "embeddings") and not caps.embeddings_supported:
                    return (
                        False,
                        f"Model '{model_id_or_alias}' does not support embedding.",
                    )
                if cap == "structured_output" and not caps.structured_output_supported:
                    return (
                        False,
                        f"Model '{model_id_or_alias}' does not support structured output.",
                    )

        if required_dimensions is not None and caps.embeddings_supported:
            if caps.embedding_dimensions != required_dimensions:
                return (
                    False,
                    f"Model '{model_id_or_alias}' vector dimension mismatch: "
                    f"requires {required_dimensions}, got {caps.embedding_dimensions}.",
                )

        return True, None

    @staticmethod
    def get_lifecycle_state(model_id: str) -> ModelLifecycleState:
        """Return lifecycle state for a model."""
        state = ModelProviderRegistry.get_operational_state(model_id)
        if state is not None:
            if state.is_blocked:
                return ModelLifecycleState.BLOCKED
            if state.is_deprecated:
                return ModelLifecycleState.DEPRECATED
            if state.live_validation_status == LiveValidationStatus.VALIDATED:
                return ModelLifecycleState.ACTIVE
            if state.catalog_status == ModelCatalogStatus.UNVERIFIED:
                return ModelLifecycleState.UNVERIFIED
            return state.lifecycle_state
        return ModelLifecycleState.UNVERIFIED

    @staticmethod
    def record_verification_result(
        model_id: str,
        success: bool,
        latency_ms: Optional[float] = None,
        error: Optional[str] = None,
    ) -> None:
        """Record live validation result backed by empirical evidence."""
        state = ModelProviderRegistry.get_operational_state(model_id)
        if state is not None:
            state.live_validation_status = (
                LiveValidationStatus.VALIDATED
                if success
                else LiveValidationStatus.FAILED
            )
            state.last_verified_at = datetime.now(timezone.utc)
            state.last_verified_latency_ms = latency_ms
            state.last_verification_error = error
            if success:
                state.is_blocked = False
                state.blocked_reason = None
                state.lifecycle_state = ModelLifecycleState.ACTIVE

    @staticmethod
    def get_compatible_embedding_models(schema_dimension: int) -> List[str]:
        """List eligible models matching specific vector schema dimension."""
        compatible = []
        for mid, state in MODEL_OPERATIONAL_REGISTRY.items():
            if state.capabilities.embeddings_supported:
                dim = (
                    state.embedding_dimensions
                    or state.capabilities.embedding_dimensions
                )
                if (
                    dim == schema_dimension
                    and not state.is_blocked
                    and not state.is_deprecated
                ):
                    compatible.append(mid)
        return compatible

    @staticmethod
    def get_health_report() -> Dict[str, Any]:
        """Generate comprehensive model health and swappability report."""
        report = {}
        for mid, state in MODEL_OPERATIONAL_REGISTRY.items():
            report[mid] = {
                "provider": state.provider,
                "lifecycle_state": ModelProviderRegistry.get_lifecycle_state(mid).value,
                "catalog_status": state.catalog_status.value,
                "endpoint_compatibility": state.endpoint_compatibility.value,
                "entitlement_status": state.entitlement_status.value,
                "live_validation_status": state.live_validation_status.value,
                "embedding_dimensions": state.embedding_dimensions,
                "compatible_vector_schema": state.compatible_vector_schema,
                "last_verified_latency_ms": state.last_verified_latency_ms,
                "is_blocked": state.is_blocked,
                "blocked_reason": state.blocked_reason,
            }
        return report
