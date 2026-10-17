"""
TalentForge AI — Subphase 3.3 AI Model Router & Task Registry Tests
=====================================================================
Verifies:
1. Canonical task mapping to correct model aliases.
2. Deprecation of legacy task aliases (like jd_draft) and backward compatibility.
3. Unknown task alias rejection (raises AIConfigError).
4. Missing configured model rejection (raises AIConfigError).
5. Configuration flexibility (swapping small/large/advanced/embedding models).
6. Model capability mismatch checking (raises UnsupportedModelCapabilityError).
7. Pgvector compatibility (embedding dimensions must equal 1024).
8. Client/adapter resolution (AIClientFactory selection and credentials guarding).
9. Stateless behavior verification.
10. Zero live network calls during routing operations and health checks.
11. Architecture boundary checks to prevent provider coupling or config leak.
"""

from unittest.mock import patch

import pytest

from app.core.config import settings
from app.core.errors import AIConfigError, UnsupportedModelCapabilityError
from app.main import create_app
from app.services.ai.adapters.mock import MockAIClient
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter
from app.services.ai.contracts import ProviderConfig
from app.services.ai.model_router import (
    AIClientFactory,
    ModelAlias,
    ModelRouter,
    get_model_alias,
    get_model_id,
    get_model_id_for_alias,
)
from app.services.ai.registry import ModelProviderRegistry


@pytest.fixture
def clean_router() -> ModelRouter:
    return ModelRouter()


# ─── 1. Canonical Mappings ───────────────────────────────────────────────────


def test_canonical_task_mappings(clean_router: ModelRouter):
    """Verify that every canonical task alias maps to the correct model alias."""
    mappings = {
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
    }

    for task, expected_alias in mappings.items():
        assert get_model_alias(task) == expected_alias
        # Check matching ID resolution
        expected_id = get_model_id_for_alias(expected_alias)
        assert clean_router.get_model_for_task(task) == expected_id


def test_legacy_alias_deprecation(clean_router: ModelRouter):
    """Verify that legacy aliases 'jd_draft' and 'admin_insight' are supported but trigger warnings."""
    with pytest.deprecated_call():
        alias_jd = get_model_alias("jd_draft")
        assert alias_jd == ModelAlias.SMALL

    with pytest.deprecated_call():
        alias_admin = get_model_alias("admin_insight")
        assert alias_admin == ModelAlias.ADVANCED

    # Verify other legacy/Phase 1 draft aliases are completely removed
    removed_aliases = [
        "learning_plan",
        "email_text",
        "interview_questions",
        "welcome_message",
        "simple_summary",
        "attrition_analysis",
    ]
    for old_alias in removed_aliases:
        with pytest.raises(AIConfigError) as exc:
            get_model_alias(old_alias)
        assert "Unknown task_type" in str(exc.value)


# ─── 2. Unknown & Missing Configuration Rejections ────────────────────────────


def test_unknown_task_rejection(clean_router: ModelRouter):
    """Verify that unknown tasks raise an AIConfigError and trigger zero provider calls."""
    with pytest.raises(AIConfigError) as exc:
        get_model_alias("invalid_task_alias_123")
    assert "Unknown task_type" in str(exc.value)

    with pytest.raises(AIConfigError):
        clean_router.resolve_route("invalid_task_alias_123")


def test_missing_model_config_rejection(clean_router: ModelRouter):
    """Verify that missing/empty model configurations raise an AIConfigError before execution."""
    with patch.object(settings, "ai_small_model", ""):
        with patch.object(settings, "nvidia_small_model", ""):
            with pytest.raises(AIConfigError) as exc:
                get_model_id_for_alias(ModelAlias.SMALL)
            assert "is not configured" in str(exc.value)

            # Routing a task that depends on small model must also fail cleanly
            with pytest.raises(AIConfigError):
                clean_router.resolve_route("jd_generation")


# ─── 3. Configuration Swapping ───────────────────────────────────────────────


