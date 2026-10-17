# AI Model Routing
## Provider
Configurable via `AI_PROVIDER` (default `mock` for local/CI; `openai_compatible` or `nvidia` for hosted inference). Supports NVIDIA NIM, OpenAI, Azure, Groq, Ollama, and self-hosted vLLM.

## Default Rule
Use the smallest suitable model first.  
Use large models only for complex reasoning.

## Models (Configuration Baseline & Upstream Lifecycle Status)
TalentForge AI enforces four distinct, task-specific model roles mapped centrally in `app/core/config.py`:
- **Small model (Generation):** `meta/llama-3.2-11b-vision-instruct` (Ordinary HR chat, JDs, onboarding text, interview questions; live HTTP 200 validated)
- **Large model (Reasoning):** `openai/gpt-oss-20b` (Resume analysis, policy reasoning, performance reviews; live HTTP 200 validated)
- **Advanced model (Complex Reasoning):** `nvidia/nemotron-3-super-120b-a12b` (Workforce analysis, multi-step strategic insights; live HTTP 200 validated with standard reasoning token budget)
- **Embedding model (2048-dim):** `nvidia/nemotron-3-embed-1b` (2048-dim policy document chunk indexing and query retrieval; live HTTP 200 validated, matches Alembic migration `0008`)
- **Retired / Blocked Upstream IDs (Excised):**
  - `meta/llama-3.1-8b-instruct` / `meta/llama-3.1-70b-instruct` / `meta/llama-3.3-70b-instruct` (HTTP 410 Gone / EOL reached 2026-08-26)
  - `nvidia/llama-3.3-nemotron-super-49b-v1.5` / `nvidia/nv-embed-v1` (HTTP 410 Gone / EOL)
  - `snowflake/arctic-embed-l` / `mistralai/mistral-7b-instruct-v0.3` / `nvidia/llama-3.1-nemotron-70b-instruct` (HTTP 404 Not Found / NVCF function unprovisioned on standard developer keys)

## Model Lifecycle & Status Categorization
| Facet | Model / Endpoint Identifier | Specification & Boundary Status |
|---|---|---|
| **Configured Models (4 Distinct Roles)** | `meta/llama-3.2-11b-vision-instruct` (small)<br>`openai/gpt-oss-20b` (large)<br>`nvidia/nemotron-3-super-120b-a12b` (advanced)<br>`nvidia/nemotron-3-embed-1b` (embedding 2048-dim) | Four distinct task-specific model IDs configured in `app/core/config.py` and model router. Fully verified across all 631 offline test suites and live API matrix. |
| **Exact Upstream Catalog Model IDs** | `meta/llama-3.2-11b-vision-instruct` (NVIDIA small generation)<br>`openai/gpt-oss-20b` (NVIDIA large reasoning)<br>`nvidia/nemotron-3-super-120b-a12b` (NVIDIA advanced reasoning)<br>`nvidia/nemotron-3-embed-1b` (NVIDIA 2048-dim catalog embedding) | Confirmed via live `GET /v1/models` against `https://integrate.api.nvidia.com/v1/models` and live generation tests. |
| **Internal Backward-Compatible Aliases** | Task Aliases: `small`, `large`, `advanced`, `embedding`<br>Distinct role mapping enforced at startup | Registered in `MODEL_CAPABILITIES_REGISTRY` (`app/services/ai/registry.py`) and `ModelRouter` to isolate feature modules from upstream ID changes. Duplicate model IDs rejected at startup. |
| **Live Validated Models** | `meta/llama-3.2-11b-vision-instruct` (HTTP 200 OK, valid text generation)<br>`openai/gpt-oss-20b` (HTTP 200 OK, valid reasoning output)<br>`nvidia/nemotron-3-super-120b-a12b` (HTTP 200 OK, workforce analysis)<br>`nvidia/nemotron-3-embed-1b` (HTTP 200 OK, 2048-dim vector) | Empirically verified live against NVIDIA hosted API (`https://integrate.api.nvidia.com/v1`). |
| **Externally Blocked / Retired Models** | `meta/llama-3.3-70b-instruct` (HTTP 410 Gone / EOL 2026-08-26)<br>`nvidia/llama-3.3-nemotron-super-49b-v1.5` (HTTP 410 Gone / EOL 2026-08-26)<br>`nvidia/llama-3.1-nemotron-70b-instruct` (HTTP 404 NVCF function not found on developer key)<br>`meta/llama-3.1-8b/70b` (HTTP 410 Gone)<br>`snowflake/arctic-embed-l` (HTTP 404 NVCF function unprovisioned) | Non-transient upstream provider blocks; system fails safely with 0 retries and 0 fallbacks. Excised from default routing. |
| **Backup Provider & Fallback Readiness** | Central Backup Configuration:<br>`AI_BACKUP_SMALL_MODEL`, `AI_BACKUP_LARGE_MODEL`, `AI_BACKUP_ADVANCED_MODEL`<br>Generic: `AI_BACKUP_CHAT_MODEL` | Validated fallback on eligible errors (transient 5xx, timeouts, 410, 404). Auth (401/403) and rate limits (429) do not trigger automatic fallbacks. |
| **Safe Migration Architecture** | `0008_migrate_policy_chunks_to_2048_dimensions.py`<br>`PolicyReembeddingService` | 2048-dim migration applied to live Neon database (`0008 (head)`). Column `policy_chunks.embedding` is `vector(2048)` with `halfvec(2048)` HNSW index. |

