---
name: talentforge-subphase
description: >-
  Authoritative autonomous subphase execution workflow for TalentForge AI.
  Use this skill whenever the user approves a subphase for implementation, asks to implement an approved subphase, or runs /talentforge-subphase.
---

# TalentForge AI — Subphase Execution Workflow

```text
Command: /talentforge-subphase
Execution Mode: AUTONOMOUS IMPLEMENTATION & VERIFICATION LOOP
Authoritative Governance: docs/ENGINEERING_EXECUTION_STANDARD.md
Plan Input: Approved Transient Subphase Implementation Plan (Conversation Artifact)
Permanent Report Target: docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md
Walkthrough Output: Transient Downloadable Final Walkthrough (.md Conversation Artifact)
Chat Output Policy: CONCISE STATUS ONLY (Full Historical Evidence in Permanent Report & Walkthrough Artifact)
```

---

## 1. Overview & Execution Mandate

This skill defines the autonomous execution contract for implementing and verifying an approved subphase across **TalentForge AI** (Phases 0 through 10+). It serves as **Prompt 2 of the Authoritative Two-Prompt Human Lifecycle**.

When invoked, the agent MUST execute the entire single autonomous loop from start to finish without requiring intermediate user prompts for testing, bug fixing, current-phase regression, dynamic all-previous-phase regression, 8 senior engineering audits, documentation synchronization, permanent 29-section report generation, master plan updates ($\le 100$ new lines), or transient walkthrough creation. There is no normal Prompt 4; all verification is completed within this autonomous invocation.

---

## 2. The Four-Artifact Model & Working Flow

Implementation begins **ONLY** when an approved transient implementation plan exists:

1. **Plan Input (Artifact 2):** Read the approved transient implementation plan from the conversation context. Verify it matches the current repository baseline.
2. **Permanent Master Phase Plan (Artifact 1):** Must already exist from Stage A before subphase planning/execution. Post-execution (Stage C), `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md` receives ONLY a concise status/DoD update ($\le 100$ new non-blank lines).
3. **Permanent Subphase Completion Report (Artifact 3):** `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md` receives the full 29-section canonical report with empirical evidence.
4. **Transient Final Walkthrough (Artifact 4):** Post-execution, generate the complete 45-point final evidence walkthrough as a native downloadable conversation artifact (`<appDataDir>/brain/<conversation-id>/walkthrough.md`) with `ArtifactMetadata` (`UserFacing: true`, `RequestFeedback: false`), exportable on-demand via the Auxiliary Pane Three-Dots menu (`⋮` -> "Export Artifact") to `/Users/sujal/Downloads/`, with fallback to the existing `/Users/sujal/Downloads/TalentForge-Artifacts/` directory or clipboard copy.
5. **Zero Workspace File Pollution:** No temporary workspace workplans or permanent walkthrough files are written to the git workspace repository.

---

## 3. The Bounded Autonomous Execution Loop (Stages A–K)

```text
READ APPROVED TRANSIENT IMPLEMENTATION PLAN (Stage A)
       │
       ▼
VERIFY REPOSITORY BASELINE & PARALLEL RECON (Stages A–B)
       │
       ▼
SYNTHESIZE DEPENDENCIES & SERIALIZED SCOPES (Stage C — Coordinator)
       │
       ▼
IMPLEMENT APPROVED SCOPE ONLY (Stage D — Single-Writer Control)
       │
       ▼
CREATE / UPDATE UNIT TESTS & RUN TARGETED TESTS (Stage E)
       │
       ▼
FIX FAILURES & RE-TEST (Stage I — Max 3 Cycles, 0 Identical Retries)
       │
       ▼
RUN CURRENT + DYNAMIC PREVIOUS + FULL REGRESSIONS (Stage E)
       │
       ▼
RUN RUFF, BLACK, ISORT, COMPILEALL & ALEMBIC HEAD CHECK (Stage E)
       │
       ▼
CONDITIONAL LOCAL /browser CHECK (Stage F — UI/Routes/Docs Only)
       │
       ▼
SECURITY AUDIT + 8-VIEW SENIOR AUDIT + VERIFIER VERDICT (Stages G–H)
       │
       ▼
SYNCHRONIZE DOCS + PERMANENT 29-SECTION REPORT + MASTER PLAN (<=100L) (Stage J)
       │
       ▼
CREATE TRANSIENT WALKTHROUGH ARTIFACT (walkthrough.md) (Stage K)
       │
       ▼
EMIT CONCISE FINAL CHAT STATUS & GUIDE MANUAL EXPORT (Stage K)
```

