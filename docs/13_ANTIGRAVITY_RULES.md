
# Antigravity Development Rules

## Objective
Antigravity must follow these rules throughout the project. Never change architecture, technology, or security decisions unless explicitly instructed.

## General Rules
- Read all files in `/docs` before generating code.
- Follow the documented architecture exactly.
- Modify only the files required for the requested task.
- Never refactor unrelated code.
- Keep the project modular and production-ready.

## Technology Rules
- Backend: FastAPI only.
- Frontend: HTML, Tailwind CSS, JavaScript, Jinja2.
- ORM: SQLAlchemy 2.x.
- Validation: Pydantic v2.
- Database: PostgreSQL (Neon).
- Vector Store: pgvector.
- Deployment Target: Render (Web Service) + Neon PostgreSQL (`pgvector`) — Phase 9 Pending *(Vercel previously considered and revoked)*.
- AI Framework: Custom Provider-Neutral AI Engine (AIEngine, ModelRouter, HTTPX OpenAI-compatible adapter).
- AI Provider: NVIDIA NIM (exclusive active inference provider; provider-neutral adapter architecture preserved behind AIEngine/ModelRouter, Mock in offline tests).

Do not replace any technology without approval.

## Folder Rules
- Keep routes, services, repositories, schemas, and models separate.
- Do not place business logic inside routes.
- Do not place database queries inside routes.
- Do not create unnecessary folders or duplicate code.

## AI Rules
- AI/LLM Provider Flexibility: The codebase must be fully model-provider-flexible while using strictly `nvidia/*` models (zero Poolside/OpenAI/other third-party fallbacks) for all four active roles (`small`, `large`, `advanced`, `embedding`) on NVIDIA NIM. All AI model IDs, API keys, base URLs, timeouts, max tokens, and routing rules must come from environment variables and centralized config only.
- No direct provider API calls: No service, route, prompt template, or feature module may hardcode model names or instantiate provider SDKs directly. All requests must route through:
  1. Centralized config (`app/core/config.py`)
  2. Generic AI client adapter
  3. Model router (`app/services/ai/model_router.py`)
- Use Pandas before calling any LLM whenever possible.
- Use the model router for every AI request.
- Use the smallest suitable model first.
- Cache repeatable AI responses.
- Never send full resumes, PDFs, or database tables to the LLM.
- Never call the AI provider APIs directly from routes.

## RAG Rules
- Use RAG only for HR policy documents.
- Retrieve only the top relevant chunks.
- Always return document citations.
- Never send the entire document to the LLM.

## Security Rules
- Never hardcode API keys or secrets.
- Always read configuration from `.env`.
- Validate every request.
- Protect routes with authentication and authorization (deferred for V1; pre-wired via company_id context).
- Apply rate limiting where required.
- Never expose stack traces or internal errors.
- Never trust frontend validation.

## Database Rules
- Use SQLAlchemy ORM only.
- Use Alembic for schema changes.
- Use parameterized queries.
- Never concatenate SQL strings.

## Coding Rules
- Write clean, readable code.
- Use meaningful names.
- Keep functions small and focused.
- Remove unused imports and dead code.
- Avoid duplicated logic.

## Git Rules
- Do not modify `.env` or commit secrets.
- Antigravity runs read-only Git inspection (`git status`, `git diff`) only; all commits, pushes, tags, and branch operations are manual owner-controlled.
- Do not rename files unless requested.

## Permanent Development Workflow
This workflow is strictly governed by the single authoritative execution standard in [docs/ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md). Every AI agent and developer MUST execute this exact workflow for every future phase and subphase of TalentForge AI.

The workflow operates on the **Four-Artifact Model** and **Stage A–B–C Lifecycle** (Stage A: Phase Master Plan Bootstrap; Stage B/Prompt 1: Individual Subphase Planning; Stage C/Prompt 2: Autonomous Execution; Plan Correction: max 3 prompts; no normal Prompt 4):
1. **Permanent Master Phase Implementation Plan** (`PHASE_<P>_IMPLEMENTATION_PLAN.md`): Created ONCE per Phase in Stage A (`docs/phase_reports/phase_<P>_<NAME>/`) before `<P>.1` planning; untouched during Stage B subphase planning; updated in Stage C ($\le 100$ new non-blank lines per subphase).
2. **Transient Downloadable Subphase Plan (`implementation_plan.md`)**: Complete engineering blueprint generated as a conversation artifact in Stage B. Zero workspace files created.
3. **Permanent Canonical Subphase Report (`phase_<P>_<S>_<subphase_name>.md`)**: 29-section completion report with full empirical evidence (Stage C).
4. **Transient Downloadable Final Walkthrough (`walkthrough.md`)**: Complete evidence-based final walkthrough generated as a conversation artifact (Stage C).

