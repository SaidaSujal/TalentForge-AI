# TalentForge AI — Project Testing Capability & Methodology Report

> [!NOTE]
> **Historical Testing Baseline & Reconciled Standard:** Sections 2–9 below document the original testing baseline established at the conclusion of Phase 2 (`106` tests, early `1024`-dim `nvidia/nv-embed-v1` prototype). Following Subphase 4.9 (`2026-11-27`), the verified repository baseline is **`634` offline tests**, Alembic revision **`0008 (head)`** (`Vector(2048)` with `nvidia/nemotron-3.5-embed-1b`, replacing the `410`-retired `nvidia/nemotron-3-embed-1b`), and **NVIDIA NIM** as the exclusive active inference provider. See **Section 10** below for the reconciled permanent subphase testing standard, [phase_4_7_full_phase_validation_final_report.md](phase_reports/phase_4_rag_infrastructure/phase_4_7_full_phase_validation_final_report.md), [phase_4_8_provider_neutral_inference_interface.md](phase_reports/phase_4_rag_infrastructure/phase_4_8_provider_neutral_inference_interface.md), and [phase_4_9_comprehensive_testing_and_nvidia_validation.md](phase_reports/phase_4_rag_infrastructure/phase_4_9_comprehensive_testing_and_nvidia_validation.md).

## 1. Executive Summary

This report establishes the testing capability boundaries, validation categories, and automation methodologies for the **TalentForge AI** platform. It provides a realistic audit of what Antigravity can automatically test, what requires manual intervention, and the detailed testing pipeline that will guide the remaining roadmap phases (Phases 3–10).

---

## 2. Antigravity Testing Capability Levels

We classify Antigravity's current testing capabilities across key validation dimensions. Each dimension is assessed as **Fully Supported**, **Partially Supported**, or **Not Yet Possible** based on current environment limits, tooling access, and code maturity.

### 2.1 Static Analysis
* **Status:** Fully Supported
* **Why:** Antigravity has direct terminal access to run static checks, formatting, and linting tools.
* **Capabilities:** Programmatic verification of import orders (`isort`), code formatting (`black`), and code quality/best-practice lints (`ruff`).
* **Limitations:** None.

### 2.2 Unit Testing
* **Status:** Fully Supported
* **Why:** The project is configured with `pytest` and `anyio` for asynchronous execution, running against a dedicated local PostgreSQL database.
* **Capabilities:** Unit testing of SQLAlchemy models, check constraints, relationship cascades, password hashing security, and database repositories.
* **Limitations:** None.

### 2.3 Database & Migration Testing
* **Status:** Fully Supported
* **Why:** Dynamic migration capability is configured via Alembic.
* **Capabilities:** Verification of single-head migration consistency, upgrade/downgrade cycle validation, transaction rollbacks on failure, and schema-metadata alignment checks.
* **Limitations:** None.

### 2.4 Tenant Isolation Testing
* **Status:** Fully Supported
* **Why:** Database partitioning is enforced at the repository layer using `company_id`.
* **Capabilities:** Automated repository tests verifying that cross-tenant read, update, list, and delete actions are blocked, and that company deletions cascade to tenant-owned rows.
* **Limitations:** None.

### 2.5 API & Endpoint Testing
* **Status:** Fully Supported
* **Why:** FastAPI endpoints can be mounted locally via Starlette's `TestClient` or `httpx.AsyncClient`.
* **Capabilities:** Mocking route requests, verifying status codes, validating response schemas, testing error handling wrappers, and rate-limiting limits.
* **Limitations:** Does not test DNS routing, SSL layers, or remote proxy issues.

### 2.6 AI & Model Routing Testing
* **Status:** Partially Supported
* **Why:** Network calls to external AI APIs are mocked in tests to maintain CI stability and avoid billing overhead.
* **Capabilities:** Testing task-based routing logic (small/medium/large model allocation), prompt construction templates, cache hit/miss flows, and latency/cost estimation calculations.
* **Limitations:** Cannot test live API availability, model changes, prompt drifting, or network response speeds.

