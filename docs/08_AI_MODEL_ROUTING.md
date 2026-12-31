# AI Model Routing
## Provider
Configurable via `AI_PROVIDER` (default `mock` for local/CI; `openai_compatible` or `nvidia` for hosted inference). The adapter interface is provider-neutral; **NVIDIA NIM is the exclusive active inference provider** per project governance (`allowed_providers = {"mock", "nvidia", "openai_compatible"}`).

## Default Rule
Use the smallest suitable model first.  
Use large models only for complex reasoning.

## Models (Configuration Baseline & Upstream Lifecycle Status — Strictly `nvidia/*`)
TalentForge AI enforces four distinct, task-specific `nvidia/*` model roles mapped centrally in `app/core/config.py` (no model is guaranteed permanent upstream availability; central routing allows swapping without touching feature services, with zero Poolside/OpenAI/other fallback in active config):
- **Small model (Generation):** `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (Ordinary HR chat, JDs, onboarding plans, interview kits; 256K/262K context, structured output supported; `OpenAICompatibleAdapter.generate_completion` sends `chat_template_kwargs={"enable_thinking": False}` by default unless overridden for ~1.6–2.0s latency and zero reasoning-token overhead; `LIVE PASS` on `2026-12-27`, replacing `poolside/laguna-xs-2.1` for strict `nvidia/*`-only compliance after `nvidia/nemotron-3.5-bolt-e4b` `ReadTimeout > 45s`)
- **Large model (Reasoning):** `nvidia/nemotron-3.5-lightning-30b-a3b` (Resume analysis, policy reasoning, performance reviews, retention strategies, learning plans; 1M context, structured output supported, `AI_MAX_TOKENS_LARGE=4096`; `LIVE PASS` on `2026-12-27`)
- **Advanced model (Complex Reasoning):** `nvidia/nemotron-3.5-super-vl-120b-a12b` (Workforce analysis, multi-step strategic insights; 262K context, structured output supported; `LIVE PASS` on `2026-12-27`)
- **Embedding model (2048-dim):** `nvidia/nemotron-3.5-embed-1b` (2048-dim policy document chunk indexing and query retrieval, Alembic `0008 (head)`; adapter forwards `input_type="passage"`/`"query"`, explicit `dimensions=2048`, and `truncate` `END`/`NONE`; **`BLOCKED` for hosted inference — NOT officially retired/deprecated**. The `2026-12-28` recovery check found zero available free hosted NVIDIA embedding endpoints and no approved free remote NVIDIA GPU host; `nemotron-3.5-embed-1b`/`8b` are downloadable, while hosted endpoints return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries; self-hosted NIM container `NOT FEASIBLE` on Apple M2 macOS)
- **Deactivated Non-`nvidia/*` & Retired / Blocked Upstream IDs:**
  - `poolside/laguna-xs-2.1` (Deactivated / `BLOCKED` in `registry.py` on `2026-12-27`; replaced as active `small` default by `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` — zero non-`nvidia/*` fallback)
  - `nvidia/nemotron-3.5-bolt-e4b` (Upstream `ReadTimeout > 45s` across default, `enable_thinking=False`, and `reasoning_budget=0/64` on `2026-12-27`)
  - `meta/llama-3.2-11b-vision-instruct` (HTTP 410 Gone / EOL `2026-11-05T09:00:00Z`), `openai/gpt-oss-20b` (HTTP 410 Gone / EOL `2026-11-18T08:00:00Z`), `nvidia/nemotron-3-super-120b-a12b` (HTTP 410 Gone / EOL `2026-10-03T09:00:00Z`), `nvidia/nemotron-3-embed-1b` (HTTP 410 Gone / EOL `2026-11-23T09:00:00Z`)
  - `nvidia/llama-nemotron-embed-1b-v2` (HTTP 410 Gone / EOL `2026-08-25`), `nvidia/llama-3.2-nv-embedqa-1b-v2` (HTTP 410 Gone / EOL `2026-05-18`), `nvidia/nv-embedqa-e5-v5` (HTTP 410 Gone / EOL `2026-08-25`)
  - `meta/llama-3.1-8b-instruct` / `meta/llama-3.1-70b-instruct` / `meta/llama-3.3-70b-instruct` (HTTP 410 Gone / EOL `2026-08-26`)
  - `nvidia/llama-3.3-nemotron-super-49b-v1.5` / `nvidia/nv-embed-v1` (HTTP 410 Gone / EOL)
  - `nvidia/llama-3.2-nv-embedqa-1b-v1`, `nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1`, `nvidia/embed-qa-4`, `nvidia/nv-embedqa-mistral-7b-v2`, `nvidia/nvclip`, `snowflake/arctic-embed-l`, `mistralai/mistral-7b-instruct-v0.3`, `nvidia/llama-3.1-nemotron-70b-instruct` (HTTP 404 Not Found / NVCF function unprovisioned for account)

### Status Taxonomy (Critical Lifecycle Distinction)
Never conflate an unavailable hosted endpoint with official model retirement/deprecation. Track these five distinct states:
- **(a) Model deprecated / EOL (`HTTP 410 Gone`):** Upstream explicitly announced end-of-life (e.g., legacy `nvidia/nemotron-3-embed-1b`, `meta/llama-3.2-11b-vision-instruct`).
- **(b) Hosted endpoint unavailable:** No active free hosted endpoint is exposed for the model (applies to `nvidia/nemotron-3.5-embed-1b` and `nvidia/nemotron-3.5-embed-8b` as of `2026-12-28`).
- **(c) Endpoint degraded (`HTTP 400 DEGRADED` -> fail-closed `503`):** Upstream NVCF function exists but returns `DEGRADED function cannot be invoked`.
- **(d) Account entitlement unavailable (`HTTP 403`/`404`):** Function unprovisioned or restricted for the account/key.
- **(e) Downloadable model without available inference infrastructure:** Container/weights are downloadable (e.g., `nvcr.io/nim/nvidia/nemotron-embed:2.5.0`), but no approved Linux + NVIDIA CUDA GPU host is available.

**Current `nvidia/nemotron-3.5-embed-1b` classification:** **(b) + (c) + (e) — `BLOCKED` for hosted inference**, NOT **(a) deprecated/retired**.

## Model Lifecycle & Status Categorization (`2026-12-27` / `2026-12-28` Strict-NVIDIA Campaign)
| Facet | Model / Endpoint Identifier | Specification & Boundary Status |
|---|---|---|
| **Configured Models (4 Distinct Strictly `nvidia/*` Roles)** | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (small)<br>`nvidia/nemotron-3.5-lightning-30b-a3b` (large)<br>`nvidia/nemotron-3.5-super-vl-120b-a12b` (advanced)<br>`nvidia/nemotron-3.5-embed-1b` (embedding 2048-dim) | Four distinct `nvidia/*` task-specific model IDs configured centrally in `app/core/config.py` and `ModelRouter` (zero Poolside/OpenAI fallbacks). `small`, `large`, and `advanced` are **`LIVE PASS`** (`2026-12-27`); `embedding` (`2048`-dim at `0008 (head)`) is **`BLOCKED`** externally across `0/11` hosted `nvidia/*` models (`400 DEGRADED` -> fail-closed `503` with `0` retries, `404`, `410`) and self-hosted NIM is **`NOT FEASIBLE`** on Apple M2 macOS. |
| **Exact Upstream Catalog Model IDs** | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (NVIDIA small generation)<br>`nvidia/nemotron-3.5-lightning-30b-a3b` (NVIDIA large reasoning)<br>`nvidia/nemotron-3.5-super-vl-120b-a12b` (NVIDIA advanced reasoning)<br>`nvidia/nemotron-3.5-embed-1b` (NVIDIA 2048-dim embedding)<br>`nvidia/nemotron-3.5-embed-8b` (NVIDIA 4096-dim Matryoshka, `dimensions=2048` configured) | `nemotron-3-nano-omni-30b-a3b-reasoning`, `nemotron-3.5-lightning-30b-a3b`, and `nemotron-3.5-super-vl-120b-a12b` verified `LIVE PASS` (`HTTP 200` + `AICache` + `9/9` headed Chrome workflows) on `2026-12-27`. Both `nvidia/nemotron-3.5-embed-1b` and `nvidia/nemotron-3.5-embed-8b` returned NVCF `400 DEGRADED` on `2026-12-27`. |
| **Internal Backward-Compatible Aliases** | Task Aliases: `small`, `large`, `advanced`, `embedding`<br>Distinct role mapping enforced at startup | Registered in `MODEL_CAPABILITIES_REGISTRY` (`app/services/ai/registry.py`) and `ModelRouter` to isolate feature modules from upstream ID changes. Duplicate model IDs rejected at startup. |
| **Verification Outcomes (`LIVE PASS` / `BLOCKED` / `NOT VERIFIED`)** | **`LIVE PASS`:** `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (`jd_generation`, `onboarding_plan`, `interview_kit`), `nvidia/nemotron-3.5-lightning-30b-a3b` (`resume_scoring`, `performance_review`, `retention_strategy`, `learning_path`, `policy_reasoning`), `nvidia/nemotron-3.5-super-vl-120b-a12b` (`workforce_analysis`)<br>**`BLOCKED` for Hosted Inference (NOT Officially Deprecated):** `nvidia/nemotron-3.5-embed-1b` & `nvidia/nemotron-3.5-embed-8b` (NVCF `400 DEGRADED` -> fail-closed `503`; `0` free hosted endpoints / no approved free GPU host as of `2026-12-28`); `nv-embedqa-1b-v1`, `vlm-embed-v1`, `embed-qa-4`, `nv-embedqa-mistral-7b-v2`, `nvclip` (`404`), `llama-nemotron-embed-1b-v2`, `llama-3.2-nv-embedqa-1b-v2`, `nv-embedqa-e5-v5`, `nemotron-3-embed-1b` (`410`); self-hosted NIM container `NOT FEASIBLE` on Apple M2 macOS<br>**`NOT VERIFIED`:** Live NVIDIA-embedded RAG ingestion/query retrieval, Cloud Render + Neon staging (Phase 9 Pending), and offline `pytest`/static gates (not executed in the `2026-12-27` live campaign) | Empirically verified live against NVIDIA hosted API (`https://integrate.api.nvidia.com/v1`, `AI_MAX_RETRIES=0`, synthetic inputs) against `talentforge_test`. |
| **Deactivated / Externally Blocked / Retired Models** | `poolside/laguna-xs-2.1` (Deactivated non-NVIDIA model)<br>`meta/llama-3.2-11b-vision-instruct`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`, `nvidia/nemotron-3-embed-1b` (HTTP 410 Gone, Oct–Nov 2026)<br>`meta/llama-3.3-70b-instruct`, `nvidia/llama-3.3-nemotron-super-49b-v1.5`, `meta/llama-3.1-8b/70b`, `nvidia/nv-embed-v1`, `nvidia/llama-nemotron-embed-1b-v2`, `nvidia/llama-3.2-nv-embedqa-1b-v2`, `nvidia/nv-embedqa-e5-v5` (HTTP 410 Gone)<br>`snowflake/arctic-embed-l`, `nvidia/llama-3.1-nemotron-70b-instruct` (HTTP 404 NVCF unprovisioned) | Non-transient upstream provider blocks and deactivated models fail fast with `0` retries and `0` fallbacks. Marked `DEPRECATED`/`BLOCKED` in both `MODEL_OPERATIONAL_REGISTRY` and `UNIFIED_MODEL_SPECS`. |
| **Backup Provider & Fallback Readiness** | Central Backup Configuration (opt-in disabled by default):<br>`AI_BACKUP_SMALL_MODEL`, `AI_BACKUP_LARGE_MODEL`, `AI_BACKUP_ADVANCED_MODEL`, `AI_BACKUP_CHAT_MODEL` | `AI_ENABLE_BACKUP_CHAT_FALLBACK=false` by default. Auth (`401`/`403`), entitlement, invalid request (`400`), quota (`402`/quota `429`), rate limits (`429`), and dimension mismatches never trigger automatic fallbacks. |
| **Safe Migration Architecture** | `0008_migrate_policy_chunks_to_2048_dimensions.py`<br>`PolicyReembeddingService` | 2048-dim migration applied to live PostgreSQL (`0008 (head)`). Column `policy_chunks.embedding` is `vector(2048)` with `halfvec(2048)` HNSW index. |

## Single API Key & Provider-Agnostic Settings Architecture
1. Centralized configuration supports canonical provider-agnostic settings with highest precedence:
   - `AI_PROVIDER`, `AI_BASE_URL`, `AI_API_KEY`
   - `AI_SMALL_MODEL`, `AI_LARGE_MODEL`, `AI_ADVANCED_MODEL`, `AI_EMBEDDING_MODEL`
   - `AI_BACKUP_SMALL_MODEL`, `AI_BACKUP_LARGE_MODEL`, `AI_BACKUP_ADVANCED_MODEL`, `AI_BACKUP_CHAT_MODEL`
   - `AI_TIMEOUT_SECONDS` (settings default `15`; `ModelRouter` `TASK_REGISTRY` enforces `min_timeout_seconds=45` across all canonical `small`, `large`, and `advanced` tasks — `jd_generation`, `onboarding_plan`, `interview_kit`, `small_generation`, `policy_reasoning`, `resume_scoring`, `performance_review`, `retention_strategy`, `learning_path`, `large_reasoning`, `workforce_analysis`, `advanced_reasoning` — and `30` on `embedding` tasks when `AI_TIMEOUT_SECONDS` is at default `15`)
   - `AI_MAX_TOKENS_SMALL=1024`, `AI_MAX_TOKENS_LARGE=4096` (raised from `2048` on `2026-12-27` so reasoning models complete CoT + JSON without truncation), `AI_MAX_TOKENS_ADVANCED=4096`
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
- **Adapter Integration:** `OpenAICompatibleAdapter.generate_embeddings` (called by `AIEngine.generate_embeddings`, `PolicyRAGService.ingest_document`, `PolicyRetrievalEngine._resolve_query_vector`, and `PolicyReembeddingService`) supplies `input_type="passage"` for document ingestion/re-embedding and `input_type="query"` for retrieval queries, explicitly forwards `dimensions=2048` (`settings.ai_embedding_dimensions`) for Matryoshka (`nemotron-3.5-embed-*`) / variable-dimension models, and enforces `math.isfinite` float validation (`AIResponseError` on non-numeric/non-finite vectors). `OpenAICompatibleAdapter.generate_completion` passes `chat_template_kwargs={"enable_thinking": False}` by default for `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` unless overridden.

## Routing Table & Canonical Capability Tiers
- `SMALL_GENERATION` (Simple chat, JD drafts, onboarding plans, interview kits) → `small` model (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`)
- `LARGE_REASONING` (Resume scoring, policy reasoning, performance review, retention strategy, learning path) → `large` model (`nvidia/nemotron-3.5-lightning-30b-a3b`)
- `ADVANCED_REASONING` (Admin insights, complex workforce analysis) → `advanced` model (`nvidia/nemotron-3.5-super-vl-120b-a12b`)
- `EMBEDDING` (Policy chunks, queries, document embeddings) → `embedding` model (`nvidia/nemotron-3.5-embed-1b`, 2048-dim)

## Operational Recovery Runbooks
### 1. Retired Model Replacement (HTTP 410)
- Example incident (Subphase 4.9, `2026-11-27`): `meta/llama-3.2-11b-vision-instruct`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`, and `nvidia/nemotron-3-embed-1b` all returned `HTTP 410 Gone` (`0` retries). Replaced centrally in `app/core/config.py`, `registry.py`, `pricing.py`, and `model_router.py` with active `nvidia/nemotron-3.5-*` equivalents while keeping `2048`-dim Alembic `0008` intact.
- Update `.env` / central settings (`AI_SMALL_MODEL`, `AI_LARGE_MODEL`, `AI_ADVANCED_MODEL`, `AI_EMBEDDING_MODEL`); no feature code changes needed.

### 2. HTTP 400 Invalid Request, NVCF Degraded Function & HTTP 402 Payment / Quota Errors
- **HTTP 400 / 422 (`AIInvalidRequestError`, `is_transient=False`, `0` retries):** Caused by invalid request parameters, unsupported `truncate` values (e.g., `nemotron-3.5-embed-1b` accepts `END` or `NONE`, not `START`), or token/schema violations. Fix the adapter or request contract — do **not** misclassify HTTP 400 as model retirement.
- **HTTP 400 NVCF Degraded Function (`AIModelUnavailableError`, HTTP `503`, `is_transient=False`, `0` retries):** When NVIDIA NVCF returns HTTP `400` with `"DEGRADED function cannot be invoked"`, `normalize_provider_error` classifies it as `AIModelUnavailableError` (`status_code=503`, `sub_category="degraded_nvcf_function"`) rather than a client-side invalid-request `400`, halting with `0` retries.
- **HTTP 402 (`AIQuotaExhaustedError`, `is_transient=False`, `0` retries):** Caused by depleted credits or paid-only endpoint access. Halt live calls immediately without backup fallback loops, paid upgrades, or provider switching.

### 3. NVIDIA 404 / Unprovisioned Model Errors
- Normalized as `AIEntitlementError` (`403`, when NVCF function unprovisioned), `AIEndpointUnavailableError` (`502`, invalid route path), or `AIModelUnavailableError` (`404`, model not found) — all non-transient with `0` retries.
- Replace model ID in central `.env` / `config.py` only after verifying root cause vs route path.

### 4. Empty Reasoning-Model Output
- Reasoning models (e.g., `nvidia/nemotron-3.5-lightning-30b-a3b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`) emit `reasoning_content` in thought tokens before generating `message.content`.
- `OpenAICompatibleAdapter` supports `reasoning_content` fallback extraction when `message.content` is null, and raises `AIResponseError` if both are empty/whitespace-only.
- Ensure `AI_MAX_TOKENS_*` is configured with sufficient budget (e.g., `2048`/`4096` tokens) so the model doesn't exhaust output budget during reasoning thoughts.

### 5. HTTP 429 & Provider Outages
- HTTP 429 (Rate Limit) is normalized as `AIRateLimitError`.
- To prevent quota exhaustion and duplicate billing, rate limits do NOT trigger automatic fallback loops.
- Single-flight deduplication (`SingleFlightGroup`) prevents concurrent duplicate requests.
- Deterministic response caching (`AICache`) serves identical queries with 0 external API calls.

### 6. Embedding Dimension Changes & Database Recovery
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
  - Historical Contract Note (Pre-0008): Earlier `vector(1024)` pgvector schema was preserved until Alembic migration `0008` upgraded `policy_chunks.embedding` to `vector(2048)`.
- **Release-Blocker Resolution (Historical Pre-0008 Context):**
  1. NVIDIA hosted inference is the exclusive active provider, routed behind a provider-neutral adapter interface.
  2. Centralized ModelRouter selects `TASK -> CAPABILITY -> ELIGIBLE MODEL` rather than hardcoding vendor model names.
  3. Single-Flight Concurrency Coordinator (`SingleFlightCoordinator`) prevents duplicate simultaneous provider calls for identical in-flight requests.
  4. Preserved baseline schema until explicit migration 0008 was approved and applied.
  5. Added provider-agnostic `AI_*` configuration precedence supporting any OpenAI-compatible adapter.
  6. Normalized error layer classifies 400, 401, 402, 403, 404, 409, 410 as non-transient with zero retry and zero unsafe fallback.
  7. Upstream provider entitlement failure is an external configuration/deployment issue, not an application-level blocker or reason to rewrite RAG.
- **Combined Phase 1–4 Final Release Gate Status (Historical Baseline — Subphase 4.9, `2026-11-27`):**
  1. **Four Distinct Model Roles:** Historical `HTTP 200` qualification with `nvidia/nemotron-3.5-bolt-e4b` (small), `nvidia/nemotron-3.5-lightning-30b-a3b` (large), `nvidia/nemotron-3.5-super-vl-120b-a12b` (advanced), and `nvidia/nemotron-3.5-embed-1b` (2048-dim embedding).
  2. **Database Migration 0008 Applied:** Live PostgreSQL verified at revision `0008 (head)` with `vector(2048)` column and `halfvec(2048)` HNSW cosine index `ix_policy_chunks_embedding_hnsw`.
  3. **Full Test Suite (Historical `2026-11-27`):** 634/634 tests passing (100% green offline) + live `matrix_d` release gate VALIDATED.
- **Strict NVIDIA-Only 4-Role Verification Status (`2026-12-27`):**
  1. **`LIVE PASS` Chat Roles & Headed Browser:** `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (`small`), `nvidia/nemotron-3.5-lightning-30b-a3b` (`large`), and `nvidia/nemotron-3.5-super-vl-120b-a12b` (`advanced`) passed live `AIEngine`/`ModelRouter`, `AICache`, and `9/9` visible headed Chrome workflows against `talentforge_test`.
  2. **`BLOCKED` Embedding Role:** `0/11` `nvidia/*` hosted embedding endpoints callable (`nemotron-3.5-embed-1b` & `nemotron-3.5-embed-8b` return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries; `5` return `404`; `4` return `410`), and self-hosted NIM container deployment is `NOT FEASIBLE` on Apple M2 macOS (requires Linux + NVIDIA CUDA GPU + Docker + NVIDIA Container Toolkit).
  3. **`NOT VERIFIED`:** Live NVIDIA-embedded PDF/DOCX ingestion & query retrieval, Cloud Render + Neon staging (Phase 9 Pending), and offline `pytest` / static gates (not executed during the `2026-12-27` live-only campaign).
- **Standalone Embedding Re-Verification & `build.nvidia.com` Catalog Check (`2026-12-28T08:42Z–08:44Z`, Zero Offline Tests):**
  1. **Zero-Token Live Catalog (`GET /v1/models`):** `HTTP 200`, `33` models (`x-request-id: b557b3dd-3ef4-484b-9a89-1ed6d5cf7f13`).
  2. **Live Embedding Probes (`0` retries, `~10` tokens):**
     - `nvidia/nemotron-3.5-embed-1b`: `HTTP 400`, `300.7 ms`, `x-request-id: b793d7f4-db7e-4ef6-aead-a737693401c4`, `nvcf-error-source: upstream_status`, `Function id 'df5396b2-ecdb-45f0-9a79-d1cc9a18d769': DEGRADED function cannot be invoked`.
     - `nvidia/nemotron-3.5-embed-8b` (`dimensions=2048`): `HTTP 400`, `147.4 ms`, `x-request-id: 34cc54f1-2ecd-4c75-8de1-b3c598f396df`, `nvcf-error-source: upstream_status`, `Function id '74e6ba8f-affb-4847-80e5-1d0a79d3b834': DEGRADED function cannot be invoked`.
  3. **Official `build.nvidia.com` Availability (`2026-12-28T08:44:12Z`):**
     - `usecase:usecase_text_to_embedding` filter lists **`2` total models**: **`0` Free Endpoints**, **`1` Partner Endpoint** (`nemotron-3.5-embed-1b` via paid OpenRouter, disallowed by NVIDIA-only policy), and **`2` Download Available** (`nvcr.io/nim/nvidia/nemotron-embed:2.5.0` for Linux + Docker + NVIDIA CUDA GPU).
     - `nemotron-3.5-embed-1b` and `nemotron-3.5-embed-8b` share the same text embedding space (1B distilled from 8B; 1B native `2048`, 8B native `4096` with Matryoshka `dimensions=2048`).
  4. **Deployment Sync (`render.yaml`):** Fixed stale `nvidia/nemotron-3.5-bolt-e4b` entries in `render.yaml` (`AI_SMALL_MODEL`, `NVIDIA_SMALL_MODEL`) to `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`. No GPU/NIM host exists in `render.yaml` or on the local Apple M2 macOS environment. *(Active deployment target confirmed as **Render + Neon**; Vercel + Neon was previously considered and revoked.)*
  5. **Database Invariant:** Verified `alembic_version = 0008`, `policy_chunks.embedding = vector(2048)`, `ix_policy_chunks_embedding_hnsw` (`halfvec(2048) halfvec_cosine_ops`), `policy_chunks` count `0`.