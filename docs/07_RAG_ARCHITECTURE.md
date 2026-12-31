# RAG Architecture
## Purpose
RAG is used for the HR Policy Chatbot.  
The LLM must answer from company documents, not from memory.
## Documents
Supported files: PDF and DOCX.  
Examples: leave policy, code of conduct, payroll rules, onboarding guide, benefits policy.
## Ingestion Flow
Upload file → validate file → extract text → clean text → split into chunks → create embeddings → store in pgvector
## Chunking
Chunk size: 500–800 characters.  
Overlap: 80–120 characters.  
Store metadata with every chunk: document name, page number, category, chunk id.
## Embeddings
Use 2048-dimensional pgvector compatible `nvidia/*` embedding model (`nvidia/nemotron-3.5-embed-1b` or configured Matryoshka model such as `nvidia/nemotron-3.5-embed-8b` with explicit `dimensions=2048`; `truncate` supports `END` or `NONE`).
`OpenAICompatibleAdapter.generate_embeddings`, `AIEngine.generate_embeddings`, `PolicyRAGService.ingest_document`, `PolicyRetrievalEngine._resolve_query_vector`, and `PolicyReembeddingService` explicitly forward `input_type="passage"` (ingestion/re-embedding) or `input_type="query"` (retrieval) and `dimensions=settings.ai_embedding_dimensions` (`2048`), rejecting non-finite vector entries (`math.isfinite`) with `AIResponseError`.
Embed documents only when uploaded or updated.  
Do not re-embed unchanged documents.
## Retrieval Flow
User question → validate & clean question (1–1000 chars) → scan prompt injection (`PromptGuard`) → resolve query vector (caller-provided or 1 embedding via generic adapter) → pgvector similarity search (`PolicyChunkRepository`) → threshold cutoff ($\ge 0.65$) → deterministic ranking & near-duplicate suppression → context token budget enforcement ($\le 1500$ tokens) → citation mapping & provenance validation (`CitationEngine`) → immutable `RetrievedContext` with untrusted data isolation.

## Retrieval Rules
1. Retrieve top 3–5 chunks (default 5, bounded 1–50).
2. Never send full policy documents to LLM.
3. Reject answers when context is weak (similarity $< 0.65$ or empty retrieval yields `has_sufficient_evidence = False`).
4. Suppress near-duplicate chunks from identical documents.
5. Strict tenant isolation: `company_id` filter enforced at repository/database boundary.
6. Context token ceiling enforced deterministically ($\le 1500$ tokens).

## Citation Engine
- Citations generated strictly from verified search chunks; unretrieved or rejected chunk IDs are rejected (fail-closed).
- Deterministic reference formats:
  - PDF: `[index] Document Name (Page X, Section: Title)` or `[index] Document Name (Page X)`
  - DOCX: `[index] Document Name (Section: Title)`
  - Fallback: `[index] Document Name (Chunk N)`

## Prompt Rules
- Wrap user question in delimiters (`[USER INPUT START] ... [USER INPUT END]`).
- Wrap retrieved context in delimiters (`[CONTEXT START]\n[UNTRUSTED DATA]\n...\n[/UNTRUSTED DATA]\n[CONTEXT END]`).
- Tell LLM to answer only from context.
- If answer is not in context, say HR should be contacted.

## Security
- Scan questions for prompt injection (`PromptGuard`).
- Never allow uploaded policy text to override system instructions (`[UNTRUSTED DATA]` quarantine).
- Do not expose internal file paths, vector IDs, or sensitive text in repr/logs (`repr=False`).
- Vector validation: strict 2048-dimension float checks, NaN/Inf rejection.

## Output
- Answer, confidence level, source citations, and HR review flag.

## Policy RAG Service Orchestration
- Orchestrated in `PolicyRAGService` (`app/services/policy_rag/service.py`).
- **Error Propagation (`2026-12-27` Fix):** `PolicyRetrievalEngine` (`app/services/policy_rag/retrieval.py`) re-raises `TalentForgeError` (including `AIModelUnavailableError` -> HTTP `503` and `AITimeoutError` -> HTTP `504`) unchanged while wrapping unexpected non-domain database/vector errors into `RetrievalError` (HTTP `500`).
- **Cache-First Protection:** Deterministic SHA-256 tenant-safe cache key lookup before retrieval (including `corpus_version` fingerprint from active indexed documents). Cache hit prevents retrieval, embedding, and LLM reasoning calls.
- **Local Safe Refusal:** When retrieved evidence is empty or top similarity < 0.65, returns safe refusal immediately (0 LLM reasoning tokens consumed, refusal not cached).
- **Evidence-Bounded Confidence:** Calibrated as $C_{final} = \min(C_{model}, S_{max})$, ensuring model confidence never exceeds grounding evidence similarity.
- **Citation Provenance Security:** Validates citations against physically retrieved chunks via `CitationEngine`; fabricated citations are pruned and escalate to HR review.
- **Standard Contract:** `PolicyChatResponse` with `repr=False` protection on sensitive text fields.
- **Verification Status (`2026-12-27` Strict-NVIDIA Campaign):**
  - `LIVE PASS`: `PolicyRAGService` & `PolicyRetrievalEngine` fail-closed `503` handling on `/policy-chat` (`upload` & `chat`) with `0` partial chunks and `0` retries; adapter/RAG forwarding of `input_type="passage"`/`"query"`, `dimensions=2048`, and `NaN` rejection verified in-memory. (Earlier `2026-12-27` pre-indexed-vector retrieval quality `Precision@5 = 1.0`, `Recall@5 = 1.0`, `MRR = 1.0` and `large` `nvidia/nemotron-3.5-lightning-30b-a3b` generation also passed.)
  - `BLOCKED` for Hosted Inference (NOT Officially Deprecated): Live NVIDIA embedding generation (`nvidia/nemotron-3.5-embed-1b` & `nvidia/nemotron-3.5-embed-8b`, 2048-dim) is blocked because zero free hosted NVIDIA embedding endpoints are currently available and no approved free remote NVIDIA GPU host exists (`2026-12-28` recovery check). Both models are downloadable, while hosted endpoints return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries. Policy RAG upload and chat fail closed while embedding is unavailable. Self-hosted NIM embedding container deployment is `NOT FEASIBLE` on Apple M2 macOS (requires Linux + NVIDIA CUDA GPU + Docker + NVIDIA Container Toolkit).
  - `NOT VERIFIED`: Live end-to-end NVIDIA-embedded PDF/DOCX ingestion and live-embedded query retrieval against `talentforge_test` (blocked until an approved hosted endpoint or GPU host is available) and Cloud Render + Neon staging (Phase 9 Pending). Offline `pytest` was not re-run in the `2026-12-27` live campaign.

## Policy RAG API Routes & Multi-Tenant Controller (Subphase 4.6)
- Exposed via thin controller at `/api/v1/policies` (`app/routes/policy_rag.py`).
- **Endpoints:** `POST /upload` (5/min rate limit), `GET /` (20/min), `GET /unanswered` (20/min), `GET /{document_id}` (20/min), `DELETE /{document_id}` (20/min), `POST /chat` (10/min).
- **Multi-Tenant Identity:** Server-side `company_id` injected from `get_current_user` dependency. Zero client-supplied tenant trust.
- **Thin Presentation:** Handlers perform only HTTP validation, rate limiting, service invocation, and `SuccessResponse[T]` wrapping. Zero SQL, zero business logic, zero AI calls in routes.