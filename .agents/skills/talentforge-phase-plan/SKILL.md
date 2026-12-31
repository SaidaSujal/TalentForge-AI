---
name: talentforge-phase-plan
description: >-
  Authoritative phase and subphase planning workflow for TalentForge AI.
  Use this skill whenever the user asks to plan a phase or subphase, create or update a Phase Master Implementation Plan, reconcile architectural assumptions, or run /talentforge-phase-plan.
---

# TalentForge AI — Phase & Subphase Planning Workflow

```text
Command: /talentforge-phase-plan
Execution Mode: PLANNING ONLY (Zero Code, Zero Migrations, Zero Tests)
Authoritative Governance: docs/ENGINEERING_EXECUTION_STANDARD.md
Artifact Generated: Transient Downloadable Subphase Implementation Plan (.md Conversation Artifact)
Workspace Footprint: ZERO Workspace Files Created / ZERO Repository Mutations
Master Plan Policy: Stage A Bootstrap Required Before Subphase <P>.1; UNTOUCHED During Stage B Subphase Planning
Chat Output Policy: CONCISE STATUS ONLY (No In-Chat Blueprint Dumps)
```

---

## 1. Overview & Purpose

This skill defines the authoritative planning workflow for any Phase or Subphase across **TalentForge AI** (Phases 0 through 10+). It enforces **Stage A (Permanent Phase Master Plan Bootstrap)** before **Stage B (Individual Subphase Planning — Prompt 1 of the Two-Prompt Subphase Lifecycle)**:

- **Stage A (Phase Bootstrap — Once per Phase):** Before planning Subphase `<P>.1`, ensure `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md` (Artifact 1) exists as the concise permanent architectural contract for the entire Phase.
- **Stage B (Individual Subphase Planning — Prompt 1):** Plan one subphase at a time as a **transient, downloadable `.md` conversation artifact** (`<appDataDir>/brain/<conversation-id>/implementation_plan.md`), while keeping the workspace repository clean (zero subphase workspace files created), leaving the existing `PHASE_<P>_IMPLEMENTATION_PLAN.md` untouched during individual subphase planning, and outputting a concise status response in chat. Owner review and approval of `implementation_plan.md` unlocks **Stage C (`/talentforge-subphase`)**.

---

## 2. The Four-Artifact Model

The TalentForge AI engineering workflow strictly distinguishes between four distinct engineering artifacts:

```text
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 1: PERMANENT MASTER PHASE PLAN (PHASE_<P>_IMPLEMENTATION_PLAN.md)              │
│ - Location: docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md       │
│ - Stage A Bootstrap: Created ONCE per Phase BEFORE individual Subphase <P>.1 planning. │
│ - Purpose: Concise permanent architectural contract for the entire Phase.              │
│ - Stage B Policy: UNTOUCHED during individual subphase planning.                       │
│ - Stage C Budget: Maximum 100 NEW NON-BLANK LINES for the completed subphase.          │
│ - PROHIBITED: Walkthroughs, full code, SQL, test matrices, transcripts.                │
└────────────────────────────────────────────────────────────────────────────────────────┘
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 2: TRANSIENT DOWNLOADABLE SUBPHASE IMPLEMENTATION PLAN (implementation_plan)  │
│ - Primary Artifact: Conversation / UI Attachment (<appDataDir>/brain/.../plan)         │
│ - Preferred Export Destination: /Users/sujal/Downloads/ (Manual Owner UI Save)         │
│ - Existing Fallback: /Users/sujal/Downloads/TalentForge-Artifacts/ (Zero Script Copy)  │
│ - Purpose: Exhaustive implementation-ready engineering blueprint (74 points / 18 sec)  │
│ - Persistence: MUST NOT exist in workspace/repository (.antigravity/, .agents/, docs/) │
│ - Downloadable: Exportable on-demand via Auxiliary Pane Three-Dots menu (⋮ -> Export)  │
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
│ - Primary Artifact: Conversation / UI Attachment (<appDataDir>/brain/.../walk)         │
│ - Preferred Export Destination: /Users/sujal/Downloads/ (Manual Owner UI Save)         │
│ - Existing Fallback: /Users/sujal/Downloads/TalentForge-Artifacts/ (Zero Script Copy)  │
│ - Purpose: Complete 45-point evidence-based final implementation walkthrough.          │
│ - Persistence: MUST NOT exist in workspace/repository (.antigravity/, .agents/, docs/) │
│ - Downloadable: Exportable on-demand via Auxiliary Pane Three-Dots menu (⋮ -> Export)  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Prohibited Storage Locations & Files:**
  - DO NOT create `.antigravity/workplans/` or any workspace working plan files.
  - DO NOT create individual subphase plan files in `docs/phase_reports/` (`implementation_plan_phase_<P>_<S>.md`).
  - DO NOT create permanent walkthrough files in `docs/phase_reports/` (`walkthrough_phase_<P>_<S>.md`).
  - DO NOT create premature subphase completion reports before implementation.
  - DO NOT modify an existing Phase master plan during Stage B individual subphase planning (only bootstrap `PHASE_<P>_IMPLEMENTATION_PLAN.md` in Stage A before `<P>.1` if it does not yet exist).

---

## 3. Mandatory Read-First Protocol

Before creating the transient implementation plan, the agent MUST dynamically enumerate and inspect:

1. **Root Governance Files:** [AGENT.md](file:///Users/sujal/TalentForge%20AI/AGENT.md), [PROJECT.md](file:///Users/sujal/TalentForge%20AI/PROJECT.md), [PRD.md](file:///Users/sujal/TalentForge%20AI/PRD.md), [README.md](file:///Users/sujal/TalentForge%20AI/README.md), and all root-level instruction documents.
2. **Recursive `docs/` Tree:** Dynamically enumerate and read EVERY documentation file currently present under `docs/` and its subdirectories (architecture, database design, RAG, security, API design, coding standards, roadmap, threat model). Never rely on a hardcoded file list.
3. **Governance Rules & Skills:** All files under `.agents/rules/` and `.agents/skills/`.
4. **Completed Reports:** All completed Phase and Subphase reports in `docs/phase_reports/`.
5. **Active Phase Master Plan:** `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md`.
6. **Active Source Code:** Current models, repositories, services, migrations, configuration, and test suites.

> **Precedence Rule:** `CURRENT REPOSITORY SOURCE` > `CURRENT ENGINEERING EXECUTION STANDARD` > `CURRENT GOVERNANCE RULES/SKILLS` > `CURRENT PROJECT DOCUMENTATION` > `HISTORICAL SUMMARIES`.

---

## 4. Sequential Planning Workflow & Automatic Command Integration

```text
RECURSIVELY READ ALL GOVERNANCE, DOCS, SOURCE, MODELS & TESTS
  (Gravitas Policy Record + Conditional Read-Only /swarm or DeepInvestigator Recon)
                             │
                             ▼
              VERIFY ENVIRONMENT BASELINE
               (pytest, alembic, git status)
                             │
                             ▼
             RECONCILE ARCHITECTURAL ASSUMPTIONS
       (CURRENT STATE -> REQUIRED STATE -> CHANGE -> REASON)
         (Conditional /plan & /boost Architecture Risk Check)
                             │
                             ▼
      CREATE TRANSIENT DOWNLOADABLE IMPLEMENTATION PLAN
      (<appDataDir>/brain/<conversation-id>/implementation_plan.md)
      (Artifact Metadata: UserFacing=true, RequestFeedback=true)
                             │
                             ▼
         SELF-VALIDATE TRANSIENT IMPLEMENTATION PLAN
               (ANTI-SHALLOW-PLAN QUALITY GATE)
                             │
                             ▼
       VERIFY ZERO WORKSPACE FILES & UNTOUCHED MASTER PLAN
                             │
                             ▼
        EMIT CONCISE STATUS CHAT RESPONSE & STOP
     (ATTACH ARTIFACT CARD & GUIDE OWNER TO MANUAL EXPORT)