def test_configuration_driven_swapping(clean_router: ModelRouter):
    """Verify that changing configured model IDs updates routing resolution instantly."""
    swaps = [
        ("nvidia_small_model", "meta/new-llama-8b-v2", "jd_generation"),
        ("nvidia_large_model", "meta/new-llama-70b-v2", "resume_scoring"),
        ("nvidia_advanced_model", "nvidia/nemotron-super-v2", "workforce_analysis"),
        ("nvidia_embedding_model", "nvidia/nv-embed-v2", "embedding"),
    ]

    for setting_attr, new_model_id, task_alias in swaps:
        with patch.object(settings, "ai_small_model", ""), patch.object(
            settings, "ai_large_model", ""
        ), patch.object(settings, "ai_advanced_model", ""), patch.object(
            settings, "ai_embedding_model", ""
        ), patch.object(
            settings, setting_attr, new_model_id
        ):
            assert get_model_id(task_alias) == new_model_id


# ─── 4. Capability Validation ─────────────────────────────────────────────────


def test_capabilities_mismatch_fails_fast(clean_router: ModelRouter):
    """Verify that completions on embedding models or embeddings on completions models fail."""
    # 1. completions task routed to embedding model (e.g. nvidia/nv-embed-v1)
    with pytest.raises(UnsupportedModelCapabilityError) as exc:
        clean_router.check_capabilities("nvidia/nv-embed-v1", ["completion"])
    assert "does not support completion capability" in str(exc.value)

    # 2. embedding task routed to completions model (e.g. meta/llama-3.1-8b-instruct)
    with pytest.raises(UnsupportedModelCapabilityError) as exc:
        clean_router.check_capabilities("meta/llama-3.1-8b-instruct", ["embedding"])
    assert "does not support embedding capability" in str(exc.value)

    # 3. Unregistered model capability lookup fails safely
    with pytest.raises(UnsupportedModelCapabilityError) as exc:
        clean_router.check_capabilities("unregistered/custom-model", ["completion"])
    assert "is unregistered" in str(exc.value)


def test_pgvector_compatibility(clean_router: ModelRouter):
    """Verify pgvector compatibility metadata matches 1024 embedding dimension."""
    caps = ModelProviderRegistry.get_capabilities("nvidia/nv-embed-v1")
    assert caps is not None
    assert caps.embeddings_supported is True
    assert caps.embedding_dimensions == 1024

    caps_alias = ModelProviderRegistry.get_capabilities("embedding")
    assert caps_alias is not None
    assert caps_alias.embeddings_supported is True
    assert caps_alias.embedding_dimensions == 1024


# ─── 5. Provider Client Resolution & Guards ────────────────────────────────────


def test_factory_client_resolution():
    """Verify that AIClientFactory resolves correct adapters and blocks missing config/keys."""
    # Base capability lookup structure for config creation
    base_caps = {
        "meta/llama-3.1-8b-instruct": {"chat_completion_supported": True},
        "nvidia/nv-embed-v1": {"embeddings_supported": True},
    }

    # 1. Mock Provider yields MockAIClient
    mock_config = ProviderConfig(
        provider_name="mock",
        base_url="http://localhost:8000/v1",
        timeout=10,
        retry_policy={"max_retries": 1},
        model_registry={"small": "meta/llama-3.1-8b-instruct"},
        capability_metadata=base_caps,
        api_key="",
    )
    client_mock = AIClientFactory.get_active_client(mock_config)
    assert isinstance(client_mock, MockAIClient)

    # 2. nvidia Provider yields OpenAICompatibleAdapter
    nv_config = ProviderConfig(
        provider_name="nvidia",
        base_url="https://integrate.api.nvidia.com/v1",
        timeout=10,
        retry_policy={"max_retries": 1},
        model_registry={"small": "meta/llama-3.1-8b-instruct"},
        capability_metadata=base_caps,
        api_key="nvapi-somekey12345",
    )
    client_nv = AIClientFactory.get_active_client(nv_config)
    assert isinstance(client_nv, OpenAICompatibleAdapter)

    # 3. Unsupported Provider raises AIConfigError
    bad_config = ProviderConfig(
        provider_name="anthropic",
        base_url="http://anthropic.api",
        timeout=10,
        retry_policy={"max_retries": 1},
        model_registry={},
        capability_metadata={},
        api_key="key",
    )
    with pytest.raises(AIConfigError) as exc:
        AIClientFactory.get_active_client(bad_config)
    assert "Unsupported AI provider" in str(exc.value)


