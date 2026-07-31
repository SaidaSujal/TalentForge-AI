# Project
TalentForge AI

# Phase
3 — AI Infrastructure

# Subphase
3.3 — Model Router & Task Registry

# Status
✅ VERIFIED COMPLETED (Post-Implementation Senior & Security Audit Passed)

# Date
2026-07-20

---

## 1. Objective
Design and implement the stateless model router, centralized capability registry, and lightweight provider client factory to enable provider-independent routing and model-swapping flexibility under strict decoupling limits.

---

## 2. Approved Scope
- **Task Aliases Mapping:** Map canonical task aliases (`jd_generation`, `resume_scoring`, `policy_reasoning`, etc.) to stable internal model aliases (`small`, `large`, `advanced`, `embedding`).
- **Model Resolution:** Map stable model aliases to dynamic configured model IDs loaded from settings.
- **Centralized Capability Registry:** Implement capability metadata configurations for each model ID or stable alias tier, specifying completion, embedding, structured-output support, context limits, and dimensions.
- **Capability Guard:** Implement validation to ensure completions cannot run on embedding-only models and embeddings require embedding-supported profiles. Raise `UnsupportedModelCapabilityError` on mismatches prior to adapter instantiation.
- **Provider-Independent Client Factory:** Implement `AIClientFactory` to resolve the concrete `BaseAIClient` adapter instance (`MockAIClient` or `OpenAICompatibleAdapter`) based on settings, enforcing credential checks offline before returning any client.
- **Unknown Task Guard:** Any unknown task alias raises an `AIConfigError` immediately instead of silently defaulting.
- **Backward Compatibility:** Deprecate but support legacy aliases (`jd_draft`, `admin_insight`) required by Phase 1/2 tests.

---

## 3. Architecture Context

The system enforces a strict one-way dependency flow to decouple feature services:

```text
[Feature Services (e.g. Onboarding, Screening)]
                    │
                    ▼
          [AIEngine (Future)] ──(Orchestrates execution and cache checks)
                    │
                    ▼
          [ModelRouter] ──(Validates tasks and capabilities locally)
            ├── ModelProviderRegistry (Capability Profiles)
            └── AIClientFactory (Creates BaseAIClient implementations)
                  │
                  ▼
            [BaseAIClient] ──(MockAIClient / OpenAICompatibleAdapter)
```

Feature modules never import adapters, read raw credentials, know concrete model IDs, or construct provider-specific payloads.

---

## 4. central Registry & Model Swap Flexibility

- **Stable Mappings (In Code):** Task aliases map to model aliases (`small`, `large`, `advanced`, `embedding`), which map to capability profiles.
- **Volatile Configuration (In `.env` / Settings):** Concrete model IDs map to aliases at runtime.
- **Model Swap Scenario:**
  - **Current Settings:** `nvidia_large_model = "meta/llama-3.1-70b-instruct"`
  - **Future Settings:** `nvidia_large_model = "meta/llama-3.1-70b-instruct-v2"` (updated in `.env` only)
  - **Outcome:** The router resolves to `meta/llama-3.1-70b-instruct-v2` dynamically. No feature services, prompts, routes, or adapters require any code adjustments.

---

## 5. Files Created