## Single API Key & Provider-Agnostic Settings Architecture
1. Centralized configuration supports canonical provider-agnostic settings with highest precedence:
   - `AI_PROVIDER`, `AI_BASE_URL`, `AI_API_KEY`
   - `AI_SMALL_MODEL`, `AI_LARGE_MODEL`, `AI_ADVANCED_MODEL`, `AI_EMBEDDING_MODEL`
   - `AI_BACKUP_SMALL_MODEL`, `AI_BACKUP_LARGE_MODEL`, `AI_BACKUP_ADVANCED_MODEL`, `AI_BACKUP_CHAT_MODEL`
   - `AI_TIMEOUT_SECONDS` (consolidated canonical timeout, default 30)
   - `AI_MAX_RETRIES=0` (release default preventing runaway quota depletion)
   - Backwards-compatible fallbacks: `NVIDIA_BASE_URL`, `NVIDIA_API_KEY`, `NVIDIA_SMALL_MODEL`, `NVIDIA_LARGE_MODEL`, `NVIDIA_ADVANCED_MODEL`, `NVIDIA_EMBEDDING_MODEL`
2. One single API key is sufficient for all model requests (reasoning, small, advanced, embedding) when pointing to any OpenAI-compatible provider.
3. Feature modules depend exclusively on `ModelRouter.resolve_route(task_alias)` and `AIEngine`. Zero feature modules contain provider imports or hardcoded model IDs.

## 2048-Dimensional Vector Contract & Alembic Migration 0008
TalentForge strictly enforces a 2048-dimensional vector contract across all architectural layers:
- **Database Schema:** `policy_chunks.embedding` column is defined as `vector(2048)` with an HNSW cosine index (`ix_policy_chunks_embedding_hnsw`, Alembic revision `0008`).
- **Index Type:** PostgreSQL pgvector `halfvec(2048)` with `halfvec_cosine_ops` for fast, memory-efficient similarity search within PostgreSQL vector index limits.
- **Repository Ingestion:** `PolicyChunkRepository._validate_vector` enforces exactly 2048 finite floats on chunk insertion.
- **Retrieval Engine:** `PolicyRetrievalEngine._resolve_query_vector` strictly enforces 2048 dimensions for caller-provided vectors and validates generated embeddings against the 2048 contract before issuing similarity queries.
- **Adapter Integration:** `OpenAICompatibleAdapter.generate_embeddings` supplies `input_type="passage"` for document ingestion and `input_type="query"` for retrieval queries.

