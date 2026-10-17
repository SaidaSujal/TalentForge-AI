# TalentForge AI — ChatGPT to Antigravity Prompt Generation Workflow

```text
Document ID: DOC-WF-GPT-AGY-001
Version: 5.0.0 (Authoritative Four-Artifact Model · Two-Prompt Human Lifecycle)
Scope: Workspace-Wide (Phases 0 through 10+)
Authoritative Antigravity Skills:
  - Planning: /talentforge-phase-plan (.agents/skills/talentforge-phase-plan/SKILL.md)
  - Execution: /talentforge-subphase (.agents/skills/talentforge-subphase/SKILL.md)
Authoritative Governance: docs/ENGINEERING_EXECUTION_STANDARD.md
Artifact Architecture: Four-Artifact Model (Master Plan · Transient Downloadable Plan · Canonical Report · Transient Downloadable Walkthrough)
```

---

## 1. Overview & Purpose

This document provides the standard prompt generation contract for **ChatGPT** (or project owners) when driving **Google Antigravity (AGY)** across all phases and subphases of **TalentForge AI**.

Because Antigravity has the authoritative engineering standards, skills, and governance installed directly inside the workspace:
- ChatGPT **DOES NOT NEED** to repeat hundreds of lines of engineering rules in every prompt. Prompts are compressed to only state exact Phase/Subphase name, current stage, and task-specific architectural concerns.
- Antigravity generates the exhaustive engineering blueprint exclusively as a **transient, downloadable `.md` conversation artifact** in the Antigravity UI.
- Antigravity outputs a **CONCISE** status in chat and creates **ZERO** temporary workspace files.
- Antigravity autonomously handles all testing, fixing, current-phase regression, dynamic all-previous-phase regression, 8 senior audits, documentation sync, permanent 29-section report creation, master plan update ($\le 100$ lines), and transient walkthrough generation during `/talentforge-subphase`.

---

## 2. The Two-Prompt Human Lifecycle

The engineering workflow strictly follows an optimized **2-Prompt Human Lifecycle** (maximum 3 prompts if plan reconciliation is requested):

```text
STANDARD SUBPHASE LIFECYCLE (EXACTLY 2 PROMPTS):

┌────────────────────────────────────────────────────────────────────────────────────────┐
│ PROMPT 1: SUBPHASE PLANNING                                                            │
│ Invokes: /talentforge-phase-plan                                                       │
│ Output: Antigravity dynamically reads docs/ & root governance, generates the complete  │
│         74-point blueprint as a transient downloadable .md conversation artifact       │
│         (implementation_plan.md), creates ZERO workspace files, leaves master plan    │
│         untouched, outputs concise chat status, and stops for owner review & approval. │
└──────────────────────────────────────────────────┬─────────────────────────────────────┘
                                                   │
                                                   ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ PROMPT 2: COMPLETE AUTONOMOUS SUBPHASE EXECUTION                                       │
│ Invokes: /talentforge-subphase                                                         │
│ Output: Antigravity reads approved transient plan, executes autonomous 21-step loop:   │
│         code -> unit tests -> targeted tests -> current-phase regression               │
│         -> dynamic ALL-previously-completed-phase regression -> full project regression│
│         -> 4 static quality gates -> 8 senior audits -> autonomous failure reopening   │
│         -> syncs canonical docs -> writes permanent 29-section report in docs/reports/ │
│         -> syncs master plan (<= 100 new non-blank lines) -> generates transient       │
│         downloadable 45-point walkthrough artifact -> outputs concise chat status.     │
└────────────────────────────────────────────────────────────────────────────────────────┘

==========================================================================================

PLAN CORRECTION LIFECYCLE (MAXIMUM 3 PROMPTS — EXCEPTION PATH ONLY):

PROMPT 1: SUBPHASE PLANNING (/talentforge-phase-plan)
PROMPT 2: PLAN RECONCILIATION (/goal — reconcile downloadable plan artifact -> STOP for approval)
PROMPT 3: COMPLETE AUTONOMOUS EXECUTION (/talentforge-subphase -> execute full loop -> STOP)

THERE IS NO NORMAL PROMPT 4. Separate verification prompts are prohibited in standard subphases because testing, fixing, regressions, audits, documentation, reports, and walkthroughs are mandatory autonomous components of Prompt 2 (/talentforge-subphase). An emergency verification prompt (/goal) is reserved solely for rare external blocking escalations.
```

---

## 3. Mandatory Slash Commands & Prohibition of Nonexistent Commands

Always use the official registered Antigravity slash commands:

| Purpose | Authoritative Slash Command | Installed Skill Location |
|---|:---:|---|
| **Phase / Subphase Planning** | `/talentforge-phase-plan` | `.agents/skills/talentforge-phase-plan/SKILL.md` |
| **Subphase Implementation & Autonomous Verification** | `/talentforge-subphase` | `.agents/skills/talentforge-subphase/SKILL.md` |
| **Long-Running Goal / Plan Correction / Blocker Escalation** | `/goal` | Antigravity Builtin |
| **Antigravity Guide & Sitemap** | `/antigravity-guide` | Antigravity Builtin |
| **Customizations (Skills, Rules, Hooks, MCP)** | `/agy-customizations` | Antigravity Builtin |
| **Interactive Design & Architecture Interview** | `/grill-me` | Antigravity Builtin |
| **Persist Learned Lessons** | `/learn` | Antigravity Builtin |
| **Background Timer / Recurring Cron** | `/schedule` | Antigravity Builtin |

> [!WARNING]
> **Prohibited Commands:** Never generate nonexistent commands such as `/plan`, `/browser`, `/execute`, `/execute-subphase`, or `/verify`. Only the registered slash commands above are valid in the TalentForge AI workspace.