---

## 4. Bounded Loop Reopening Rule & Failure Recovery

If ANY verification gate, static quality check, test assertion, audit view, report quality gate, or documentation consistency check fails during execution:

```text
FAIL ──► ROOT CAUSE ──► MINIMAL FIX ──► RETEST ──► REQUIRED REGRESSION ──► AUDIT ──► CONTINUE
```

- **Bounded Retry Cap:** Maximum **3 distinct autonomous fix-and-retest cycles** per failing gate.
- **No Byte-Identical Retries:** Never repeat an identical failing command or approach without a material diagnostic/code change (Gravitas Invariant 4).
- **Escalation Stop Condition:** Do NOT prompt the user for intermediate failure corrections. However, if a gate still fails after 3 distinct cycles or hits a genuine external blocker (e.g., missing credentials, unauthorized schema/provider change), **STOP**, preserve state, and report exact failing evidence honestly.

---

## 5. The 8-View Senior Engineering Audits

Every completed subphase MUST pass all 8 audit perspectives:

1. **Senior Architecture Audit:** Modular layout, clean unidirectional dependency flow (`routes` $\rightarrow$ `services` $\rightarrow$ `repositories` $\rightarrow$ `models`), zero cyclic imports.
2. **Senior Code Audit:** Full Python 3.11+ type hints, complete docstrings, clean variable naming, zero dead code.
3. **Senior Security Audit:** Pydantic `repr=False` privacy safeguards, zero hardcoded secrets/keys, parameterized SQLAlchemy queries, safe exception handling (`handle_db_errors`).
4. **Senior Performance Audit:** Async session usage, bulk operations, memory efficiency, target latency $< 50$ms for local operations.
5. **Senior SOLID Audit:** Single Responsibility, Open/Closed, Liskov Substitution, Interface Segregation, Dependency Inversion.
6. **Senior Maintainability Audit:** Modular code structure, reusable base class patterns, self-documenting implementation.
7. **Multi-Tenant Audit:** Mandatory `company_id` scoping on every entity, query, cache key, and log entry. Zero cross-tenant leakage pathways. Dual-tenant scoping on pgvector joins (`chunk.company_id == repo.company_id AND doc.company_id == repo.company_id`).
8. **Provider-Independence Audit:** Zero direct provider SDK coupling (`nvidia_nim`, `openai`, `google.generativeai`). All AI calls routed through `AIEngine` and `ModelRouter`.

---

## 6. Dynamic All-Previous-Phase Regression Resolution

The agent MUST dynamically determine which phases are already completed by inspecting:
- `docs/14_ROADMAP.md`
- Completed phase report directories under `docs/phase_reports/`
- Current repository test suite structure

Do NOT hardcode a static phase list. As future phases (Phase 4, Phase 5, Phase 6, etc.) complete, they automatically enter this regression set.

Regression execution order:
1. Targeted subphase tests
2. Cumulative current phase tests
3. **EVERY PREVIOUSLY COMPLETED PHASE INDEPENDENTLY** (dynamically resolved)
4. Full cumulative project test suite (`PYTHONPATH=. .venv/bin/pytest -v`)

Target pass rate: **100% across all suites**.

