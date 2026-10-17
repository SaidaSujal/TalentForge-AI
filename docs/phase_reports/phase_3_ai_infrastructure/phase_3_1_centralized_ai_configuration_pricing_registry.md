# Subphase 3.1 — Centralized AI Configuration & Pricing Registry Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 3 — AI Infrastructure<br>
**Subphase:** 3.1 — Centralized AI Configuration & Pricing Registry<br>
**Historical Completion Date:** 2026-07-16<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 3.1 designed and implemented the centralized configuration management and local pricing catalog for TalentForge AI. The primary objective was to define generic, provider-agnostic settings in Pydantic Settings (`app/core/config.py`), enforce fail-fast boundary validations on timeouts, retries, backoff factors, and token budgets, eliminate hardcoded secrets, and build an offline pricing catalog (`app/services/ai/pricing.py`) capable of computing precise token cost estimates using exact `Decimal` arithmetic without live provider network dependencies.

---

## 2. Architectural Responsibilities & Placement

Subphase 3.1 establishes the configuration foundation that drives all downstream AI services (`AIEngine`, `ModelRouter`, and client adapters):

```
┌────────────────────────────────────────────────────────┐
│                   Environment / .env                   │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│              app/core/config.py (Settings)             │
│   - Fail-fast Pydantic v2 @model_validator             │
│   - Validates ranges: timeout (1-60s), retries (0-5)   │
│   - Blocks placeholder / empty keys for live providers │
│   - Enforces 4 distinct model roles at startup         │
└─────────────┬────────────────────────────┬─────────────┘
              │                            │
┌─────────────▼─────────────┐┌─────────────▼─────────────┐
│ app/services/ai/pricing.py││ app/services/ai/router.py │
│   (Offline PricingRegistry││   (Resolves task routes   │
│    using exact Decimal)   ││    from config settings)  │
└───────────────────────────┘└───────────────────────────┘
```

### Module Location & Structure
- **Configuration Management:** `app/core/config.py` (`Settings` class using `pydantic-settings`).
- **Pricing Catalog:** `app/services/ai/pricing.py` (`PricingRegistry`, `PricingResult`, `UnknownModelPriceError`).
- **Environment Validation:** `scripts/validate_env.py` (checks required environment keys depending on active `AI_PROVIDER`).
- **Configuration Documentation:** `.env.example` (template with safe defaults and zero live credentials).

---

## 3. Configuration Parameters & Validation Rules

All AI runtime options are centralized in `app/core/config.py` and validated at application boot:

| Variable Name | Default Value | Validated Bounds / Rules | Purpose |
|---|---|---|---|
| `AI_PROVIDER` | `"mock"` | Must be one of `"mock"`, `"nvidia"`, `"openai_compatible"` | Active adapter selection |
| `AI_BASE_URL` | `""` | Valid URL string (starts with `http://` or `https://`) | Base endpoint for provider |
| `AI_API_KEY` | `""` | Non-empty, non-placeholder when `ai_provider != "mock"` | Provider API authentication key |
| `AI_REQUEST_TIMEOUT_SEC` | `15` | Integer between `1` and `60` seconds | Per-request network timeout |
| `AI_MAX_RETRIES` | `3` | Integer between `0` and `5` retries | Maximum retry attempts on transient 5xx |
| `AI_BACKOFF_FACTOR` | `2.0` | Float between `1.0` and `5.0` | Exponential retry backoff multiplier |
| `AI_MAX_TOKENS_BUDGET` | `4096` | Integer between `512` and `16384` | Ceiling for prompt + completion tokens |
| `CACHE_TTL_HOURS` | `24` | Integer between `1` and `168` hours | Cache validity window |

### Four Distinct Model Role Validations
`app/core/config.py` configures and enforces four distinct model roles:
- `MODEL_SMALL`: default `meta/llama-3.2-11b-vision-instruct`
- `MODEL_LARGE`: default `openai/gpt-oss-20b`
- `MODEL_ADVANCED`: default `nvidia/nemotron-3-super-120b-a12b`
- `MODEL_EMBEDDING`: default `nvidia/nemotron-3-embed-1b`

Startup validation ensures no two roles share the same model ID, guaranteeing that model capabilities cannot collapse into a single unified model.

---

## 4. Pricing Registry & Exact Decimal Safety

`app/services/ai/pricing.py` provides offline token cost estimation:

1. **Exact Decimal Arithmetic:**
   - Float-to-Decimal conversions are prohibited to prevent binary floating-point precision errors.
   - Pricing rates per 1,000 tokens are defined as exact strings (e.g. `Decimal("0.000150")`).
   - All results are quantized to 6 decimal places: `.quantize(Decimal("0.000001"))`.
2. **Deterministic Edge-Case Protection:**
   - Negative token counts are sanitized using `max(0, tokens)`.
   - Unregistered models return `PricingResult(cost=Decimal("0.000000"), is_supported=False, is_estimate=True)`, and `calculate_raw_cost` raises `UnknownModelPriceError` to avoid silent cost underreporting.
3. **Zero Network Overhead:**
   - Evaluates costs entirely in memory, avoiding network round-trips or live pricing API queries.

---

## 5. Security & Sensitive-Data Handling

1. **Zero Hardcoded Secrets:** All credentials are read from environment variables or local `.env`.
2. **Credential Sanitization:** Real keys are never logged, formatted into JSON error responses, or committed to Git.
3. **Placeholder Detection:** The validator checks for common placeholder tokens (e.g. `your-key-here`, `placeholder`, `sk-xxx`) and halts startup if live providers are enabled with invalid credentials.

---

## 6. Verification Evidence & Test Results

Subphase 3.1 is verified by `tests/test_phase3_1_config.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase3_1_config.py -v
```

**Results:**
- Tests Executed: **14 passed** (100% success)
- Execution Duration: ~0.12 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_settings_default_mock_provider` | Validates default mock provider settings | ✅ PASS |
| `test_settings_provider_validation` | Tests validation of allowed provider strings | ✅ PASS |
| `test_settings_timeout_range_constraints` | Confirms timeouts $<1$s or $>60$s are rejected | ✅ PASS |
| `test_settings_retry_range_constraints` | Confirms retries $<0$ or $>5$ are rejected | ✅ PASS |
| `test_settings_backoff_range_constraints` | Confirms backoffs $<1.0$ or $>5.0$ are rejected | ✅ PASS |
| `test_settings_tokens_budget_range_constraints` | Confirms token budgets $<512$ or $>16384$ are rejected | ✅ PASS |
| `test_settings_nvidia_api_key_validation` | Validates required key when provider is nvidia | ✅ PASS |
| `test_settings_openai_api_key_validation` | Validates required key when provider is openai_compatible | ✅ PASS |
| `test_pricing_registry_calculations` | Verifies cost estimates for all supported models | ✅ PASS |
| `test_pricing_registry_unsupported_model` | Verifies graceful fallback for unpriced models | ✅ PASS |
| `test_pricing_registry_raw_cost_safety` | Confirms UnknownModelPriceError on unknown models | ✅ PASS |
| `test_pricing_registry_edge_cases` | Validates zero-token and negative-token handling | ✅ PASS |
| `test_model_roles_distinct_enforcement` | Confirms duplicate model roles raise ValueError | ✅ PASS |
| `test_placeholder_key_rejection` | Confirms placeholder credential rejection | ✅ PASS |

All unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 3.1 Certification:** Complete, verified, and foundational to AI configuration and cost control.