---

## 4. Standard Compressed ChatGPT Prompt Templates

### Template 1: Subphase Planning (Prompt 1)

```text
/talentforge-phase-plan

PLAN ONLY — DO NOT IMPLEMENT.

TARGET:
[Exact Official Subphase Name, e.g. Subphase 4.4 — Context Retrieval & Citation Engine]

This is PROMPT 1 of the TalentForge AI 2-prompt engineering lifecycle.

Produce the complete, implementation-ready engineering blueprint as a downloadable .md conversation artifact (implementation_plan.md), following docs/ENGINEERING_EXECUTION_STANDARD.md and .agents/skills/talentforge-phase-plan/SKILL.md.

DO NOT implement application code, create tests, create migrations, or modify the master plan during planning.
Output a concise chat status and wait for approval.
```

---

### Template 2: Subphase Execution (Prompt 2 — Standard Case)

```text
/talentforge-subphase

EXECUTE APPROVED SUBPHASE:
[Exact Official Subphase Name, e.g. Subphase 4.4 — Context Retrieval & Citation Engine]

This is PROMPT 2 of the TalentForge AI 2-prompt engineering lifecycle.

The downloadable engineering blueprint artifact (implementation_plan.md) generated in conversation is APPROVED.

Execute the complete autonomous implementation, testing, current-phase regression, dynamic all-previous-phase regression, full project regression, 4 static quality gates, 8 senior engineering audits, documentation sync, permanent 29-section report generation, master-plan synchronization (<= 100 new non-blank lines), and downloadable transient walkthrough generation following docs/ENGINEERING_EXECUTION_STANDARD.md and .agents/skills/talentforge-subphase/SKILL.md.

Output a concise final chat status upon completion.
```

---

### Template 3: Plan Correction / Reconciliation (Prompt 2 — Optional Exception Path)

```text
/goal

PLAN RECONCILIATION ONLY — DO NOT IMPLEMENT.

TARGET:
[Exact Official Subphase Name]

This is PROMPT 2 (Plan Correction Exception Path) of the TalentForge AI engineering lifecycle.

Please adjust the transient engineering blueprint artifact (implementation_plan.md) based on the following architectural feedback:
[List specific architectural feedback]

Re-evaluate the blueprint, regenerate the downloadable .md plan artifact, leave workspace clean and master plan untouched, and output a concise chat status. Wait for owner approval.
```

---

### Template 4: Corrected Plan Execution (Prompt 3 — Following Plan Correction)

```text
/talentforge-subphase

EXECUTE APPROVED REVISED SUBPHASE:
[Exact Official Subphase Name]

This is PROMPT 3 (Execution following Plan Correction) of the TalentForge AI engineering lifecycle.

The revised downloadable engineering blueprint artifact (implementation_plan.md) is APPROVED. Execute the complete autonomous execution loop end-to-end and output a concise final chat status.
```

---

## 5. The Authoritative Four-Artifact Model

1. **Permanent Master Phase Implementation Plan (`PHASE_<P>_IMPLEMENTATION_PLAN.md`):**
   - Location: `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md`
   - Hard budget: Maximum **100 new non-blank lines** per subphase.
   - Concise architectural contract only.
   - UNTOUCHED during planning. Updated only post-implementation.
   - NEVER dump method walkthroughs, SQL listings, or test matrices into it.
2. **Transient Downloadable Subphase Implementation Plan (`implementation_plan.md`):**
   - Generated as an Antigravity conversation artifact attached to the chat UI.
   - Contains exhaustive 74-point / 18 mandatory section engineering blueprint.
   - MUST NOT exist anywhere in the repository/workspace (zero workspace pollution).
3. **Permanent Subphase Completion Report (`phase_<P>_<S>_<subphase_name>.md`):**
   - Canonical 29-section report generated after full implementation and verification.
   - Stored in `docs/phase_reports/phase_<P>_<NAME>/`.
4. **Transient Downloadable Final Walkthrough (`walkthrough.md`):**
   - Generated as an Antigravity conversation artifact attached to the chat UI.
   - Contains complete 45-point evidence-based final implementation walkthrough.
   - MUST NOT be stored in the repository/workspace.

---

## 6. Autonomous Loop Reopening (Zero Prompt Overhead)

The `/talentforge-subphase` skill is designed to be **100% autonomous**. If any of the following occur during execution, Antigravity MUST automatically reopen the loop and resolve the failure without asking the user for guidance:

- Unit test assertion failures
- Dynamic regression test failures
- Static analysis quality gate failures (Ruff, Black, isort, compileall)
- 8-view senior engineering audit failures
- Report Quality Gate failures
- Documentation consistency mismatches

```text
FAIL ──► ROOT CAUSE ──► FIX ──► RETEST ──► REGRESS ──► AUDIT ──► CONTINUE
```

---

## 7. Security, Provider Independence & Git Rules

- **Zero Hardcoded Secrets:** Consume all keys and secrets from `app.core.config.settings`.
- **Zero Direct Provider SDK Coupling:** Never import `openai`, `google.generativeai`, or `nvidia_nim` into feature modules. All AI requests resolve through `AIEngine` and `ModelRouter`.
- **Mandatory Multi-Tenant Scoping:** Every query, table, cache key, and repository method must filter by `company_id`. Dual-tenant scoping required on vector joins.
- **Git Prohibition:** Antigravity may run `git status`, `git diff`, and `git diff --stat` for inspection. Antigravity must **NEVER** run `git add`, `git commit`, `git push`, `git tag`, or `git amend`. The project owner manages all Git mutations manually.