## Routing Table & Canonical Capability Tiers
- `SMALL_GENERATION` (Simple chat, JD drafts, emails, interview questions) → `small` model (`meta/llama-3.2-11b-vision-instruct`)
- `LARGE_REASONING` (Resume scoring, policy reasoning, performance review, learning path) → `large` model (`openai/gpt-oss-20b`)
- `ADVANCED_REASONING` (Admin insights, complex workforce analysis) → `advanced` model (`nvidia/nemotron-3-super-120b-a12b`)
- `EMBEDDING` (Policy chunks, queries, document embeddings) → `embedding` model (`nvidia/nemotron-3-embed-1b`)

## Operational Recovery Runbooks
### 1. Retired Model Replacement (HTTP 410)
- Update `.env` (or environment variable): `AI_SMALL_MODEL`, `AI_LARGE_MODEL`, `AI_ADVANCED_MODEL`, or `AI_EMBEDDING_MODEL`.
- No feature code changes needed; `ModelRouter` and `AIEngine` dynamically re-route.
- If primary model returns HTTP 410, `AIEngine` will check and invoke approved backup if configured (`AI_ENABLE_BACKUP_CHAT_FALLBACK=true`).

### 2. NVIDIA 404 / Unprovisioned Model Errors
- Model exists in marketing catalog but developer account lacks NVCF entitlement.
- Normalized as `AIModelNotFoundError` (non-transient). System halts retries immediately (0 retries).
- Replace model ID in central `.env` with a provisioned model verified via `GET /v1/models`.

### 3. Empty Reasoning-Model Output
- Reasoning models (e.g., `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`) emit `reasoning_content` in thought tokens before generating `message.content`.
- Adapter requires non-empty `message.content`; empty or whitespace-only completions raise `AIResponseError`.
- Ensure `AI_MAX_TOKENS_*` is configured with sufficient budget (e.g. 2048/4096 tokens) so the model doesn't exhaust output budget during reasoning thoughts.

### 4. HTTP 429 & Provider Outages
- HTTP 429 (Rate Limit) is normalized as `AIRateLimitError`.
- To prevent quota exhaustion and duplicate billing, rate limits do NOT trigger automatic fallback loops.
- Single-flight deduplication (`SingleFlightGroup`) prevents concurrent duplicate requests.
- Deterministic response caching (`AICache`) serves identical queries with 0 external API calls.

### 5. Embedding Dimension Changes & Database Recovery
- If the embedding model changes dimensions, run `PolicyReembeddingService` with tenant-scoped batching.
- If schema migration is required, apply Alembic migration with transactional DDL.
- Test against an isolated disposable database before production. Keep verified database snapshot before executing migration.

## Cost Rules
Cache every repeatable AI response.  
Limit max tokens per request.  
Do Pandas preprocessing before LLM.  
Never send full resumes, PDFs, or database rows to LLM.

## Safety Rules
All prompts must use delimiters.  
Raw user input must not go directly into system prompts.  
Validate LLM output before saving to database.  
AI outputs are recommendations, not final HR decisions.

