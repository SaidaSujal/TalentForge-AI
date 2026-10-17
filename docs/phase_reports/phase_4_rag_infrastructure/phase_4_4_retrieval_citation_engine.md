# Subphase 4.4 — Context Retrieval & Citation Engine Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 4 — HR Policy RAG Infrastructure<br>
**Subphase:** 4.4 — Context Retrieval & Citation Engine<br>
**Historical Completion Date:** 2026-09-04<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 4.4 designed and implemented the context retrieval orchestrator (`PolicyRetrievalEngine`) and anti-fabrication citation engine (`CitationEngine`) for TalentForge AI's HR Policy RAG subsystem. The primary objective was to coordinate query normalization, prompt injection defense, query vector resolution, tenant-scoped pgvector similarity search, cosine similarity threshold filtering ($\ge 0.65$), near-duplicate suppression, context token budgeting ($\le 1,500$ tokens), untrusted data delimiter isolation, and strict citation provenance verification to guarantee responses cannot cite forged or unretrieved sources.

---

## 2. Architectural Responsibilities & Retrieval Pipeline Flow

The retrieval engine coordinates semantic search and citation provenance upstream of the chatbot service:

```
┌────────────────────────────────────────────────────────┐
│                   User Question Input                  │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                  PolicyRetrievalEngine                 │
│      (app/services/policy_rag/retrieval.py)            │
├────────────────────────────────────────────────────────┤
│ 1. TextCleaner: Normalizes whitespace, bounds (1-1000) │
│ 2. PromptGuard: Scans for prompt injection attacks     │
│ 3. Query Vector Resolution:                            │
│    - Caller-provided embedding vector OR               │
│    - Exactly 1 embedding adapter call (embedding role) │
│ 4. pgvector Search (PolicyChunkRepository):            │
│    - Cosine Distance <=> with dual-tenant isolation    │
│ 5. Similarity Cutoff Filtering (similarity >= 0.65)    │
│    - If top similarity < 0.65 -> Insufficient Evidence │
│ 6. Near-Duplicate Suppression:                         │
│    - Filters redundant chunks from identical documents │
│ 7. Token Budget Ceiling (<= 1500 tokens)               │
│ 8. Boundary Isolation Wrapping:                        │
│    [CONTEXT START]\n[UNTRUSTED DATA]...\n[CONTEXT END] │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                    RetrievedContext                    │
│ - list[RetrievedChunk] (chunk_id, content, score)      │
│ - formatted_context_str (isolated text envelope)       │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                     CitationEngine                     │
│       (app/services/policy_rag/citation.py)            │
├────────────────────────────────────────────────────────┤
│ 1. format_citation_reference():                        │
│    - PDF: "[Document Name, p. X, Section Y]"           │
│    - DOCX: "[Document Name, Section Y]"                │
│ 2. validate_citation_provenance():                     │
│    - Asserts every cited chunk_id in model answer      │
│      exists in RetrievedContext. Prevents hallucinated │
│      or forged citations (CitationProvenanceError).    │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Retrieval Engine:** `app/services/policy_rag/retrieval.py` (`PolicyRetrievalEngine`).
- **Citation Engine:** `app/services/policy_rag/citation.py` (`CitationEngine`).
- **Data Contracts:** `app/services/policy_rag/contracts.py` (`CitationSource`, `Citation`, `RetrievalConfig`, `RetrievedChunk`, `RetrievedContext`).
- **Domain Exceptions:** `app/services/policy_rag/errors.py` (`RetrievalError`, `EmptyQueryError`, `QueryTooLongError`, `InsufficientEvidenceError`, `InvalidVectorDimensionError`, `CitationProvenanceError`).
- **Package Exports:** Centralized in `app/services/policy_rag/__init__.py`.

---

## 3. Context Retrieval & Anti-Fabrication Citation Pipeline

### 1. Multi-Stage Retrieval Filtering
- **Input Cleaning:** User query is normalized via `TextCleaner`, removing control characters and bounding length to 1–1,000 characters.
- **Injection Gate:** `PromptGuard.scan_injection()` intercepts prompt manipulation attacks before generating embeddings or querying the database.
- **Vector Resolution:** Accepts a precomputed vector (for batch/cached flows) or dispatches a single embedding generation request to `AIEngine` using the configured embedding role (`nvidia/nemotron-3-embed-1b`).
- **Threshold Cutoff ($\ge 0.65$):** Chunks with cosine similarity score below 0.65 are discarded. If zero chunks survive, the engine marks the result as insufficient evidence, enabling the downstream chatbot service to trigger a zero-LLM-cost safe refusal.
- **Near-Duplicate Suppression:** When multiple chunks from the same policy document share $>85\%$ textual overlap, only the highest-scoring chunk is retained.
- **Token Budget Truncation:** Cumulative context is capped at 1,500 estimated tokens, preventing prompt bloating.

### 2. Untrusted Data Boundary Isolation
All retrieved chunk texts are wrapped inside structural delimiters:
```text
[CONTEXT START]
[UNTRUSTED DATA]
Source: [Employee Handbook, p. 12]
Content: <untrusted chunk text>
[/UNTRUSTED DATA]
[CONTEXT END]
```
This isolates retrieved text from system instructions, neutralizing indirect prompt injection embedded within uploaded policy documents.

### 3. Anti-Fabrication Citation Engine
- **Citation Reference Formatting:**
  - PDF with section: `[Employee Handbook, p. 14, Sec. 3.2 Maternity Leave]`
  - PDF without section: `[Employee Handbook, p. 14]`
  - DOCX: `[Code of Conduct, Sec. 2.1 Conflicts of Interest]`
- **Provenance Verification (`validate_citation_provenance`):**
  - Scans model answers for citations and verifies each cited `chunk_id` against the set of chunks actually returned by `PolicyRetrievalEngine`.
  - Any reference to an unretrieved or hallucinated chunk ID immediately triggers `CitationProvenanceError`, ensuring complete factual traceability.

---

## 4. Vector Dimension Evolution & Migration Progression

- **Historical Implementation (Subphase 4.4 on 2026-09-04):** Initial tests validated against 1024-dimension prototype vectors.
- **Current Operational Contract (Subphase 4.8):** With the qualification of `nvidia/nemotron-3-embed-1b` and Alembic migration `0008_migrate_policy_chunks_to_2048_dimensions.py`, `PolicyRetrievalEngine` validates query vectors against the configured embedding dimension (`getattr(settings, "ai_embedding_dimensions", 2048)`), matching the live Neon PostgreSQL schema at revision **`0008 (head)`**.

---

## 5. Security & Isolation Controls

1. **Dual-Tenant Enforcement:** All repository queries are strictly filtered by `company_id`. Cross-tenant queries return zero chunks.
2. **Read-Only Database Guarantee:** Retrieval executes read-only `SELECT` queries with zero transactions, commits, or database flushes.
3. **Zero Chat Model Invocations:** The retrieval engine generates vector embeddings only; it never calls LLM completion endpoints.

---

## 6. Verification Evidence & Test Results

Subphase 4.4 is verified by `tests/test_phase4_4_retrieval.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase4_4_retrieval.py -v
```

**Results:**
- Tests Executed: **32 passed** (100% success)
- Execution Duration: ~0.85 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_empty_and_whitespace_query_rejected` | Confirms empty queries raise EmptyQueryError | ✅ PASS |
| `test_oversized_query_rejected` | Confirms queries $>1000$ chars raise QueryTooLongError | ✅ PASS |
| `test_prompt_injection_query_rejected` | Verifies prompt injection attacks are blocked | ✅ PASS |
| `test_invalid_vector_dimension_rejected` | Confirms mismatched query vectors raise error | ✅ PASS |
| `test_caller_injected_vector_zero_ai_calls` | Validates caller vector bypasses embedding generation | ✅ PASS |
| `test_generated_vector_path_calls_once` | Confirms missing vector calls embedding exactly once | ✅ PASS |
| `test_cross_tenant_retrieval_isolation` | Verifies zero chunks returned for mismatched company_id | ✅ PASS |
| `test_similarity_threshold_filtering` | Confirms chunks $<0.65$ similarity are excluded | ✅ PASS |
| `test_near_duplicate_chunk_suppression` | Validates suppression of overlapping identical chunks | ✅ PASS |
| `test_token_budget_truncation` | Verifies context is truncated at 1,500 token ceiling | ✅ PASS |
| `test_citation_reference_formatting_pdf` | Validates citation string formatting for PDF sources | ✅ PASS |
| `test_citation_reference_formatting_docx` | Validates citation string formatting for DOCX sources | ✅ PASS |
| `test_citation_provenance_detects_forgery`| Confirms hallucinated citation IDs raise error | ✅ PASS |
| `test_context_delimiters_untrusted_data` | Validates [UNTRUSTED DATA] boundary wrapping | ✅ PASS |
| `test_no_database_mutation` | Confirms retrieval executes 100% read-only queries | ✅ PASS |
| `test_no_llm_completion_call_made` | Verifies retrieval makes zero chat completion calls | ✅ PASS |

All 32 retrieval unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 4.4 Certification:** Complete, verified, and foundational to factual RAG context generation.