If any regression fails (capped at maximum 3 distinct fix/retest cycles per failing gate; 0 byte-identical retries):
`FAIL` $\rightarrow$ `ROOT CAUSE` $\rightarrow$ `MINIMAL FIX` $\rightarrow$ `RETEST` $\rightarrow$ `RERUN IMPACTED PREVIOUS PHASE REGRESSIONS` $\rightarrow$ `RERUN CURRENT PHASE REGRESSION` $\rightarrow$ `RERUN FULL PROJECT REGRESSION` $\rightarrow$ `RERUN AUDITS` $\rightarrow$ `CONTINUE`.

---

## 6.1 RAG-Specific Quality & API Cost Protection Invariants

Whenever a subphase touches RAG or AI:
- **Vector Retrieval Quality:** Cosine distance metric ($s = 1.0 - d$), similarity threshold cutoff ($\ge 0.65$), bounded top-$k$ ($1 \le k \le 50$), chunk/section provenance preservation (document name, page number, section title, chunk index), and minimal token context injection.
- **Dual-Tenant Isolation:** pgvector search joins MUST filter `chunk.company_id == repo.company_id AND doc.company_id == repo.company_id`.
- **API Cost & Limit Protection:** Prefer local deterministic logic (SQL aggregation, Pandas, Scikit-learn) before calling AI. Use tenant-aware SHA-256 prompt caching and single-flight deduplication. Select logical task aliases (`small`, `large`, `advanced`, `embedding`) resolved centrally from `app/core/config.py` and `ModelRouter` (verified active NVIDIA NIM catalog as of Subphase 4.9: `nvidia/nemotron-3.5-bolt-e4b` [small], `nvidia/nemotron-3.5-lightning-30b-a3b` [large], `nvidia/nemotron-3.5-super-vl-120b-a12b` [advanced], `nvidia/nemotron-3.5-embed-1b` [2048-dim embedding]; always check live `app/core/config.py` before citing model IDs). Embed documents on-demand; never re-embed unchanged files. Zero external AI calls during offline unit tests. Zero provider SDK imports in feature modules.

## 6.2 Deep Testing Scope & Capability Boundaries

Every applicable subphase MUST run the deepest local verification Antigravity supports:
1. **Baseline & Discovery:** Baseline `pytest` count, `.venv/bin/alembic heads`, `git status --short`, coverage-gap inspection.
2. **Database & Integration:** PostgreSQL ORM, constraint, repository, and Alembic schema-consistency checks (never substitute SQLite for PostgreSQL-dependent checks).
3. **API & Security:** FastAPI `TestClient`/`AsyncClient` tests, validation/malformed-input/exception/rate-limit tests, multi-tenant + cross-tenant negative cases, prompt-injection & `repr=False`/logging checks.
4. **Mocked AI & RAG:** Task-alias routing, timeout, bounded retry, HTTP 404/410 fail-closed, cache hit/miss, single-flight deduplication, RAG chunking, cosine distance, threshold ($\ge 0.65$), provenance, citation, and 2048-dim enforcement tests.
5. **Conditional Browser Check:** Local `/browser` DOM, form, console, and network inspection on `http://127.0.0.1:8000` with synthetic data only when UI/routes/docs change.
6. **Honest Capability Boundaries:** Distinguish (a) locally verified DB/API/static checks, (b) mocked AI routing/failure checks (not live LLM quality), (c) authorized live NVIDIA checks (synthetic inputs, strict budgets, redacted logs), (d) browser-observed local behavior (not pixel-perfect visual QA), and (e) Render/Neon cloud infrastructure (cannot be certified locally).

---

## 7. Static Analysis Quality Gates

Before declaring completion, code MUST pass all 4 static gates:
1. **Ruff:** `.venv/bin/ruff check app tests` (0 warnings/errors)
2. **Black:** `.venv/bin/black --check app tests` (0 formatting diffs)
3. **isort:** `.venv/bin/isort --check app tests` (0 import ordering diffs)
4. **compileall:** `python -m compileall app tests` (0 syntax/compilation errors)

