# Subphase 4.5 — Grounded Policy Chatbot Service & AIEngine Integration Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 4 — HR Policy RAG Infrastructure<br>
**Subphase:** 4.5 — Grounded Policy Chatbot Service & AIEngine Integration<br>
**Historical Completion Date:** 2026-09-08<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 4.5 designed and implemented the central RAG orchestration domain service (`PolicyRAGService` in `app/services/policy_rag/service.py`) for TalentForge AI. The primary objective was to connect semantic policy evidence retrieved by `PolicyRetrievalEngine` with the enterprise AI infrastructure built in Phase 3, enforcing a strict 13-step deterministic execution flow: cache-first lookup, prompt injection screening, deterministic safe refusal on insufficient evidence ($S_{max} < 0.65$) with zero LLM reasoning calls, quarantined context delimiters, provider-neutral reasoning dispatch (`policy_reasoning`), structured output validation, anti-fabrication citation provenance enforcement, evidence-bounded confidence calibration, and savepoint-isolated caching.

---

## 2. Architectural Responsibilities & 13-Step Execution Pipeline

`PolicyRAGService` orchestrates the complete grounded Q&A workflow:

```
┌────────────────────────────────────────────────────────┐
│               User Chat Question Request               │
│          (query, company_id, category, doc_id)         │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                    PolicyRAGService                    │
│        (app/services/policy_rag/service.py)            │
├────────────────────────────────────────────────────────┤
│ 1. Normalize Query (TextCleaner, 1-1000 chars)         │
│ 2. PromptGuard Scan (Fail-closed on prompt injection)  │
│ 3. Compute Deterministic SHA-256 Tenant Cache Key      │
│ 4. AICacheRepository Lookup:                           │
│    - If HIT: Return cached answer (0 calls, 0 tokens)  │
│ 5. On Miss: PolicyRetrievalEngine.retrieve_context()   │
│ 6. Evaluate Evidence Cutoff:                           │
│    - If zero chunks or S_max < 0.65:                   │
│      Return Deterministic Safe Refusal (0 LLM calls,   │
│      zero refusal cache pollution)                     │
│ 7. Format Context with [UNTRUSTED DATA] Delimiters     │
│ 8. Call AIEngine.execute_task("policy_reasoning")      │
│ 9. Single-Flight Concurrency Lock                      │
│ 10. AIStructuredValidator (PolicyReasoningOutput)      │
│ 11. CitationEngine.validate_citation_provenance()      │
│     (Prunes ungrounded/forged citations)               │
│ 12. Calibrate Confidence: C_final = min(C_model, S_max)│
│ 13. Persist Grounded Output in AICache & AIHistory     │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                   PolicyChatResponse                   │
│ (answer, citations, confidence, refusal_reason, tokens)│
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Service Implementation:** `app/services/policy_rag/service.py` (`PolicyRAGService`).
- **Data Contracts:** `app/services/policy_rag/contracts.py` (`RefusalReason`, `PolicyChatRequest`, `PolicyChatCitation`, `PolicyChatResponse`).
- **Domain Exceptions:** `app/services/policy_rag/errors.py` (`PolicyRAGServiceError`, `MalformedPolicyResponseError`, `FabricatedCitationError`).
- **Package Exports:** Centralized in `app/services/policy_rag/__init__.py`.

---

## 3. Strict Deterministic Safe Refusal Policy

To eliminate hallucinations and conserve API costs, `PolicyRAGService` enforces a strict refusal protocol:

1. **Deterministic Threshold Check:**
   - If vector search yields zero chunks or the top chunk similarity falls below the cutoff threshold ($S_{max} < 0.65$), the service **aborts before calling any LLM model**.
2. **Safe Refusal Response:**
   - Returns a standardized advisory refusal:
     > *"This information was not found in the uploaded HR policies. Please contact HR directly for assistance."*
   - Returns `refusal_reason=RefusalReason.INSUFFICIENT_EVIDENCE`.
   - Returns `confidence=0.0` and empty citation list.
   - Consumes **0 LLM reasoning tokens** and **$0 API cost**.
3. **No Refusal Cache Pollution:**
   - Refusal responses are explicitly barred from being written to `AICacheRepository`, ensuring that once HR uploads the relevant policy document, subsequent queries immediately retrieve and answer from the new policy context.

---

## 4. Citation Provenance & Evidence-Bounded Confidence

1. **Anti-Fabrication Citation Enforcement:**
   - The model is required to return cited chunk UUIDs within structured output.
   - `CitationEngine.validate_citation_provenance()` verifies every cited ID against the set of chunks physically retrieved in step 5.
   - Ungrounded or forged citations are automatically pruned from the response, and high-discrepancy hallucinations trigger human review flags.
2. **Evidence-Bounded Confidence Calibration:**
   - LLM self-reported confidence ($C_{model}$) can hallucinate high certainty on weak context.
   - `PolicyRAGService` enforces mathematical bounding:
     $$C_{final} = \min(C_{model}, S_{max})$$
   - An answer generated from evidence with similarity $0.72$ can never report confidence greater than $0.72$, ensuring trustworthy calibration.

---

## 5. Model Routing & AI Infrastructure Integration

- **Model Assignment:** Dispatches to logical task alias `policy_reasoning`, mapped via `ModelRouter` to the Large Reasoning model role (`openai/gpt-oss-20b`).
- **Embedding Assignment:** Query vector generation routes to the Embedding role (`nvidia/nemotron-3-embed-1b`, 2048 dimensions).
- **Single-Flight Deduplication:** Leverages `app/services/ai/single_flight.py` to collapse identical concurrent requests into a single in-flight provider invocation.
- **Provider Decoupling:** The service imports zero vendor SDKs (`openai`, `anthropic`, `nvidia`), depending strictly on `AIEngine`.

---

## 6. Verification Evidence & Test Results

Subphase 4.5 is verified by `tests/test_phase4_5_service.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase4_5_service.py -v
```

**Results:**
- Tests Executed: **30 passed** (100% success)
- Execution Duration: ~1.10 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_cache_hit_prevents_retrieval_and_reasoning`| Confirms cache hit skips embedding & LLM calls | ✅ PASS |
| `test_cache_key_deterministic_tenant_isolation` | Validates tenant-scoped SHA-256 cache key | ✅ PASS |
| `test_insufficient_evidence_causes_safe_refusal`| Confirms $S_{max} < 0.65$ triggers refusal with 0 LLM calls | ✅ PASS |
| `test_no_evidence_causes_zero_reasoning_calls` | Validates empty retrieval causes zero reasoning calls | ✅ PASS |
| `test_invalid_and_refusal_never_cached` | Confirms refusals are excluded from AICache | ✅ PASS |
| `test_cache_miss_permits_exactly_one_call` | Confirms uncached request calls LLM exactly once | ✅ PASS |
| `test_caller_injected_vector_bypasses_embedding`| Validates precomputed vector skips embedding call | ✅ PASS |
| `test_prompt_injection_query_rejected` | Confirms prompt injection triggers fail-closed audit | ✅ PASS |
| `test_malicious_retrieved_context_quarantined` | Validates `[UNTRUSTED DATA]` quarantine isolation | ✅ PASS |
| `test_structured_output_validation_success` | Validates PolicyReasoningOutput schema compliance | ✅ PASS |
| `test_fabricated_citation_pruned` | Validates pruning of hallucinated citation chunk IDs | ✅ PASS |
| `test_confidence_calibration_evidence_bounding`| Confirms $C_{final} = \min(C_{model}, S_{max})$ | ✅ PASS |
| `test_zero_provider_sdk_imports` | Validates complete provider decoupling in service code | ✅ PASS |
| `test_tenant_a_cannot_access_tenant_b_evidence`| Confirms tenant isolation prevents cross-tenant access | ✅ PASS |

All 30 service unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 4.5 Certification:** Complete, verified, and foundational to grounded policy chatbot Q&A.
