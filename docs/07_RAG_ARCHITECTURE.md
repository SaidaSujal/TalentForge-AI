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
Use 2048-dimensional pgvector compatible embedding model (`nvidia/nemotron-3-embed-1b` or configured compatible model).
Input type parameter: `"passage"` for policy document chunks, `"query"` for search query embeddings.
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
- **Cache-First Protection:** Deterministic SHA-256 tenant-safe cache key lookup before retrieval. Cache hit prevents retrieval, embedding, and LLM reasoning calls.
- **Local Safe Refusal:** When retrieved evidence is empty or top similarity < 0.65, returns safe refusal immediately (0 LLM reasoning tokens consumed, refusal not cached).
- **Evidence-Bounded Confidence:** Calibrated as $C_{final} = \min(C_{model}, S_{max})$, ensuring model confidence never exceeds grounding evidence similarity.
- **Citation Provenance Security:** Validates citations against physically retrieved chunks via `CitationEngine`; fabricated citations are pruned and escalate to HR review.
- **Standard Contract:** `PolicyChatResponse` with `repr=False` protection on sensitive text fields.

## Policy RAG API Routes & Multi-Tenant Controller (Subphase 4.6)
- Exposed via thin controller at `/api/v1/policies` (`app/routes/policy_rag.py`).
- **Endpoints:** `POST /upload` (5/min rate limit), `GET /` (20/min), `GET /unanswered` (20/min), `GET /{document_id}` (20/min), `DELETE /{document_id}` (20/min), `POST /chat` (10/min).
- **Multi-Tenant Identity:** Server-side `company_id` injected from `get_current_user` dependency. Zero client-supplied tenant trust.
- **Thin Presentation:** Handlers perform only HTTP validation, rate limiting, service invocation, and `SuccessResponse[T]` wrapping. Zero SQL, zero business logic, zero AI calls in routes.