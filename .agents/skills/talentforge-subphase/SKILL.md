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
2. **Permanent Master Phase Plan (Artifact 1):** Post-execution, `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md` receives ONLY a concise status/DoD update ($\le 100$ new non-blank lines).
3. **Permanent Subphase Completion Report (Artifact 3):** `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md` receives the full 29-section canonical report with empirical evidence.
4. **Transient Final Walkthrough (Artifact 4):** Post-execution, generate the complete 45-point final evidence walkthrough as a downloadable conversation artifact (`<appDataDir>/brain/<conversation-id>/walkthrough.md`).
5. **Zero Workspace File Pollution:** No temporary workspace workplans or permanent walkthrough files are written to the git workspace repository.

---

## 3. The 21-Step Autonomous Execution Loop

```text
READ APPROVED TRANSIENT IMPLEMENTATION PLAN
       │
       ▼
VERIFY REPOSITORY BASELINE (pytest, git status, alembic heads)
       │
       ▼
VERIFY APPROVED SUBPHASE SCOPE ONLY
       │
       ▼
IMPLEMENT APPROVED SCOPE ONLY
       │
       ▼
SELF REVIEW CODE
       │
       ▼
EXECUTE 8-VIEW SENIOR ENGINEERING AUDITS
       │
       ▼
CREATE / UPDATE UNIT TESTS
       │
       ▼
RUN TARGETED UNIT TESTS
       │
       ▼
FIX FAILURES & RE-TEST (AUTONOMOUS REOPENING)
       │
       ▼
RUN CURRENT PHASE REGRESSION
       │
       ▼
RUN ALL PREVIOUSLY COMPLETED PHASE REGRESSIONS DYNAMICALLY
       │
       ▼
RUN FULL PROJECT REGRESSION (pytest -v)
       │
       ▼
RUN RUFF (.venv/bin/ruff check app tests)
       │
       ▼
RUN BLACK (.venv/bin/black --check app tests)
       │
       ▼
RUN ISORT (.venv/bin/isort --check app tests)
       │
       ▼
RUN COMPILEALL (python -m compileall app tests)
       │
       ▼
VERIFY ALEMBIC HEAD (.venv/bin/alembic heads)
       │
       ▼
SYNCHRONIZE ALL AFFECTED CANONICAL DOCUMENTATION
       │
       ▼
GENERATE PERMANENT 29-SECTION SUBPHASE REPORT & PASS REPORT QUALITY GATE
       │
       ▼
UPDATE CONCISE MASTER PHASE PLAN (<= 100 NON-BLANK LINES BUDGET)
       │
       ▼
CREATE TRANSIENT DOWNLOADABLE FINAL WALKTHROUGH ARTIFACT (walkthrough.md)
       │
       ▼
EMIT CONCISE FINAL CHAT STATUS & TERMINATE
```

---

## 4. Mandatory Loop Reopening Rule

If ANY verification gate, static quality check, test assertion, audit view, report quality gate, or documentation consistency check fails during execution:

```text
FAIL ──► ROOT CAUSE ──► FIX ──► RETEST ──► REGRESS ──► AUDIT ──► CONTINUE
```

Do NOT prompt the user for intermediate failure corrections. Resolve and verify autonomously.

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

If any regression fails:
`FAIL` $\rightarrow$ `ROOT CAUSE` $\rightarrow$ `FIX` $\rightarrow$ `RETEST` $\rightarrow$ `RERUN IMPACTED PREVIOUS PHASE REGRESSIONS` $\rightarrow$ `RERUN CURRENT PHASE REGRESSION` $\rightarrow$ `RERUN FULL PROJECT REGRESSION` $\rightarrow$ `RERUN AUDITS` $\rightarrow$ `CONTINUE`.

---

## 6.1 RAG-Specific Quality & API Cost Protection Invariants

Whenever a subphase touches RAG or AI:
- **Vector Retrieval Quality:** Cosine distance metric ($s = 1.0 - d$), similarity threshold cutoff ($\ge 0.65$), bounded top-$k$ ($1 \le k \le 50$), chunk/section provenance preservation (document name, page number, section title, chunk index), and minimal token context injection.
- **Dual-Tenant Isolation:** pgvector search joins MUST filter `chunk.company_id == repo.company_id AND doc.company_id == repo.company_id`.
- **API Cost & Limit Protection:** Prefer local deterministic logic (SQL aggregation, Pandas, Scikit-learn) before calling AI. Use SHA-256 prompt response caching. Select the smallest suitable model (`meta/llama-3.1-8b-instruct` for JDs/onboarding; `meta/llama-3.1-70b-instruct` for RAG; `llama-3.3-nemotron-super-49b-v1.5` only for complex analytics). Embed documents on-demand; never re-embed unchanged files. Zero external AI calls during unit tests (all test fixtures mocked offline). Zero provider SDK imports in feature modules.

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

---

## 10. Chat Output Policy (Concise Status Only)

The Antigravity chat response for `/talentforge-subphase` MUST NOT output large code walkthroughs, full test logs, or massive audit tables into chat prose. All detailed historical evidence belongs in the permanent completion report and the downloadable walkthrough artifact.

The chat response must output ONLY a concise execution summary:

```markdown
# Subphase <P>.<S> — <Subphase Name> Execution Complete

- **Status:** ✅ COMPLETED & FULLY VERIFIED
- **Permanent Completion Report:** `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<subphase_name>.md`
- **Downloadable Final Walkthrough:** Transient `.md` artifact attached in conversation UI (`walkthrough.md`)
- **Master Phase Plan:** `docs/phase_reports/phase_<P>_<NAME>/PHASE_<P>_IMPLEMENTATION_PLAN.md` (synchronized within <= 100 lines budget)
- **Tests Executed:** <N> Targeted | <N> Cumulative Phase | <N> Full Project (100% Passed)
- **Quality Gates:** Ruff (0 errors) · Black (0 diffs) · isort (0 diffs) · compileall (0 errors)
- **Alembic Head:** <head_rev> (Verified)
- **8 Senior Audits:** All 8 views PASSED
- **Workspace State:** Clean / Zero temporary workspace files created
- **Future Subphases:** Zero future subphases scaffolded or started.

Please inspect the full empirical evidence in the permanent completion report and attached walkthrough artifact.
```

---

## 11. Non-Negotiable Invariants

- **Master Plan Budget:** Maximum 100 new non-blank lines added to `PHASE_<P>_IMPLEMENTATION_PLAN.md` for the subphase. Master plan is NEVER modified during planning or execution before all gates pass.
- **Zero Workspace Artifact Pollution:** No plan files in `.antigravity/` and no walkthrough files in `docs/phase_reports/`.
- **Zero Git Mutations:** Antigravity must NEVER run `git add`, `git commit`, `git push`, `git tag`, or `git amend`. Run `git status` and `git diff` only.
- **Zero Hardcoded Secrets:** Consume all keys and secrets from `app.core.config.settings`.
- **Empirical Truthfulness Only:** Every reported number must come directly from executed terminal output.