### 2.7 RAG (Retrieval-Augmented Generation) Testing
* **Status:** Partially Supported
* **Why:** Similarity search uses local `pgvector` operations, but embedding generation requires mocking.
* **Capabilities:** Verifying document chunking metrics, vector index fallbacks, chunk coordinate citations, and pgvector cosine distance operations (`<=>`).
* **Limitations:** Live embedding generation via NVIDIA NIM (`nvidia/nemotron-3.5-embed-1b`, 2048-dim; replacing the retired `nvidia/nemotron-3-embed-1b` and `nvidia/nv-embed-v1` models) must be mocked in offline tests.

### 2.8 Browser & UI Testing
* **Status:** Partially Supported
* **Why:** Headless browser tools can run DOM inspections on local server instances.
* **Capabilities:** Validating element visibility, checking Jinja2 template rendering, testing forms validation, and verifying API response integration in DOM elements.
* **Limitations:** Cannot automatically identify micro-spacing discrepancies, visual layout rendering defects in different viewports, or canvas chart rendering errors.

### 2.9 Deployment & Production Infrastructure Testing
* **Status:** Not Yet Possible
* **Why:** Render cloud and Neon database hosting environments are managed externally.
* **Capabilities:** None.
* **Limitations:** Validation of Render auto-scaling, cold start delays, SSL handshakes, and Neon remote database backups requires manual deployment staging.

---

## 3. Capability Matrix

| Validation Level | Support Status | Key Automation Tool | Primary Limitation |
| :--- | :--- | :--- | :--- |
| **Static Analysis** | Fully Supported | `ruff`, `black`, `isort` | None |
| **Unit Testing** | Fully Supported | `pytest` | None |
| **Database Testing** | Fully Supported | `alembic`, `pytest` | Local PG vs. Neon Cloud differences |
| **Tenant Isolation** | Fully Supported | `pytest` (Repo tests) | None |
| **API / Endpoints** | Fully Supported | FastAPI `TestClient` | No DNS or network proxy checking |
| **AI Routing & Cache**| Partially Supported | `pytest` (Mock clients) | Mocked responses; no live LLM quality check |
| **RAG pgvector** | Partially Supported | `pytest` (Mock embedding) | Simulated vector values |
| **Browser / UI** | Partially Supported | Chrome DevTools / Puppeteer | Limited visual styling checks |
| **Deployment / Infra**| Not Yet Possible | N/A | External cloud execution environments |

---

## 4. Testing Categories for TalentForge AI

The automated test suite is structured around eight key categories:

1. **Identity & Foundation (Phase 2.1)**: Verification of user fields, role enums, and password hashing security.
2. **HR Core Schema (Phase 2.2)**: Validation of employee structures, self-referential manager links, candidate scores, soft-delete lifecycles, and resume associations.
3. **Policy RAG Schema (Phase 2.3)**: Verification of page citation offsets, document name constraints, chunk index constraints, and pgvector fallbacks.
4. **HR Core Workflows (Phase 2.4)**: Validation of onboarding task states, progress calculations, performance SMART goal mappings, attrition SHAP weights, and interview rubrics.
5. **AI Systems & Security (Phase 2.5)**: Verification of prompt cache expiration, cost constraints, latency bounds, append-only logs, and atomic download tracking.
6. **Repository Scoping (Phase 2.6)**: Verification of strict multi-tenant boundaries on list, count, updates, and deletes, along with mass-assignment protections.
7. **Deterministic Seeding (Phase 2.7)**: Verification of namespace-based stable UUIDs, reset execution, environment blocking, and masked database logger credentials.
8. **HTTP Middleware & API (Phase 1 & Phase 10)**: Validation of health checks, rate-limiting HTTP headers, CORS configurations, and exception translations.

---

## 5. Current Phase 2 Testing Coverage

At the completion of Phase 2, the automated test suite includes **106 test cases** with **100% passing status**:

* **`test_phase1_foundation.py`**: 6 tests covering API health, rate limiting, and security headers.
* **`test_phase2_1_users.py`**: 5 tests verifying user password hashing, email uniqueness, and company links.
* **`test_phase2_2_hr_models.py`**: 11 tests verifying employees, candidates, soft delete, and candidate match scores.
* **`test_phase2_3_policy_models.py`**: 10 tests verifying RAG schemas, active document uniqueness, and vector dimensions.
* **`test_phase2_4_workflow_models.py`**: 7 tests verifying onboarding progress, performance PIP, attrition RISK, and interview duration checks.
* **`test_phase2_5_ai_cache_audit_export.py`**: 11 tests verifying cache TTL, audit log append-only rules, and export counts.
* **`test_phase2_6_repository_layer.py`**: 16 tests verifying multi-tenant read/update/delete isolation, mass-assignment blocking, and exception translations.
* **`test_phase2_7_seed_data.py`**: 16 tests verifying stable seeder UUIDs, reset capabilities, production blocks, and password hash masking.

---

## 6. Bug Detection Capabilities

### 6.1 Bugs Antigravity Can Realistically Detect Automatically
- **Cross-Tenant Data Leaks**: Detected via repository test cases executing queries using mismatched company IDs.
- **ORM Metadata Mismatch**: Catches missing database constraints (e.g., token bounds, match score limits) not represented in the ORM.
- **SQLSTATE Translation Failures**: Verification of database errors (foreign key violations, duplicate entries) mapping to custom exceptions.
- **Cascade Delete Failures**: Verification of children deletion (e.g. employee plans) when parent rows (e.g. companies) are removed.
- **Import/Formatting Issues**: Static checks catch unformatted imports or styling violations.
- **Idempotency Failures**: Running the seeder twice to ensure it does not duplicate database rows.

### 6.2 Bugs Requiring Manual Browser Testing
- **Visual Regression**: Layout shifting, Tailwind class bugs, or color styling issues.
- **Canvas Rendering**: Broken analytics charts (Chart.js / canvas).
- **Clipboard Failures**: Copy-to-clipboard interactions on generated JDs, onboarding welcome emails, or interview invitations.
- **Progress Animation**: Interactive rendering of file upload progress bars and loading state spinners.

### 6.3 Bugs Requiring Real NVIDIA NIM API Testing
- **API Outages**: Network connectivity drops or service downtime with NVIDIA endpoints.
- **Parsing Failures**: Malformed response formatting from LLM generation (e.g. JSON extraction failures).
- **Relevance Errors**: Inaccurate RAG answers, hallucinated context citations, or low confidence scores.
- **Prompt Injection Bypass**: Real security checks against adversarial inputs bypass under reasoning.

### 6.4 Bugs Requiring Deployment on Render/Neon
- **Cold-Start Latency**: Delays on first load due to Render free-tier spin-down.
- **Connection Exhaustion**: Database pool exhaustion when scaling database connections under traffic load on Neon PostgreSQL.
- **CORS/Origin Blocks**: Production CORS blocks from domain mismatches.
- **SSL Redirects**: Missing SSL redirects or insecure cookie transfers.

---

## 7. Phase 2 Release Confidence

**Confidence Level:** **HIGH**
* **Rationale:** The entire database foundation has been validated with 106 automated tests. Strict database constraints (check, unique, foreign key) protect data integrity. Multi-tenant isolation is enforced at the repository layer, preventing data leakage. Downgrade and upgrade migrations run safely, and formatting is synchronized using `.isort.cfg`.

---

## 8. Detailed End-to-End Testing Methodology (Future Phases)

For all future roadmap phases (Phases 3–10), the following testing methodology must be strictly followed:

```
[PLAN] Determine scope & write tests  ──>  [DEV] Implement services & logic
                                                   │
    ┌──────────────────────────────────────────────┘
    ▼
[TEST] Run pytest & local PG  ──>  [LINT] Run isort, black, ruff  ──>  [WALKTHROUGH] Document results
```

1. **Step 1: Test Planning**: Write service tests concurrently with the feature implementation plan. Define explicit mock structures for external dependencies.
2. **Step 2: Database Constraints Verification**: Add check constraints to both migrations and ORM classes to ensure physical-metadata alignment.
3. **Step 3: Execution**: Run unit and repository tests locally against PostgreSQL.
4. **Step 4: Regression Testing**: Ensure new code changes do not break existing test cases.
5. **Step 5: Formatting and Linting**: Run `isort`, `black`, and `ruff` checks. Correct any formatting conflicts.
6. **Step 6: Staging Walkthrough**: Document the modified files, test outputs, and validation metrics in a phase report.