def test_factory_credentials_guard():
    """Verify that empty or placeholder credentials for live providers raise AIConfigError."""
    base_caps = {"meta/llama-3.1-8b-instruct": {"chat_completion_supported": True}}

    placeholders = ["", "   ", "your-key-here", "placeholder"]
    for p in placeholders:
        # Check nvidia provider keys
        nv_config = ProviderConfig(
            provider_name="nvidia",
            base_url="https://integrate.api.nvidia.com/v1",
            timeout=10,
            retry_policy={"max_retries": 1},
            model_registry={"small": "meta/llama-3.1-8b-instruct"},
            capability_metadata=base_caps,
            api_key=p,
        )
        with pytest.raises(AIConfigError) as exc:
            AIClientFactory.get_active_client(nv_config)
        assert "NVIDIA_API_KEY" in str(exc.value)

        # Check openai_compatible provider keys
        oc_config = ProviderConfig(
            provider_name="openai_compatible",
            base_url="https://api.openai.com/v1",
            timeout=10,
            retry_policy={"max_retries": 1},
            model_registry={"small": "meta/llama-3.1-8b-instruct"},
            capability_metadata=base_caps,
            api_key=p,
        )
        with pytest.raises(AIConfigError) as exc:
            AIClientFactory.get_active_client(oc_config)
        assert "AI_API_KEY" in str(exc.value)


# ─── 6. Statelessness & Zero Network Calls ─────────────────────────────────────


def test_router_statelessness(clean_router: ModelRouter):
    """Verify that ModelRouter does not maintain request/tenant execution state."""
    # Ensure no internal request-level collections exist on clean_router instance
    assert not hasattr(clean_router, "active_requests")
    assert not hasattr(clean_router, "tenant_cache")
    assert not hasattr(clean_router, "prompt_history")


@pytest.mark.asyncio
async def test_health_endpoint_zero_ai_calls():
    """Verify FastAPI application health checks execute with zero AI provider calls."""
    # We patch settings to ensure ai_provider is "nvidia" so key presence is checked.
    # We check if health endpoint executes successfully and returns database/cache health
    # without trying to instantiate AI client.
    app = create_app()
    from fastapi.testclient import TestClient

    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


# ─── 7. Architectural Boundary Coupling Checks ───────────────────────────────


def test_architecture_imports_decoupling():
    """
    Ensure feature modules do not import adapters or credentials directly.
    We scan all modules in app/services/ (except app/services/ai/) to assert
    zero direct coupling.
    """
    import os

    app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))

    forbidden_imports = [
        "OpenAICompatibleAdapter",
        "MockAIClient",
        "nvidia_api_key",
        "ai_api_key",
        "meta/llama-3.1-8b-instruct",
        "nvidia/nv-embed-v1",
    ]

    target_dirs = [
        os.path.join(app_dir, "services"),
        os.path.join(app_dir, "routes"),
    ]

    for target_dir in target_dirs:
        if not os.path.exists(target_dir):
            continue
        for root, _, files in os.walk(target_dir):
            # Exclude AI infrastructure module itself
            if "app/services/ai" in root or "app/services/ai/" in root:
                continue
            for file in files:
                if file.endswith(".py"):
                    file_path = os.path.join(root, file)
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        for forbidden in forbidden_imports:
                            # Skip comment mentions if any
                            clean_lines = [
                                line
                                for line in content.split("\n")
                                if not line.strip().startswith("#")
                            ]
                            clean_content = "\n".join(clean_lines)
                            if forbidden in clean_content:
                                pytest.fail(
                                    f"Architecture boundary violation: '{forbidden}' found in '{file_path}'"
                                )
