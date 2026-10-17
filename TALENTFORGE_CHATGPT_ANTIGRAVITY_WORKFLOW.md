# TalentForge AI — ChatGPT & Antigravity Workflow Reference

```text
Document ID: DOC-WF-GPT-AGY-002
Authoritative Guide: TALENTFORGE_AI_CHATGPT_PROMPT_GENERATION_WORKFLOW.md
Authoritative Standards: docs/ENGINEERING_EXECUTION_STANDARD.md
Artifact Architecture: Four-Artifact Model (Master Plan · Transient Downloadable Plan · Canonical Report · Transient Downloadable Walkthrough)
```

---

## Quick Reference Summary

This workspace implements a standardized pair programming workflow between **ChatGPT** (prompt generator / high-level architect) and **Google Antigravity (AGY)** (autonomous execution agent):

### 1. Slash Commands
- **Planning:** `/talentforge-phase-plan`
- **Execution:** `/talentforge-subphase`
- *Prohibited:* Do not invent commands like `/plan`, `/browser`, `/execute`, or `/verify`.

### 2. The Four-Artifact Model
1. **Permanent Master Phase Plan (`PHASE_<P>_IMPLEMENTATION_PLAN.md`):** Concise architectural contract in `docs/phase_reports/phase_<P>_<NAME>/` ($\le 100$ new non-blank lines per subphase). Untouched during planning; updated post-implementation only.
2. **Transient Downloadable Subphase Plan (`implementation_plan.md`):** Generated exclusively as an attached downloadable `.md` conversation artifact in the Antigravity UI. Contains all 74 points / 18 mandatory sections. Zero workspace files created.
3. **Permanent Canonical Subphase Report (`phase_<P>_<S>_<subphase_name>.md`):** Canonical 29-section report in `docs/phase_reports/phase_<P>_<NAME>/` containing full empirical historical evidence.
4. **Transient Downloadable Final Walkthrough (`walkthrough.md`):** Generated exclusively as an attached downloadable `.md` conversation artifact in the Antigravity UI. Contains complete 45-point final evidence walkthrough.

### 3. Chat Output Policy (Concise Status Only)
- **Planning Turn:** Antigravity reports concise status pointing to the downloadable conversation artifact, baseline test count, and zero code changes. Does NOT dump the blueprint into chat prose.
- **Execution Turn:** Antigravity reports concise status with permanent report path, downloadable walkthrough artifact notice, verification results, and zero future subphase creep.

### 4. Key Invariants
- **Two-Prompt Lifecycle:** Normal subphases complete in exactly 2 prompts (Prompt 1: `/talentforge-phase-plan`; Prompt 2: `/talentforge-subphase`). Plan correction requires maximum 3 prompts. No normal Prompt 4.
- **Dynamic Recursive `docs/` Reading:** All documentation under `docs/` and root governance is dynamically inspected.
- **Dynamic All-Previous-Phase Regression:** Every subphase autonomously regresses all previously completed phases dynamically.
- **Autonomous Loop Reopening:** Any test/audit/report failure is fixed autonomously without extra user prompts.
- **Git Safety:** Antigravity runs `git status` and `git diff` only. Zero `git commit` or `git push`.

For complete prompt templates and workflow details, see [TALENTFORGE_AI_CHATGPT_PROMPT_GENERATION_WORKFLOW.md](file:///Users/sujal/TalentForge%20AI/TALENTFORGE_AI_CHATGPT_PROMPT_GENERATION_WORKFLOW.md).
