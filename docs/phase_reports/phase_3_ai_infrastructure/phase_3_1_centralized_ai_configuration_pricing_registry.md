# Project
TalentForge AI

# Phase
3 — AI Infrastructure

# Subphase
3.1 — Centralized AI Configuration & Pricing Registry

# Status
✅ VERIFIED COMPLETED (Post-Implementation Audit Passed)

# Date
2026-07-16

---

## 1. Objective
Define and implement centralized AI settings, dynamic range validations, and a local pricing registry to resolve cost estimations offline with zero latency or external provider network dependencies.

---

## 2. Approved Scope
- **Centralized Settings:** centralize AI provider, endpoint base URLs, credentials, timeouts, retries, exponential backoffs, and token budgets inside Pydantic Settings.
- **Validations:** enforce boundary rules on timeout limits, retry counts, backoff values, and token budgets at application startup. Block empty, whitespace-only, or placeholder credentials for active live providers.
- **Pricing Registry:** build a decoupled local registry containing pricing data for default model IDs, calculating cost estimates offline using safe `Decimal` mathematics. Return a distinct status for unpriced/unregistered models rather than pretending they are accurate.

---

## 3. Prerequisites
- Phase 2 database structure and configurations.
- Passing Phase 2 test suite containing 106 tests.

---

## 4. Architecture Context
To support dynamic provider replacement without refactoring business modules, a strict separation of concerns is maintained. Subphase 3.1 implements the foundational configuration and offline analytics layer:

```text
[Environment / .env]
       │
       ▼
 [config.py (Pydantic Settings)] ──(Enforces boundary checks and blocks unsafe placeholders)
       │
       ▼
 [pricing.py (PricingRegistry)] ──(Resolves offline Decimal estimates & blocks unpriced drift)
```

---

## 5. Implementation Flow
1. **Startup Check:** The application loads configuration from the system environment and `.env` file via Pydantic Settings.
2. **Settings Validation:** `@model_validator(mode="after")` intercepts the fields, running range and string integrity validations.
3. **Execution Routing (Future):** Calling services will resolve pricing locally by querying the `PricingRegistry` before logging details to database tables.

---

## 6. Files Created

