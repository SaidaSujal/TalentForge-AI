# Subphase 2.3 — Policy Models Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 2 — Database and Multi-Tenant Foundation<br>
**Subphase:** 2.3 — Policy Models<br>
**Historical Completion Date:** 2026-07-08<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 2.3 designed and implemented the relational and vector database foundation for the HR Policy RAG subsystem in TalentForge AI. The primary objective was to model uploaded policy manuals (`PolicyDocument`) and their granular, searchable segments (`PolicyChunk`), integrate PostgreSQL vector capabilities via `pgvector`, establish partial unique constraints to prevent duplicate active uploads within a tenant, and configure vector indexing with dynamic migration fallbacks.

---

## 2. Architectural Responsibilities & System Placement

The policy models serve as the storage substrate for the Phase 4 HR Policy RAG ingestion and semantic retrieval pipeline:

```
┌────────────────────────────────────────────────────────┐
│                   Company Model                        │
│             (app/db/models/company.py)                 │
└───────────────────────────┬────────────────────────────┘
                            │ 1 : N
                            ▼
┌────────────────────────────────────────────────────────┐
│               PolicyDocument Model                     │
│         (app/db/models/policy_document.py)             │
├────────────────────────────────────────────────────────┤
│ - id: UUID (PK)                                        │
│ - company_id: UUID (FK -> companies.id, NOT NULL)      │
│ - name: VARCHAR(255) (NOT NULL)                        │
│ - category: VARCHAR(100) (default='General')           │
│ - status: PolicyDocumentStatus (UPLOADED, INDEXED, ..) │
│ - file_name, file_path, file_size, mime_type           │
│ - document_hash: VARCHAR(64) (SHA-256)                 │
│ - chunk_count: INTEGER (default=0)                     │
│ - indexed_at: TIMESTAMPTZ (nullable)                   │
│ - is_deleted: BOOLEAN (default=False)                  │
└───────────────────────────┬────────────────────────────┘
                            │ 1 : N (ondelete="CASCADE")
                            ▼
┌────────────────────────────────────────────────────────┐
│                 PolicyChunk Model                      │
│          (app/db/models/policy_chunk.py)               │
├────────────────────────────────────────────────────────┤
│ - id: UUID (PK)                                        │
│ - company_id: UUID (FK -> companies.id, NOT NULL)      │
│ - document_id: UUID (FK -> policy_docs.id, NOT NULL)   │
│ - chunk_index: INTEGER (NOT NULL)                      │
│ - section_title: VARCHAR(255) (nullable)               │
│ - page_number: INTEGER (nullable)                      │
│ - token_count: INTEGER (default=0)                     │
│ - content: TEXT (NOT NULL)                             │
│ - embedding: Vector (pgvector column)                  │
│ - metadata_json: JSONB (nullable)                      │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Models:** `app/db/models/policy_document.py` and `app/db/models/policy_chunk.py`
- **Enums:** `PolicyDocumentStatus` (`UPLOADED`, `PARSING`, `CHUNKED`, `INDEXING`, `INDEXED`, `FAILED`)
- **Metadata Autodiscovery:** Re-exported via `app/db/models/__init__.py` and `app/db/models.py`.
- **Downstream Repositories:** Leveraged by `PolicyDocumentRepository` and `PolicyChunkRepository` (implemented in Phase 4.3).

---

## 3. Database Schema, Constraints & Vector Indexing

The schema was initially provisioned in Alembic migration `0005_create_policy_tables.py`:

### Table Specifications

#### 1. `policy_documents`
- `id`: UUID primary key.
- `company_id`: UUID foreign key (`companies.id`, ON DELETE CASCADE), indexed.
- `name`: VARCHAR(255), NOT NULL.
- `description`: TEXT, nullable.
- `category`: VARCHAR(100), default `'General'`, indexed.
- `status`: `policy_document_status_enum`, default `'UPLOADED'`, indexed.
- `file_name`: VARCHAR(255), NOT NULL.
- `file_path`: VARCHAR(500), NOT NULL.
- `file_size`: BIGINT, NOT NULL.
- `mime_type`: VARCHAR(100), NOT NULL.
- `document_hash`: VARCHAR(64), NOT NULL (SHA-256 hex digest of file bytes).
- `chunk_count`: INTEGER, default 0.
- `indexed_at`: TIMESTAMPTZ, nullable.
- `error_message`: TEXT, nullable.
- `is_deleted`: BOOLEAN, default `FALSE` (soft-delete flag).
- `created_at`, `updated_at`: TIMESTAMPTZ.

#### 2. `policy_chunks`
- `id`: UUID primary key.
- `company_id`: UUID foreign key (`companies.id`, ON DELETE CASCADE), indexed.
- `document_id`: UUID foreign key (`policy_documents.id`, ON DELETE CASCADE), indexed.
- `chunk_index`: INTEGER, NOT NULL.
- `section_title`: VARCHAR(255), nullable.
- `page_number`: INTEGER, nullable.
- `token_count`: INTEGER, NOT NULL, default 0.
- `content`: TEXT, NOT NULL.
- `embedding`: High-dimensional vector column (`pgvector`).
- `metadata_json`: JSONB, nullable (stores section hierarchy and token boundaries).
- `created_at`, `updated_at`: TIMESTAMPTZ.

### Partial Unique Indexes & Integrity Constraints
- `uq_policy_documents_active_name`: Partial unique index on `(company_id, name)` WHERE `is_deleted = FALSE`. Prevents duplicate policy titles within a tenant while allowing re-upload of previously deleted policy names.
- `uq_policy_documents_active_hash`: Partial unique index on `(company_id, document_hash)` WHERE `is_deleted = FALSE`. Prevents duplicate identical document uploads within a tenant.
- `uq_policy_chunks_doc_chunk_index`: Unique index on `(company_id, document_id, chunk_index)`. Enforces segment ordering and prevents chunk index collisions.

---

## 4. Vector Dimension Evolution: Historical 1024 to Current 2048 Contract

A central architectural evolution occurred between Phase 2 and Phase 4:

1. **Phase 2 Implementation Baseline:**
   - Migration `0005_create_policy_tables.py` historically created `policy_chunks.embedding` as `Vector(1024)`.
   - This supported initial 1024-dimensional model specifications (such as early prototype `nvidia/nv-embed-v1`).
   - Migration `0005` implemented dynamic index creation detecting pgvector versions: HNSW cosine index when pgvector $\ge 0.5.0$, IVFFlat fallback for earlier versions, or graceful skip for non-vector environments.

2. **Phase 4 Subphase 4.8 Upgrade:**
   - In Phase 4, the active embedding model was finalized to the hosted NVIDIA NIM `nvidia/nemotron-3-embed-1b`, which outputs **2048-dimensional** embeddings.
   - Alembic migration `0008_migrate_policy_chunks_to_2048_dimensions.py` altered `policy_chunks.embedding` to **`Vector(2048)`**.
   - It dropped legacy vector indexes and constructed the optimized **`halfvec(2048)` HNSW cosine index** `ix_policy_chunks_embedding_hnsw` using `((embedding)::halfvec(2048)) halfvec_cosine_ops`.
   - `app/db/models/policy_chunk.py` was updated to `Vector(2048)`.
   - The live Neon PostgreSQL database is verified at revision **`0008 (head)`**, matching the 2048-dimension embedding contract.

---

## 5. Security & Tenant Isolation Controls

1. **Scoped Partial Uniqueness:** Constraints on document names and content hashes are scoped strictly to `company_id`. Different corporate tenants can independently upload files with identical filenames or identical standard policy text without cross-tenant collision.
2. **Cascade Isolation:** Deleting a `PolicyDocument` automatically cascades and deletes all associated `PolicyChunk` records via foreign key constraints.
3. **Partitioned Query Paths:** Composite indexes on `(company_id, document_hash)` and `(company_id, document_id)` ensure that vector search and metadata retrieval queries are strictly filtered by tenant boundaries.

---

## 6. Verification Evidence & Test Results

The policy models, constraints, and vector handling are verified by `tests/test_phase2_3_policy_models.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase2_3_policy_models.py -v
```

**Results:**
- Tests Executed: **11 passed** (100% success)
- Execution Duration: ~0.35 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_policy_document_creation_success` | Verifies document fields, enum defaults, and timestamps | ✅ PASS |
| `test_policy_chunk_creation_and_vector` | Validates chunk creation, JSONB metadata, and pgvector storage | ✅ PASS |
| `test_wrong_vector_dimension_rejection` | Validates rejection of mismatched vector dimensions | ✅ PASS |
| `test_document_active_uniqueness_constraints` | Validates partial unique constraints on active title and hash | ✅ PASS |
| `test_duplicate_allowed_after_soft_delete` | Confirms duplicate uploads are permitted once prior doc is soft-deleted | ✅ PASS |
| `test_chunk_unique_index_constraint` | Tests uniqueness constraint on `(company_id, document_id, chunk_index)` | ✅ PASS |
| `test_relationships_and_cascade` | Verifies document deletion cascades cleanly to chunks | ✅ PASS |
| `test_tenant_isolation` | Confirms documents and chunks cannot leak across companies | ✅ PASS |
| `test_indexed_at_and_chunk_count_fields` | Validates indexing lifecycle and chunk count counters | ✅ PASS |
| `test_migration_lifecycle` | Validates migration schema upgrade and downgrade consistency | ✅ PASS |
| `test_vector_similarity_query` | Validates cosine distance execution on stored embeddings | ✅ PASS |

All 11 unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 2.3 Certification:** Complete, verified, and foundational to the pgvector RAG infrastructure.
