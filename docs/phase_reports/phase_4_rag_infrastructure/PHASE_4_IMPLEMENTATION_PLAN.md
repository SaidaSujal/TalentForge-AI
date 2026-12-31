# Phase 4 Development Plan: HR Policy RAG Infrastructure

```text
Status: COMPLETE — FOUR DISTINCT MODELS CONFIGURED & 2048-DIM MIGRATION APPLIED
Current Phase: Phase 4 — RAG Infrastructure (Subphases 4.1–4.8 Complete)
Implementation State: Complete (631/631 Tests Passing)
Source of Truth: Yes
```

## Document Control

| Parameter | Value |
|---|---|
| **Project Name** | TalentForge AI |
| **Phase Name** | Phase 4 — RAG Infrastructure |
| **Approval Status** | COMPLETE — RELEASE BLOCKER RESOLVED & LIVE VALIDATED |
| **Plan Version** | 1.1 |
| **Target Architecture** | FastAPI · SQLAlchemy 2.x · Neon PostgreSQL (pgvector 2048) · Multi-Provider (`meta/llama-3.2-11b-vision-instruct`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`, `nvidia/nemotron-3-embed-1b`) |
| **Rule** | Any changes or deviations from the architecture or plan require explicit user approval. |

---

## Mandatory Task-Start Rule

> [!IMPORTANT]
> **Before every Phase 4 planning, implementation, debugging, testing, audit, or documentation task, Antigravity must first read:**
> 1. [AGENT.md](file:///Users/sujal/TalentForge%20AI/AGENT.md)
> 2. [PRD.md](file:///Users/sujal/TalentForge%20AI/PRD.md)
> 3. [PROJECT.md](file:///Users/sujal/TalentForge%20AI/PROJECT.md)
> 4. [README.md](file:///Users/sujal/TalentForge%20AI/README.md)
> 5. All specification files under `docs/` (especially [07_RAG_ARCHITECTURE.md](file:///Users/sujal/TalentForge%20AI/docs/07_RAG_ARCHITECTURE.md) and [08_AI_MODEL_ROUTING.md](file:///Users/sujal/TalentForge%20AI/docs/08_AI_MODEL_ROUTING.md))
> 6. [14_ROADMAP.md](file:///Users/sujal/TalentForge%20AI/docs/14_ROADMAP.md)
> 7. All completed Phase 1, Phase 2, and Phase 3 validation reports
> 8. [PHASE_4_IMPLEMENTATION_PLAN.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_4_rag_infrastructure/PHASE_4_IMPLEMENTATION_PLAN.md)
> 9. [ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md) (Mandatory execution workflow for all subphases)
> 10. Current relevant source code and database models (`PolicyDocument`, `PolicyChunk`, `TenantRepository`, `AIEngine`, `ModelRouter`)

---

## Goal Description

Build the enterprise-grade **Retrieval-Augmented Generation (RAG) Infrastructure** for HR Policy Q&A in **TalentForge AI**.

The RAG system enables HR administrators and employees to upload HR policy documents (PDF, DOCX), process and segment text into semantic chunks, generate 2048-dimensional dense vector embeddings (`nvidia/nemotron-3-embed-1b`), store and search vectors via PostgreSQL `pgvector`, retrieve top relevant context, enforce tenant isolation (`company_id`), generate grounded chatbot answers with precise citations, and safely refuse questions when retrieved policy context is insufficient.

---

## User Review & Architecture Guarantees

> [!IMPORTANT]
> **Database Schema & 2048-Dimension Contract:**
> Alembic migration `0008_migrate_policy_chunks_to_2048_dimensions.py` upgrades `policy_chunks.embedding` to `Vector(2048)` with `halfvec(2048)` HNSW cosine index `ix_policy_chunks_embedding_hnsw`. Live Neon PostgreSQL database is verified at revision `0008 (head)` with 2048-dimension vector indexing.

> [!IMPORTANT]
> **Strict AI Cost Minimization & Safe Refusal Policy:**
> 1. **SQL/Local Filtering First:** Duplicate files are detected via SHA-256 hashes without calling any AI model.
> 2. **Embedding On-Demand:** Embeddings are generated only upon initial upload or explicit document update—never re-embedded on unchanged files or system boot.
> 3. **Query Caching:** Repeatable questions are cached per tenant using deterministic prompt hashing in `ai_cache` (returning cached answers in <10ms with $0 provider cost).
> 4. **Safe Refusal Without LLM Call:** If vector search returns zero chunks or top chunk similarity falls below the cutoff threshold (0.65), the system executes a **Deterministic Safe Refusal** ("This information was not found in the uploaded policies. Please contact HR directly.") **WITHOUT calling the LLM API**, saving 100% of LLM provider costs and tokens while logging the question for HR review.

> [!WARNING]
> **Provider Flexibility Guarantee:**
> Phase 4 feature modules, repositories, and routes contain **ZERO direct references** to provider-specific SDKs, concrete model IDs, API keys, or provider endpoints. All AI interactions resolve task aliases (`policy_reasoning`, `embedding`) through `AIEngine` and `ModelRouter`. Future provider swaps (NVIDIA $\rightarrow$ OpenAI $\rightarrow$ Gemini $\rightarrow$ Azure $\rightarrow$ Groq $\rightarrow$ Ollama) require only `.env` and adapter updates—zero feature code changes.

> [!WARNING]
> **File Handling & Temporary Storage Safety:**
> Uploaded PDF and DOCX files are validated (MIME check, magic bytes, extension check, 10MB limit), assigned UUID-randomized temporary filenames, parsed into clean text, and **immediately deleted from the disk**. Raw binaries are NEVER stored permanently.

---

## Architecture Compliance & Layering

All Phase 4 subphases strictly follow the mandated enterprise architectural patterns:

```text
Request / HTTP Route
       │
       ▼
Thin Route Controller (app/routes/policy_rag.py) — Thin (10–15 lines max)
       │
       ▼
PolicyRAGService (app/services/policy_rag/service.py) — Business Logic & Orchestration
       │
       ├──► 1. DocumentParser & PolicyChunker (PyPDF2, python-docx, text cleaning)
       ├──► 2. PolicyDocumentRepository & PolicyChunkRepository (pgvector cosine search)
       │
       ▼
AIEngine Orchestrator (app/services/ai/orchestrator.py)
       │
       ├──► PromptGuard (Scans input query & retrieved text for injection)
       ├──► AICacheRepository (Tenant-scoped SHA-256 query cache)
       ├──► ModelRouter (Routes task_type="embedding" -> nvidia/nemotron-3-embed-1b, "policy_reasoning" -> openai/gpt-oss-20b)
       ├──► ModelProviderRegistry -> AIClientFactory -> BaseAIClient (Generates 2048-dim vectors & LLM completions)
       ├──► AIStructuredValidator (Validates & repairs JSON responses)
       └──► AIHistoryRepository (Logs telemetry, tokens, costs, latency, citations)
```

---

## Reusable Components from Phase 2 & Phase 3

Phase 4 reuses existing, validated architecture without duplicating code:

| Component | Layer | Location | Phase 4 Reuse Purpose |
|---|---|---|---|
| `PolicyDocument` | DB Model | `app/db/models/policy_document.py` | Document metadata, upload status, hashes, chunk counts |
| `PolicyChunk` | DB Model | `app/db/models/policy_chunk.py` | Text chunks, page numbers, section titles, 2048-dim `Vector` column |
| `TenantRepository` | Repository | `app/db/repositories/base.py` | Base class for tenant isolation via `company_id` & soft deletes |
| `handle_db_errors` | DB Core | `app/db/repositories/base.py` | Exception translation for DB constraint violations |
| `AIEngine` | AI Orchestrator | `app/services/ai/orchestrator.py` | Central entrypoint for embedding generation, caching, LLM execution, history |
| `ModelRouter` | AI Routing | `app/services/ai/model_router.py` | Resolves `task_type="policy_reasoning"` $\rightarrow$ `ModelAlias.LARGE` and `task_type="embedding"` $\rightarrow$ `ModelAlias.EMBEDDING` |
| `BaseAIClient` | AI Adapter | `app/services/ai/adapters/base.py` | Standard interface for `generate_embeddings()` and `generate_completion()` |
| `PromptGuard` | AI Security | `app/services/ai/prompts/guard.py` | Scans query and document text for prompt injection keywords |
| `PromptTemplate` | AI Prompts | `app/services/ai/prompts/templates.py` | Manages RAG system prompts and context delimiters |
| `TextCleaner` | Preprocessing | `app/services/ai/preprocessing/cleaner.py` | Sanitizes null bytes, control characters, and excess whitespace |
| `AIStructuredValidator` | Validation | `app/services/ai/validation/structured.py` | Validates LLM JSON output against Pydantic schemas |
| `Settings` | Core Config | `app/core/config.py` | Centralized config for embedding models, chunk size, max upload size |

---

## Proposed Subphase Breakdown & Master Roadmap

Phase 4 is partitioned into 7 bounded, sequential subphases:

```mermaid
graph TD
    S41[Subphase 4.1: Document Parser & Ingestion Engine] --> S42[Subphase 4.2: Semantic Chunking Engine & Tokenization Pipeline]
    S42 --> S43[Subphase 4.3: Policy Repositories & pgvector Search Engine]
    S43 --> S44[Subphase 4.4: Context Retrieval & Citation Engine]
    S44 --> S45[Subphase 4.5: Grounded Policy Chatbot Service & AIEngine Integration]
    S45 --> S46[Subphase 4.6: Policy RAG API Routes & Multi-Tenant Controller]
    S46 --> S47[Subphase 4.7: Full Phase 4 Validation, Security Audit & Final Report]
```

---

### [Subphase 4.1] Document Parser & Ingestion Engine

- **Objective:** Build robust, safe document text extraction for uploaded PDF and DOCX files.
- **Scope:**
  - Validate MIME types (`application/pdf`, `application/vnd.openxmlformats-officedocument.wordprocessingml.document`), magic bytes, extension, and file size ($\le 10$ MB).
  - Generate randomized UUID temporary storage path and compute SHA-256 binary hash.
  - Parse PDFs with `PyPDF2` and DOCX with `python-docx`, extracting clean text with page number references.
  - Delete temporary files immediately after parsing.
- **Files Expected to Change:**
  - `[NEW]` [contracts.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/contracts.py)
  - `[NEW]` [parser.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/parser.py)
  - `[NEW]` [test_phase4_1_parser.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_1_parser.py)
- **Reused Components:** `TextCleaner` (`app/services/ai/preprocessing/cleaner.py`), `Settings` (`app/core/config.py`), `app/core/errors.py`.
- **New Components:** `DocumentParser` base class, `PDFParser`, `DOCXParser`, `ExtractedDocument` payload object.
- **Security Considerations:** File size checks, extension/MIME verification, UUID path sanitization to prevent path traversal, immediate binary deletion.
- **Multi-Tenant Considerations:** Document hashes checked within tenant boundary (`company_id`) to block duplicate uploads per tenant.
- **AI-Saving Strategy:** Pure Python local processing. 0 AI calls made during parsing.
- **Testing Strategy:** Unit tests with mock/sample PDF and DOCX streams, corrupt file handling, oversized file rejection, invalid MIME type rejection, text extraction accuracy.
- **Expected Deliverables:** `parser.py` module with complete extraction capabilities and unit test suite passing 100%.
- **Completion Criteria:** All test cases pass for PDF and DOCX parsing, text cleaning, duplicate detection hash generation, and file cleanup.
- **Dependencies:** `PyPDF2`, `python-docx`.
- **Risks:** Complex PDF layouts or image-only PDFs (handled via clean exception handling returning user-friendly error if unparseable).

---

### [Subphase 4.2] Semantic Chunking Engine & Tokenization Pipeline

- **Objective:** Segment document text into optimal semantic chunks with metadata for RAG retrieval.
- **Scope:**
  - Split document text into bounded chunks (500–800 characters, 80–120 overlap).
  - Detect section headers/titles and associate with chunk metadata.
  - Track origin page numbers per chunk for exact citations.
  - Compute word/token count approximations per chunk.
- **Files Expected to Change:**
  - `[NEW]` [chunker.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/chunker.py)
  - `[NEW]` [schemas.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/schemas.py)
  - `[NEW]` [test_phase4_2_chunker.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_2_chunker.py)
- **Reused Components:** `TextCleaner` (`app/services/ai/preprocessing/cleaner.py`), `Settings` (`app/core/config.py`).
- **New Components:** `PolicyChunker` class, `ChunkPayload` Pydantic model.
- **Security Considerations:** Strip potential control characters and prompt injection delimiters during chunk creation.
- **Multi-Tenant Considerations:** Chunks created with target `company_id` and `document_id`.
- **AI-Saving Strategy:** 100% local rule-based text segmentation. 0 AI provider calls.
- **Testing Strategy:** Test edge cases (short documents < 500 chars, long policies > 50,000 chars, overlap boundaries, page number mapping, header detection).
- **Expected Deliverables:** Deterministic `PolicyChunker` engine and comprehensive unit tests.
- **Completion Criteria:** Verified chunk size constraints (500-800 chars), overlap accuracy (80-120 chars), page number preservation.
- **Dependencies:** Subphase 4.1.
- **Risks:** Text boundary splitting mid-sentence (mitigated by sentence-boundary aware splitting logic).

---

### [Subphase 4.3] Policy Repositories & pgvector Search Engine — COMPLETED ✅

- **Status:** ✅ COMPLETED & FULLY VERIFIED (2026-08-28)
- **Canonical Report:** [docs/phase_reports/phase_4_rag_infrastructure/phase_4_3_pgvector_search_repository.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_4_rag_infrastructure/phase_4_3_pgvector_search_repository.md)
- **Objective:** Implement asynchronous, tenant-isolated SQLAlchemy 2.x repositories for `PolicyDocument` metadata management and `PolicyChunk` pgvector similarity search, establishing deterministic persistence and vector retrieval for Subphase 4.4.
- **Implemented Scope:**
  - `PolicyDocumentRepository` ([app/db/repositories/policy.py](file:///Users/sujal/TalentForge%20AI/app/db/repositories/policy.py)): Tenant-scoped document CRUD, hash lookup/deduplication (`get_by_hash`), name lookup (`get_by_name`), eager chunk loading (`get_with_chunks`), status transitions (`UPLOADED` $\rightarrow$ `INDEXED` / `FAILED` / `ARCHIVED`), and atomic cascade soft-deletion (`delete`).
  - `PolicyChunkRepository` ([app/db/repositories/policy.py](file:///Users/sujal/TalentForge%20AI/app/db/repositories/policy.py)): Bulk chunk creation with strict 1024-dimension float validation (`bulk_create_chunks`), ordered chunk retrieval by document (`get_chunks_by_document`), and pgvector cosine similarity search (`search_similar_chunks`) with dual-tenant isolation, threshold cutoff, bounded top-$k$ ($1 \le k \le 50$), category filtering, and deterministic tie-breaking.
  - Package exports in [app/db/repositories/__init__.py](file:///Users/sujal/TalentForge%20AI/app/db/repositories/__init__.py).
  - Test suite in [tests/test_phase4_3_repositories.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_3_repositories.py) (27 tests, 100% pass rate).
- **Verification Evidence:**
  - Targeted tests: 27 passed (0.70s)
  - Cumulative Phase 4 regression: 73 passed (1.67s)
  - Full project regression: 347 passed (100%)
  - Static Quality Gates: Ruff (0 errors), Black (0 diffs), isort (0 diffs), compileall (0 errors)
  - Alembic Head: 0007 (head) — 0 migrations created
  - 8 Senior Engineering Audits: All 8 views PASSED
- **Zero Future Subphase Creep:** Subphases 4.4, 4.5, 4.6, 4.7 remain strictly pending.

---

### [Subphase 4.4] Context Retrieval & Citation Engine

- **Status:** ✅ COMPLETED (2026-09-04)
- **Canonical Report:** [docs/phase_reports/phase_4_rag_infrastructure/phase_4_4_retrieval_citation_engine.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_4_rag_infrastructure/phase_4_4_retrieval_citation_engine.md)
- **Objective:** Build deterministic, tenant-isolated context retrieval orchestration, similarity threshold filtering, context token budgeting, and anti-fabrication citation mapping logic.
- **Implemented Scope:**
  - `PolicyRetrievalEngine` ([app/services/policy_rag/retrieval.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/retrieval.py)): Full retrieval pipeline from query normalization and PromptGuard scan to query vector resolution, pgvector search via `PolicyChunkRepository.search_similar_chunks`, similarity filtering ($\ge 0.65$), near-duplicate suppression, token budgeting ($\le 1500$ tokens), and immutable `RetrievedContext` assembly.
  - `CitationEngine` ([app/services/policy_rag/citation.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/citation.py)): Deterministic citation references for PDF (page + section / page only), DOCX (section), and fallback chunks with strict anti-fabrication provenance validation.
  - Immutable Contracts & Errors ([app/services/policy_rag/contracts.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/contracts.py), [app/services/policy_rag/errors.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/errors.py)): `CitationSource`, `Citation`, `RetrievalConfig`, `RetrievedChunk`, `RetrievedContext` with Pydantic v2 `extra="forbid"`, `frozen=True`, and `repr=False` privacy redaction.
  - Package exports in [app/services/policy_rag/__init__.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/__init__.py).
  - Test suite in [tests/test_phase4_4_retrieval.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_4_retrieval.py) (32 tests, 100% pass rate).
- **Security & Tenant Invariants:**
  - Strict tenant isolation: `company_id` enforced at both query and database boundary; cross-tenant access impossible.
  - Prompt injection defense: Fail-closed query scanning (`PromptGuard.scan_injection`) and `[UNTRUSTED DATA]` context boundaries.
  - Query vector validation: Strict 1024-dimension float checks with NaN/Inf rejection.
  - Read-only execution: Zero database mutations, commits, or flushes.
  - Zero LLM calls: No completion models invoked; caller-provided vectors make 0 embedding calls; missing vectors make exactly 1 embedding call via generic adapter boundary.
- **Verification Evidence:**
  - Targeted tests: 32 passed (1.39s)
  - Cumulative Phase 4 regression: 105 passed (1.80s)
  - Dynamic previous-phase regression: 274 passed (19.36s)
  - Full project regression: 379 passed (20.32s, 100%)
  - Static Quality Gates: Ruff (0 errors), Black (0 diffs), isort (0 diffs), compileall (0 errors)
  - Alembic Head: `0007 (head)` — 0 migrations created, 0 schema changes
  - 8 Senior Engineering Audits: All 8 views PASSED
- **Zero Future Subphase Creep:** Subphases 4.5, 4.6, 4.7 remain strictly deferred and pending.

---

### [Subphase 4.5] Grounded Policy Chatbot Service & AIEngine Integration

- **Status:** ✅ COMPLETED (2026-09-08)
- **Canonical Report:** [docs/phase_reports/phase_4_rag_infrastructure/phase_4_5_policy_chatbot_service.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_4_rag_infrastructure/phase_4_5_policy_chatbot_service.md)
- **Objective:** Build thin, tenant-isolated `PolicyRAGService` orchestrator integrating `PolicyRetrievalEngine`, `AIEngine`, caching, PromptGuard, safe refusal, structured-output validation, citation provenance verification, and evidence-bounded confidence calibration.
- **Implemented Scope:**
  - `PolicyRAGService` ([app/services/policy_rag/service.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/service.py)): 13-step deterministic orchestration pipeline with cache-first lookup, input normalization/sanitization, prompt injection check, local safe refusal (0 LLM calls on empty/weak evidence), bounded RAG prompt assembly with `[UNTRUSTED DATA]` quarantine, single reasoning model call via `policy_reasoning` task alias, Pydantic structured output validation, citation provenance security, evidence-bounded confidence calibration ($C_{final} = \min(C_{model}, S_{max})$), tenant-safe cache persistence, and telemetry recording.
  - Contracts & Errors ([app/services/policy_rag/contracts.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/contracts.py), [app/services/policy_rag/errors.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/errors.py)): Added `RefusalReason`, `PolicyChatRequest`, `PolicyChatCitation`, `PolicyChatResponse` with `repr=False` privacy redaction; `PolicyRAGServiceError`, `MalformedPolicyResponseError`, `FabricatedCitationError`.
  - Package exports in [app/services/policy_rag/__init__.py](file:///Users/sujal/TalentForge%20AI/app/services/policy_rag/__init__.py).
  - Test suite in [tests/test_phase4_5_service.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_5_service.py) (30 tests, 100% pass rate).
- **Security & Tenant Invariants:**
  - Cache-first tenant protection: SHA-256 cache key deterministically hashes `company_id`, normalized query, category, document_id, task alias, model ID, and prompt version; cache hit prevents retrieval, embedding, and reasoning LLM calls.
  - Safe refusal: 0 LLM calls, 0 retries, and refusal responses are never cached.
  - Evidence-bounded confidence: Model confidence never exceeds grounding evidence similarity score.
  - Citation security: Citations verified against physically retrieved chunk UUIDs via `CitationEngine`; fabricated citations pruned with HR review escalation.
  - Zero provider SDK imports: Feature code uses generic `AIEngine` and `ModelRouter` task alias `policy_reasoning`.
- **Verification Evidence:**
  - Targeted tests: 30 passed (1.73s)
  - Cumulative Phase 4 regression: 135 passed (2.23s)
  - Dynamic previous-phase regression: 274 passed (Phase 1: 30, Phase 2: 76, Phase 3: 168)
  - Full project regression: 409 passed (20.83s, 100%)
  - Static Quality Gates: Ruff (0 errors), Black (0 diffs), isort (0 diffs), compileall (0 errors)
  - Alembic Head: `0007 (head)` — 0 migrations created, 0 schema changes
  - 8 Senior Engineering Audits: All 8 views PASSED
- **Zero Future Subphase Creep:** Subphases 4.6 and 4.7 remain strictly deferred and pending.

---

### [Subphase 4.6] Policy RAG API Routes & Multi-Tenant Controller

- **Objective:** Create clean FastAPI HTTP endpoints for policy document management and RAG chatbot Q&A.
- **Scope:**
  - `POST /api/v1/policies/upload`: File upload, validation, parsing, chunking, embedding, DB persistence.
  - `GET /api/v1/policies`: List policy documents for tenant with status and chunk counts.
  - `GET /api/v1/policies/{document_id}`: Retrieve document metadata and chunk list.
  - `DELETE /api/v1/policies/{document_id}`: Soft delete policy document and orphan chunks.
  - `POST /api/v1/policies/chat`: Query policy chatbot, returning answer, citations, confidence, and review flag.
  - `GET /api/v1/policies/unanswered`: List unanswered policy questions flagged for HR review.
  - Enforce thin controller design (10–15 lines max per route handler), Pydantic request/response validation, rate limiting.
- **Files Expected to Change:**
  - `[NEW]` [policy_rag.py](file:///Users/sujal/TalentForge%20AI/app/routes/policy_rag.py)
  - `[MODIFY]` [main.py](file:///Users/sujal/TalentForge%20AI/app/main.py) (Register policy router)
  - `[NEW]` [test_phase4_6_routes.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_6_routes.py)
- **Reused Components:** `PolicyRAGService`, `DemoUser` dependency, rate limiter middleware, standard response envelopes (`SuccessResponse`, `ErrorResponse`).
- **New Components:** Policy RAG router endpoints in `app/routes/policy_rag.py`, Pydantic API request/response schemas in `app/schemas/policy_rag.py`.
- **Security Considerations:** Rate limiting (10 req/min for chat, 5 req/min for uploads), payload size validation, secure exception handling (zero leaked stack traces).
- **Multi-Tenant Considerations:** Router extracts tenant `company_id` from request context and passes to service methods.
- **AI-Saving Strategy:** HTTP 429 rate limiting prevents API abuse; caching served at route layer.
- **Testing Strategy:** FastAPI `TestClient` integration tests for upload, list, get, delete, chat, and unanswered endpoints. Rate limiting and error response validation.
- **Expected Deliverables:** Complete, registered `policy_rag` router with test suite.
- **Completion Criteria:** All 6 endpoints operational, passing HTTP integration tests, thin controller compliance verified.
- **Execution Evidence & Audit:**
  - Status: COMPLETED ✅ (2026-09-08)
  - Permanent Report: [phase_4_6_policy_rag_routes.md](phase_4_6_policy_rag_routes.md)
  - Tests: 36/36 passed in `tests/test_phase4_6_routes.py`, Cumulative Phase 4: 171/171 passed, Full Project: 445/445 passed.
  - Endpoints: 6 official routes (`POST /upload`, `GET /`, `GET /unanswered`, `GET /{id}`, `DELETE /{id}`, `POST /chat`).
  - Audits: 8-view senior audit PASSED, zero SQL/business logic in routes, 0 new DB migrations (head: `0007`).
- **Dependencies:** Subphase 4.5.
- **Risks:** Multi-part file upload form parsing errors (handled via standard FastAPI `UploadFile` and Pydantic validation).

---

### [Subphase 4.7] Full Phase 4 Validation, Security Audit & Final Report

- **Objective:** Execute full cumulative test suite, perform tenant isolation audit, security verification, and document Phase 4 completion.
- **Scope:**
  - Execute complete project test suite (Phase 1 + Phase 2 + Phase 3 + Phase 4).
  - Verify static quality (Ruff, Black, isort).
  - Perform security audit: Verify no hardcoded secrets, no raw stack trace leaks, prompt injection blocking.
  - Perform tenant isolation audit: Verify cross-tenant access to documents, chunks, or chat queries is strictly impossible.
  - Generate permanent documentation artifacts in `docs/phase_reports/phase_4_rag_infrastructure/`.
- **Files Expected to Change:**
  - `[NEW]` [test_phase4_7_full_validation.py](file:///Users/sujal/TalentForge%20AI/tests/test_phase4_7_full_validation.py)
  - `[NEW]` [phase_4_final_report.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_4_rag_infrastructure/phase_4_final_report.md)
  - `[MODIFY]` [README.md](file:///Users/sujal/TalentForge%20AI/docs/phase_reports/phase_4_rag_infrastructure/README.md)
  - `[MODIFY]` [14_ROADMAP.md](file:///Users/sujal/TalentForge%20AI/docs/14_ROADMAP.md)
- **Reused Components:** Entire cumulative test suite and validation scripts.
- **New Components:** Cumulative Phase 4 validation test suite and final completion report.
- **Security Considerations:** End-to-end security and privacy verification.
- **Multi-Tenant Considerations:** End-to-end multi-tenant isolation audit.
- **AI-Saving Strategy:** Verify dashboard KPI metric tracking for "API calls saved by cache".
- **Testing Strategy:** Run full pytest suite (`pytest -v`), check coverage and zero test failures.
- **Expected Deliverables:** Final validation report and updated roadmap status.
- **Completion Criteria:** 100% passing tests across all phases, clean static checks, zero open security bugs.
- **Dependencies:** Subphase 4.6.
- **Risks:** None.

---

## Complete File Modification Plan

```text
TalentForge-AI/
├── app/
│   ├── main.py                                   # [MODIFY] Register policy_rag router
│   ├── db/
│   │   ├── repositories/
│   │   │   ├── __init__.py                       # [MODIFY] Export policy repositories
│   │   │   └── policy.py                         # [NEW] PolicyDocumentRepository & PolicyChunkRepository
│   ├── schemas/
│   │   └── policy_rag.py                         # [NEW] Pydantic request/response schemas for RAG
│   ├── services/
│   │   ├── policy_rag/
│   │   │   ├── __init__.py                       # [MODIFY] Package exports
│   │   │   ├── contracts.py                      # [NEW] Document parser interface & data structures
│   │   │   ├── parser.py                         # [NEW] PDFParser & DOCXParser implementations
│   │   │   ├── chunker.py                        # [NEW] Semantic text chunker (500-800 chars)
│   │   │   ├── retrieval.py                      # [NEW] Context retrieval & threshold filter
│   │   │   ├── citation.py                       # [NEW] Citation format engine
│   │   │   ├── schemas.py                        # [NEW] Service-level data schemas
│   │   │   └── service.py                        # [NEW] PolicyRAGService orchestrator
│   ├── routes/
│   │   └── policy_rag.py                         # [NEW] FastAPI router endpoints for policy RAG
├── docs/
│   ├── 14_ROADMAP.md                             # [MODIFY] Update Phase 4 status post-completion
│   └── phase_reports/
│       └── phase_4_rag_infrastructure/
│           ├── README.md                         # [MODIFY] Dashboard & progress tracking
│           ├── PHASE_4_IMPLEMENTATION_PLAN.md    # [NEW] Master approved implementation plan
│           ├── phase_4_1_document_parser_ingestion.md
│           ├── phase_4_2_semantic_chunking_tokenization.md
│           ├── phase_4_3_pgvector_search_repository.md
│           ├── phase_4_4_retrieval_citation_engine.md
│           ├── phase_4_5_policy_chatbot_service.md
│           ├── phase_4_6_policy_rag_routes.md
│           └── phase_4_final_report.md           # [NEW] Final phase completion report
└── tests/
    ├── test_phase4_1_parser.py                   # [NEW] Parser unit tests
    ├── test_phase4_2_chunker.py                  # [NEW] Chunker unit tests
    ├── test_phase4_3_repositories.py             # [NEW] Policy repositories & pgvector search tests
    ├── test_phase4_4_retrieval.py                # [NEW] Context retrieval & citation tests
    ├── test_phase4_5_service.py                  # [NEW] Grounded chatbot service tests
    ├── test_phase4_6_routes.py                   # [NEW] API route integration tests
    └── test_phase4_7_full_validation.py         # [NEW] Cumulative Phase 4 test suite
```

---

## Phase Progress Dashboard & Permanent Report Filenames

| Subphase | Subphase Title | Permanent Report Filename | Expected Status |
| :---: | :--- | :--- | :---: |
| **4.1** | Document Parser & Ingestion Engine | `phase_4_1_document_parser_ingestion.md` | ✅ Complete |
| **4.2** | Semantic Chunking Engine & Tokenization Pipeline | `phase_4_2_semantic_chunking_tokenization.md` | ✅ Complete |
| **4.3** | Policy Repositories & pgvector Search Engine | `phase_4_3_pgvector_search_repository.md` | ✅ Complete |
| **4.4** | Context Retrieval & Citation Engine | `phase_4_4_retrieval_citation_engine.md` | ✅ Complete |
| **4.5** | Grounded Policy Chatbot Service & AIEngine Integration | `phase_4_5_policy_chatbot_service.md` | ✅ Complete |
| **4.6** | Policy RAG API Routes & Multi-Tenant Controller | `phase_4_6_policy_rag_routes.md` | ✅ Complete |
| **4.7** | Full Phase 4 Validation, Security Audit & Final Report | `phase_4_final_report.md` | ✅ Complete |
| **4.8** | Provider-Neutral Inference Interface & Swappability | `phase_4_8_provider_neutral_inference_interface.md` | ✅ Complete |

---

## Verification Plan

### Automated Tests
1. **Parser & Upload Validation Tests:** `pytest tests/test_phase4_1_parser.py -v`
2. **Chunking & Tokenizer Tests:** `pytest tests/test_phase4_2_chunker.py -v`
3. **Repository & Vector Search Tests:** `pytest tests/test_phase4_3_repositories.py -v`
4. **Retrieval & Citation Engine Tests:** `pytest tests/test_phase4_4_retrieval.py -v`
5. **Policy RAG Service & Refusal Tests:** `pytest tests/test_phase4_5_service.py -v`
6. **API Endpoint Route Tests:** `pytest tests/test_phase4_6_routes.py -v`
7. **Full Cumulative Validation Suite:** `pytest -v` (Executed all 274 Phase 1–3 + 357 Phase 4 tests = 631 total with 100% pass rate).
8. **Model-Swappability & Vector Contract Tests:** `pytest tests/test_phase4_model_swappability.py -v` (72 tests verifying operational model swappability, four distinct roles, retirement of EOL models, and reasoning fallback).
9. **Provider-Neutral Interface & Concurrency Tests:** `pytest tests/test_phase4_8_provider_neutral.py -v` (44 tests verifying canonical AI_* configuration precedence, timeout consolidation, deterministic provider swap feature invariance, single-flight deduplication, error normalization, and fail-closed validation).

### Manual & Security Verification
1. **Static Analysis & Linting:** `ruff check app tests`, `black --check app tests`, `isort --check app tests`, and `python -m compileall app tests`.
2. **Multi-Tenant Isolation Audit:** Verify queries with different `company_id` values return zero cross-tenant policy documents or vector chunks; verify tenant-scoped single-flight keys.
3. **Safe Refusal Verification:** Confirm out-of-domain questions return safe refusal response without triggering LLM provider API calls.
4. **Prompt Injection Resistance:** Verify injection attempts in policy text or query parameters are blocked by `PromptGuard`.
5. **Provider Swappability & Vector Dimension Audit:** Verified OpenAI-compatible adapters can be selected via configuration with zero feature-code rewrites; verified non-2048 embeddings fail closed against 2048-dim schema contract.

---

## Phase 4 Completion & Certification (Historical Subphase 4.8 Baseline — Superseded by Subphase 4.9 Below)
Phase 4 implementation, four distinct model roles, safe 2048-dimensional embedding migration, single-flight concurrency, and provider-neutral architecture are 100% complete and certified.

### Four Distinct Model Roles & Database Migration Certification:
- **Four Distinct Model IDs:**
  1. Small: `meta/llama-3.2-11b-vision-instruct` (simple HR chat, JDs, onboarding text, interview questions).
  2. Large: `openai/gpt-oss-20b` (resume analysis, policy reasoning, performance-review generation).
  3. Advanced: `nvidia/nemotron-3-super-120b-a12b` (complex workforce analysis, multi-step insights).
  4. Embeddings: `nvidia/nemotron-3-embed-1b` (2048-dim policy document chunk indexing and query retrieval).
- **Startup Enforcement:** Pydantic validator strictly rejects duplicate model IDs across roles at startup with `ValueError`.
- **Database Migration 0008:** Applied to live Neon PostgreSQL database (`0008 (head)`). Column altered to `Vector(2048)` with `halfvec(2048)` HNSW cosine index `ix_policy_chunks_embedding_hnsw`. Distance between identical 2048-dim vectors verified live at `0.0`.
- **Offline Software Verification:** 631/631 tests passing (100% green; 0 failures across all Phase 1–4 suites).
- **Static Quality Gates:** Ruff (0 errors), Black (127 files clean), isort (clean), compileall (0 errors), Alembic head `0008 (head)`, Git diff --check (0 errors).
- **Phase 5 Status:** Strictly NOT STARTED. Zero Git mutations performed.

Permanent Subphase 4.8 Report: [phase_4_8_provider_neutral_inference_interface.md](phase_4_8_provider_neutral_inference_interface.md).
Permanent Final Report: [phase_4_final_report.md](phase_4_final_report.md).

---

## Pre-Phase-5 Verification Gate & NVIDIA Model Recovery (Subphase 4.9 — 2026-11-27)

- **Status:** ✅ CERTIFIED COMPLETE (`VERDICT: PASS` across all 8 Senior Audit Views; Phase 5 remains NOT STARTED).
- **Offline Regression Suite:** `634 passed, 21 warnings in 27.20s` (`Phase 1`: `30`, `Phase 2`: `76`, `Phase 3`: `168`, `Phase 4`: `360`; 0 failed, 0 skipped; 0 external AI calls).
- **Static Quality Gates:** Ruff (`0` errors), Black (`136` files unchanged), isort (`0` diffs), compileall (`0` errors), `git diff --check -- app/ tests/ scripts/` (`0` errors).
- **Database & Vector Invariant:** `alembic heads` == `alembic current` == `0008 (head)`; PostgreSQL `policy_chunks.embedding` verified `vector(2048)` with `ix_policy_chunks_embedding_hnsw` (`halfvec(2048) halfvec_cosine_ops`).
- **Live NVIDIA NIM Recovery & Validation (`AI_MAX_RETRIES=0`, synthetic inputs, `[REDACTED]`):**
  - Confirmed HTTP `410 Gone` retirement on all 4 prior models (`meta/llama-3.2-11b-vision-instruct`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`, `nvidia/nemotron-3-embed-1b`) and marked them `DEPRECATED`/`BLOCKED` in both `MODEL_OPERATIONAL_REGISTRY` and `UNIFIED_MODEL_SPECS`.
  - Centrally upgraded to 4 verified `HTTP 200` `Free Endpoint: Available` replacements: `nvidia/nemotron-3.5-bolt-e4b` (Small), `nvidia/nemotron-3.5-lightning-30b-a3b` (Large), `nvidia/nemotron-3.5-super-vl-120b-a12b` (Advanced), `nvidia/nemotron-3.5-embed-1b` (2048-dim Embedding, frozen `Nemotron-3-Embed-1B` text vector space).
  - Passed `validate_live_nvidia_nim.py`, `validate_live_nvidia_cache.py` (`CACHE_HIT`, `0` calls), `validate_live_phase4_rag.py` (`3/3` calls, `0.7954` confidence, `0`-call cache hit), and `validate_live_release_gate.py --mode matrix_d` (`RELEASE GATE VALIDATED`).
- **Verified Defect Fixes:** `retrieval.py:317` (`dim_err.got`), `errors.py` sanitization on timeout/network/fallback errors, `model_router.py` case-normalization & `2048` fallback, `orchestrator.py` fallback narrowing & `2048` fallback, `openai_compatible.py` `truncate="START"->"END"` guard, `service.py` `embedding_model` metadata parity, `security.py` non-prod Swagger `style-src` CSP fix (`swagger-ui.css` `200`).
- **Permanent Report:** [phase_4_9_comprehensive_testing_and_nvidia_validation.md](phase_4_9_comprehensive_testing_and_nvidia_validation.md).