---

## 9. Future Testing Strategy (Phases 3–10)

* **Phase 3 (AI Infrastructure)**:
  - Mock NVIDIA NIM clients with `unittest.mock` to simulate success, timeout, and API rate limits.
  - Assert that all LLM queries are logged in `ai_invocation_histories`.
  - Validate prompt injection validators against a local benchmark suite of common exploit phrases.
* **Phase 4 (RAG Infrastructure):**
  - Mock embedding generation via a deterministic encoder matching the active database dimension contract (`2048`-dim under Alembic `0008 (head)`, replacing the Phase 2 `1024`-dim prototype).
  - Test RAG similarity retrievals, cosine threshold cutoffs, citation provenance, and dual-tenant scoping using local PostgreSQL `pgvector`.
  - Validate PDF and DOCX text extractors with test fixtures.
* **Phases 5 & 6 (HR Core & Analytics):**
  - Test local logic calculations (onboarding checkbox progress, Scikit-learn risk predictions).
  - Verify dashboard SQL aggregation queries to ensure correct KPIs are computed.
* **Phase 7 (Exports):**
  - Test generation of Excel/CSV formats using openpyxl.
  - Assert that generated files are structured correctly.
* **Phase 10 (Authentication & RBAC):**
  - Verify JWT signing, claims validation, and role scopes.
  - Assert that endpoints block unauthorized requests.

---

## 10. Reconciled Deep Testing Standard & Capability Boundaries (Phases 5–10+)

All subphase executions under `/talentforge-subphase` and [ENGINEERING_EXECUTION_STANDARD.md](ENGINEERING_EXECUTION_STANDARD.md) must execute the deepest locally verifiable testing suite:

### 10.1 Mandatory Deep Testing Scope
1. **Baseline & Discovery:** Baseline `pytest` pass count, `.venv/bin/alembic heads`, `git status --short`, and coverage-gap analysis.
2. **PostgreSQL & Alembic Verification:** Unit/integration tests for models, constraints, repositories, cascading deletes, and schema-metadata alignment (never substitute SQLite for PostgreSQL-dependent checks).
3. **API, Validation & Rate Limits:** FastAPI `TestClient` / `AsyncClient` tests covering schemas, malformed inputs, HTTP status mapping, exception translation, and rate limits.
4. **Multi-Tenant & Security:** Cross-tenant negative read/update/delete tests (`company_id` isolation), prompt-injection defense checks, `repr=False` redaction, and secret-leakage assertions.
5. **Mocked AI & RAG Suites:** Task-alias resolution (`AIEngine`/`ModelRouter`), centralized active NVIDIA config validation, timeout handling, HTTP 404/410 non-transient fail-closed behavior (`0` retries), tenant-scoped SHA-256 cache hits/misses, single-flight deduplication, RAG chunking, cosine similarity threshold ($\ge 0.65$), provenance, citation checks, and 2048-dim enforcement.
6. **Conditional Browser Verification:** When UI templates, routes, or OpenAPI docs change, drive `/browser` on `http://127.0.0.1:8000` with synthetic data only to inspect DOM, forms, console errors, and network requests, then cleanly terminate the local server.
7. **Dynamic Regression Hierarchy & Static Gates:** Targeted tests $\rightarrow$ current-phase regression $\rightarrow$ dynamically discovered previous-phase regressions $\rightarrow$ full project regression (`pytest -v`), followed by `.venv/bin/ruff check app tests`, `.venv/bin/black --check app tests`, `.venv/bin/isort --check app tests`, and `python3 -m compileall app tests`.
8. **Bounded Autonomous Recovery:** `FAIL -> ROOT CAUSE -> MINIMAL FIX -> RETEST -> REQUIRED REGRESSION`, capped at **3 distinct cycles** per failing gate with **0 byte-identical retries**.