---

## 8. Canonical Permanent Report & Quality Gate (Artifact 3)

Save the permanent subphase completion report at:
`docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md`

The report MUST strictly follow the standardized 29-section canonical template defined in Section 13 of [docs/ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md).

Before completion, the report MUST pass the **Report Quality Gate**:
- 100% section template compliance in exact sequence.
- Zero placeholder text (`[TODO]`, `TBD`, unpopulated brackets).
- Empirical test commands and exact pass counts captured from terminal runs.
- Complete file inventories with clickable markdown links (`file:///...`).

---

## 9. The 45-Point Transient Final Walkthrough (Artifact 4)

Generate the complete 45-point final evidence walkthrough as a downloadable conversation artifact:
- Location: `<appDataDir>/brain/<conversation-id>/walkthrough.md`
- Metadata: `UserFacing: true`, `RequestFeedback: false`
- Mandatory 45 points:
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
- Zero workspace pollution: Never stored inside the workspace git repository.

### 9.1 Native Artifact UI Export & Manual Download Procedure

Artifact 4 (`walkthrough.md`) is generated exclusively as a **Native Antigravity Conversation Artifact** (`<appDataDir>/brain/<conversation-id>/walkthrough.md`) with `ArtifactMetadata` (`UserFacing: true`, `RequestFeedback: false`). It is presented in the Antigravity conversation UI for review and owner-controlled export:

1. **Primary Native Export (Manual Save Dialog):**
   - Click the **Artifact Card** in the conversation stream to focus it in the right-side **Auxiliary Pane** (`artifactView`).
   - In the Auxiliary Pane header, click the **Three-Dots Menu (`⋮`)** (`more_vert`).
   - Select **"Export Artifact"** (`download`).
   - The native macOS Save Dialog (`NSSavePanel`) opens, pre-populated with `walkthrough.md`.
   - The owner manually selects `/Users/sujal/Downloads/` (or any preferred local folder) and clicks **Save**.
   - Electron copies the source file and displays a confirmation notification: `Artifact exported to <path>`.

2. **Verified Fallback Directory:**
   - If the native UI file dialog is blocked by OS permissions, the existing folder `/Users/sujal/Downloads/TalentForge-Artifacts/` is designated as the supported local directory without creating new folders.

3. **Instant Clipboard Fallback:**
   - The owner may select **"Copy"** (`content_copy`) from the exact same Three-Dots menu (`⋮`) to copy the complete raw Markdown text directly to the system clipboard.

4. **Strict Scripting Prohibitions:**
   - **NEVER** run `cp`, `mv`, `rsync`, Python copying scripts, or shell commands to copy files to Downloads automatically.
   - **NEVER** create directories in `Downloads` or elsewhere via shell scripts.
   - **NEVER** save transient walkthroughs inside the TalentForge workspace or git repository (`.antigravity/`, `.agents/`, `docs/`, etc.).
   - **NEVER** present an internal Brain storage path as the owner's downloaded file.
   - **NEVER** claim a download succeeded until the owner has actually completed the export.

---

## 10. Bounded 8-Role Multi-Agent Engineering Architecture (Stages A through K)

Within `/talentforge-subphase`, the bounded 8-role team operates under the **Single-Writer Invariant** and Gravitas verification hierarchy (`VERDICT: PASS` / `VERDICT: FAIL`):

1. **Stage A (Baseline & Scope — Lead Coordinator / Architect):** Monitors overall execution, emits Gravitas Policy Record, reads approved plan, verifies baseline `pytest` / `alembic heads` / `git status`, and assigns explicit deliverables and dependencies.
2. **Stage B (Parallel Read-Only Reconnaissance):**
   - **Repository Investigator** maps affected modules, models, callers, and migrations.
   - **Security Reviewer** audits baseline tenant isolation, secrets, injection defenses, and NVIDIA provider boundaries.
   - **Test Engineer** maps test coverage gaps and regression suites.
