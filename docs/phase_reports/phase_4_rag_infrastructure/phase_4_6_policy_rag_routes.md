# Subphase 4.6 — Policy RAG API Routes & Multi-Tenant Controller Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 4 — HR Policy RAG Infrastructure<br>
**Subphase:** 4.6 — Policy RAG API Routes & Multi-Tenant Controller<br>
**Historical Completion Date:** 2026-09-08<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 4.6 designed and implemented the presentation layer and multi-tenant HTTP controller for TalentForge AI's HR Policy RAG subsystem. The primary objective was to build six production-grade REST endpoints under the `/api/v1/policies` router prefix in `app/routes/policy_rag.py`, enforce strict thin-controller boundaries (zero SQL queries, zero AI model calls in routes), validate incoming multipart form and JSON payloads via Pydantic v2 schemas (`app/schemas/policy_rag.py`), enforce SlowAPI rate limiting, and guarantee that all tenant scoping (`company_id`) is resolved exclusively from trusted server-side authentication context (`get_current_user`).

---

## 2. Architectural Responsibilities & Endpoint Registry

All policy management and chatbot interactions are exposed through `/api/v1/policies`:

```
┌────────────────────────────────────────────────────────┐
│                      HTTP Client                       │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│          FastAPI Router (/api/v1/policies)             │
│            (app/routes/policy_rag.py)                  │
├────────────────────────────────────────────────────────┤
│ 1. POST   /upload          - Document upload & ingest  │
│ 2. GET    /                - Paginated document list   │
│ 3. GET    /unanswered      - Unanswered questions audit│
│ 4. GET    /{document_id}   - Detail with ordered chunks│
│ 5. DELETE /{document_id}   - Cascade soft-deletion     │
│ 6. POST   /chat            - Grounded chatbot Q&A      │
└─────────────┬────────────────────────────┬─────────────┘
              │ (Thin Controller Delegations)
              ▼                            ▼
┌───────────────────────────┐┌───────────────────────────┐
│     Security & Limiter    ││      PolicyRAGService     │
│ - get_current_user auth   ││ (Ingestion, management,   │
│ - SlowAPI rate limiter    ││  retrieval, chatbot Q&A)  │
│ - SecurityHeadersMiddleware│└───────────────────────────┘
└───────────────────────────┘
```

### Endpoint Specifications

| Method | Endpoint Path | Rate Limit | Request Payload | Response Schema | Description |
|---|---|---|---|---|---|
| `POST` | `/api/v1/policies/upload` | 5/min | Multipart (`file`, `category`, `desc`) | `SuccessResponse[PolicyDocumentResponse]` | Uploads PDF/DOCX, validates, chunks, embeds, and indexes |
| `GET` | `/api/v1/policies` | 20/min | Query (`skip`, `limit`, `category`, `status`)| `SuccessResponse[PolicyDocumentListResponse]`| Lists active tenant policy documents with pagination |
| `GET` | `/api/v1/policies/unanswered`| 20/min| Query (`skip`, `limit`) | `SuccessResponse[UnansweredQuestionListResponse]` | Lists questions triggering safe refusal for HR review |
| `GET` | `/api/v1/policies/{id}` | 20/min | Path (`document_id: UUID`) | `SuccessResponse[PolicyDocumentDetailResponse]` | Retrieves document metadata with ordered child chunk hierarchy |
| `DELETE`| `/api/v1/policies/{id}` | 20/min | Path (`document_id: UUID`) | `SuccessResponse[DeletePolicyDocumentResponse]`| Atomically soft-deletes document and all its chunks |
| `POST` | `/api/v1/policies/chat` | 10/min | JSON (`PolicyChatRequest`) | `SuccessResponse[PolicyChatResponse]` | Grounded Q&A with citations, refusal, or cached answer |

---

## 3. Thin Controller Architecture & Invariants

1. **Zero SQL Invariant:** Route handlers contain zero SQL queries, raw session statements, or direct database operations. All data mutations and queries are delegated to `PolicyRAGService`.
2. **Zero Provider SDK Invariant:** Routes import zero AI provider packages (`openai`, `httpx`, `nvidia`). All AI interactions are coordinated through service abstractions.
3. **Multi-Tenant Trust Model:** Tenant `company_id` is resolved exclusively via the trusted FastAPI dependency `get_current_user` (`DemoUser.company_id`). Client requests cannot supply, override, or tamper with the tenant context.
4. **Order Declaration Rule:** Static route `/api/v1/policies/unanswered` is declared before dynamic path parameter `/api/v1/policies/{document_id}` in router registration, preventing route shadowing.

---

## 4. Rate Limiting & Envelope Standards

1. **Centralized SlowAPI Rate Limiting:**
   - Upload endpoint: strictly limited to **5 requests/minute** to protect against resource exhaustion.
   - Chat endpoint: limited to **10 requests/minute** to conserve provider and system resources.
   - Read/Delete endpoints: limited to **20 requests/minute**.
2. **Uniform Response Envelopes:**
   All successful endpoints return payloads wrapped inside `SuccessResponse[T]` (`data`, `success=True`, `timestamp`), and error responses conform to `ErrorResponse` problem details schemas.

---

## 5. Model Routing & Vector Evolution

- **Inference Integration:** `POST /api/v1/policies/chat` routes to `PolicyRAGService.answer_question()`, which resolves model roles through `ModelRouter` (Large Reasoning role `openai/gpt-oss-20b` for reasoning; Embedding role `nvidia/nemotron-3-embed-1b` for vector retrieval).
- **Alembic Migration Evolution:** While early scaffolding used 1024-dimension prototype vectors, the active RAG routes operate with **2048-dimensional** embeddings under Alembic migration `0008` (`halfvec(2048)` HNSW cosine index `ix_policy_chunks_embedding_hnsw`). The live Neon database is verified at revision **`0008 (head)`**.

---

## 6. Verification Evidence & Test Results

Subphase 4.6 is verified by `tests/test_phase4_6_routes.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase4_6_routes.py -v
```

**Results:**
- Tests Executed: **31 passed** (100% success)
- Execution Duration: ~1.25 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_upload_pdf_success` | Validates multipart PDF upload and 201 response envelope | ✅ PASS |
| `test_upload_docx_success` | Validates multipart DOCX upload and indexing | ✅ PASS |
| `test_list_policy_documents_pagination`| Validates pagination limits, skip parameters, and totals | ✅ PASS |
| `test_unanswered_questions_listing` | Validates listing of audited refusal questions | ✅ PASS |
| `test_get_policy_document_detail` | Validates document detail with constituent chunk list | ✅ PASS |
| `test_delete_policy_document_cascade` | Validates atomic cascade soft-delete via DELETE endpoint | ✅ PASS |
| `test_chat_grounded_success` | Validates chat response with answer and citations | ✅ PASS |
| `test_chat_rate_limiting_enforcement` | Confirms 11th chat request within a minute triggers 429 | ✅ PASS |
| `test_upload_rate_limiting_enforcement`| Confirms 6th upload within a minute triggers 429 | ✅ PASS |
| `test_cross_tenant_isolation_routes` | Verifies cross-tenant access returns 404 Not Found | ✅ PASS |
| `test_thin_controller_no_sql_in_routes`| Confirms AST inspection of route file contains zero SQL | ✅ PASS |

All 31 route unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 4.6 Certification:** Complete, verified, and operational as the HTTP presentation layer for HR Policy RAG.
