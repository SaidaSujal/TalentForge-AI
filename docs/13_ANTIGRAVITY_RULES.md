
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
- AI Framework: Custom Provider-Neutral AI Engine (AIEngine, ModelRouter, HTTPX OpenAI-compatible adapter).
- AI Provider: Provider-neutral (NVIDIA NIM, OpenAI, Groq, Together, Ollama, or Mock via config/adapter/router).

Do not replace any technology without approval.

## Folder Rules
- Keep routes, services, repositories, schemas, and models separate.
- Do not place business logic inside routes.
- Do not place database queries inside routes.
- Do not create unnecessary folders or duplicate code.

## AI Rules
- AI/LLM Provider Flexibility: The codebase must be fully model-provider-flexible. All AI model IDs, API keys, base URLs, timeouts, max tokens, and routing rules must come from environment variables and centralized config only.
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
- Do not modify `.env`.
- Do not commit secrets.
- Keep commits focused on one task.
- Do not rename files unless requested.

## Permanent Development Workflow
This workflow is strictly governed by the single authoritative execution standard in [docs/ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md). Every AI agent and developer MUST execute this exact workflow for every future phase and subphase of TalentForge AI.

The workflow operates on the **Four-Artifact Model** and **Two-Prompt Human Lifecycle** (Standard: exactly 2 prompts; Plan Correction: max 3 prompts; no normal Prompt 4):
1. **Permanent Master Phase Implementation Plan** (`PHASE_<P>_IMPLEMENTATION_PLAN.md`): Concise architectural contract in `docs/phase_reports/phase_<P>_<NAME>/` ($\le 100$ new non-blank lines per subphase). Untouched during planning.
2. **Transient Downloadable Subphase Plan (`implementation_plan.md`)**: Complete engineering blueprint generated as a conversation artifact. Zero workspace files created.
3. **Permanent Canonical Subphase Report (`phase_<P>_<S>_<subphase_name>.md`)**: 29-section completion report with full empirical evidence.
4. **Transient Downloadable Final Walkthrough (`walkthrough.md`)**: Complete evidence-based final walkthrough generated as a conversation artifact.

### Planning Phase Workflow (`/talentforge-phase-plan` — Prompt 1)
1. **Read Governance & Documents:** Dynamically read `AGENT.md`, `PRD.md`, `PROJECT.md`, `README.md`, all files in `docs/`, `docs/14_ROADMAP.md`, current phase `README.md`, and all previous phase reports.
2. **Generate Transient Plan Artifact:** Create the complete 74-point / 18-section blueprint as a transient downloadable conversation artifact (`implementation_plan.md`). Zero workspace files created. Master plan remains untouched during planning.
3. **Approval Gate:** Output a concise chat status and wait for explicit project-owner review and approval before starting implementation.

### Autonomous Subphase Implementation Workflow (`/talentforge-subphase` — Prompt 2)
When a subphase is approved, execute the single autonomous execution loop end-to-end without requiring intermediate user prompts:
1. **Implement Approved Scope Only:** Write clean code strictly for the active subphase.
2. **8-View Senior Engineering Audit:** Automatically execute the mandatory 8-view Senior Audit (Architecture, Code, Security, Performance, SOLID, Maintainability, Multi-Tenant Isolation, Provider Independence). Fix any issues found.
3. **Unit Tests & Failure Recovery:** Create unit tests, run targeted tests, fix failures, and rerun.
4. **Dynamic All-Previous-Phase Regression:** Execute targeted tests $\rightarrow$ active phase cumulative tests $\rightarrow$ regression suite for **ALL PREVIOUSLY COMPLETED PHASES** (dynamically resolved from `docs/14_ROADMAP.md` and phase reports) $\rightarrow$ full project regression suite (`pytest -v`).
5. **4 Static Quality Gates:** Pass Ruff (`0 warnings/errors`), Black (`0 formatting diffs`), isort (`0 import ordering diffs`), and compileall (`0 compilation errors`).
6. **Database & Git Verification:** Verify Alembic head revision is unchanged and inspect `git status` / `git diff`.
7. **Automatic Documentation Synchronization:** Review and update all affected governance, architecture, API, database, and roadmap documentation across `docs/`.
8. **Permanent Subphase Report & Quality Gate:** Save the 29-section canonical completion report to `docs/phase_reports/phase_<P>_<NAME>/phase_<P>_<S>_<official_subphase_name>.md` and pass the mandatory Report Quality Gate (zero placeholders, 100% template compliance).
9. **Concise Master Plan Update:** Synchronize the active subphase section in `PHASE_<P>_IMPLEMENTATION_PLAN.md` within the $\le 100$ new non-blank lines limit.
10. **Transient Downloadable Final Walkthrough:** Generate the complete 45-point final walkthrough artifact (`walkthrough.md`) in conversation UI.
11. **Failure Loop Re-Opening Rule:** Failure of ANY gate, test, check, or audit view immediately reopens the loop to fix the issue and rerun verification.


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