```

### 4.1 Automatic Antigravity Capability Usage During Planning
During Prompt 1 (`/talentforge-phase-plan`), the Lead Coordinator automatically applies supported Antigravity capabilities when warranted—without requiring the owner to name them:
- **`/gravitas`:** Always active for grounded read-first reconnaissance, planning-policy depth calibration, and zero unverified claims.
- **`/swarm` / `/boost` (`DeepInvestigator`):** Invoked read-only when cross-module blast radius or unfamiliar subsystems justify parallel codebase/dependency reconnaissance.
- **`/plan`:** Used internally to structure multi-file dependency ordering without introducing extra human approval prompts.
- **`/generative_ui`:** Used optionally only if an interactive visual diagram materially clarifies complex architecture; never replaces `implementation_plan.md`.
- **`/browser`:** Not used for planning unless live UI reference inspection is explicitly required; never forced onto backend-only plans.

---

## 5. The 74-Point Transient Implementation Plan Structure (Artifact 2)

The transient implementation plan generated as a conversation artifact (`implementation_plan.md`) MUST be exhaustive, covering all 74 engineering dimensions across 18 mandatory sections:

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

### 18 Mandatory Sections Breakdown:
1. **Plan Metadata:** Project, phase, subphase, baseline pass counts, Alembic head, status, prerequisites, upstream/downstream dependencies, scope, non-goals, DoR, DoD.
2. **Governance Reconciliation:** Authoritative documents inspected, conflicts resolved, reconciliation table (`CURRENT -> REQUIRED -> CHANGE -> REASON`).
3. **Current Architecture & Boundaries:** Module boundaries, dependency direction, database architecture, service architecture, AI/RAG boundaries, multi-tenant boundaries.
4. **Complete File Inventory:** Categorized table (`NEW`, `MODIFY`, `VERIFY ONLY`, `DELETE ONLY`) with paths, purpose, risk.
5. **File-by-File Engineering Walkthrough:** Mandatory 33-field specification for EVERY affected file (Status, Current State, Purpose, Why Involved, Changes, Classes, Methods, Signatures, Imports, Dependencies, Callers, Callees, Data Flow, DB Ops, Query Behavior, Indexes, Constraints, Tx Behavior, Validation, Error Handling, Security, Tenant Isolation, Soft Delete, Performance, Memory, AI Boundary, Caching, Logging, Observability, Tests, Downstream Contract, Upstream Contract, Compatibility, Out of Scope).
6. **Exact Class/Method Design:** Responsibilities, constructors, attributes, signatures, inputs, outputs, exceptions.
7. **Database Engineering:** Models, tables, columns, relations, FKs, indexes, constraints, soft delete, status lifecycle, transactions, rollback, pgvector distance metrics, threshold, top-k.
8. **RAG Engineering (Where Applicable):** Ingestion to retrieval data pipeline, chunk provenance, thresholding, top-k bounding, context size control.
9. **AI/API Cost Protection:** AI call permission declaration (`YES/NO`), 0 LLM calls in repo/persistence layers, local heuristics first, embedding reuse, token protection.
10. **Security Threat Model:** Threat analysis table (`THREAT -> ATTACK PATH -> CONTROL -> LOCATION -> TEST`).
11. **Test Implementation Blueprint:** Comprehensive deep-testing matrix covering happy paths, boundaries, negatives, PostgreSQL ORM/constraints/Alembic, FastAPI `TestClient`/`AsyncClient` & rate limits, tenant isolation + cross-tenant negative cases, mocked AI routing/404-410/cache/single-flight, RAG chunking/provenance/2048-dim, prompt injection/privacy, and conditional local `/browser` verification (synthetic data only), plus explicit testing capability boundaries.
12. **Regression Plan:** Targeted $\rightarrow$ current phase $\rightarrow$ dynamically resolved previous phases $\rightarrow$ full project $\rightarrow$ 4 static gates (`ruff`, `black`, `isort`, `compileall`) $\rightarrow$ Alembic check.
13. **Eight Senior Audits & 8-Role Assignment Plan:** Concrete PASS/FAIL criteria for Architecture, Code, Security, Performance, SOLID, Maintainability, Multi-Tenant, Provider Independence, plus bounded 8-role responsibilities and Single-Writer serialization plan for Prompt 2.
14. **Documentation Update Plan:** Exact list of affected canonical documentation files.
15. **Master Plan Synchronization Plan:** Exact concise update ($\le 100$ new non-blank lines).
16. **Permanent Completion Report Plan:** Canonical report path and required evidence categories.
17. **Failure/Loop Behavior:** Bounded autonomous loop reopening rule (`FAIL -> ROOT CAUSE -> MINIMAL FIX -> RETEST -> REQUIRED REGRESSION -> AUDIT -> CONTINUE`, capped at **3 distinct cycles** per failing gate with **0 byte-identical retries**; stop on external blockers).
18. **Future Subphase Boundary:** Explicit protection against future subphase feature creep.

---

## 6. Native Artifact UI Export & Manual Download Procedure

Artifact 2 (`implementation_plan.md`) is generated exclusively as a **Native Antigravity Conversation Artifact** (`<appDataDir>/brain/<conversation-id>/implementation_plan.md`) with `ArtifactMetadata` (`UserFacing: true`, `RequestFeedback: true`). It is presented in the Antigravity conversation UI for review and owner-controlled export:

1. **Primary Native Export (Manual Save Dialog):**
   - Click the **Artifact Card** in the conversation stream to focus it in the right-side **Auxiliary Pane** (`artifactView`).
   - In the Auxiliary Pane header, click the **Three-Dots Menu (`⋮`)** (`more_vert`).
   - Select **"Export Artifact"** (`download`).
   - The native macOS Save Dialog (`NSSavePanel`) opens, pre-populated with `implementation_plan.md`.
   - The owner manually selects `/Users/sujal/Downloads/` (or any preferred local folder) and clicks **Save**.
   - Electron copies the source file and displays a confirmation notification: `Artifact exported to <path>`.

2. **Verified Fallback Directory:**
   - If the native UI file dialog is blocked by OS permissions, the existing folder `/Users/sujal/Downloads/TalentForge-Artifacts/` is designated as the supported local directory without creating new folders.

3. **Instant Clipboard Fallback:**
   - The owner may select **"Copy"** (`content_copy`) from the exact same Three-Dots menu (`⋮`) to copy the complete raw Markdown text directly to the system clipboard.

4. **Strict Scripting Prohibitions:**
   - **NEVER** run `cp`, `mv`, `rsync`, Python copying scripts, or shell commands to copy files to Downloads automatically.
   - **NEVER** create directories in `Downloads` or elsewhere via shell scripts.
   - **NEVER** save transient plans inside the TalentForge workspace or git repository (`.antigravity/`, `.agents/`, `docs/`, etc.).
   - **NEVER** present an internal Brain storage path as the owner's downloaded file.
   - **NEVER** claim a download succeeded until the owner has actually completed the export.

---

## 7. Blueprint Self-Validation Gate

Before completing planning, the agent MUST inspect the generated artifact `implementation_plan.md` in the conversation artifact directory. Planning **FAILS** if:

1. Any of the 18 mandatory sections or 74 detailed dimensions is missing or incomplete.
2. Any affected file lacks the mandatory 33-field walkthrough.
3. Any method lacks exact Python signatures or type annotations.
4. Generic statements exist (e.g. "implement repository", "add tests", "ensure tenant isolation").
5. The artifact `implementation_plan.md` was not registered with proper `ArtifactMetadata` (`UserFacing: true`, `RequestFeedback: true`).
6. Any workspace subphase plan/walkthrough file was created in the repository (e.g. under `.antigravity/`, `.agents/`, or `docs/`).
7. An existing Phase master plan was modified during Stage B individual subphase planning (Stage A bootstrap of a missing `PHASE_<P>_IMPLEMENTATION_PLAN.md` is permitted only when explicitly performing Phase-level bootstrap).
8. The detailed blueprint was dumped as raw text into chat prose.
9. Any application code, unit tests, or migrations were created.

If any deficiency is detected, the agent **MUST NOT STOP**; it must complete the missing engineering detail in the artifact first.

---

## 8. Chat Output Policy (Concise Status Only)

The Antigravity chat response for `/talentforge-phase-plan` MUST NOT output the detailed engineering blueprint as chat prose. It must output ONLY a concise status report:

```markdown
# Subphase <P>.<S> — <Subphase Name> Planning Complete