### 10.2 Explicit Capability Boundaries (Truthfulness Contract)
- **Locally Verified:** Static gates, ORM/PostgreSQL repository logic, Alembic revision consistency, FastAPI endpoints, tenant isolation, and mocked AI/RAG control flow.
- **Mocked Provider Results:** Validate routing, caching, single-flight, and error normalization—**not** live NVIDIA NIM uptime, entitlement, or reasoning quality.
- **Live NVIDIA Validation:** Permitted only when explicitly authorized by the owner using synthetic inputs, strict request/token budgets, and redacted logs.
- **Browser-Observed Results:** Validate observable local DOM/console/network behavior—cannot guarantee pixel-perfect styling across all viewports.
- **Cloud Infrastructure (Render / Remote Neon):** Requires authorized staging access and cannot be certified from local tests alone.

### 10.3 Pre-Phase-5 Verification Gate & NVIDIA Nemotron-3.5 Cutover (2026-11-27)
- **Offline Suite:** `634 passed, 21 warnings in 27.20s` (`Phase 1`: `30`, `Phase 2`: `76`, `Phase 3`: `168`, `Phase 4`: `360`; 0 external AI calls).
- **Database & Schema:** `alembic heads` == `alembic current` == `0008 (head)`; `policy_chunks.embedding` verified as `vector(2048)` with `ix_policy_chunks_embedding_hnsw` (`halfvec(2048) halfvec_cosine_ops`).
- **Live NVIDIA NIM Verification (Synthetic Inputs, `AI_MAX_RETRIES=0`, `[REDACTED]`):**
  - Retired `410 Gone` models detected & marked `DEPRECATED`/`BLOCKED`: `meta/llama-3.2-11b-vision-instruct`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`, `nvidia/nemotron-3-embed-1b`.
  - Verified active `HTTP 200` replacements: `nvidia/nemotron-3.5-bolt-e4b` (Small), `nvidia/nemotron-3.5-lightning-30b-a3b` (Large), `nvidia/nemotron-3.5-super-vl-120b-a12b` (Advanced), `nvidia/nemotron-3.5-embed-1b` (2048-dim Embedding).
  - Controlled live RAG & Release Gate (`matrix_d`) validated with `0`-call SHA-256 cache hits and clean DB rollback.
- **Local Browser Inspection:** Verified `/api/v1/health` (`200`), `/api/openapi.json` (`200`), `/api/v1/policies` (`200`), and `/api/docs` (`swagger-ui.css` `200` after non-prod `style-src` CSP fix).

### 10.4 Strict NVIDIA-Only 4-Role Live & Headed-Browser Verification Campaign (`2026-12-27`)
- **Offline Tests:** Intentionally **NOT VERIFIED / NOT RUN** during this `2026-12-27` live-only campaign (`pytest`, `ruff`, `black`, `isort`, `compileall` were prohibited from re-running; Section 10.3 `634` and Phase 8 `599` counts remain historical baselines).
- **Database Invariant (`talentforge_test`):** `alembic heads` == `alembic current` == `0008 (head)`; `policy_chunks.embedding` is `vector(2048)` with `ix_policy_chunks_embedding_hnsw` (`halfvec(2048) halfvec_cosine_ops`).
- **Live Model & Browser Results (`AI_MAX_RETRIES=0`, synthetic inputs):**
  - **`LIVE PASS`:** `small` (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` with `chat_template_kwargs={"enable_thinking": False}`, replacing `poolside/laguna-xs-2.1` after `nvidia/nemotron-3.5-bolt-e4b` `ReadTimeout > 45s`), `large` (`nvidia/nemotron-3.5-lightning-30b-a3b`), and `advanced` (`nvidia/nemotron-3.5-super-vl-120b-a12b`) across `AIEngine`/`ModelRouter`, `AICache`, and `9/9` visible headed Chrome workflows (`0` console errors, `0` page errors).
  - **`BLOCKED`:** `embedding` (`nvidia/nemotron-3.5-embed-1b` & `nvidia/nemotron-3.5-embed-8b` return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries; `0/11` hosted `nvidia/*` embeddings callable; self-hosted NIM container `NOT FEASIBLE` on Apple M2 macOS).
  - **`NOT VERIFIED`:** Live NVIDIA-embedded PDF/DOCX ingestion/query retrieval and Cloud Render/Neon staging.