3. **Stage C (Task Synthesis & Dependency Control):** Lead Coordinator relays structured findings across roles and serializes write ownership (using `/plan` internally if multi-file decomposition is needed without extra human prompts).
4. **Stage D (Serialized Implementation — Single-Writer Control):**
   - **Backend Engineer / Reviewer** implements/reviews FastAPI, services, repositories, SQLAlchemy, and migrations.
   - **Frontend Engineer / Reviewer** implements/reviews Jinja2, HTML, Tailwind CSS, and Vanilla JS after Backend contracts lock.
   - Isolated workspaces (`workspace:"share"`) are used only when genuinely safe; Lead Coordinator merges sequentially and never permits concurrent edits to the same shared file.
5. **Stage E (Deep Testing & Regression Hierarchy — Test Engineer):** Executes targeted tests $\rightarrow$ current-phase regression $\rightarrow$ dynamically discovered previous-phase regressions $\rightarrow$ full project regression (`PYTHONPATH=. .venv/bin/pytest -v`, offline mocked AI) + 4 static gates (`ruff`, `black`, `isort`, `compileall`) + Alembic head verification.
6. **Stage F (Conditional Local Browser Verification — Browser / UI Tester):** Invokes `/browser` ONLY when UI templates, routes, or OpenAPI docs change; inspects `http://127.0.0.1:8000` with synthetic data only; verifies DOM, forms, console, and network; cleanly stops server.
7. **Stage G (Independent Security Audit — Security Reviewer):** Audits final git diff, `company_id` scoping, prompt delimiters, `repr=False`, and zero secret/PII leakage.
8. **Stage H (Adversarial Senior Review — `/boost` & Independent Senior Verifier):** `/boost` deep analysis + **Independent Senior Verifier** challenges completion claims, checks raw terminal evidence across all 8 senior audit views, and issues `VERDICT: PASS` or `VERDICT: FAIL`.
9. **Stage I (Bounded Autonomous Recovery):** Coordinator resolves failures via `FAIL -> ROOT CAUSE -> MINIMAL FIX -> RETEST -> REQUIRED REGRESSION` (max 3 distinct cycles; 0 byte-identical retries; stop on external blocker).
10. **Stage J (Documentation & Canonical Report — Lead Coordinator):** Syncs affected `docs/`, writes permanent 29-section report (Artifact 3), passes Report Quality Gate, and syncs Master Phase Plan ($\le 100$ new non-blank lines, Artifact 1).
11. **Stage K (Walkthrough & Clean Stop — Lead Coordinator):** Generates transient downloadable `walkthrough.md` (Artifact 4), verifies `git status`/`git diff`, optionally renders `/generative_ui` summary only if materially helpful, runs `/learn` only for durable owner-approved conventions, emits concise status, and **STOPS**.

### 10.1 Automatic Antigravity Command & Skill Integration Matrix
The Lead Coordinator automatically selects supported commands when relevant—even when the owner only invokes `/talentforge-subphase`:
- **`/gravitas`:** Always active (skill-level invariants, Policy Record, `VERDICT: PASS/FAIL` gate).
- **`/teamwork`:** For coordinated multi-role work; verify runtime availability and fall back cleanly to bounded `invoke_subagent` roles if unavailable.
- **`/swarm`:** For genuinely independent parallel read-only investigations/reviews (or isolated `workspace:"share"` authors).
- **`/boost`:** For complex debugging, architecture/security analysis, and adversarial senior audits (`DeepInvestigator`/`DeepCoder`).
- **`/plan`:** Supplementary internal decomposition only (zero extra human approval cycle).
- **`/browser`:** Conditional UI/route/OpenAPI verification on local loopback only (never on backend-only tasks).
- **`/generative_ui` & `/learn`:** Conditional visual inspection aid (`/generative_ui`) or durable convention capture (`/learn`); never decorative and never fabricated.

