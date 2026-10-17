# Phase 3 Development Contract: AI Infrastructure

```text
Status: APPROVED FOR IMPLEMENTATION
Current Phase: Phase 3 — AI Infrastructure
Implementation State: Fully Implemented & Verified
Source of Truth: Yes
```

## Document Control

| Parameter | Value |
|---|---|
| **Project Name** | TalentForge AI |
| **Phase Name** | Phase 3 — AI Infrastructure |
| **Approval Status** | APPROVED FOR IMPLEMENTATION |
| **Approval Date** | 2026-07-16 |
| **Current Implementation Status** | Fully Implemented & Verified |
| **Plan Version** | 1.0 |
| **Rule** | Any changes or deviations from the architecture or plan require explicit user approval. |

---

## Mandatory Task-Start Rule

> [!IMPORTANT]
> **Before every Phase 3 planning, implementation, debugging, testing, audit, or documentation task, Antigravity must first read:**
> 1. [AGENT.md](file:///Users/sujal/TalentForge%20AI/AGENT.md)
> 2. [PRD.md](file:///Users/sujal/TalentForge%20AI/PRD.md)
> 3. [PROJECT.md](file:///Users/sujal/TalentForge%20AI/PROJECT.md)
> 4. [README.md](file:///Users/sujal/TalentForge%20AI/README.md)
> 5. All specification files under `docs/`
> 6. [14_ROADMAP.md](file:///Users/sujal/TalentForge%20AI/docs/14_ROADMAP.md)
> 7. [Phase 3 README](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_3_ai_infrastructure/README.md)
> 8. [PHASE_3_IMPLEMENTATION_PLAN.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_3_ai_infrastructure/PHASE_3_IMPLEMENTATION_PLAN.md)
> 9. All completed Phase 3 subphase reports
> 10. Current relevant source code and tests
> 
> *No Phase 3 task may begin without this inspection.*

---

## Permanent Development Boundaries

*   **Subphase Isolation:** Antigravity must implement only one approved subphase at a time.
*   **No Auto-Start:** Antigravity must not automatically begin the next subphase without explicit user authorization.
*   **Development Cycle:** Every subphase must follow: inspect $\rightarrow$ implement $\rightarrow$ test $\rightarrow$ detect bugs $\rightarrow$ fix $\rightarrow$ retest $\rightarrow$ security audit $\rightarrow$ architecture audit $\rightarrow$ tenant audit $\rightarrow$ documentation update $\rightarrow$ walkthrough.
*   **Bounded Correction:** If tests or audits fail, continue the bounded correction loop until they pass or a concrete external blocker is documented.
*   **Authoritative Contract:** The implementation plan is authoritative. Any deviation from the plan must be reported before implementation and requires user approval.
*   **Decoupling Constraints:** Feature modules must never depend directly on NVIDIA, provider SDKs, API keys, endpoints, or concrete model IDs.
*   **Flexibility Principle:** Future model replacement should normally require only environment or central registry changes.
*   **Git Boundaries:** Antigravity must never commit, push, amend, create tags, or perform release actions. The user performs all Git operations manually.

---

# Approved Phase 3 Implementation Plan

## Goal Description
Build the robust, provider-flexible, and cost-controlled AI Infrastructure for **TalentForge AI**. This infrastructure serves as the single gateway for all LLM and embedding operations across the application, implementing the strict **API-saving rule** via localized Pandas, NumPy, and Scikit-learn preprocessing. 

This plan defines the architecture, files, tests, and boundaries for Phase 3, ensuring zero external provider calls in CI/CD and production-grade safety controls.

---

## User Review Required

> [!IMPORTANT]
> **No Database Migrations Required:** A detailed inspection of the Phase 2 database schema confirms that the `input_metadata_json` (JSONB) column in `ai_invocation_histories` is fully capable of storing all new metrics (`raw_input_size`, `reduced_input_size`, `estimated_tokens_saved`, `avoided_provider_call`, `execution_mode`, `cache_savings`, `provider_usage`, `retry_count`, and `validation_status`) without altering the database schema. No database migrations are proposed.

> [!IMPORTANT]
> **Orchestration Boundary (`AIEngine`):** The `model_router` remains strictly limited to task/model alias resolution. The complete execution pipeline (data cleaning, cache lookup, necessity check, execution, JSON repair, logging) is orchestrated exclusively by `AIEngine` inside the `app/services/ai/orchestrator.py` module.

> [!WARNING]
> **NVIDIA API Key Lifecycle Constraints:** The live `NVIDIA_API_KEY` must never be logged, printed, or committed. The connectivity validation is opt-in, non-automated, and restricted to a manual check using the smallest configured model. Normal and CI test runs will execute exclusively on a `MockAIClient` adapter.

---

## Important Architectural Decisions

1.  **Orchestrator Pattern:**
    *   The `model_router` (`app/services/ai/model_router.py`) is restricted strictly to task alias, model alias, and configured model ID resolution. It must not handle caching, history logging, local preprocessing, or structured output repairs.
    *   The orchestration boundary is the `AIEngine` class in `app/services/ai/orchestrator.py`, which coordinates the entire pipeline.
2.  **Responsibility-Based Package Structure:**
    Instead of single oversized files, the AI infrastructure is split into a clean package under `app/services/ai/`:
    *   `app/services/ai/contracts.py` — Client adapter interface.
    *   `app/services/ai/pricing.py` — Configurable model pricing catalog and cost estimates.
    *   `app/services/ai/adapters/` — Concrete provider client implementations (Nvidia NIM, Mock).
    *   `app/services/ai/prompts/` — System prompts, delimiters, and injection guards.
    *   `app/services/ai/preprocessing/` — Local data cleaning, reduction (Pandas/NumPy), and necessity checks.
    *   `app/services/ai/validation/` — JSON extraction, schema validations, and output repair.
    *   `app/services/ai/orchestrator.py` — Core `AIEngine` coordination script.
3.  **Token Counting and Estimations:**
    *   **Pre-call:** Use character-based token estimates: $\text{Prompt Tokens} \approx \text{len(prompt)} / 4$. We explicitly avoid adding `tiktoken` to prevent dependency bloat and Python version compatibility issues.
    *   **Post-call:** Extract actual token usage metadata from the provider's API response and write it to `AIHistory`.
    *   **Mock runs:** Use character-based approximations for input and output logs.
4.  **No Database Migrations Required:**
    *   A detailed inspection of the Phase 2 database schema confirms that the `input_metadata_json` (JSONB) column in `ai_invocation_histories` is fully capable of storing all new metrics (`raw_input_size`, `reduced_input_size`, `estimated_tokens_saved`, `avoided_provider_call`, `execution_mode`, `cache_savings`, `provider_usage`, `retry_count`, and `validation_status`) without altering the database schema. No database migrations are required.
5.  **Strict NVIDIA_API_KEY Lifecycle:**
    *   Subphase 3.1 adds configuration fields and validation only.
    *   Subphase 3.2 implements the adapter but uses mocked calls for testing.
    *   The project owner manually places the real key only in the root local `.env`.
    *   Antigravity must never create, write, print, read back, expose, log, commit, or include the real key in reports.
    *   `.env.example` contains a placeholder only.
    *   The first real use occurs only during the optional controlled connectivity validation near final Phase 3 validation, after mocked implementation and security checks pass.
    *   Real connectivity validation never runs automatically, in CI, during pytest, at startup, or through normal health checks.
    *   The live test uses the smallest configured model, minimal input (`"PING"`), minimal output tokens, one request, redacted output, and no persistent sensitive prompt content.

---

## Strict Dependency Direction & Boundary Guarantees

To ensure complete decoupling and prevent vendor lock-in, the system enforces a strict one-way dependency chain:

```text
[Feature Routes / Services]
       │
       ▼
  [AIEngine]  (Orchestrator Boundary)
       │
       ▼
 [Model Router]  (Resolves Task Alias ➔ Model Alias ➔ Model ID)
       │
       ▼
 [Model/Provider Registry]  (Validates Provider Configurations & Capability Metadata)
       │
       ▼
 [BaseAIClient Contract]  (Generic Interface Interface)
       │
       ▼
 [Provider Client Adapters]  (OpenAICompatibleAdapter / MockAIClient / Custom Adapters)
```

### Boundary Constraints:
1.  **Feature Input Scope:** Feature routes and services must interface *only* with the `AIEngine` orchestrator and pass:
    *   `task_type` (Task alias string, e.g. `"jd_generation"`)
    *   `task_data` (Sanitized and preprocessed inputs, e.g., cleaned job title and skills list)
    *   `output_schema` (The expected Pydantic model class for structured output)
    *   `context` (Tenant `company_id` and optional `user_id` context)
    *   `execution_options` (Optional dictionary for runtime options like overrides, if approved)
2.  **No Provider Leaks:** Feature routes, services, prompt templates, repositories, and preprocessing modules must **never**:
    *   Import or reference provider-specific SDKs (e.g. `openai`, `anthropic`).
    *   Import or reference concrete adapter classes (e.g. `NvidiaNIMClient`).
    *   Reference direct provider model IDs (e.g. `"meta/llama-3.1-8b-instruct"`).
    *   Use or parse provider-specific environment variables (e.g. `NVIDIA_API_KEY`).
    *   Construct provider-specific HTTP headers or payloads.
    *   Branch on provider name strings (e.g. `if provider == "nvidia"`).
3.  **Generic Configuration Object:** Adapters must not receive raw settings classes or provider-specific keys. Instead, they receive an immutable configuration data class `ProviderConfig` containing generic attributes:
    *   `provider_name` (e.g., `"nvidia"`, `"openai"`)
    *   `api_key` (Redacted key string)
    *   `base_url` (API endpoint target)
    *   `timeout` (HTTP timeout value)
    *   `retry_policy` (Attempts, backoff config)
    *   `model_registry` (Dict mapping aliases to concrete model IDs)
    *   `capability_metadata` (Dict defining features supported by each model ID)

---

## Centralized Configurations & Capabilities Registry

All configurations are centralized in Pydantic Settings (`app/core/config.py`) and validated by the `ModelProviderRegistry` (`app/services/ai/registry.py`).

### Stable Aliases Map

#### 1. Stable Model Aliases:
*   `small` — Fast, low-cost, instruction-following tasks.
*   `large` — Deep reasoning and complex structured evaluations.
*   `advanced` — Multi-document aggregations and workforce analysis.
*   `embedding` — Dense vector representations.

#### 2. Stable Task Aliases:
*   `jd_generation` $\rightarrow$ Map to `small`
*   `resume_scoring` $\rightarrow$ Map to `large`
*   `policy_reasoning` $\rightarrow$ Map to `large`
*   `performance_review` $\rightarrow$ Map to `large`
*   `retention_strategy` $\rightarrow$ Map to `large`
*   `learning_path` $\rightarrow$ Map to `large`
*   `onboarding_plan` $\rightarrow$ Map to `small`
*   `interview_kit` $\rightarrow$ Map to `small`
*   `workforce_analysis` $\rightarrow$ Map to `advanced`
*   `embedding` $\rightarrow$ Map to `embedding`

### Provider Capability Metadata
The registry validates that each model configured supports the specific capabilities required by the routed task.

```python
class ModelCapabilities(BaseModel):
    chat_support: bool          # Can execute chat/completion tasks
    embedding_support: bool     # Can generate vectors
    structured_output: bool     # Supports JSON schemas/structured returns
    max_context_tokens: int     # Upper bound of context window
    max_output_tokens: int      # Upper limit on generation
    streaming_support: bool     # Supports output streaming
    embedding_dimensions: int   # Dimension count (for embeddings only)
```

The `ModelRouter` validates these capabilities **before** initiating provider adapters. If a task requires `structured_output` (e.g., resume scoring) but the resolved model ID does not support it, the router fails safely by raising `UnsupportedModelCapabilityError`.

---

## Canonical Pipeline Execution Flow

For every AI request, the `AIEngine` executes these steps in order:

```text
[Incoming Request]
  │
  ├── 1. Validate input structures (Pydantic models)
  ├── 2. Perform tenant-scoped SQL retrieval (filter by company_id)
  ├── 3. Clean and sanitize user input string
  ├── 4. Apply Pandas filtering, deduplication, aggregation, and summarization
  ├── 5. Apply NumPy or Scikit-learn classifiers / rules where suitable
  ├── 6. Record Raw vs. Reduced character counts & estimate token savings
  ├── 7. Generate normalized tenant-scoped cache key
  ├── 8. Check AICache for key (if HIT -> log cache_hit mode -> return output)
  ├── 9. Evaluate AI-necessity decision (if False -> local_resolution mode -> return output)
  ├── 10. Scan input for prompt injections & verify input/token budget
  ├── 11. Resolve task alias to model alias (via model_router)
  ├── 12. Retrieve configured model ID and timeout values (from config)
  ├── 13. Call provider adapter (NvidiaNIMClient / MockAIClient)
  ├── 14. Extract JSON response and execute bounded Pydantic validation/repair
  ├── 15. Write valid output to AICache table (if cache_hit is False)
  └── 16. Log invocation to AIHistory (with mode, token metrics, latency, and estimated cost)
```

---

## Proposed Dependencies

| Dependency | Purpose | Reason for Selection | Alternatives Considered |
|---|---|---|---|
| `tenacity` | Declarative retries | Industry standard for implementing exponential backoffs and retry rules. | Custom loop logic (harder to maintain, error-prone). |
| `scikit-learn` | TF-IDF and local ML | Required for vector similarity matching and attrition risk categorization. | `nltk` (lacks mathematical matrix utilities). |
| `pandas` | Data aggregation | Robust structure for data filtering, aggregation, and summarization. | Native Python lists (slower, verbose). |
| `numpy` | Mathematical checks | Faster numerical processing and statistical classifications. | Native `math` library. |

---

## Complete Environment Variable Table

All settings are managed under `app/core/config.py`.

| Variable Name | Default Value | Description | Validation Rule |
|---|---|---|---|
| `AI_PROVIDER` | `"mock"` | Primary adapter to load (`nvidia`, `mock`). | Must be one of `nvidia`, `mock`. |
| `NVIDIA_API_KEY` | `""` | Live NVIDIA API key. | Must not be empty if `AI_PROVIDER == "nvidia"`. |
| `NVIDIA_BASE_URL` | `"https://integrate.api.nvidia.com/v1"` | NVIDIA NIM Base URL. | Must start with `http://` or `https://`. |
| `AI_REQUEST_TIMEOUT_SEC` | `15` | Absolute timeout for adapter connections. | Integer between 1 and 60. |
| `AI_MAX_RETRIES` | `3` | Maximum retry attempts for transient errors. | Integer between 0 and 5. |
| `AI_BACKOFF_FACTOR` | `2.0` | Multiplier for exponential backoff. | Float between 1.0 and 5.0. |
| `AI_MAX_TOKENS_BUDGET` | `4096` | Upper limit of combined tokens in a prompt. | Integer between 512 and 16384. |
| `CACHE_TTL_HOURS` | `24` | Cache retention lifetime. | Integer between 1 and 168. |

---

## Exact Scope & Non-Goals

### In Scope
1.  **Orchestrator Pattern:** Implement the complete `AIEngine` pipeline handling.
2.  **Adapters:** Implement concrete `NvidiaNIMClient` and `MockAIClient` adapters.
3.  **Prompt guard:** Delimiter wrapping, sanitizers, and pattern injection scanning.
4.  **Local preprocess:** Libraries and modules for text cleaning, cosine similarities, and necessity rules.
5.  **Audit integration:** Intercepting pipeline outputs to update `AICache` and `AIHistory` repositories.
6.  **Structured outputs:** JSON string extraction, schema validation, and retry repairs.
7.  **Pricing Registry:** Centralized price resolver returning estimate costs.

### Non-Goals (Out of Scope for Phase 3)
1.  **No Live Calls in CI/CD:** Real network connectivity validation is strictly manual.
2.  **No UI integration:** Development is restricted entirely to services, configuration, and testing.
3.  **No RAG vectors ingestion:** PDF indexing and pgvector chunk writing belong to Phase 4.
4.  **No Database Migrations:** New columns are prohibited.

---

## Risks & Trade-Offs

*   **Risk:** Preprocessing overhead adding processing latency.
    *   *Mitigation:* Preprocessing utilizes compiled regex and vectorized Pandas/NumPy calculations. Enforce timeout checks on all preprocessing actions.
*   **Risk:** Structured output validation failing on complex JSON formats.
    *   *Mitigation:* Enforce explicit JSON schemas in prompts, extract matching blocks via robust bracket parsing, and use small-budget repair retries.
*   **Risk:** Token counts approximations drifting from provider reporting.
    *   *Mitigation:* Clearly mark calculated costs as estimates. Use provider-returned metadata values as source-of-truth counts where available.

---

## Phase 3 Subphases Detailed Plan

### 3.1 — Centralized AI Configuration & Pricing Registry

1. **Goal and Justification:** Define centralized settings, schema validations, and a local model pricing catalog to support latency-free cost estimations without calling live provider endpoints.
2. **Prerequisites:** Completed Phase 2 database structure and configurations.
3. **Exact Files to Create and Modify:**
   * **Modify:** `app/core/config.py` (Add settings for `ai_provider`, `ai_base_url`, `ai_api_key`, timeouts, retries, model mappings, and configuration validations)
   * **Create:** `app/services/ai/pricing.py` (Local model pricing catalog & cost calculator)
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `PricingRegistry` (`app/services/ai/pricing.py`):
     * `get_cost_estimate(model_id: str, prompt_tokens: int, completion_tokens: int) -> Decimal`: Resolves input/output costs locally.
   * `Settings` Updates (`app/core/config.py`):
     * Pydantic validation checks verifying API URLs and ensuring keys are provided when non-mock providers are active.
5. **Environment Variables and Validation Behavior:**
   * `AI_PROVIDER`, `AI_BASE_URL`, `AI_API_KEY`, timeouts, retries. Startup validates configurations.
6. **Dependencies with Justification:** `pydantic-settings` (centralized settings management).
7. **Existing Database Tables and Repositories Used:** None.
8. **Migration Assessment:** None required (in-memory settings).
9. **Detailed Architecture Flow:** Startup $\rightarrow$ Settings loaded $\rightarrow$ Pydantic validation checks $\rightarrow$ Pricing registry matches configurations.
10. **Failure and Rollback Behavior:** Invalid settings fail fast and block application initialization. Rollback implies resolving `.env` syntax errors.
11. **Security and Sensitive-Data Handling:**
    * Ensure `.env.example` contains placeholders.
    * API keys are never printed to console logs or included in JSON reports.
12. **Tenant-Isolation Enforcement:** Global configuration parameters apply to all operations; overrides can be loaded through `AppSettings` database records.
13. **API-Limit and Token-Saving Enforcement:** None (configuration-level).
14. **Observability and Safe Logging:** Redact keys from startup output log records.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Validate configuration constraint violations on timeouts ($<1\text{s}$ or $>60\text{s}$).
    * Validate pricing registry resolves rates for all 4 required model tiers.
16. **Mocking Strategy:** Use isolated environment configurations (`monkeypatch`).
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `ruff check app/core/config.py app/services/ai/pricing.py`
    * `black --check app/core/config.py app/services/ai/pricing.py`
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_1_config.py -v`
18. **Expected Walkthrough Evidence:** Pytest prints successful settings compilations.
19. **Risks and Mitigations:** Hardcoded pricing drift. Add explicit warnings clarifying all calculated rates are estimated values.
20. **Explicit Completion and Stopping Criteria:** Settings compile successfully; pricing registry returns valid cost estimates.

---

### 3.2 — Generic AI Client Adapter & NVIDIA NIM Adapter

1. **Goal and Justification:** Build generic provider contracts, an OpenAI-compatible adapter, and a deterministic mock client for test environments.
2. **Prerequisites:** Centralized settings from Subphase 3.1.
3. **Exact Files to Create and Modify:**
   * **Create:** `app/services/ai/contracts.py` (Base abstract contracts and `ProviderConfig` structures)
   * **Create:** `app/services/ai/adapters/base.py` (Base class interface bindings)
   * **Create:** `app/services/ai/adapters/openai_compatible.py` (HTTPX client adapter communicating with NIM or compatible APIs)
   * **Create:** `app/services/ai/adapters/mock.py` (Deterministic local mock client)
   * **Create:** `app/services/ai/adapters/__init__.py` (Package exports)
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `ProviderConfig` (`app/services/ai/contracts.py`): Immutable configuration dataclass.
   * `BaseAIClient` (`app/services/ai/contracts.py`): Abstract class specifying `generate_completion` and `generate_embeddings`.
   * `OpenAICompatibleAdapter` (`BaseAIClient`): Integrates with any OpenAI-compatible base URL. Implements timeout checks, network retries, and error conversions.
   * `MockAIClient` (`BaseAIClient`): Generates static responses and 1024-dimension vectors.
5. **Environment Variables and Validation Behavior:**
   * `AI_PROVIDER`, `AI_API_KEY`, `AI_BASE_URL`.
6. **Dependencies with Justification:** `httpx` (async HTTP connection), `tenacity` (retry orchestration framework).
7. **Existing Database Tables and Repositories Used:** None.
8. **Migration Assessment:** None.
9. **Detailed Architecture Flow:** AIEngine $\rightarrow$ Adapter Call $\rightarrow$ HTTPX Async request $\rightarrow$ Response translation.
10. **Failure and Rollback Behavior:** Failed calls raise `AIServiceError` or `AITimeoutError`.
11. **Security and Sensitive-Data Handling:**
    * HTTP request headers containing authorization keys are excluded from standard logging.
12. **Tenant-Isolation Enforcement:** Stateless operations.
13. **API-Limit and Token-Saving Enforcement:** Timeout budgets abort hung connections.
14. **Observability and Safe Logging:** Log request duration and request/response character sizes.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Validate Mock client completions.
    * Verify exception mappings for network failures (5xx, 429).
16. **Mocking Strategy:** Mock NIM base URL targets using `pytest-httpx`.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_2_adapters.py -v`
18. **Expected Walkthrough Evidence:** Exception handler maps connection timeouts to `AITimeoutError`.
19. **Risks and Mitigations:** Host endpoint changes. Resolved by keeping paths configurable via `.env`.
20. **Explicit Completion and Stopping Criteria:** All adapter units pass mock pipeline integration checks.

---

### 3.3 — Model Router & Task Registry

1. **Goal and Justification:** Build the capability registry and model router. Resolve task aliases to model aliases and validate provider capabilities prior to execution.
2. **Prerequisites:** Complete Subphase 3.2 adapters.
3. **Exact Files to Create and Modify:**
   * **Create:** `app/services/ai/registry.py` (Defines capability schemas and provider registry definitions)
   * **Modify:** `app/services/ai/model_router.py` (Dynamic task resolutions, validation checks, adapter factory)
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `ModelCapabilities` (`app/services/ai/registry.py`): Pydantic configuration class for capabilities metadata.
   * `ModelProviderRegistry` (`app/services/ai/registry.py`): Stores capability definitions for each model.
   * `ModelRouter` updates:
     * `resolve_route(task_type: str) -> tuple[str, str, ProviderConfig]`: Resolves task to model alias and returns generic configs.
     * `check_capabilities(model_id: str, required_caps: list[str])`: Raises `UnsupportedModelCapabilityError` if checks fail.
5. **Environment Variables and Validation Behavior:** None.
6. **Dependencies with Justification:** None.
7. **Existing Database Tables and Repositories Used:** None.
8. **Migration Assessment:** None.
9. **Detailed Architecture Flow:** AIEngine $\rightarrow$ Router $\rightarrow$ Registry checks capabilities $\rightarrow$ Returns matched config and model ID.
10. **Failure and Rollback Behavior:** Capability mismatch fails fast, preventing requests from being sent to paid API endpoints.
11. **Security and Sensitive-Data Handling:** Registry definitions exclude PII.
12. **Tenant-Isolation Enforcement:** Stateless checks.
13. **API-Limit and Token-Saving Enforcement:** Blocks execution immediately if required model configuration is missing from settings.
14. **Observability and Safe Logging:** Log checked model capability flags.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Test embedding model routed for completions raises `UnsupportedModelCapabilityError`.
    * Verify validation checks fail on missing required model configurations.
16. **Mocking Strategy:** Configuration assertions.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_3_router.py -v`
18. **Expected Walkthrough Evidence:** Router throws expected error when running completions on vector models.
19. **Risks and Mitigations:** Incorrect capability metadata maps. Checked using strict static test suite comparisons.
20. **Explicit Completion and Stopping Criteria:** capability router checks block execution on mismatch failures.

---

### 3.4 — Prompt Templates, Validation & Injection Protection

1. **Goal and Justification:** Build templates, sanitization filters, and injection protection utilities to prevent prompt manipulation.
2. **Prerequisites:** Complete Subphase 3.3 model router.
3. **Exact Files to Create and Modify:**
   * **Create:** `app/services/ai/prompts/templates.py` (Prompt catalog with version metadata)
   * **Create:** `app/services/ai/prompts/guard.py` (Delimiters, sanitizers, injection checks)
   * **Create:** `app/services/ai/prompts/__init__.py`
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `PromptTemplate` (`app/services/ai/prompts/templates.py`): Compiles prompts with input mapping variables.
   * `PromptGuard` (`app/services/ai/prompts/guard.py`):
     * `sanitize(user_input: str) -> str`: Strips dangerous tags.
     * `scan_injection(user_input: str) -> bool`: Regex scans for common injection phrases.
     * `wrap_delimiters(user_input: str) -> str`: Enforces `[USER INPUT START]` tags.
5. **Environment Variables and Validation Behavior:** None.
6. **Dependencies with Justification:** `re` (regex matching).
7. **Existing Database Tables and Repositories Used:** None.
8. **Migration Assessment:** None.
9. **Detailed Architecture Flow:** Input $\rightarrow$ PromptGuard (sanitize & wrap) $\rightarrow$ Template builder $\rightarrow$ Complete prompt text.
10. **Failure and Rollback Behavior:** Detections raise `PromptInjectionViolationError`.
11. **Security and Sensitive-Data Handling:** Block prompt injection vectors.
12. **Tenant-Isolation Enforcement:** Log injection violations to `AuditLog` mapping the context company.
13. **API-Limit and Token-Saving Enforcement:** Abort executions early on injection warnings.
14. **Observability and Safe Logging:** Log blocked injection indicators to AuditLogs.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Validate delimiter wrapping.
    * Run regression checks with classic injection attack vectors.
16. **Mocking Strategy:** Independent validation tests.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_4_prompts.py -v`
18. **Expected Walkthrough Evidence:** System blocks jailbreaks and alerts log structures.
19. **Risks and Mitigations:** False positives on normal text. Mitigated using targeted regex patterns instead of generic string matches.
20. **Explicit Completion and Stopping Criteria:** Inputs wrapped, validated, and scanner blocks common attack vectors.

---

### 3.5 — Local Preprocessing & AI-Necessity Decision Layer

1. **Goal and Justification:** Set up local cleaning, similarity models, data reduction metrics, and the LLM necessity layer to enforce the API-saving rules.
2. **Prerequisites:** Complete Subphase 3.4 template guards.
3. **Exact Files to Create and Modify:**
   * **Create:** `app/services/ai/preprocessing/cleaner.py` (Pandas text reductions)
   * **Create:** `app/services/ai/preprocessing/necessity.py` (AI necessity checks)
   * **Create:** `app/services/ai/preprocessing/__init__.py`
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `LocalPreprocessor` (`app/services/ai/preprocessing/cleaner.py`):
     * `clean_text(text: str) -> str`: Normalizes text character scopes.
     * `calculate_similarity(text_a: str, text_b: str) -> float`: Vector similarities using TF-IDF.
     * `measure_reduction(raw: str, reduced: str) -> tuple[int, int, int]`: Returns raw size, reduced size, and token savings.
   * `AINecessityLayer` (`app/services/ai/preprocessing/necessity.py`):
     * `should_call_llm(task_type: str, context: dict) -> bool`: Bypasses LLM calls if criteria met.
5. **Environment Variables and Validation Behavior:** None.
6. **Dependencies with Justification:** `pandas`, `numpy`, `scikit-learn` (vector calculations, cleaning data).
7. **Existing Database Tables and Repositories Used:** None.
8. **Migration Assessment:** None.
9. **Detailed Architecture Flow:** Inputs $\rightarrow$ LocalPreprocessor (reduces size) $\rightarrow$ NecessityLayer (checks bypass rules).
10. **Failure and Rollback Behavior:** Fallback to standard templates on necessity bypass.
11. **Security and Sensitive-Data Handling:**
    * Ensure preprocessors filter raw documents or database rows.
12. **Tenant-Isolation Enforcement:** Local ML calculations run purely on tenant session scopes.
13. **API-Limit and Token-Saving Enforcement:** Blocks external calls for requests that can be handled locally.
14. **Observability and Safe Logging:** Log character sizes and estimated token savings metrics.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Test TF-IDF similarities.
    * Validate necessity logic for low-risk attrition classifications.
16. **Mocking Strategy:** Python-based data tests.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_5_preprocessing.py -v`
18. **Expected Walkthrough Evidence:** Pandas normalizer reduces input size by $>50\%$.
19. **Risks and Mitigations:** Preprocessing performance degradation. Solved using vector aggregations.
20. **Explicit Completion and Stopping Criteria:** Data reduction rules compile; necessity evaluator successfully blocks LLM calls for low-risk entries.

---

### 3.6 — Cache, History, Usage & Cost Integration

1. **Goal and Justification:** Build the core execution pipeline orchestrator (`AIEngine`). Wire AICache lookup and AIHistory database logger transactions.
2. **Prerequisites:** Complete Subphase 3.5 preprocessing modules.
3. **Exact Files to Create and Modify:**
   * **Create:** `app/services/ai/orchestrator.py` (Main `AIEngine` orchestrator)
   * **Modify:** `app/services/ai/cache.py` (Remove skeleton stubs, map repository lookup methods)
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `AIEngine` (`app/services/ai/orchestrator.py`):
     * `async def execute(self, db: AsyncSession, company_id: uuid.UUID, user_id: Optional[uuid.UUID], task_type: str, module: str, prompt_variables: dict) -> dict`: Coordinates the complete canonical pipeline.
5. **Environment Variables and Validation Behavior:** `CACHE_TTL_HOURS`.
6. **Dependencies with Justification:** `sqlalchemy` (database transactions).
7. **Existing Database Tables and Repositories Used:** `ai_responses_cache`, `ai_invocation_histories`.
8. **Migration Assessment:** None. The fields (e.g. `execution_mode`, `raw_input_size`, etc.) fit within the existing schema as details stored in `input_metadata_json` (JSONB) or maps to standard columns.
9. **Detailed Architecture Flow:** `AIEngine.execute` $\rightarrow$ Cache Check $\rightarrow$ Preprocess $\rightarrow$ Call Adapter $\rightarrow$ Save Cache $\rightarrow$ Save History.
10. **Failure and Rollback Behavior:** Database write failures log alerts but do not abort successful generation returns to the end user.
11. **Security and Sensitive-Data Handling:**
    * Metadata keys containing PII are redacted before serialization.
12. **Tenant-Isolation Enforcement:**
    * Cache lookup uses `company_id`.
    * History entries use `company_id`.
13. **API-Limit and Token-Saving Enforcement:** Cache hits return data without invoking the client adapter.
14. **Observability and Safe Logging:**
    * Log execution modes and latency tracking parameters.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Assert cache hits bypass adapters.
    * Verify cost estimates and token metrics logging.
    * Test concurrent database write operations.
16. **Mocking Strategy:** SQLite/Postgres test databases and mock adapters.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_6_engine.py -v`
18. **Expected Walkthrough Evidence:** Duplicate executions return cached values in $< 5\text{ms}$.
19. **Risks and Mitigations:** Database bottlenecks. Cache updates are processed asynchronously where possible.
20. **Explicit Completion and Stopping Criteria:** Core `AIEngine` executes, uses cache, and logs execution details.

---

### 3.7 — Structured Output, Explainability & Human Review

1. **Goal and Justification:** Ensure output fits standard JSON structures, validate payload schema against targets, and apply bounded retry repairs.
2. **Prerequisites:** Complete Subphase 3.6 engine.
3. **Exact Files to Create and Modify:**
   * **Create:** `app/services/ai/validation/structured.py` (JSON validations, repair helpers)
   * **Create:** `app/services/ai/validation/__init__.py`
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `AIStructuredValidator` (`app/services/ai/validation/structured.py`):
     * `extract_json(text: str) -> dict`: Regex parser for JSON objects.
     * `validate(data: dict, schema: BaseModel) -> dict`: Checks payload schema.
     * `repair_output(db: AsyncSession, adapter: BaseAIClient, raw_text: str, schema: BaseModel, error_msg: str) -> dict`: Invokes a small-token LLM request to correct JSON structures (max 2 attempts).
5. **Environment Variables and Validation Behavior:** None.
6. **Dependencies with Justification:** `pydantic` (schema validations).
7. **Existing Database Tables and Repositories Used:** None.
8. **Migration Assessment:** None.
9. **Detailed Architecture Flow:** Adapter Output $\rightarrow$ JSON Extraction $\rightarrow$ Validate $\rightarrow$ Apply Repair if invalid $\rightarrow$ Return parsed JSON.
10. **Failure and Rollback Behavior:** Failed repairs raise `AIValidationError`.
11. **Security and Sensitive-Data Handling:** Sanitize parsed outputs of script tags.
12. **Tenant-Isolation Enforcement:** Tenant context is passed to repair LLM calls.
13. **API-Limit and Token-Saving Enforcement:** Local JSON parser attempts corrections before using LLM repair calls.
14. **Observability and Safe Logging:** Log output repair attempts and validation success status.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Test parsing text containing JSON.
    * Test repair logic with malformed payloads.
16. **Mocking Strategy:** Local validation unit tests.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_7_structured.py -v`
18. **Expected Walkthrough Evidence:** Malformed JSON strings are parsed and repaired successfully.
19. **Risks and Mitigations:** LLM fails to repair JSON. Raise error and alert user to try again.
20. **Explicit Completion and Stopping Criteria:** Validator extracts schemas, validates Pydantic compliance, and performs bounded repairs.

---

### 3.8 — Full Phase 3 Validation, Architectural Auditing & Report

1. **Goal and Justification:** Verify provider swaps, scan import syntax, run integration test suite, and compile final phase summaries.
2. **Prerequisites:** All subphases 3.1 to 3.7.
3. **Exact Files to Create and Modify:**
   * **Create:** `tests/test_phase3_integration.py` (E2E integration test suite)
   * **Create:** `tests/test_phase3_architecture.py` (Automated import scanner and boundary checker)
   * **Create:** `docs/phase_reports/phase_3_ai_infrastructure/README.md` (Progress summaries index)
   * **Create:** `docs/phase_reports/phase_3_ai_infrastructure/phase_3_validation_report.md` (Validation details)
   * **Modify:** `docs/14_ROADMAP.md` (Update development progress)
4. **Classes, Protocols, Schemas, Methods, and Responsibilities:**
   * `ArchitectureBoundaryTest` (`tests/test_phase3_architecture.py`):
     * Scans all code files in `app/services/` (excluding `ai/`) to verify zero references to provider adapters or raw model IDs.
5. **Environment Variables and Validation Behavior:** None.
6. **Dependencies with Justification:** `pytest` (validation runner).
7. **Existing Database Tables and Repositories Used:** All AI system tables.
8. **Migration Assessment:** None.
9. **Detailed Architecture Flow:** Test Runner $\rightarrow$ Scans files $\rightarrow$ Asserts no architectural boundaries are violated $\rightarrow$ Runs mock integrations.
10. **Failure and Rollback Behavior:** Failed build/architecture validations halt phase completion.
11. **Security and sensitive-data handling:** Scans code to assert no keys are checked in or printed.
12. **Tenant-isolation enforcement:**
    * Verify cross-tenant requests return cache misses.
13. **API-limit and token-saving enforcement:** Confirm cache lookups bypass adapter executions.
14. **Observability and Safe Logging:** Verify logs are structured JSON.
15. **Unit, Integration, Regression, Concurrency, and Negative Tests:**
    * Integration checks verifying changing model variables in settings routes correctly.
    * Concurrency and race-condition checks for writing history files.
16. **Mocking Strategy:** Mock adapter classes.
17. **Exact Test, Lint, Formatting, Migration, Secret-Scan, and Regression Commands:**
    * `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_* -v`
18. **Expected Walkthrough Evidence:** Boundary scanner confirms zero provider SDK imports inside feature packages.
19. **Risks and mitigations:** New dependencies breaking boundary rules. Mitigated by continuous import validation checks.
20. **Explicit Completion and Stopping Criteria:** All tests pass; architecture scanner reports zero boundary violations; documentation is updated.

---

## Detailed Preprocessing & Avoided-Call Guidelines

For each product module, preprocessing follows specific patterns:
*   **Resume Screening:** Normalize text, extract skills locally, run TF-IDF locally, send skill gaps and top paragraphs. If local cosine similarity is $< 0.15$, trigger a local rejection.
*   **Performance Reviews:** Aggregate numeric metrics with Pandas, and pass final KPI summary statements (e.g. "Goals met: 90%"). Bypasses LLM for reviews with rating $>4.5$ or $<2.0$.
*   **Attrition Prediction:** Score employees locally via a rule-based scorecard. Trigger LLM calls only for High/Critical risk factors to build retention plans.
*   **Learning recommendations:** Calculate skill differences locally. Send missing items list to LLM. Bypasses LLM if no skill gap exists.
*   **Policy / RAG:** Split documents locally into chunks of 500-800 characters with 100-character overlap.
*   **Job Description Generation:** Load default templates from repositories, request LLM optimization for missing parameters only.
*   **Interview Kits:** Load questions from indexed banks, request LLM questions only for custom scenarios.
*   **Employee Onboarding:** Construct checklists based on pre-defined templates; request LLM only for welcome email content.
*   **Dashboard Analytics:** Perform Pandas aggregations. **Always bypass LLM.**

---

## Testing Matrix

| Test Suite | Focus Area | Mocking Strategy | Verification Commands |
|---|---|---|---|
| `test_phase3_1_config` | Settings & validations | Isolated environments | `pytest tests/test_phase3_1_config.py` |
| `test_phase3_2_adapters` | Client adapters | `pytest-httpx` intercepts | `pytest tests/test_phase3_2_adapters.py` |
| `test_phase3_3_router` | Task resolution | Stateless mocks | `pytest tests/test_phase3_3_router.py` |
| `test_phase3_4_prompts` | Injection guards | Input validation checks | `pytest tests/test_phase3_4_prompts.py` |
| `test_phase3_5_preprocessing`| Text cleaning & necessity | Python-based validations | `pytest tests/test_phase3_5_preprocessing.py` |
| `test_phase3_6_engine` | Cache & history integrations | Isolated SQLite DB | `pytest tests/test_phase3_6_engine.py` |
| `test_phase3_7_structured` | JSON validation & repair | Mapped repair tests | `pytest tests/test_phase3_7_structured.py` |
| `test_phase3_integration` | End-to-end flow | Complete mock setup | `pytest tests/test_phase3_integration.py` |
| `test_phase3_architecture` | Import & coupling checks | Abstract syntax tree scans | `pytest tests/test_phase3_architecture.py` |

---

## Optional Real-Provider Connectivity Protocol

1. Add the real `NVIDIA_API_KEY` to local `.env`.
2. Run manual connectivity test:
   ```bash
   RUN_LIVE_CONNECTIVITY_TEST=1 PYTHONPATH=. python scripts/validate_ai_connectivity.py
   ```
3. Script validates connection with smallest model, prompt `"Write the word 'PING' only."`, max 5 tokens.
4. Redact credentials from output and restore placeholder keys immediately.

---

## Phase 4 Readiness Checklist

- [x] Complete Phase 3 test suite passes with zero errors (168 tests active & passing).
- [x] Active `AIEngine` handles validation, cache lookups, necessity checks, and cost calculations.
- [x] Dynamic task resolution mapping maps all 10 task aliases.
- [x] Prompt injection protection and input wrapping block attack payloads.
- [x] Structured validator parses outputs and performs bounded repairs.
- [x] Phase 3 final validation report and subphase documentation are complete.
- [x] User review and approval have been obtained.