### `app/services/ai/registry.py`
- **Path:** [registry.py](file:///Users/sujal/TalentForge%20AI/app/services/ai/registry.py)
- **Classes:**
  - `ModelCapabilities`: Pydantic schema for capability metadata.
  - `ModelProviderRegistry`: Static registry holding capabilities profiles for models and aliases (with fallback profiles for `small`, `large`, `advanced`, and `embedding` tiers).

### `tests/test_phase3_3_router.py`
- **Path:** [test_phase3_3_router.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase3_3_router.py)
- **Purpose:** Full test suite verifying task mapping, unknown task rejection, missing config rejection, configuration swaps, capability mismatches, client resolution, factory guards, statelessness, zero network calls, and import decoupling.

---

## 6. Files Modified

### `app/core/errors.py`
- **Path:** [errors.py](file:///Users/sujal/TalentForge%20AI/app/core/errors.py)
- **Changes:** Added `UnsupportedModelCapabilityError` inheriting from `AIConfigError` to signal capability mismatch failures.

### `app/services/ai/model_router.py`
- **Path:** [model_router.py](file:///Users/sujal/TalentForge%20AI/app/services/ai/model_router.py)
- **Changes:**
  - Cleaned `ROUTING_TABLE` to map only approved canonical task aliases (plus deprecated `jd_draft` and `admin_insight` for backward compatibility).
  - Raised `AIConfigError` on unknown task types instead of defaulting.
  - Implemented `resolve_route(task_type)` returning `(ModelAlias, model_id, ProviderConfig)` with integrated capability validation.
  - Implemented `check_capabilities(model_id, required_caps)` raising `UnsupportedModelCapabilityError` on mismatches.
  - Implemented `AIClientFactory.get_active_client(config)` to instantiate and return concrete clients after performing credentials checks.

### `app/services/ai/__init__.py`
- **Path:** [__init__.py](file:///Users/sujal/TalentForge%20AI/app/services/ai/__init__.py)
- **Changes:** Exported `ModelRouter`, `model_router`, `AIClientFactory`, `ModelProviderRegistry`, `ModelCapabilities`, and `ModelAlias` for clean packages boundaries.

### `tests/test_phase1_foundation.py`
- **Path:** [test_phase1_foundation.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase1_foundation.py)
- **Changes:** Updated `test_unknown_task_defaults_to_small` to verify that unknown task aliases raise `AIConfigError` (conforming to the new safety rules).

---

## 7. Verification and Test Results

### Subphase 3.3 Targeted Test Suite
- **Command:** `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_3_router.py -vv`
- **Result:** `12 passed in 0.34s`

### Phase 3 Infrastructure Test Suite
- **Command:** `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_1_config.py tests/test_phase3_2_adapters.py tests/test_phase3_3_router.py -vv`
- **Result:** `39 passed in 3.52s`

### Complete Cumulative Regression Suite
- **Command:** `PYTHONPATH=. .venv/bin/pytest -v`
- **Result:** `145 passed in 12.88s` (All Phase 1, Phase 2, and Phase 3 tests pass successfully with 100% success rate).

### Static Analysis and Code Quality
- **Ruff Check:** Passed cleanly (`All checks passed!`).
- **Black Check:** Passed cleanly (`82 files left unchanged.`).
- **isort Check:** Passed cleanly (`All checks passed!`).
- **Python Compilation check:** Passed cleanly (`python -m compileall app tests scripts`).
- **Alembic Heads:** Passed cleanly (`0007 (head)`).
- **Git Diff check:** Passed cleanly (`git diff --check`).

---

## 8. Quality and Security Audits

### Security Audit (Passed)
- **No Credentials Leaked:** Verify no API keys, credentials, or secrets are printed, logged, or included in registry metadata.
- **Key Guards:** Verify that placeholders like `"your-key-here"` or `"placeholder"` are rejected at factory startup for live providers.
- **Untracked `.env`:** Checked that `.env` is fully ignored by Git (`git check-ignore` confirms `.env` is ignored).

### Provider-Decoupling Audit (Passed)
- Checked all feature modules (`app/services/` and `app/routes/` outside of the AI infrastructure). Zero occurrences of provider SDKs, adapter imports (`OpenAICompatibleAdapter`, `MockAIClient`), base URLs, or concrete model IDs were found.

### Architecture Audit (Passed)
- Tested statelessness: `ModelRouter` does not maintain request, session, or tenant execution details.
- Verified that client resolution, routing, and adapter protocol execution are cleanly decoupled across `ModelRouter`, `AIClientFactory`, and `BaseAIClient` adapters.

### Tenant-Isolation Audit (Passed)
- The router is stateless with respect to tenant details. It performs zero database queries and stores no company-specific prompts or data.

### API-Saving & Preprocessing Audit (Passed)
- Zero external HTTP requests are made during test execution, application startup, or through the health check endpoint.
- Mapped all canonical task aliases to the smallest suitable models. The router is designed to accept inputs downstream of the future preprocessor layer.

---

## 9. Limitations & Deferred Work
- **Deferred:** Prompt template cataloging, sanitization guards, prompt injection scanners, local preprocessors, cache/history database integrations, structured-output repairs, and human review systems are deferred to Subphases 3.4 through 3.7.
- **Legacy Aliases:** `jd_draft` and `admin_insight` are deprecated. They will be removed in Phase 8 (Testing & QA) when Phase 1 and 2 tests are refactored to use canonical aliases.
