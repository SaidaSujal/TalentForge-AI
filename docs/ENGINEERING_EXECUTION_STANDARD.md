# TalentForge AI — Engineering Execution Standard
## Permanent Authoritative Repository-Wide Subphase Engineering & Verification Contract

```text
Document ID: DOC-ENG-STD-001
Version: 14.1.0 (Unified Authoritative Execution Standard — Four-Artifact Model, Stage A Phase Master Plan Bootstrap & 2-Prompt Subphase Lifecycle)
Status: PERMANENT AUTHORITATIVE GOVERNANCE STANDARD (Single Source of Truth)
Scope: Repository-Wide (All Phases & Subphases: Phases 0 through 10+)
Enforcement: Mandatory for every AI agent and developer working on TalentForge AI
```

---

## 1. Overview & Purpose

This document establishes the single authoritative, immutable engineering execution contract for all planning, implementation, testing, auditing, and documentation activities across the **TalentForge AI** codebase.

Every future implementation plan, subphase task, or code modification MUST adhere to this standard. Future implementation plans must reference this standard directly rather than duplicating workflow text.

---

## 2. Mandatory Read-First Process

Before starting any planning, implementation, debugging, or documentation task, every agent MUST inspect and digest the following authoritative governance files:

1. [AGENT.md](file:///Users/sujal/TalentForge%20AI/AGENT.md) — Core project rules and architectural constraints.
2. [PRD.md](file:///Users/sujal/TalentForge%20AI/PRD.md) — Product requirements and module specifications.
3. [PROJECT.md](file:///Users/sujal/TalentForge%20AI/PROJECT.md) — Project status and module tracking.
4. [README.md](file:///Users/sujal/TalentForge%20AI/README.md) — Setup and overview.
5. **Recursive `docs/` Tree:** Dynamically enumerate and read EVERY documentation file currently present under `docs/` and its subdirectories (architecture, database design, RAG, security, API design, coding standards, roadmap, threat model). Never rely on a hardcoded list.
6. All governance rules under `.agents/rules/` and skills under `.agents/skills/`.
7. All completed Phase reports (Phase 1, Phase 2, Phase 3, and active Phase reports).
8. Active master phase implementation plan (`docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md`).
9. Current active source code, database models, repositories, and unit tests.

> **Precedence Rule:** `CURRENT REPOSITORY SOURCE` > `CURRENT ENGINEERING EXECUTION STANDARD` > `CURRENT GOVERNANCE RULES/SKILLS` > `CURRENT PROJECT DOCUMENTATION` > `HISTORICAL SUMMARIES`.

---

## 3. Repository Baseline Verification

Before taking any modifying action, the environment baseline MUST be verified:

1. Execute full pytest suite (`PYTHONPATH=. .venv/bin/pytest`) and confirm test pass count against the expected baseline.
2. Execute Alembic head check (`.venv/bin/alembic heads`) and verify current migration revision.
3. Inspect Git working directory state (`git status`) to ensure clean state or document existing uncommitted changes.
4. Report any baseline mismatch immediately before proceeding.

---

## 4. Implementation Rules & Scope Boundaries

1. **Approved Scope Only:** Implement strictly what is defined in the approved transient implementation plan for the active subphase.
2. **Zero Unapproved Feature Creep:** Never add extra endpoints, fields, UI features, or model abstractions not specified in the plan.
3. **Never Touch Future Subphases:** Do not start, implement, or scaffold code, tests, or persistent tables belonging to subsequent subphases.
4. **Preserve Existing Contracts:** Maintain backward compatibility with all previously completed phases and subphases.

---

## 5. Security & Privacy Rules

1. **Zero Secret Leakage:** Never hardcode secrets, API keys, or JWT keys. Always consume from `app.core.config.settings`.
2. **Untrusted User Input:** Treat all document content, uploaded files, and query strings as untrusted data.
3. **Pydantic Repr Protection:** Sensitive content fields MUST set `repr=False` in Pydantic models to prevent text leakage into server logs or stack traces.
4. **Prompt Injection Defense:** Wrap user input and retrieved context in explicit delimiters (`[CONTEXT START]`, `[USER QUESTION START]`).
5. **No Code Execution:** Never execute LLM output or user payload text as shell/Python code.

---

## 6. Multi-Tenant Isolation Rules

1. **Mandatory Tenant Scoping:** Every tenant-scoped database table, repository query, cache key, and telemetry log MUST be filtered by `company_id`.
2. **Zero Cross-Tenant Data Leakage:** Queries without `company_id` filters on tenant-owned entities are strictly prohibited.
3. **Dual Tenant Protection on Vector Joins:** Vector search joins between `policy_chunks` and `policy_documents` must explicitly predicate on `PolicyChunk.company_id == company_id` AND `PolicyDocument.company_id == company_id`.
4. **Pre-wired Architecture:** Even in single-tenant V1 mode, `company_id` MUST be passed through all service and repository interfaces.

---

## 7. Provider Independence, AI Cost Protection & RAG Quality Contract

1. **Zero Direct Provider SDK Coupling in Feature Modules:** Services, parsers, chunkers, repositories, and routes must NEVER import provider-specific SDKs (e.g. `google.generativeai`, `openai`, `nvidia_nim`).
2. **Abstract AI Routing:** All AI calls resolve task aliases (`policy_reasoning`, `embedding`, etc.) through `AIEngine` and `ModelRouter`.
3. **Config-Driven Swapping:** Switching compatible hosted models requires only centralized `.env` / configuration updates—zero feature code rewrites—provided API protocol and capabilities (including the 2048-dim vector contract) remain compatible; incompatible vector dimensions require an explicit migration and re-embedding plan.
4. **API Limit & Token Cost Protection:** Prefer local deterministic logic (SQL aggregation, Pandas, Scikit-learn, rule engines) before invoking AI. Implement tenant-aware SHA-256 prompt response caching and single-flight deduplication. Route via logical roles (`small`, `large`, `advanced`, `embedding`) resolved centrally from `app/core/config.py` and `ModelRouter` (strictly `nvidia/*` active catalog as of `2026-12-27`: `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` [small, `LIVE PASS`], `nvidia/nemotron-3.5-lightning-30b-a3b` [large, `LIVE PASS`], `nvidia/nemotron-3.5-super-vl-120b-a12b` [advanced, `LIVE PASS`], `nvidia/nemotron-3.5-embed-1b` [2048-dim, externally `BLOCKED` on hosted NVCF]; always verify live config rather than copying stale IDs). Embed documents on-demand; never re-embed unchanged files. Zero external AI calls during unit tests (all test fixtures must be mocked offline).
5. **RAG Retrieval Quality over Volume:** Vector search must enforce strict tenant isolation (`chunk.company_id == company_id` AND `doc.company_id == company_id`), cosine distance metrics ($s = 1.0 - d$), bounded top-$k$ ($1 \le k \le 50$, default 3–5), sensible similarity thresholds ($\ge 0.65$), chunk/section provenance preservation (document name, page number, section title, chunk index), irrelevant-chunk rejection, and minimal token context injection to prevent token budget exhaustion.

---

## 8. Testing, Capability Boundaries & Regression Rules

1. **Deep Testing Checklist (Where Applicable):** Execute baseline (`pytest`, `alembic heads`, `git status`), coverage-gap analysis, unit/boundary/error tests, PostgreSQL ORM/constraint/migration checks (no SQLite substitution for PostgreSQL-dependent checks), FastAPI `TestClient`/`AsyncClient` + validation/rate-limit tests, multi-tenant + cross-tenant negative tests, mocked AI routing/alias/timeout/retry/HTTP 404-410/cache/single-flight tests, RAG chunking/retrieval/threshold/provenance/citation/2048-dim tests, prompt-injection & `repr=False`/logging privacy tests, and conditional local `/browser` inspection using synthetic data only.
2. **No Real Network Calls & Capability Boundaries:** Local tests must make 0 real NVIDIA API calls. Clearly distinguish locally verified checks, mocked provider tests (which validate routing/errors, not live LLM quality), authorized live NVIDIA checks (synthetic inputs, strict budgets, redacted logs), browser-observed local behavior (not pixel-perfect visual QA), and external Render/Neon infrastructure (requiring authorized staging access).
3. **Dynamic All-Previous-Phase Regression:** Every subphase execution MUST dynamically discover all previously completed phases from the authoritative repository state (`docs/14_ROADMAP.md` and completed phase report directories under `docs/phase_reports/`). Do NOT hardcode phase lists. Automatically execute targeted subphase tests $\rightarrow$ current phase cumulative regression $\rightarrow$ regression suite for **EVERY PREVIOUSLY COMPLETED PHASE** dynamically $\rightarrow$ full cumulative project regression suite.
4. **Pass Rate Target:** 100% test pass rate required across all existing and new test files. If any regression fails, autonomously diagnose root cause, implement minimal fix, and rerun the entire test hierarchy within the bounded recovery limit.

---

## 9. Static Analysis Quality Gates

Before declaring any implementation ready, code MUST pass all 4 static quality gates:

1. **Ruff:** `.venv/bin/ruff check app tests` (0 warnings/errors)
2. **Black:** `.venv/bin/black --check app tests` (0 formatting diffs)
3. **isort:** `.venv/bin/isort --check app tests` (0 import ordering diffs)
4. **compileall:** `python -m compileall app tests` (0 syntax/compilation errors)

---

## 10. Senior Engineering Audit Mandate

Every completed subphase must undergo an exhaustive 8-view Senior Engineering Audit:

1. **Senior Architecture Audit:** Clean modular layout, unidirectional dependencies, zero cyclic imports.
2. **Senior Code Audit:** Python 3.11+ type hints, docstrings, clean variable naming, no dead code.
3. **Senior Security Audit:** `repr=False` privacy, prompt injection defenses, 0 hardcoded keys, safe exceptions.
4. **Senior Performance Audit:** Memory efficiency, bounded loops, minimal allocation overhead, target latency $< 50$ms for local operations.
5. **Senior Maintainability Audit:** Clean design patterns, modular extensibility, self-documenting code.
6. **Senior SOLID Audit:** Single Responsibility, Open/Closed, Liskov Substitution, Interface Segregation, Dependency Inversion.
7. **Multi-Tenant Audit:** Tenant `company_id` scoping intact, zero cross-tenant leakage pathways.
8. **Provider-Independence Audit:** 0 provider SDK coupling, generic Pydantic contracts.

---

## 11. Execution Loop Contract

Every subphase implementation MUST execute this exact sequential loop:

```text
READ APPROVED TRANSIENT IMPLEMENTATION PLAN (Stage A)
       │
       ▼
VERIFY REPOSITORY BASELINE & PARALLEL RECON (Stages A–B)
       │
       ▼
SYNTHESIZE DEPENDENCIES & SERIALIZED SCOPES (Stage C — Single-Writer)
       │
       ▼
IMPLEMENT APPROVED SCOPE ONLY (Stage D)
       │
       ▼
CREATE / UPDATE UNIT TESTS & RUN TARGETED TESTS (Stage E)
       │
       ▼
FIX FAILURES & RE-TEST (Stage I — Max 3 Cycles, 0 Identical Retries)
       │
       ▼
RUN CURRENT + DYNAMIC PREVIOUS + FULL PROJECT REGRESSION (Stage E)
       │
       ▼
RUN RUFF, BLACK, ISORT, COMPILEALL, ALEMBIC HEAD & GIT DIFF (Stage E)
       │
       ▼
CONDITIONAL LOCAL /browser CHECK (Stage F — UI/Routes/Docs Only)
       │
       ▼
SECURITY AUDIT + 8-VIEW SENIOR AUDIT + VERIFIER VERDICT (Stages G–H)
       │
       ▼
SYNCHRONIZE CANONICAL DOCS + 29-SECTION REPORT + MASTER PLAN (<=100L) (Stage J)
       │
       ▼
CREATE TRANSIENT DOWNLOADABLE FINAL WALKTHROUGH ARTIFACT (walkthrough.md) (Stage K)
       │
       ▼
EMIT CONCISE FINAL CHAT STATUS, GUIDE MANUAL EXPORT & TERMINATE (Stage K)
```

> **Bounded Autonomous Loop Reopening Rule:** Failure of ANY validation gate, static check, test, documentation consistency check, or audit view MUST immediately reopen the loop (`FAIL -> ROOT CAUSE -> MINIMAL FIX -> RETEST -> REQUIRED REGRESSION`), capped at **maximum 3 distinct fix/retest cycles** per failing gate with **0 byte-identical retries**. Stop and report genuine external blockers instead of fabricating success.

---

## 12. Mandatory Evidence & Truthfulness Rules

1. **Empirical Evidence Only:** Every reported result MUST include exact executed command(s), actual pass counts, and real outputs captured directly from terminal runs.
2. **Zero Fabrication:** Never claim commands were executed when they were not. Never claim tests passed without running them. Never claim files were created or modified when absent or unchanged.
3. **Verifiable Artifacts:** Every claimed output artifact (code, test, report) MUST exist as a physical file on the filesystem and be readable.

---

## 13. Canonical 29-Section Report Template (Artifact 3)

Every permanent subphase completion report stored in `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md` MUST contain all 29 mandatory sections in exact numerical sequence:

1. Subphase Metadata & Executive Summary
2. Baseline Verification
3. Scope & Requirements Traceability
4. Architectural & System Design
5. Data Flow & Sequence Architecture
6. Detailed File-by-File Changes
7. Verification & Code Review Findings
8. Comprehensive Testing & Validation Strategy
9. Complete Test Execution Records
10. Dynamic Regression Suite Execution
11. Full Project Cumulative Regression Results
12. Static Analysis Quality Gates
13. Database & Migration Verification
14. Security & Privacy Audit Findings
15. Performance, Latency & Resource Utilization
16. Multi-Tenant Isolation Verification
17. AI Engine & Provider-Independence Audit
18. Edge Cases, Failure Modes & Resilience
19. Configuration, Environment & Portability
20. Upstream & Downstream Integration Points
21. Documentation Synchronization Record
22. Master Phase Implementation Plan Reconciliation
23. Definition of Ready (DoR) Compliance
24. Definition of Done (DoD) Compliance
25. 8-View Senior Engineering Audit Scorecard
26. Known Limitations & Technical Debt
27. Future Subphase Protection & Explicit Deferred Scope
28. Report Quality Gate Verification
29. Final Sign-off & Terminal Readiness Assessment

---

## 14. Authoritative Four-Artifact Governance & Storage Rules

The TalentForge AI engineering workflow strictly distinguishes between four distinct engineering artifacts:

```text
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 1: PERMANENT MASTER PHASE PLAN (PHASE_<P>_IMPLEMENTATION_PLAN.md)              │
│ - Location: docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md       │
│ - Purpose: Concise permanent architectural contract for the entire Phase.              │
│ - Planning Policy: UNTOUCHED during planning. No detailed subphase blueprints added.   │
│ - Post-Execution Budget: Maximum 100 NEW NON-BLANK LINES for the completed subphase.   │
│ - PROHIBITED: Walkthroughs, full code, SQL, test matrices, transcripts.                │
└────────────────────────────────────────────────────────────────────────────────────────┘
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 2: TRANSIENT DOWNLOADABLE SUBPHASE IMPLEMENTATION PLAN (implementation_plan)  │
│ - Location: Conversation / UI Artifact Attachment ONLY (<appDataDir>/brain/.../plan)  │
│ - Purpose: Exhaustive implementation-ready engineering blueprint (74 points / 18 sec)  │
│ - Persistence: MUST NOT exist in workspace/repository (.antigravity/, .agents/, docs/) │
│ - Downloadable: Available in Antigravity UI for project owner review and approval.     │
└────────────────────────────────────────────────────────────────────────────────────────┘
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 3: PERMANENT CANONICAL SUBPHASE REPORT (phase_<P>_<S>_<subphase_name>.md)     │
│ - Location: docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md       │
│ - Purpose: Canonical 29-section report containing full empirical historical evidence.  │
│ - Creation: Generated ONLY after all tests, regressions, static gates, and audits pass.│
│ - Governance: Not subject to the 100-line master-plan limit.                           │
└────────────────────────────────────────────────────────────────────────────────────────┘
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 4: TRANSIENT DOWNLOADABLE FINAL WALKTHROUGH (walkthrough.md)                  │
│ - Location: Conversation / UI Artifact Attachment ONLY (<appDataDir>/brain/.../walk)   │
│ - Purpose: Complete 45-point evidence-based final implementation walkthrough.          │
│ - Persistence: MUST NOT exist in workspace/repository (.antigravity/, .agents/, docs/) │
│ - Downloadable: Available in Antigravity UI for project owner inspection.              │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### Prohibited Storage Locations & Automation Rules
- **DO NOT** create `.antigravity/workplans/` or any workspace working plan files.
- **DO NOT** create individual subphase plan files in `docs/phase_reports/` (`implementation_plan_phase_<P>_<S>.md`).
- **DO NOT** create permanent walkthrough files in `docs/phase_reports/` (`walkthrough_phase_<P>_<S>.md`).
- **DO NOT** append detailed engineering blueprints or walkthroughs into the permanent master phase plan.
- **DO NOT** automatically copy, move, or export artifacts to `Downloads` using shell commands or scripts (`cp`, `rsync`, Python scripts).
- **DO NOT** create `~/Downloads/TalentForge-Artifacts/` or any other directory automatically.

### Native UI Export & Manual Download Specification
Both `implementation_plan.md` (Artifact 2) and `walkthrough.md` (Artifact 4) are presented exclusively as **Native Antigravity Conversation Artifacts** (`<appDataDir>/brain/<conversation-id>/...`) with standard `ArtifactMetadata`. They are exported manually by the owner through the native IDE UI:
1. **Primary UI Export:** Open artifact in the right-side **Auxiliary Pane** $\rightarrow$ click **Three-Dots Menu (`⋮`)** $\rightarrow$ select **"Export Artifact"** $\rightarrow$ standard macOS Save Dialog (`NSSavePanel`) opens $\rightarrow$ owner manually selects `/Users/sujal/Downloads/` $\rightarrow$ file saved.
2. **Verified Fallback Directory:** If the native UI save dialog is restricted by OS permissions, the existing directory `/Users/sujal/Downloads/TalentForge-Artifacts/` is designated as the supported local destination without creating new folders.
3. **Clipboard Fallback:** The **"Copy"** option in the Three-Dots menu provides an instant system clipboard copy of the raw Markdown source.

### Bounded 8-Role Multi-Agent Engineering Architecture & Command Integration
Subphase execution under `/talentforge-subphase` utilizes a bounded 8-role team governed by the **Single-Writer Invariant** and Gravitas verification (`VERDICT: PASS` / `VERDICT: FAIL`):
- **8 Roles:** (1) Lead Coordinator / Architect (overall monitor, task assignment, dependency control, Single-Writer integration), (2) Repository Investigator (read-only architecture/DB/doc recon), (3) Backend Engineer / Reviewer (FastAPI, services, repositories, SQLAlchemy, migrations), (4) Frontend Engineer / Reviewer (Jinja2, HTML, Tailwind, Vanilla JS), (5) Test Engineer (deep test design, regressions, 4 static gates), (6) Security Reviewer (secrets, `repr=False`, prompt injection, `company_id` isolation, NVIDIA/router boundaries), (7) Browser / UI Tester (conditional local `/browser` check with synthetic data), (8) Independent Senior Verifier (adversarial audit of diffs, logs, and claims issuing `VERDICT: PASS/FAIL`).
- **Relay & Isolation Rules:** Agents exchange structured findings, file paths, raw outputs, risks, and blockers via native peer channels when available or through the Lead Coordinator as structured relay. Only genuinely independent read-only investigations/reviews run in parallel; shared repository mutations are serialized strictly through the Lead Coordinator (isolated `workspace:"share"` only when supported and safe).
- **Automatic Command Integration:** Authoritative commands `/talentforge-phase-plan`, `/talentforge-subphase`, and `/gravitas` remain primary entrypoints; the Coordinator automatically invokes supported capabilities when warranted (`/teamwork`, `/swarm`, `/boost`, `/plan`, conditional `/browser` for UI/routes, `/generative_ui`, `/learn`) after verifying availability and falling back cleanly when restricted or unavailable.
- **Execution Stages (A through K):** Stage A (Baseline & Scope) $\rightarrow$ Stage B (Parallel Read-Only Recon) $\rightarrow$ Stage C (Task Synthesis) $\rightarrow$ Stage D (Serialized Implementation) $\rightarrow$ Stage E (Deep Testing & Regressions) $\rightarrow$ Stage F (Conditional Local Browser Check) $\rightarrow$ Stage G (Security Audit) $\rightarrow$ Stage H (Adversarial Senior Review & `VERDICT`) $\rightarrow$ Stage I (Bounded 3-Cycle Autonomous Recovery) $\rightarrow$ Stage J (Doc Sync, Canonical Report & Master Plan) $\rightarrow$ Stage K (Transient Walkthrough & Clean Stop).

### Active Provider & Database Invariants
- **Active Inference Provider (NVIDIA Only):** NVIDIA NIM is the exclusive active inference provider (`AIEngine -> ModelRouter -> centralized config/registry -> adapter -> NVIDIA NIM`). Unauthorized switching to Groq, Together AI, Ollama, or other providers is prohibited. Compatible NVIDIA model replacements are handled centrally whenever protocol and capabilities match; incompatible embedding dimensions require explicit owner-approved migration/re-embedding. HTTP 404/410 errors are non-transient with 0 retries.
- **Database Schema Invariant (Alembic 0008 / 2048-Dim):** Revision head invariant at `0008 (head)`. `policy_chunks.embedding` is `Vector(2048)` indexed via HNSW halfvec cosine index. Zero unauthorized migrations, downgrades, or resets; never substitute SQLite for PostgreSQL-dependent validation.

### Chat Output Rule (Concise Status Only)
Antigravity chat responses MUST remain concise:
- **Planning Turn:** Report concise status, attached downloadable plan artifact notice, manual export guidance to `/Users/sujal/Downloads/`, baseline test count, Alembic head, and confirmation of zero code changes. Do NOT dump the blueprint into chat.
- **Execution Turn:** Report concise status, permanent report path, attached downloadable walkthrough artifact notice, manual export guidance to `/Users/sujal/Downloads/`, verification summary, and confirmation of zero future subphase creep. Do NOT dump raw logs or transcripts into chat.

---

## 15. The 74-Point Transient Implementation Plan Requirement (Artifact 2)

The downloadable `implementation_plan.md` artifact MUST be exhaustive and cover all 74 engineering dimensions:

1. Project/Phase/Subphase metadata
2. Current repository baseline
3. Prerequisites
4. Existing architecture dependencies
5. Existing source-code inspection findings
6. Existing model inspection
7. Existing repository inspection
8. Existing migration/schema inspection
9. Existing test inspection
10. Exact scope
11. Explicit non-goals
12. Architecture
13. Component responsibilities
14. Complete data flow
15. Control flow
16. File-by-file implementation map
17. Every new file
18. Every modified file
19. Every intentionally untouched file
20. Classes
21. Functions
22. Methods
23. Method responsibilities
24. Important signatures/contracts
25. SQL/query strategy
26. Database constraints
27. Indexes
28. Transaction boundaries
29. Idempotency
30. Error handling
31. Tenant isolation
32. Authentication/authorization boundaries
33. Security controls
34. Validation
35. Logging/privacy
36. Provider independence
37. AIEngine/ModelRouter boundaries
38. AI/API-call minimization
39. Caching/reuse
40. Token/request budgets
41. RAG retrieval quality strategy
42. Chunk/provenance preservation
43. Vector-search strategy
44. Similarity metric/threshold strategy
45. Top-k strategy
46. Irrelevant-context reduction
47. Context-size control
48. Prompt-injection considerations
49. Performance/scalability
50. Failure modes
51. Recovery behavior
52. Testing architecture
53. Unit-test matrix
54. Integration-test matrix
55. Tenant-isolation tests
56. Negative/security tests
57. Current-phase regression
58. Dynamically discovered previous-phase regression
59. Full-project regression
60. Ruff
61. Black
62. isort
63. compileall
64. Alembic verification
65. Eight senior audits
66. Documentation synchronization
67. Permanent canonical report requirements
68. Master-plan synchronization rules
69. Definition of Ready
70. Definition of Done
71. Risks
72. Mitigations
73. Future-subphase boundary protection
74. Expected evidence

---

## 16. The 45-Point Transient Final Walkthrough Requirement (Artifact 4)

The downloadable `walkthrough.md` artifact generated post-execution MUST cover all 45 empirical dimensions:

1. Exact subphase
2. Baseline
3. Final state
4. Every created file
5. Every modified file
6. Every intentionally untouched file
7. Exact implementation changes
8. Architecture
9. Class/function/method changes
10. Data flow
11. Database behavior
12. SQL/query behavior
13. Tenant isolation
14. Security
15. Provider independence
16. AI/API usage
17. Caching/reuse
18. RAG retrieval quality
19. Tests
20. Targeted tests
21. Current-phase regression
22. Every previously completed Phase regression
23. Full project regression
24. Ruff
25. Black
26. isort
27. compileall
28. Alembic
29. All eight senior audits
30. Failures discovered
31. Fixes performed
32. Retesting
33. Documentation changes
34. Permanent report
35. Master-plan update
36. Master-plan line-count verification
37. Future-subphase protection
38. Git status/diff verification
39. Limitations
40. Definition of Done
41. Exact empirical evidence
42. Exact commands actually executed
43. Actual test counts
44. Actual audit outcomes
45. Final verification

---

## 17. The Authoritative Stage A–B–C Phase & Subphase Lifecycle
```text
STAGE A — PERMANENT PHASE MASTER PLAN BOOTSTRAP (ONCE PER PHASE, BEFORE <P>.1):
→ Create docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md (Artifact 1)
→ Concise permanent architectural & execution contract (exact Phase & subphase names, scope, boundaries, shared contracts, DoR/DoD)
→ STOP FOR OWNER REVIEW BEFORE PLANNING SUBPHASE <P>.1

STAGE B — PROMPT 1: INDIVIDUAL SUBPHASE PLANNING (ONE SUBPHASE AT A TIME):
→ /talentforge-phase-plan
→ Dynamically read docs/, root governance, and existing PHASE_<P>_IMPLEMENTATION_PLAN.md
→ Generate exhaustive downloadable implementation_plan.md artifact (Artifact 2)
→ ZERO workspace plan files
→ Master plan UNTOUCHED during individual subphase planning
→ Concise chat status
→ STOP FOR OWNER REVIEW & APPROVAL

STAGE C — PROMPT 2: COMPLETE AUTONOMOUS SUBPHASE EXECUTION
→ /talentforge-subphase
→ Execute approved plan autonomously end-to-end
→ Code -> Unit Tests -> Targeted Tests -> Current Phase Regression
→ Dynamic ALL Completed Previous Phase Regressions -> Full Project Regression
→ 4 Static Quality Gates (Ruff, Black, isort, compileall)
→ 8-View Senior Engineering Audits (Architecture, Code, Security, Performance, SOLID, Maintainability, Multi-Tenant, Provider-Independence)
→ Autonomous Failure Loop Reopening if any gate fails (Fix -> Retest -> Regress)
→ Synchronize all affected canonical documentation
→ Create permanent canonical 29-section report in docs/phase_reports/ (Artifact 3)
→ Synchronize master plan (Artifact 1, <= 100 new non-blank lines)
→ Generate downloadable transient walkthrough.md artifact (Artifact 4)
→ ZERO workspace plan/walkthrough files
→ Concise final chat status & termination

================================================================================

PLAN CORRECTION LIFECYCLE (MAXIMUM 3 PROMPTS — EXCEPTION PATH ONLY):

PROMPT 1: SUBPHASE PLANNING (/talentforge-phase-plan)
PROMPT 2: PLAN RECONCILIATION (/goal — reconcile downloadable plan artifact -> STOP for approval)
PROMPT 3: COMPLETE AUTONOMOUS EXECUTION (/talentforge-subphase -> execute full loop -> STOP)

There is NO NORMAL PROMPT 4. A separate verification prompt is strictly prohibited for standard subphases because testing, fixing, regressions, audits, documentation, reports, and walkthroughs are mandatory parts of /talentforge-subphase. An exceptional verification prompt (/goal) is reserved solely for rare external blocking escalations.
```

---

## 18. Stop Conditions & Autonomous Termination Rules

An implementation task MUST NOT terminate until:
1. Every source code file and test file exists, compiles, and passes 100%.
2. All 4 static quality gates (Ruff, Black, isort, compileall) pass cleanly with zero errors.
3. Alembic migration head is verified unchanged.
4. Permanent Phase Report is saved to `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md` following the 29-section format and passes the Report Quality Gate.
5. Affected canonical documentation is synchronized.
6. Master Phase Implementation Plan is updated within the $\le 100$ lines limit.
7. Transient downloadable walkthrough artifact (`walkthrough.md`) is generated in the conversation UI.
8. Zero workspace pollution exists (clean git status with no stray workplan files).
9. Proof is established that zero future subphases were started.