### Stage A & Stage B Planning Workflow (`/talentforge-phase-plan` — Prompt 1)
1. **Stage A (Phase Bootstrap, if `PHASE_<P>_IMPLEMENTATION_PLAN.md` does not yet exist):** Create the concise permanent Master Phase Plan first and stop for review before planning `<P>.1`.
2. **Stage B (Individual Subphase Planning):** Dynamically read `AGENT.md`, `PRD.md`, `PROJECT.md`, `README.md`, all files in `docs/`, `docs/14_ROADMAP.md`, `PHASE_<P>_IMPLEMENTATION_PLAN.md` (and phase `README.md`), and all previous phase reports. Generate the complete 74-point / 18-section blueprint as a transient downloadable conversation artifact (`implementation_plan.md`). Zero workspace files created. Existing Master plan remains untouched during Stage B.
3. **Approval Gate:** Output a concise chat status and wait for explicit project-owner review and approval before starting Stage C implementation.

### Autonomous Subphase Implementation Workflow (`/talentforge-subphase` — Prompt 2)
When a subphase is approved, execute the single bounded autonomous execution loop end-to-end under the **8-Role Bounded Team** and **Single-Writer Invariant** (integrating `/gravitas`, `/teamwork`, `/swarm`, `/boost`, `/plan`, conditional `/browser`, `/generative_ui`, and `/learn` automatically when relevant):
1. **Implement Approved Scope Only:** Write clean code strictly for the active subphase (preserving strict `nvidia/*`-only NVIDIA NIM exclusive routing across all 4 roles and Alembic `0008` / `Vector(2048)` invariants).
2. **Truthful Verification Reporting:** Explicitly distinguish `LIVE PASS`, `BLOCKED`, and `NOT VERIFIED`; never disguise an externally blocked model as fixed, and never claim offline `pytest` or static gates ran in a live-only verification campaign unless actually executed.
3. **8-View Senior Engineering Audit & Adversarial Verdict:** Execute all 8 Senior Audit views with Independent Senior Verifier `VERDICT: PASS` / `VERDICT: FAIL`.
4. **Deep Testing & Failure Recovery:** Execute baseline checks, unit/PostgreSQL/ORM/Alembic checks, FastAPI `TestClient`/`AsyncClient` + rate limits, multi-tenant negative tests, mocked AI/RAG tests, prompt-injection checks, and conditional local `/browser` checks (synthetic data only).
5. **Dynamic All-Previous-Phase Regression:** Execute targeted tests $\rightarrow$ active phase cumulative tests $\rightarrow$ regression suite for **ALL PREVIOUSLY COMPLETED PHASES** $\rightarrow$ full project regression suite (`pytest -v`).
6. **4 Static Quality Gates:** Pass Ruff (`0 errors`), Black (`0 diffs`), isort (`0 diffs`), and compileall (`0 errors`).
7. **Database & Git Verification:** Verify Alembic head (`0008 (head)`) is unchanged and inspect `git status` / `git diff` (zero Git mutations).
8. **Automatic Documentation Synchronization:** Review and update affected documentation across `docs/`.
9. **Permanent Subphase Report & Quality Gate:** Save the 29-section canonical completion report to `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<official_subphase_name>.md` and pass the Report Quality Gate.
10. **Concise Master Plan Update:** Synchronize `PHASE_<P>_IMPLEMENTATION_PLAN.md` within the $\le 100$ new non-blank lines limit.
11. **Transient Downloadable Final Walkthrough:** Generate the complete 45-point final walkthrough artifact (`walkthrough.md`) in the conversation UI for manual export (`⋮` $\rightarrow$ Export Artifact; never saved in repo or auto-copied).
12. **Bounded Loop Re-Opening Rule:** Failure of ANY gate, test, check, or audit view reopens `FAIL -> ROOT CAUSE -> MINIMAL FIX -> RETEST -> REQUIRED REGRESSION`, capped at **3 distinct cycles** per failing gate with **0 byte-identical retries**; stop and report genuine external blockers.


## Never Do
- Change project architecture.
- Replace libraries or frameworks.
- Disable security features.
- Skip validation.
- Add unnecessary dependencies.
- Delete existing functionality without permission.
- Generate placeholder code when a complete implementation is possible.

## Final Rule
If any user request conflicts with the documentation in `/docs`, ask for confirmation before changing the architecture or breaking established project rules.