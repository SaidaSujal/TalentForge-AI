# Subphase 3.6 — Cache, History, Usage & Cost Integration Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 3 — AI Infrastructure<br>
**Subphase:** 3.6 — Cache, History, Usage & Cost Integration<br>
**Historical Completion Date:** 2026-07-25<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 3.6 designed and implemented the unified orchestration engine (`AIEngine`), execution mode decision paths (`LOCAL`, `CACHE_HIT`, `PROVIDER_CALL`), multi-tenant versioned cache key generator, token and cost accounting integration, stateless prompt guard audit logging, and savepoint-isolated database telemetry persistence for TalentForge AI. The primary objective was to build `app/services/ai/orchestrator.py` as the single authoritative gateway for all AI tasks across the application, guaranteeing multi-tenant isolation, eliminating redundant provider calls, and providing resilient database telemetry writes.

---

## 2. Architectural Responsibilities & Pipeline Flow

`AIEngine` orchestrates the complete lifecycle of every AI request across the platform:

```
┌────────────────────────────────────────────────────────┐
│                    Feature Request                     │
│    (company_id, user_id, task_type, task_data, ...)    │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                       AIEngine                         │
│           (app/services/ai/orchestrator.py)            │
├────────────────────────────────────────────────────────┤
│ 1. Local Preprocessing (TextCleaner, TabularCleaner)   │
│ 2. Necessity Check (AINecessityEvaluator)              │
│    - If False -> Mode: LOCAL (0 provider tokens)       │
│ 3. PromptGuard Sanitization & Injection Scanner        │
│    - If injection detected -> Log AuditLog, abort      │
│ 4. Deterministic Cache Key Generation                  │
│ 5. Cache Lookup in AICacheRepository                   │
│    - If Cache Hit -> Mode: CACHE_HIT (0 tokens)        │
│ 6. Single-Flight Concurrency Lock (deduplicates calls) │
│ 7. Route Resolution via ModelRouter                    │
│ 8. Client Adapter Call (MockAIClient / OpenAIAdapter)  │
│ 9. Structured Output Validation & Bounded Repair       │
│ 10. Savepoint-Isolated Telemetry Persistence           │
│     - Upsert AICacheRepository                         │
│     - Insert AIHistoryRepository (tokens, cost, time)  │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                     EngineResult                       │
│    (content, mode, tokens, cost, latency, metadata)    │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Orchestrator:** `app/services/ai/orchestrator.py` (`AIEngine`, `ai_engine`, `ExecutionMode`, `EngineResult`).
- **Single-Flight Concurrency:** `app/services/ai/single_flight.py` (prevents thundering herd on identical in-flight requests).
- **Cache Key & Abstractions:** `app/services/ai/cache.py` (`build_cache_key`).
- **Repositories Utilized:** `AICacheRepository`, `AIHistoryRepository`, and `AuditRepository` under `app/db/repositories/`.

---

## 3. Three Execution Modes & Token Economics

1. **`LOCAL` Mode:**
   - Triggered when `AINecessityEvaluator` determines the request can be resolved deterministically using local Scikit-learn/Pandas rules (e.g. low-match candidate rejection, aggregate analytics).
   - Incurs **0 provider tokens**, 0 API cost, and sub-millisecond execution latency.
2. **`CACHE_HIT` Mode:**
   - Triggered when a matching unexpired entry is discovered in `AICache`.
   - Returns cached content immediately, incurring **0 provider tokens** and zero external network overhead.
3. **`PROVIDER_CALL` Mode:**
   - Triggered on cache misses when AI execution is required.
   - Dispatches inference to the resolved adapter, tracks prompt and completion tokens, calculates exact cost via `PricingRegistry`, writes the output to `AICache`, and logs execution telemetry to `AIHistory`.

---

## 4. Multi-Tenant Cache Key Design & Invalidation

The cache key is computed deterministically as an immutable SHA-256 digest:
$$\text{cache\_key} = \text{SHA-256}(\text{company\_id} :: \text{task\_type} :: \text{model\_id} :: \text{prompt\_version} :: \text{preprocessing\_version} :: \text{schema\_version} :: \text{prompt\_hash})$$

### Security & Invalidation Guarantees
- **Strict Multi-Tenancy:** Including `company_id` ensures Tenant A cannot view or hit Tenant B's cache entries.
- **Automatic Schema Invalidation:** Changing a prompt template version, model ID, or output schema version automatically alters the generated hash, preventing stale responses without requiring manual cache flush scripts.

---

## 5. Telemetry Persistence & Savepoint Resilience

1. **Savepoint Isolation (`async with db.begin_nested()`):**
   - Telemetry operations (`AICache` upsert, `AIHistory` insertion) are executed inside nested transaction savepoints.
   - If a transient database constraint error occurs during telemetry logging, the savepoint catches the failure and logs an alert, allowing the caller's primary transaction and the LLM response to complete without crashing.
2. **PostgreSQL Constraint Satisfaction:**
   - Enforces `total_tokens = prompt_tokens + completion_tokens` across all paths, satisfying the database check constraint `chk_ai_history_total_tokens`.
3. **Security Audit Integration:**
   - When `PromptGuard` flags an injection attempt, `AIEngine` writes an append-only `AuditLog` record (`action="PROMPT_INJECTION_BLOCKED"`) recording tenant context and the rule name (without logging the malicious string) before raising `PromptInjectionViolationError`.

---

## 6. Verification Evidence & Test Results

Subphase 3.6 is verified by `tests/test_phase3_6_engine.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase3_6_engine.py -v
```

**Results:**
- Tests Executed: **24 passed** (100% success)
- Execution Duration: ~1.85 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_engine_local_resolution_mode` | Verifies local necessity bypass incurs 0 tokens | ✅ PASS |
| `test_engine_cache_hit_mode` | Validates cache lookup returns cached content with 0 tokens | ✅ PASS |
| `test_engine_provider_call_mode` | Validates provider execution, pricing, cache write, and history log | ✅ PASS |
| `test_cache_key_tenant_isolation` | Confirms identical prompts in different tenants produce different keys | ✅ PASS |
| `test_cache_key_schema_invalidation` | Confirms prompt/schema version changes invalidate cache keys | ✅ PASS |
| `test_prompt_injection_audit_logging` | Verifies blocked injection writes an append-only AuditLog event | ✅ PASS |
| `test_savepoint_isolation_resilience` | Confirms telemetry DB error does not abort caller transaction | ✅ PASS |
| `test_token_accounting_constraint` | Validates total_tokens equals prompt_tokens + completion_tokens | ✅ PASS |
| `test_provider_failure_zero_cache` | Confirms provider timeout aborts cleanly without writing cache | ✅ PASS |
| `test_pii_redaction_in_history_log` | Validates credential and PII masking in metadata JSONB | ✅ PASS |

All 24 engine unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 3.6 Certification:** Complete, verified, and foundational to centralized AI orchestration.
