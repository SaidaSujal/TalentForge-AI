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
│ - Purpose: Concise permanent architectural contract for the entire Phase.              │
│ - Planning Behavior: UNTOUCHED during planning. No detailed blueprints appended.       │
│ - Post-Execution Update: Maximum 100 NEW NON-BLANK LINES for the completed subphase.   │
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

## 8. Testing, Quality Gates & Autonomous Loop Reopening

- **Dynamic Regression Across All Completed Phases:** Targeted subphase tests $\rightarrow$ current phase cumulative regression $\rightarrow$ dynamic regression of ALL previously completed phases $\rightarrow$ full project regression (`pytest -v`). 100% pass rate required.
- **4 Static Quality Gates:** Ruff (`0 errors`), Black (`0 diffs`), isort (`0 diffs`), compileall (`0 errors`).
- **8-View Senior Engineering Audit:** Architecture, Code Quality, Security, Performance, SOLID, Maintainability, Multi-Tenant, and Provider Independence.
- **Mandatory Loop Reopening Rule:** If ANY test, static check, audit view, or report gate fails during execution, immediately reopen the loop autonomously: `FAIL` $\rightarrow$ `ROOT CAUSE` $\rightarrow$ `FIX` $\rightarrow$ `RETEST` $\rightarrow$ `RERUN REQUIRED VALIDATION`. Do not prompt the user for intermediate failure fixes.

---

## 9. Reporting & Permanent Evidence

- **29-Section Canonical Report:** Every subphase completion report must strictly follow the standardized 29-section format and pass the mandatory Report Quality Gate.
- **Empirical Truthfulness Only:** Every reported result MUST include exact executed command(s), actual pass counts, and real outputs captured directly from terminal runs. Zero fabrication.

---

## 10. Git Operations Prohibition

- **Inspection Only:** Antigravity may run `git status`, `git diff`, and `git diff --stat`.
- **Strictly Prohibited:** Antigravity must NEVER run `git add`, `git commit`, `git push`, `git tag`, `git amend`, or release commands. The project owner manages all Git lifecycle operations manually.

---

## 11. The Authoritative Two-Prompt Human Lifecycle

- **Standard Subphase (Exactly 2 Prompts):**
  1. **Prompt 1 (`/talentforge-phase-plan`):** Generate exhaustive downloadable `implementation_plan.md` artifact in conversation UI $\rightarrow$ STOP for review & approval. Zero workspace files created. Master plan untouched during planning.
  2. **Prompt 2 (`/talentforge-subphase`):** Complete autonomous execution end-to-end $\rightarrow$ code $\rightarrow$ unit tests $\rightarrow$ targeted tests $\rightarrow$ current-phase regression $\rightarrow$ dynamic ALL-previously-completed-phase regression $\rightarrow$ full project regression $\rightarrow$ 4 static quality gates $\rightarrow$ 8 senior engineering audits $\rightarrow$ documentation sync $\rightarrow$ permanent 29-section report in `docs/phase_reports/` $\rightarrow$ master plan sync ($\le 100$ new non-blank lines) $\rightarrow$ transient downloadable `walkthrough.md` artifact in conversation UI $\rightarrow$ concise chat status & termination.
- **Plan Correction Exception Case (Maximum 3 Prompts):**
  1. **Prompt 1:** `/talentforge-phase-plan`
  2. **Prompt 2 (Optional):** `/goal` (reconcile plan artifact $\rightarrow$ STOP for approval)
  3. **Prompt 3:** `/talentforge-subphase` (complete autonomous execution $\rightarrow$ STOP)
- **No Normal Prompt 4:** Testing, fixing, regressions, audits, documentation, reports, and walkthroughs are mandatory autonomous components of Prompt 2 (`/talentforge-subphase`). Separate verification prompts are prohibited in the standard lifecycle.
