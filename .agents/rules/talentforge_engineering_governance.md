---
trigger: always_on
description: Authoritative workspace-wide engineering governance rules for TalentForge AI
---
# TalentForge AI — Engineering Governance Rules

```text
Scope: Workspace-Wide (TalentForge AI: Phases 0 through 10+)
Authoritative Execution Contract: docs/ENGINEERING_EXECUTION_STANDARD.md
Authoritative Planning Skill: .agents/skills/talentforge-phase-plan/SKILL.md
Authoritative Execution Skill: .agents/skills/talentforge-subphase/SKILL.md
Artifact Architecture: Four-Artifact Model (Master Plan · Transient Downloadable Plan · Canonical Report · Transient Downloadable Walkthrough)
Priority: Highest (Overrides historical summaries, prompt assumptions, and inline requests)
```

---

## 1. Single Authoritative Execution Contract

Every AI agent and developer working on TalentForge AI MUST strictly adhere to the engineering, architectural, testing, auditing, reporting, and verification standards defined in:

> [docs/ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md)

This standard is the single source of truth for all software development activities across all phases.

---

## 2. Mandatory Read-First Protocol

Before starting any planning, implementation, debugging, or documentation task, agents MUST read and digest:

1. [AGENT.md](file:///Users/sujal/TalentForge%20AI/AGENT.md) — Core architecture, tech stack, and multi-tenant rules.
2. [PRD.md](file:///Users/sujal/TalentForge%20AI/PRD.md) — Product requirements and module specifications.
3. [PROJECT.md](file:///Users/sujal/TalentForge%20AI/PROJECT.md) — Project status and module tracking.
4. [docs/ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md) — Unified execution loop and audit standards.
5. **Recursive `docs/` Tree:** Dynamically enumerate and inspect ALL documentation files under `docs/` and subdirectories. Never rely on a hardcoded list.
6. All completed Phase reports in `docs/phase_reports/`.
7. The active master phase plan (`docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md`).
8. Current active source code, database models, repositories, and unit tests.

> **Precedence Rule:** `CURRENT REPOSITORY SOURCE` > `CURRENT ENGINEERING EXECUTION STANDARD` > `CURRENT GOVERNANCE RULES/SKILLS` > `CURRENT PROJECT DOCUMENTATION` > `HISTORICAL SUMMARIES`.

---

## 3. Scope Boundaries & Official Naming

- **Exact Naming:** Always use exact official Phase and Subphase names (e.g. `Subphase 4.3 — Policy Repositories & pgvector Search Engine`). Never invent synonyms.
- **Approved Scope Only:** Implement strictly what is defined in the approved transient implementation plan for the active subphase.
- **Zero Future Subphase Creep:** Never start, implement, or scaffold code, tests, or database tables for future subphases.

---

## 4. The Authoritative Four-Artifact Model & Storage Governance

The TalentForge AI engineering workflow strictly distinguishes between four distinct engineering artifacts:

```text
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ ARTIFACT 1: PERMANENT MASTER PHASE PLAN (PHASE_<P>_IMPLEMENTATION_PLAN.md)              │
│ - Location: docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md       │
│ - Stage A Bootstrap: Created ONCE per Phase BEFORE individual Subphase <P>.1 planning. │
│ - Purpose: Concise permanent architectural contract for the entire Phase.              │
│ - Subphase Planning (Stage B): UNTOUCHED during individual subphase planning.          │
│ - Post-Execution Update (Stage C): <= 100 NEW NON-BLANK LINES for completed subphase.  │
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

### Prohibited Storage Locations
- **DO NOT** create `.antigravity/workplans/` or any workspace working plan files.
- **DO NOT** create individual subphase plan files in `docs/phase_reports/` (`implementation_plan_phase_<P>_<S>.md`).
- **DO NOT** create permanent walkthrough files in `docs/phase_reports/` (`walkthrough_phase_<P>_<S>.md`).
- **DO NOT** append detailed engineering blueprints or walkthroughs into the permanent master phase plan.

---

## 5. Chat Output Policy (Concise Status Only)

Antigravity chat responses MUST remain concise:
- **Planning Turn (`/talentforge-phase-plan`):** Emit ONLY a concise status report pointing to the downloadable conversation artifact, baseline test count, Alembic head, and confirmation of zero code changes. Do NOT dump the blueprint into chat prose.
- **Execution Turn (`/talentforge-subphase`):** Emit ONLY a concise status report with permanent completion report path, downloadable walkthrough artifact notice, verification summary, and confirmation of zero future subphase creep. Do NOT dump raw logs or transcripts into chat.

---

## 6. Multi-Tenant Isolation & Security Invariants

- **Mandatory Tenant Scoping:** Every tenant-scoped database table, repository query, cache key, and telemetry log MUST be filtered by `company_id`.
- **Zero Cross-Tenant Leakage:** Queries without `company_id` filters on tenant-owned entities are strictly prohibited.
- **Dual Tenant Scoping on Vector Search:** pgvector similarity queries MUST enforce `chunk.company_id == repo.company_id AND doc.company_id == repo.company_id`.
- **Secrets Management:** Never hardcode secrets, passwords, or API keys. Consume exclusively from `app.core.config.settings`. Never log secrets or PII.
- **Privacy Safeguards:** Sensitive content fields MUST set `repr=False` in Pydantic models to prevent log leakage.
- **Prompt Injection Defense:** Wrap untrusted user input and retrieved context in explicit delimiters (`[CONTEXT START]`, `[USER QUESTION START]`).
- **Local Logic First:** Prefer SQL, Pandas, and local heuristics before calling AI. Embed documents on-demand; never re-embed unchanged files.

---

## 7. Provider Independence & Abstraction

- **Zero Direct Provider SDK Coupling:** Feature modules, services, repositories, and routes must NEVER import provider-specific SDKs (`google.generativeai`, `openai`, `nvidia_nim`).
- **Abstract AI Routing:** All AI calls must resolve task aliases through `AIEngine` and `ModelRouter`.

---

## 8. Testing, Quality Gates & Bounded Autonomous Loop Reopening

- **Deep Testing Scope:** Every applicable subphase MUST execute baseline checks (`pytest`, `alembic heads`, `git status`), targeted unit/integration tests, PostgreSQL ORM/constraint/Alembic checks, FastAPI `TestClient`/`AsyncClient` validation & rate-limit tests, multi-tenant + cross-tenant negative tests, mocked AI routing/404-410/cache/single-flight/timeout/retry tests, RAG chunking/cosine/threshold/provenance/citation/2048-dim tests, prompt-injection/privacy tests, and conditional local `/browser` verification using synthetic data only.
- **Capability Boundaries (Honesty Contract):** Local tests must make 0 real NVIDIA API calls (mocked AI validates routing/failures, not live LLM quality). Live NVIDIA calls require explicit owner authorization, synthetic inputs, strict budgets, and redacted logs. Automated browser checks validate observable local behavior, not pixel perfection. Cloud Render/Neon validation requires authorized staging access.
- **Dynamic Regression Across All Completed Phases:** Targeted subphase tests $\rightarrow$ current phase cumulative regression $\rightarrow$ dynamic regression of ALL previously completed phases $\rightarrow$ full project regression (`pytest -v`). 100% pass rate required.
- **4 Static Quality Gates:** Ruff (`0 errors`), Black (`0 diffs`), isort (`0 diffs`), compileall (`0 errors`).
- **8-View Senior Engineering Audit:** Architecture, Code Quality, Security, Performance, SOLID, Maintainability, Multi-Tenant, and Provider Independence.
- **Bounded Loop Reopening Rule:** If ANY test, static check, audit view, or report gate fails during execution, immediately reopen the loop autonomously: `FAIL` $\rightarrow$ `ROOT CAUSE` $\rightarrow$ `MINIMAL FIX` $\rightarrow$ `RETEST` $\rightarrow$ `RERUN REQUIRED VALIDATION`. Enforce a hard cap of **maximum 3 distinct fix/retest cycles** per failing gate with **0 byte-identical retries** (Gravitas Invariant 4). Do not prompt the user for intermediate failure fixes; stop and report genuine external blockers after 3 failed cycles.

---

## 9. Reporting & Permanent Evidence

- **29-Section Canonical Report:** Every subphase completion report must strictly follow the standardized 29-section format and pass the mandatory Report Quality Gate.
- **Empirical Truthfulness Only:** Every reported result MUST include exact executed command(s), actual pass counts, and real outputs captured directly from terminal runs. Zero fabrication.

---

## 10. Git Operations Prohibition

- **Inspection Only:** Antigravity may run `git status`, `git diff`, and `git diff --stat`.
- **Strictly Prohibited:** Antigravity must NEVER run `git add`, `git commit`, `git push`, `git tag`, `git amend`, or release commands. The project owner manages all Git lifecycle operations manually.

---

## 11. The Authoritative Phase Bootstrap & Two-Prompt Subphase Lifecycle

- **Stage A — Permanent Phase Master Plan Bootstrap (Once per Phase, Before Subphase `<P>.1` Planning):**
  - Create `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md` (Artifact 1) defining the exact Phase name, all exact subphase names/sequence, scope/dependencies/boundaries, shared architecture/DB/tenant/security/AI-routing/testing/reporting contracts, Phase DoR/DoD, and future-phase boundaries. Do NOT copy detailed subphase blueprints into it.
  - Review & verify before beginning individual Subphase `<P>.1` planning.
- **Stage B & Stage C — Standard Subphase Lifecycle (One Subphase at a Time, Exactly 2 Prompts):**
  1. **Stage B — Prompt 1 (`/talentforge-phase-plan`):** Plan one subphase at a time $\rightarrow$ generate exhaustive downloadable `implementation_plan.md` artifact (Artifact 2) in conversation UI $\rightarrow$ STOP for review & approval. Zero workspace files created. Existing Master Phase Plan remains untouched during individual subphase planning.
  2. **Stage C — Prompt 2 (`/talentforge-subphase`):** Complete autonomous execution end-to-end $\rightarrow$ coordinate bounded 8-role team $\rightarrow$ code $\rightarrow$ unit tests $\rightarrow$ targeted tests $\rightarrow$ current-phase regression $\rightarrow$ dynamic ALL-previously-completed-phase regression $\rightarrow$ full project regression $\rightarrow$ 4 static quality gates $\rightarrow$ 8 senior engineering audits $\rightarrow$ permanent 29-section report in `docs/phase_reports/` (Artifact 3) $\rightarrow$ master plan sync ($\le 100$ new non-blank lines) $\rightarrow$ documentation sync $\rightarrow$ transient downloadable `walkthrough.md` artifact in conversation UI (Artifact 4) $\rightarrow$ STOP before the next subphase until owner approval.
- **Plan Correction Exception Case (Maximum 3 Prompts):**
  1. **Prompt 1:** `/talentforge-phase-plan`
  2. **Prompt 2 (Optional):** `/goal` (reconcile plan artifact $\rightarrow$ STOP for approval)
  3. **Prompt 3:** `/talentforge-subphase` (complete autonomous execution $\rightarrow$ STOP)
- **No Normal Prompt 4:** Testing, fixing, regressions, audits, documentation, reports, and walkthroughs are mandatory autonomous components of `/talentforge-subphase`. Separate verification prompts are prohibited in the standard lifecycle.

---

## 12. Bounded 8-Role Multi-Agent Architecture, Command Integration & Single-Writer Invariant

- **Bounded 8-Role Team Structure (With Scope, Deliverables, Dependencies & Reporting):**
  1. **Lead Coordinator / Architect (Monitor & Single Writer):** Owns scope, task decomposition, dependency control, architecture conformance, Single-Writer integration, bounded retry control, doc sync, and Artifacts 1/3/4. Monitors all agents and collects deliverables.
  2. **Repository Investigator (Read-Only):** Architecture, dependencies, source, `docs/`, and database reconnaissance; reports structured file/line maps to Coordinator.
  3. **Backend Engineer / Reviewer (Scoped):** FastAPI routes, Pydantic schemas, Services, SQLAlchemy repositories, and Alembic migrations; submits scoped diffs/reviews to Coordinator.
  4. **Frontend Engineer / Reviewer (Scoped):** Jinja2 templates, HTML, Tailwind CSS, and Vanilla JS; builds/reviews UI after Backend API contracts stabilize.
  5. **Test Engineer (QA & Gates):** Test design, execution, coverage-gap analysis, dynamic phase regressions, and 4 static quality gates; reports raw terminal outputs to Coordinator and Role 8.
  6. **Security Reviewer (Read-Only):** Independent audit of secrets, `repr=False`, prompt injection, `company_id` multi-tenant isolation, and `AIEngine`/`ModelRouter`/NVIDIA boundaries; blocks closure on FAIL.
  7. **Browser / UI Tester (Conditional Local Inspector):** Drives Chrome DevTools (`/browser`) against `http://127.0.0.1:8000` using synthetic data ONLY when UI/routes/docs change; never uploads confidential HR data; cleanly stops server.
  8. **Independent Senior Verifier (Adversarial Audit):** Independently challenges diffs, raw test evidence, and completion claims across all 8 senior views, issuing final `VERDICT: PASS` or `VERDICT: FAIL`.
- **Structured Relay & Peer Communication:** Agents exchange structured findings (file paths, line numbers, raw outputs, risks, blockers). Use native peer messaging where supported (e.g., `/swarm` board); otherwise the Lead Coordinator acts as the structured relay. Never claim direct agent communication occurred without evidence.
- **Single-Writer Safety Invariant:** Read-only investigations and reviews may run in parallel. Isolated workspaces (`workspace:"share"`) are permitted only when safe and verified; shared repository mutations, migrations, and shared test runs are serialized strictly through the Lead Coordinator. Concurrent edits to the same file are prohibited.
- **Automatic Antigravity Command & Skill Integration:** While `/talentforge-phase-plan`, `/talentforge-subphase`, and `/gravitas` remain the authoritative entrypoints, the Lead Coordinator automatically invokes supported capabilities when relevant (without requiring the owner to name them): `/teamwork` (bounded team coordination, falling back to subagents if unavailable), `/swarm` (genuinely independent parallel recon/reviews), `/boost` (deep reasoning & adversarial senior audits), `/plan` (internal Stage C decomposition without extra approval prompts), `/browser` (conditional local UI verification only), `/generative_ui` (material visual/test clarity), and `/learn` (durable convention capture). Always verify runtime availability; never invoke commands merely for decoration or claim unavailable commands ran.

---

## 13. Active Provider & Database Invariants

- **Active Inference Provider (NVIDIA Only):** NVIDIA NIM is the exclusive active inference provider. Groq, Together AI, Ollama, or unauthorized provider switching are strictly prohibited. All calls route through `AIEngine -> ModelRouter -> centralized config/registry -> BaseAIClient adapter -> NVIDIA NIM`. Compatible NVIDIA model replacements are handled centrally whenever protocol and capabilities (including embedding dimensions) permit—never claim a replacement is one-file-only if dimension or protocol changes require migration/re-embedding.
- **HTTP 404/410 Error Contract:** Normalized as non-transient with 0 retries. Retired models do not enter retry or fallback loops.
- **Database Schema Invariant (Alembic 0008 / 2048-Dim):** Alembic revision head invariant at `0008 (head)`. `policy_chunks.embedding` is `Vector(2048)` indexed via HNSW halfvec cosine index. Backward compatibility for legacy 1024-dim models is maintained in model configuration without altering the active 2048-dim retrieval path. Zero unauthorized migrations, downgrades, or resets; never substitute SQLite for PostgreSQL-dependent validation.
- **Strict Prohibition on Automated Downloads Copying:** Scripts must never copy, move, or automatically export files to `~/Downloads/`. Artifact export is strictly an owner-controlled manual UI action. Preferred destination: `/Users/sujal/Downloads/`; existing directory fallback: `/Users/sujal/Downloads/TalentForge-Artifacts/`.
