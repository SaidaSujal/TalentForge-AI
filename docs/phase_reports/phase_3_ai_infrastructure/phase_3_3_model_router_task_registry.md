# Subphase 3.3 — Model Router & Task Registry Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 3 — AI Infrastructure<br>
**Subphase:** 3.3 — Model Router & Task Registry<br>
**Historical Completion Date:** 2026-07-20<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 3.3 designed and implemented the stateless model routing engine, capability metadata registry, and decoupled client factory for TalentForge AI. The primary objective was to establish a provider-agnostic task routing architecture (`app/services/ai/model_router.py` and `app/services/ai/registry.py`) that maps business task aliases to logical model roles, validates model capability metadata prior to provider invocation, enforces strict unknown-task guards, and dynamically instantiates concrete client adapters (`BaseAIClient`) without exposing provider credentials or concrete model IDs to feature modules.

---

## 2. Architectural Responsibilities & Routing Pipeline

The model router acts as the capability gatekeeper between business services and provider adapters:

```
┌────────────────────────────────────────────────────────┐
│             Feature Services & Orchestrator            │
│         Calls: model_router.resolve_route(task_type)   │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                      ModelRouter                       │
│           (app/services/ai/model_router.py)            │
├────────────────────────────────────────────────────────┤
│ 1. Validate task alias in ROUTING_TABLE                │
│    (Unknown alias -> AIConfigError)                    │
│ 2. Map task alias -> logical ModelAlias                │
│    (small, large, advanced, embedding)                 │
│ 3. Resolve ModelAlias -> configured model ID           │
│ 4. Verify capabilities via ModelProviderRegistry       │
│    (Mismatch -> UnsupportedModelCapabilityError)       │
│ 5. Retrieve ProviderConfig & concrete client adapter   │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                   AIClientFactory                      │
│        (Instantiates MockAIClient or OpenAIAdapter)    │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Router Implementation:** `app/services/ai/model_router.py` (`ModelRouter`, `AIClientFactory`, `ModelAlias`).
- **Capability Metadata Registry:** `app/services/ai/registry.py` (`ModelProviderRegistry`, `ModelCapabilities`).
- **Domain Exceptions:** `app/core/errors.py` (`UnsupportedModelCapabilityError`, `AIConfigError`).
- **Package Exports:** Centralized in `app/services/ai/__init__.py`.

---

## 3. Canonical Task Mapping & Logical Model Roles

`ModelRouter` defines canonical mappings from high-level HR tasks to four logical model roles:

| Task Alias | Logical Role | Operational Model ID | Required Capabilities |
|---|---|---|---|
| `jd_generation` | `small` | `meta/llama-3.2-11b-vision-instruct` | Chat completion, instruction following |
| `onboarding_plan` | `small` | `meta/llama-3.2-11b-vision-instruct` | Chat completion |
| `interview_kit` | `small` | `meta/llama-3.2-11b-vision-instruct` | Chat completion, structured output |
| `resume_scoring` | `large` | `openai/gpt-oss-20b` | Chat completion, structured output, reasoning |
| `policy_reasoning` | `large` | `openai/gpt-oss-20b` | Grounded context reasoning, chat |
| `performance_review`| `large` | `openai/gpt-oss-20b` | Structured evaluation, reasoning |
| `retention_strategy`| `large` | `openai/gpt-oss-20b` | Structured strategy, reasoning |
| `learning_path` | `large` | `openai/gpt-oss-20b` | Skills curriculum synthesis, chat |
| `workforce_analysis`| `advanced` | `nvidia/nemotron-3-super-120b-a12b`| Deep analytics, large context reasoning |
| `embedding` | `embedding` | `nvidia/nemotron-3-embed-1b` | Vector embeddings (2048 dimensions) |

*(Backward Compatibility Note: Legacy aliases `jd_draft` and `admin_insight` are retained as deprecated aliases mapping to `small` and `advanced` respectively).*

---

## 4. Capability Validation & Fail-Fast Safeguards

1. **Pre-Execution Capability Verification:** Before dispatching an inference call, `ModelRouter.check_capabilities()` cross-references the required capabilities against `ModelProviderRegistry`:
   - A task requiring vector generation routed to a text completion model raises `UnsupportedModelCapabilityError`.
   - A task requiring chat completion routed to an embedding-only model raises `UnsupportedModelCapabilityError`.
   - A task requiring structured JSON output routed to a model lacking structured schema support raises `UnsupportedModelCapabilityError`.
2. **Unknown Task Guard:** Any unmapped task string immediately raises `AIConfigError`, preventing unpredictable fallback behavior or misrouted inferences.
3. **Model Swappability Guarantee:** Feature services pass only the task alias (e.g. `resume_scoring`). Changing an underlying model ID in configuration or `.env` requires zero changes in business logic or route handlers.

---

## 5. Security & Decoupling Controls

1. **Complete Provider Decoupling:** Feature modules never import `httpx`, concrete adapter classes, or provider SDKs. They interact exclusively with the router or higher-level orchestrator.
2. **Stateless Operation:** `ModelRouter` maintains zero session, request, or tenant state in memory. All tenant scoping is managed downstream in the database and caching layers.
3. **Safe Error Masking:** Router errors inherit from `AIConfigError` and map to safe, generic HTTP 500/503 envelopes via FastAPI middleware.

---

## 6. Verification Evidence & Test Results

Subphase 3.3 is verified by `tests/test_phase3_3_router.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase3_3_router.py -v
```

**Results:**
- Tests Executed: **20 passed** (100% success)
- Execution Duration: ~0.45 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_canonical_task_resolution` | Verifies resolution of all 10 canonical task aliases | ✅ PASS |
| `test_unknown_task_rejection` | Confirms unknown task strings raise `AIConfigError` | ✅ PASS |
| `test_model_alias_resolution` | Validates mapping of aliases to configured model IDs | ✅ PASS |
| `test_capability_checking_chat_model` | Confirms chat models pass completion capability checks | ✅ PASS |
| `test_capability_checking_embedding_model` | Confirms vector models pass embedding capability checks | ✅ PASS |
| `test_capability_mismatch_raises_error` | Verifies mismatch raises `UnsupportedModelCapabilityError` | ✅ PASS |
| `test_router_statelessness` | Validates concurrent, stateless route resolution | ✅ PASS |
| `test_client_factory_mock_resolution` | Confirms factory returns MockAIClient when AI_PROVIDER=mock | ✅ PASS |
| `test_client_factory_openai_resolution` | Confirms factory returns OpenAICompatibleAdapter | ✅ PASS |
| `test_client_factory_credential_check` | Confirms factory rejects empty keys for live providers | ✅ PASS |
| `test_legacy_aliases_backward_compat` | Validates deprecated aliases `jd_draft` and `admin_insight` | ✅ PASS |

All 20 router unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 3.3 Certification:** Complete, verified, and foundational to capability-based model routing.