- **Status:** PLANNING COMPLETE — AWAITING PROJECT OWNER APPROVAL
- **Downloadable Implementation Plan:** Transient `.md` artifact attached in conversation UI (`implementation_plan.md`)
- **Preferred Local Destination:** `/Users/sujal/Downloads/` (Manual UI Export via Three-Dots `⋮` -> Export Artifact)
- **Verified Fallback Directory:** `/Users/sujal/Downloads/TalentForge-Artifacts/` (or Clipboard Copy)
- **Workspace State:** Zero workspace files created / Clean repository
- **Master Phase Plan:** Untouched during planning (reconciled post-execution within <= 100 lines budget)
- **Baseline Test Suite:** <N> Passed (100%)
- **Alembic Head:** <head_rev> (Zero migrations created)
- **Application Code / Tests:** Zero code, zero tests, zero migrations implemented.

### How to Manually Export to /Users/sujal/Downloads/:
1. Click the **Artifact Card** above to open it in the right-side **Auxiliary Pane**.
2. Click the **Three-Dots Menu (`⋮`)** in the top-right header and select **"Export Artifact"**.
3. In the native macOS Save Dialog, select `/Users/sujal/Downloads/` and click **Save**.

Approve when ready to begin autonomous execution via `/talentforge-subphase`.
```

---

## 9. Planning Stop Condition

After writing and self-validating the transient implementation plan artifact, verifying zero workspace mutations, and outputting the concise chat status:

1. **STOP IMMEDIATELY.**
2. Do NOT implement application code.
3. Do NOT create tests.
4. Do NOT create migrations.
5. Do NOT begin future subphases.
6. Wait for explicit project-owner approval before starting execution with `/talentforge-subphase`.