---

## 11. Chat Output Policy (Concise Status Only)

The Antigravity chat response for `/talentforge-subphase` MUST NOT output large code walkthroughs, full test logs, or massive audit tables into chat prose. All detailed historical evidence belongs in the permanent completion report and the downloadable walkthrough artifact.

The chat response must output ONLY a concise execution summary:

```markdown
# Subphase <P>.<S> — <Subphase Name> Execution Complete

- **Status:** ✅ COMPLETED & FULLY VERIFIED
- **Permanent Completion Report:** `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md`
- **Downloadable Final Walkthrough:** Transient `.md` artifact attached in conversation UI (`walkthrough.md`)
- **Preferred Local Destination:** `/Users/sujal/Downloads/` (Manual UI Export via Three-Dots `⋮` -> Export Artifact)
- **Verified Fallback Directory:** `/Users/sujal/Downloads/TalentForge-Artifacts/` (or Clipboard Copy)
- **Master Phase Plan:** `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md` (synchronized within <= 100 lines budget)
- **Tests Executed:** <N> Targeted | <N> Cumulative Phase | <N> Full Project (100% Passed)
- **Quality Gates:** Ruff (0 errors) · Black (0 diffs) · isort (0 diffs) · compileall (0 errors)
- **Alembic Head:** <head_rev> (Verified)
- **8 Senior Audits:** All 8 views PASSED
- **Workspace State:** Clean / Zero temporary workspace files created
- **Future Subphases:** Zero future subphases scaffolded or started.

### How to Manually Export to /Users/sujal/Downloads/:
1. Click the **Artifact Card** above (`walkthrough.md`) to open it in the right-side **Auxiliary Pane**.
2. Click the **Three-Dots Menu (`⋮`)** in the top-right header and select **"Export Artifact"**.
3. In the native macOS Save Dialog, select `/Users/sujal/Downloads/` and click **Save**.
```

---

## 12. Non-Negotiable Invariants

- **Single-Writer Protection:** Lead Coordinator alone integrates changes into shared project files and relays findings when direct peer communication is unavailable. Concurrent edits to shared files are strictly prohibited.
- **Bounded Failure Recovery:** Maximum 3 distinct fix/retest cycles per failing gate; zero byte-identical retries; stop and report genuine external blockers.
- **Master Plan Budget:** Maximum 100 new non-blank lines added to `PHASE_<P>_IMPLEMENTATION_PLAN.md` for the subphase. Master plan is NEVER modified during planning or execution before all gates pass.
- **Zero Workspace Artifact Pollution:** No plan files in `.antigravity/` and no walkthrough files in `docs/phase_reports/`.
- **Zero Git Mutations:** Antigravity must NEVER run `git add`, `git commit`, `git push`, `git tag`, or `git amend`. Run `git status` and `git diff` only.
- **Active Inference Provider (NVIDIA Only):** NVIDIA NIM is the exclusive active inference provider. All calls route through `AIEngine -> ModelRouter -> centralized config/registry -> adapter`. Compatible NVIDIA model replacements happen centrally when protocol/dimensions match; incompatible embedding dimensions require explicit owner-approved migration/re-embedding.
- **Database Schema Invariant (Alembic 0008 / 2048-Dim):** Alembic revision head invariant at `0008 (head)`. `policy_chunks.embedding` is `Vector(2048)` indexed via HNSW halfvec cosine index. Zero unauthorized migrations, downgrades, or resets, and never substitute SQLite for PostgreSQL-dependent validation.
- **Zero Hardcoded Secrets:** Consume all keys and secrets from `app.core.config.settings`.
- **Empirical Truthfulness Only:** Every reported number must come directly from executed terminal output; clearly distinguish local, mocked, live NVIDIA, browser-observed, and unverified cloud staging checks.