### `app/services/ai/pricing.py`
- **Path:** [pricing.py](file:///Users/sujal/TalentForge%20AI/app/services/ai/pricing.py)
- **Classes:**
  - `UnknownModelPriceError` (Exception subclassing `ValueError`)
  - `PricingResult` (Encapsulates cost estimation, support status, and estimate flags)
  - `PricingRegistry` (Static pricing table registry)
- **Methods:**
  - `get_cost_estimate(model_id, prompt_tokens, completion_tokens) -> PricingResult`: Returns a `PricingResult` with `is_supported=False` and `cost=0` on unregistered models. Logs a safe warning containing no PII or credentials.
  - `calculate_raw_cost(model_id, prompt_tokens, completion_tokens) -> Decimal`: Returns the calculated raw Decimal. Raises `UnknownModelPriceError` on unregistered models, preventing silent fallbacks.

### `tests/test_phase3_1_config.py`
- **Path:** [test_phase3_1_config.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase3_1_config.py)
- **Purpose:** Test suite for Subphase 3.1 configuration constraints and offline pricing registry calculations.

---

## 7. Files Modified

### `app/core/config.py`
- **Path:** [config.py](file:///Users/sujal/TalentForge%20AI/app/core/config.py)
- **Changes:** Added generic settings fields:
  - `ai_provider` (default `"mock"`, validated values: `"mock"`, `"nvidia"`, `"openai_compatible"`)
  - `ai_base_url` (default `""`)
  - `ai_api_key` (default `""`)
  - `ai_request_timeout_sec` (default `15`, boundary limits: `1` to `60`)
  - `ai_max_retries` (default `3`, boundary limits: `0` to `5`)
  - `ai_backoff_factor` (default `2.0`, boundary limits: `1.0` to `5.0`)
  - `ai_max_tokens_budget` (default `4096`, boundary limits: `512` to `16384`)
- Added `@model_validator(mode="after")` validating all range parameters and ensuring credentials for live providers (`nvidia`, `openai_compatible`) are present and do not match placeholder patterns (e.g. `your-key-here`, `placeholder`).

### `scripts/validate_env.py`
- **Path:** [validate_env.py](file:///Users/sujal/TalentForge%20AI/scripts/validate_env.py)
- **Changes:** Modified validation script to dynamically build required environment variables based on `AI_PROVIDER`. In `mock` mode, the NVIDIA key is treated as optional, avoiding test failures on developer machines without NIM setup.

### `.env.example`
- **Path:** [.env.example](file:///Users/sujal/TalentForge%20AI/.env.example)
- **Changes:** Documented the new generic settings variables (`AI_PROVIDER`, `AI_BASE_URL`, `AI_API_KEY`, etc.) along with default values.

---

## 8. Pricing Registry Design & Decimal Safety
Calculated costs are marked explicitly as estimates by returning `PricingResult` objects containing `is_estimate=True`.
To avoid floating-point binary precision problems, the pricing registry adheres to strict Decimal safety rules:
- Constructing Decimal values directly from binary floats is prohibited. Rates are defined as strings (`Decimal("0.000150")`) or integers (`Decimal(prompt_tokens)`).
- Rounding behavior is deterministic, utilizing `.quantize(Decimal("0.000001"))` to enforce a scale of 6 decimal places.
- Negative token inputs are safeguarded by converting input values via `max(0, tokens)`.

---

## 9. Configuration Validation Behavior
Startup validations enforce:
- **AI_PROVIDER:** Must be one of `mock`, `nvidia`, `openai_compatible`.
- **Credential Guards:**
  - `nvidia_api_key` must not be blank, whitespace-only, or contain placeholders when `ai_provider == "nvidia"`.
  - `ai_api_key` must not be blank, whitespace-only, or contain placeholders when `ai_provider == "openai_compatible"`.
- **Boundaries:**
  - Timeout: $1 \le \text{timeout} \le 60$
  - Retries: $0 \le \text{retries} \le 5$
  - Backoff: $1.0 \le \text{backoff} \le 5.0$
  - Token Budget: $512 \le \text{budget} \le 16384$

---

## 10. Verification and Proof Command Results

### Subphase 3.1 Test Suite
- **Command:** `PYTHONPATH=. .venv/bin/pytest tests/test_phase3_1_config.py -vv`
- **Result:** `12 passed in 0.09s`
- **Coverage Details:**
  * `test_settings_default_mock_provider` PASSED
  * `test_settings_provider_validation` PASSED
  * `test_settings_timeout_range_constraints` PASSED
  * `test_settings_retry_range_constraints` PASSED
  * `test_settings_backoff_range_constraints` PASSED
  * `test_settings_tokens_budget_range_constraints` PASSED
  * `test_settings_nvidia_api_key_validation` PASSED
  * `test_settings_openai_api_key_validation` PASSED
  * `test_pricing_registry_calculations` PASSED
  * `test_pricing_registry_unsupported_model` PASSED
  * `test_pricing_registry_raw_cost_safety` PASSED
  * `test_pricing_registry_edge_cases` PASSED

### Cumulative Regression Suite
- **Command:** `PYTHONPATH=. .venv/bin/pytest -v`
- **Result:** `118 passed, 1 warning in 9.52s` (All Phase 1, Phase 2, and new Phase 3.1 tests pass)

### Quality Audits
- **Ruff Lint Check:**
  * **Command:** `.venv/bin/ruff check app tests`
  * **Result:** `All checks passed!`
- **Black Format Check:**
  * **Command:** `.venv/bin/black --check app tests`
  * **Result:** `All checks passed!`
- **isort Import Sort Check:**
  * **Command:** `.venv/bin/isort --check-only app tests`
  * **Result:** `All checks passed!`
- **Python Compilation check:**
  * **Command:** `.venv/bin/python -m compileall app`
  * **Result:** Successfully listed all directories and compiled all updated modules.
- **Alembic Heads verification:**
  * **Command:** `.venv/bin/alembic heads`
  * **Result:** `0007 (head)` (confirmed database schema up to date).
- **Git Diff Whitespace Check:**
  * **Command:** `git diff --check`
  * **Result:** Successfully completed with no trailing whitespace errors.

---

## 11. Security, Architecture, Tenant, and API-Saving Audits

### Security Audit (Verified)
- **Secrets:** Verified no real credentials or API keys were printed, logged, or checked in. `.env.example` contains only placeholders.
- **Credential Presence Constraints:** Placeholder variations (e.g. `your-key-here`, `placeholder`) are blocked on startup for live providers.
- **Silent Network Calls:** Settings loading is stateless and makes no HTTP requests to live endpoints.
- **Local .env File:** Verified `.env` is not tracked in Git history. A previous copy-paste status typo in a chat reply suggested it was modified/tracked, but independent verification using `git ls-files` and `git check-ignore` confirms it is untracked and ignored by `.gitignore`. No credentials from `.env` are exposed or tracked.

### Provider-Decoupling Audit (Verified)
- Config mappings are kept centralized. No feature module imports provider-specific SDKs. Model names and routing aliases remain fully provider-agnostic.

### Architecture Audit (Verified)
- Subphase 3.1 contains only configuration parameters and pricing structures. No provider adapters (`openai` / `langchain_nvidia_ai_endpoints`) or routing execution mechanisms are introduced.

### Tenant-Isolation Audit (Verified)
- AI configuration and pricing are global settings. AppSettings database overrides are planned in Phase 3.3 and do not interact with active DB session contexts in this subphase.

### API-Saving Audit (Verified)
- Core `PricingRegistry` cost calculation runs entirely locally on Decimal data mappings, resolving pricing statistics without consuming external API tokens.

---

## 12. Deviations, Known Limitations & Deferred Work
- **Deviations:** None.
- **Deferred Work:** Concrete client adapters, abstract adapter contracts, model router mappings, necessity evaluation, prompt template cataloging, pipeline orchestrator, and structured validation are deferred to Subphases 3.2 through 3.7.

---

## 13. Completion Criteria Verified
- [x] Pydantic Settings class loads configurations correctly.
- [x] Enforces strict timeout, retry, backoff, and token budget boundary limits.
- [x] Enforces key presence checks for active live providers.
- [x] Local PricingRegistry computes cost estimations using off-line Decimal mathematics.
- [x] Enforces explicit cost unavailability for unregistered models, preventing silent fallbacks.
- [x] All 118 unit tests pass successfully. Ruff, Black, and isort checks pass.

---

## 14. Current Status & Next Subphase
- **Current Status:** Subphase 3.1 Post-Implementation Audit verified complete. Staging contract saved.
- **Next Subphase:** [Subphase 3.2 — Generic AI Client Adapter & NVIDIA NIM Adapter] (Pending).