## Provider Entitlement & Historical Validation Evidence
- **Prompt 3 Validation Result (Historical):** Classified as **Decision C (BLOCKED — PROVIDER / MODEL / QUOTA ISSUE)**. The live request to `https://integrate.api.nvidia.com/v1/embeddings` returned `HTTP 410 Gone` (upstream account provisioning limitation on NVIDIA NIM for public API endpoints). In accordance with strict quota protection rules, live testing was halted immediately with zero retries. Full offline regression remained 100% green (532/532 tests passed).
- **Exceptional Provider Validation Result (Historical):** Classified as **Decision B (PROVIDER BLOCKED)** & **Decision C (ARCHITECTURAL MODEL MIGRATION REQUIRED)**. Attempted 1 live reasoning request with `meta/llama-3.3-70b-instruct` on `https://integrate.api.nvidia.com/v1/chat/completions`. Returned `HTTP 410 Gone` due to upstream NVIDIA account lacking "Public API Endpoints" permission. Halted immediately with 0 retries under strict hard limit of 3 calls.
- **Controlled Real-Provider Validation & Credential Qualification (Historical Intermediate State):** Classified as **Decision C (PROVIDER ENTITLEMENT/ACCESS BLOCKED)**.
  - Executed under strict quota protection (ceiling: 3 calls max, 0 retries, 0 fallbacks).
  - Call 1 (Credential Qualification & Small Generation): Attempted live small generation request with `meta/llama-3.1-8b-instruct` via `https://integrate.api.nvidia.com/v1/chat/completions`.
  - HTTP Status: `410 Gone`.
  - Response Payload: `{"type":"about:blank","title":"Gone","status":410,"detail":"The model 'meta/llama-3.1-8b-instruct' has reached its end of life on 2026-08-26T09:00:00Z and is no longer available."}`.
  - Latency: 503.46ms. Tokens: 0 in / 0 out. Retries: 0. Fallbacks: 0.
  - Call 2 & 3: Halted immediately pursuant to quota protection and non-transient error normalization.
  - Root Cause Analysis: The failure is definitively an **external provider lifecycle / entitlement block**. On the hosted NVIDIA NIM platform, `meta/llama-3.1-8b-instruct`, `meta/llama-3.1-70b-instruct`, and `nvidia/nv-embed-v1` are retired (HTTP 410 Gone), and `snowflake/arctic-embed-l` is unprovisioned on NVCF (HTTP 404).
  - Backup Provider Inspection: Inspected local environment for backup commercial credentials (OpenAI, Groq, Together). Confirmed zero secondary keys present. System refuses to fabricate success.
  - Quota Accounting: Total calls attempted: 1 / 3. Calls failed: 1. Retries: 0. Fallbacks: 0.
  - Contract Preservation: `vector(1024)` pgvector schema and HNSW index preserved without migration.
- **Release-Blocker Resolution (Historical Pre-0008 Context):**
  1. NVIDIA hosted inference is optional, not architecturally required. TalentForge AI is fully provider-independent.
  2. Centralized ModelRouter selects `TASK -> CAPABILITY -> ELIGIBLE MODEL` rather than hardcoding vendor model names.
  3. Single-Flight Concurrency Coordinator (`SingleFlightCoordinator`) prevents duplicate simultaneous provider calls for identical in-flight requests.
  4. Preserved baseline schema until explicit migration 0008 was approved and applied.
  5. Added provider-agnostic `AI_*` configuration precedence supporting any OpenAI-compatible provider (Groq, Together, Ollama, OpenAI, vLLM).
  6. Normalized error layer classifies 401, 403, 404, 409, 410 as non-transient with zero retry and zero unsafe fallback.
  7. Upstream provider entitlement failure is an external configuration/deployment issue, not an application-level blocker or reason to rewrite RAG.
- **Combined Phase 1–4 Final Release Gate Status (Current Baseline):**
  1. **Four Distinct Model Roles:** Live qualified with `meta/llama-3.2-11b-vision-instruct` (small), `openai/gpt-oss-20b` (large), `nvidia/nemotron-3-super-120b-a12b` (advanced), and `nvidia/nemotron-3-embed-1b` (embedding).
  2. **Database Migration 0008 Applied:** Live Neon PostgreSQL verified at revision `0008` with `vector(2048)` column and `halfvec(2048)` HNSW cosine index `ix_policy_chunks_embedding_hnsw`.
  3. **Full Test Suite:** 631/631 tests passing (100% green). All 4 matrix combinations (A, B, C, D) verified. Phase 5 remains strictly gated.