# Subphase 4.3 — Policy Repositories & pgvector Search Engine Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 4 — HR Policy RAG Infrastructure<br>
**Subphase:** 4.3 — Policy Repositories & pgvector Search Engine<br>
**Historical Completion Date:** 2026-08-28<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 4.3 designed and implemented the asynchronous, tenant-isolated data access layer for HR policy document management and pgvector semantic vector search in TalentForge AI. The primary objective was to build `PolicyDocumentRepository` and `PolicyChunkRepository` under `app/db/repositories/policy.py`, subclassing `TenantRepository`, to support tenant-scoped CRUD, document status lifecycle management, atomic cascade soft-deletion, bulk chunk persistence with strict vector dimension validation, and pgvector Cosine Distance (`<=>`) vector similarity search with dual-tenant isolation, threshold filtering, category filtering, and deterministic tie-breaking.

---

## 2. Architectural Responsibilities & Placement

The policy repositories bridge the domain storage layer (`PolicyDocument`, `PolicyChunk`) with the higher-level RAG retrieval and chatbot services:

```
┌────────────────────────────────────────────────────────┐
│             PolicyRAGService / Chatbot                 │
│         (Context Retrieval & Ingestion Pipeline)       │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                  Repository Layer                      │
│            (app/db/repositories/policy.py)             │
│                                                        │
│  ┌───────────────────────────┐┌──────────────────────┐ │
│  │ PolicyDocumentRepository  ││PolicyChunkRepository │ │
│  │ - get_by_hash()           ││- bulk_create_chunks()│ │
│  │ - get_by_name()           ││- get_chunks()        │ │
│  │ - get_with_chunks()       ││- search_similar()    │ │
│  │ - update_status()         ││  (<=> cosine search) │ │
│  │ - delete() [Cascade Soft] ││  (dual tenant bounds)│ │
│  └───────────────────────────┘└──────────────────────┘ │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│      Neon PostgreSQL with pgvector (0008 head)         │
│   - policy_documents table                             │
│   - policy_chunks table (Vector(2048) + HNSW index)    │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Repository Implementation:** `app/db/repositories/policy.py` (`PolicyDocumentRepository`, `PolicyChunkRepository`).
- **Base Infrastructure:** Extends `TenantRepository[ModelT]` from `app/db/repositories/base.py`.
- **Package Exports:** Centralized in `app/db/repositories/__init__.py`.
- **ORM Entities:** `PolicyDocument` and `PolicyChunk` from `app/db/models/`.

---

## 3. Vector Similarity Search & Repository Capabilities

### 1. `PolicyDocumentRepository`
- **Tenant-Scoped Lookup:** Retrieves documents by primary key, SHA-256 content hash (`get_by_hash`), or document name (`get_by_name`), strictly scoped to `self.company_id`.
- **Eager Loading:** `get_with_chunks()` loads the parent document alongside all ordered child chunks in a single query via `selectinload(PolicyDocument.chunks)`.
- **Lifecycle Management:** `update_status()` coordinates transitions across `UPLOADED`, `PARSING`, `CHUNKED`, `INDEXING`, `INDEXED`, and `FAILED`, automatically stamping `indexed_at` and recording total `chunk_count`.
- **Atomic Cascade Soft-Deletion:** `delete()` sets `is_deleted = TRUE` on the document and atomically cascades the soft-delete flag to all associated `PolicyChunk` records within the transaction.

### 2. `PolicyChunkRepository`
- **Bulk Chunk Ingestion:** `bulk_create_chunks()` validates parent document ownership within the tenant and inserts chunk lists with full metadata JSON.
- **Strict Vector Validation:** `_validate_vector()` verifies that embedding vectors match expected dimensions, contain non-null values, and reject non-finite `NaN` or `Inf` floats.
- **pgvector Cosine Distance Search (`search_similar_chunks`):**
  - Uses PostgreSQL pgvector cosine distance operator `<=>`:
    $$\text{similarity} = 1.0 - (\text{embedding} \iff \text{query\_vector})$$
  - **Dual-Tenant Boundary Enforcement:** Enforces `PolicyChunk.company_id == self.company_id` AND `PolicyDocument.company_id == self.company_id`, preventing cross-tenant leakage.
  - **Document State Filtering:** Filters strictly for `PolicyDocument.status == INDEXED`, `PolicyDocument.is_deleted == FALSE`, and `PolicyChunk.is_deleted == FALSE`.
  - **Similarity Thresholding:** Filters out chunks falling below the minimum threshold (e.g. $\ge 0.65$).
  - **Deterministic Ordering:** Orders by `(distance ASC, chunk_index ASC)` to break exact similarity ties deterministically.

---

## 4. Vector Dimension Evolution: 1024 to 2048 Contract

1. **Historical Baseline (Subphase 4.3 completion on 2026-08-28):**
   - Historically implemented against the 1024-dimension schema created in migration `0005_create_policy_tables.py`.
   - Validated vectors against 1024 dimensions.
2. **Current Operational Contract (Subphase 4.8 upgrade):**
   - In Subphase 4.8, the project upgraded the embedding model to `nvidia/nemotron-3-embed-1b`, which outputs **2048-dimensional** embeddings.
   - Migration `0008_migrate_policy_chunks_to_2048_dimensions.py` altered `policy_chunks.embedding` to `Vector(2048)` and added `halfvec(2048)` HNSW index `ix_policy_chunks_embedding_hnsw`.
   - `PolicyChunkRepository` dynamically resolves expected vector dimensions via `self.expected_dimension or getattr(settings, "ai_embedding_dimensions", 2048)`, guaranteeing strict compatibility with 2048-dimension embeddings while allowing explicit overrides in legacy test fixtures.

---

## 5. Security & Tenant Isolation Guarantees

1. **Dual-Tenant Verification:** Every vector search query joins `policy_chunks` to `policy_documents` and asserts `company_id` on both tables, eliminating vector similarity leaks.
2. **Exclusion of Soft-Deleted Content:** Deleted documents and chunks are permanently excluded from similarity search indexes.
3. **Pure SQL Execution:** Vector search executes 100% within PostgreSQL; zero external AI API calls or socket connections are opened during query execution.

---

## 6. Verification Evidence & Test Results

Subphase 4.3 is verified by `tests/test_phase4_3_repositories.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase4_3_repositories.py -v
```

**Results:**
- Tests Executed: **27 passed** (100% success)
- Execution Duration: ~0.70 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_create_and_get_policy_document_success` | Validates document insertion, tenant scoping, and defaults | ✅ PASS |
| `test_get_by_hash_and_validation` | Validates hash lookup and empty string validation | ✅ PASS |
| `test_get_by_name_and_validation` | Validates name lookup and active status filtering | ✅ PASS |
| `test_get_with_chunks_eager_loading` | Confirms eager loading of ordered chunk collections | ✅ PASS |
| `test_update_status_lifecycle_and_validation` | Validates document status state transitions | ✅ PASS |
| `test_soft_delete_document_and_cascade_chunks`| Validates cascade soft-delete to child chunks | ✅ PASS |
| `test_bulk_create_chunks_success` | Confirms bulk chunk insertion with vector validation | ✅ PASS |
| `test_vector_dimension_validation_fails_closed`| Confirms mismatched dimensions raise ValidationFailedError | ✅ PASS |
| `test_vector_finite_values_validation` | Confirms NaN and Inf floats are strictly rejected | ✅ PASS |
| `test_exact_cosine_similarity_ranking` | Validates cosine distance calculation and ranking | ✅ PASS |
| `test_similarity_threshold_filtering` | Verifies low-similarity chunks are excluded by threshold | ✅ PASS |
| `test_top_k_bounds_validation_and_limiting` | Validates top_k bounds (1 to 100) | ✅ PASS |
| `test_dual_tenant_vector_search_isolation` | Confirms cross-tenant vector searches return zero results | ✅ PASS |
| `test_unindexed_and_deleted_excluded` | Verifies unindexed and deleted chunks are excluded | ✅ PASS |
| `test_zero_external_ai_calls` | Validates vector search executes purely in database | ✅ PASS |

All 27 repository unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 4.3 Certification:** Complete, verified, and foundational to pgvector semantic search.
