# TalentForge AI

> Enterprise-grade AI-Powered HR Intelligence Platform<br>
> Multi-tenant SaaS · FastAPI · Neon PostgreSQL · pgvector · Provider-Neutral AI Engine<br>
> Mandatory Engineering Standard: [docs/ENGINEERING_EXECUTION_STANDARD.md](file:///Users/sujal/TalentForge%20AI/docs/ENGINEERING_EXECUTION_STANDARD.md)

---

## Project Status

**Current Phase:** Phase 5 — Core HR Modules **Completed ✅ (8/8: Subphases 5.1–5.8)** | Next Recommended: Phase 6 — Dashboard & Analytics (Pending)
**Architecture:** Completed
**Coding:** Phases 1–5 Completed (8/8 Core HR Modules); Phase 8 Offline QA for Phases 1–5 previously reported (`2026-12-18`; canonical `phase_8_*.md` report files are missing on disk — unresolved evidence gap, full-scope Phase 8 QA recommended after Phases 6, 7, 10 & Module Controls). Strict NVIDIA-Only 4-Role Live & Headed-Browser Verification (`2026-12-27`): `small` (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`, `LIVE PASS`), `large` (`nvidia/nemotron-3.5-lightning-30b-a3b`, `LIVE PASS`), & `advanced` (`nvidia/nemotron-3.5-super-vl-120b-a12b`, `LIVE PASS`) verified via `AIEngine`/`ModelRouter`, `AICache`, and `9/9` visible headed Chrome workflows against `talentforge_test`. Embedding (`nvidia/nemotron-3.5-embed-1b`, 2048-dim, Alembic `0008 (head)`) is **`BLOCKED` for hosted inference** (NOT officially retired/deprecated; `2026-12-28` recovery check found zero free hosted NVIDIA embedding endpoints and no approved free remote NVIDIA GPU host; downloadable models exist, hosted endpoints unavailable -> Policy RAG upload & chat fail closed `503` with `0` retries). Cloud Render + Neon deployment **`NOT VERIFIED` / Pending Phase 9**; Phase 6, 7, 9, 10 NOT Started.
**Authentication:** Deferred to Phase 10 (prerequisite for future Owner-Only Module Availability Controls)
**Deployment:** Render (Web Service) + Neon (PostgreSQL + pgvector) — owner-selected target, Phase 9 Pending (not yet deployed; Vercel previously considered and revoked)

---

## Project Purpose

TalentForge AI is a functionality-first HR SaaS dashboard for real HR workflows.

It includes AI, RAG, ML, analytics, document parsing, exports, dashboard workflows, and secure production-ready architecture.

This is **not** a marketing website.

---

## Core Modules

1. Resume Screening
2. HR Policy Chatbot with RAG
3. Job Description Generator
4. Employee Onboarding Assistant
5. Performance Review Generator
6. Employee Attrition Prediction
7. Learning Recommendation Engine
8. Interview Kit Generator

Shared features:

- Dashboard analytics
- Employee management
- Candidate management
- ATS pipeline
- Global search
- Notifications
- AI history
- Explainable AI
- Export center
- Demo seed data

---

## Final Stack

- Backend: FastAPI
- Frontend: Jinja2 + Tailwind CSS + JavaScript
- Database: Neon PostgreSQL
- Vector Search: pgvector
- ORM: SQLAlchemy 2.x
- Migrations: Alembic
- Validation: Pydantic v2
- AI: NVIDIA NIM (exclusive active inference provider behind Provider-Neutral AI Engine; OpenAI-compatible adapters preserved)
- ML/Data: Pandas, NumPy, Scikit-learn
- Deployment: Render (Web Service) + Neon (PostgreSQL + pgvector) — Phase 9 Pending *(Vercel previously considered and revoked)*

Do not use Streamlit, Flask, SQLite production, Next.js, or React for V1.

---

## AI Models (Capability-Based Routing — Strictly `nvidia/*`)

- Small: `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (`LIVE PASS` `2026-12-27` — simple HR chat, JDs, onboarding, interview kits; replaced `poolside/laguna-xs-2.1` for strict NVIDIA-only compliance; `OpenAICompatibleAdapter` sends `chat_template_kwargs={"enable_thinking": False}` by default)
- Large: `nvidia/nemotron-3.5-lightning-30b-a3b` (`LIVE PASS` `2026-12-27` — resume analysis, policy reasoning, performance reviews, retention strategy, learning paths)
- Advanced: `nvidia/nemotron-3.5-super-vl-120b-a12b` (`LIVE PASS` `2026-12-27` — workforce analysis, multi-step insights)
- Embedding: `nvidia/nemotron-3.5-embed-1b` (2048-dim with Alembic `0008 (head)`; **`BLOCKED` for hosted inference** — not officially deprecated/retired; `2026-12-28` check found zero free hosted NVIDIA embedding endpoints and no approved free remote NVIDIA GPU host; downloadable models exist, hosted endpoints return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries; self-hosted NIM `NOT FEASIBLE` on Apple M2 macOS)

All AI calls must go through `AIEngine` and `ModelRouter` — zero direct vendor imports in feature modules.

---

## Authentication Decision

Authentication and RBAC are deferred.

For V1:

- Use demo-user/current-company context.
- Every tenant-owned table must support `company_id`.
- Services and repositories must accept `company_id`.
- JWT/RBAC must be addable later without refactoring.

---

## Documentation Index

| File | Purpose |
|---|---|
| `AGENT.md` | Single source of truth for AI agents |
| `PRD.md` | Product requirements |
| `README.md` | Setup and usage |
| `docs/00_PROJECT_OVERVIEW.md` | Project overview |
| `docs/01_FEATURES.md` | Feature specs |
| `docs/02_TECH_STACK.md` | Tech stack |
| `docs/03_SYSTEM_ARCHITECTURE.md` | System architecture |
| `docs/04_BACKEND_ARCHITECTURE.md` | Backend architecture |
| `docs/05_FRONTEND_ARCHITECTURE.md` | Frontend architecture |
| `docs/06_DATABASE_DESIGN.md` | Database design |
| `docs/07_RAG_ARCHITECTURE.md` | RAG architecture |
| `docs/08_AI_MODEL_ROUTING.md` | AI routing |
| `docs/09_SECURITY_GUIDELINES.md` | Security |
| `docs/10_API_DESIGN.md` | API design |
| `docs/11_DEPLOYMENT.md` | Deployment |
| `docs/12_CODING_STANDARDS.md` | Coding standards |
| `docs/13_ANTIGRAVITY_RULES.md` | Antigravity rules |
| `docs/14_ROADMAP.md` | Development roadmap |
| `docs/15_DATA_FLOW.md` | Data flows |
| `docs/16_THREAT_MODEL.md` | Threat model |
| `docs/17_PERFORMANCE_TARGETS.md` | Performance targets |
| `docs/18_DEFINITION_OF_READY.md` | Definition of Ready |
| `docs/19_PROMPT_LIBRARY_RULES.md` | Prompt library rules |
| `docs/phase_reports/` | Phase validation reports |

---

## Development Rule

After every roadmap phase:

1. Run relevant tests.
2. Perform static inspection.
3. Verify security.
4. Verify tenant isolation.
5. Update affected docs.
6. Create phase report.
7. Update roadmap status only after tests pass.

---

## Current Roadmap (Official Phase Numbers Preserved)

- Phase 0 — Architecture & Planning: **Completed**
- Phase 1 — Project Foundation: **Completed**
- Phase 2 — Database & Multi-Tenant Foundation: **Completed**
- Phase 3 — AI Infrastructure: **Completed**
- Phase 4 — RAG Infrastructure: **Completed** (9/9 Subphases Complete; live RAG embedding currently `BLOCKED` externally)
- Phase 5 — Core HR Modules: **Completed ✅** (8/8 Subphases Complete — Subphases 5.1–5.8 Complete)
- Phase 6 — Dashboard & Analytics: **Pending**
- Phase 7 — Reports & Export System: **Pending**
- Phase 8 — Testing & QA: **Pending** (Full-scope QA covering Phases 6, 7, 10 & Module Controls; prior Phases 1–5 offline QA reported `2026-12-18`, canonical `phase_8_*.md` reports missing on disk)
- Phase 9 — Deployment (Render + Neon): **Pending** *(Vercel previously considered and revoked)*
- Phase 10 — Authentication & RBAC Post-V1: **Pending / Future** (prerequisite for Owner-Only Module Availability Controls)
- Future Requirement — Owner-Only Module Availability Controls: **Proposed / Recommended** (follow-on after Phase 10 Auth/RBAC; no official Phase 11 invented)

> **Recommended Execution Order:** Doc Sync → Owner GitHub Push → Phase 6 → Phase 7 → Phase 10 → Owner-Only Module Controls → Phase 8 (Full QA) → Phase 9 (Render + Neon). See [docs/14_ROADMAP.md](docs/14_ROADMAP.md).

---

## Non-Negotiable Rules

- Never hardcode secrets.
- Never commit `.env`.
- Never put business logic in routes.
- Never put DB queries in routes.
- Never call external AI provider APIs directly from routes or feature modules.
- Never send full resumes/PDFs/database rows to LLM.
- Never skip validation.
- Never expose stack traces.
- Never create marketing pages.
- Never add authentication before all 8 modules work.

---

`PROJECT.md` is only an index.  
Detailed rules live in `AGENT.md` and `/docs`.