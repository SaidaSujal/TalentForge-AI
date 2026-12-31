# TalentForge AI

> **Enterprise-Grade AI-Powered HR Intelligence Platform**
> Multi-tenant SaaS · FastAPI · Neon PostgreSQL · pgvector · Provider-Neutral AI Engine

---

## 1. Project Overview

TalentForge AI is a functionality-first, enterprise-oriented Human Resources intelligence SaaS platform. The system is designed to streamline critical HR operations by combining server-side business rules, local machine learning models, RAG (Retrieval-Augmented Generation) policy search, and provider-neutral AI inference.

This application is designed as a modular monolith optimized for clean separation of concerns, high performance, strict multi-tenant data isolation, and deployment to cloud architectures.

---

## 2. Current Completion Status

The project has completed **Phase 0 (Architecture & Planning)**, **Phase 1 (Project Foundation)**, **Phase 2 (Database & Multi-Tenant Foundation)**, **Phase 3 (AI Infrastructure)**, **Phase 4 (RAG Infrastructure & Provider-Neutral Interface)**, and **Phase 5 (Core HR Modules — all 8/8 modules: Subphases 5.1–5.8)**. Phases **6, 7, 9, and 10** remain **Pending / Deferred**. Offline QA scoped to Phases 1–5 was previously reported on `2026-12-18` (evidence gap: canonical `phase_8_*.md` report files are missing on disk; full-scope Phase 8 QA is recommended after Phases 6, 7, 10 & Module Controls).
- **Database Schema**: `21` SQLAlchemy 2.0 ORM tables (`22` PostgreSQL tables including `alembic_version`) with pgvector `vector(2048)` / `halfvec(2048)` HNSW index (`ix_policy_chunks_embedding_hnsw`) at Alembic head revision `0008 (head)`.
- **Tenant Isolation**: Database-level isolation using `company_id` columns, compound indexes, dual-tenant pgvector query joins, and server-side `get_current_user` (`DemoUser`) enforcement.
- **AI Infrastructure**: Centralized `AIEngine`, `ModelRouter` (`TASK -> CAPABILITY -> ELIGIBLE MODEL`), single-flight concurrency deduplication, token preprocessing, `PromptGuard` injection protection, `AICache`, structured output validation, and opt-in backup chat fallback (`AI_ENABLE_BACKUP_CHAT_FALLBACK=false`).
- **Provider-Neutral Architecture & Active Strictly-`nvidia/*` NIM Roles**: Zero direct vendor SDK imports in `app/`; four distinct `nvidia/*` task-specific roles configured centrally (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` for `small`, `nvidia/nemotron-3.5-lightning-30b-a3b` for `large`, `nvidia/nemotron-3.5-super-vl-120b-a12b` for `advanced`, `nvidia/nemotron-3.5-embed-1b` for `embedding`), with zero Poolside, OpenAI, or other third-party fallbacks. Live verification status (`2026-12-27` / `2026-12-28`):
  - **`LIVE PASS` (`2026-12-27`)**: `small` (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` with `chat_template_kwargs={"enable_thinking": False}`), `large` (`nvidia/nemotron-3.5-lightning-30b-a3b`), and `advanced` (`nvidia/nemotron-3.5-super-vl-120b-a12b`) all passed live `AIEngine`/`ModelRouter` + `AICache` checks and `9/9` visible headed Chrome workflows (`0` console errors, `0` page errors).
  - **`BLOCKED` for Hosted Inference (`2026-12-27`/`2026-12-28`)**: `nvidia/nemotron-3.5-embed-1b` (2048-dim) is **NOT officially retired/deprecated** — it is **`BLOCKED` for hosted inference**. The `2026-12-28` recovery check found zero available free hosted NVIDIA embedding endpoints and no approved free remote NVIDIA GPU host. Nemotron 3.5 Embed 1B/8B are downloadable, but their free hosted endpoints return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries. Policy RAG upload and chat fail closed while embedding is unavailable; self-hosted NIM container deployment is `NOT FEASIBLE` on Apple M2 macOS (requires Linux + NVIDIA CUDA GPU + Docker + NVIDIA Container Toolkit).
  - **`NOT VERIFIED`**: Live end-to-end NVIDIA-embedded PDF/DOCX ingestion & live-embedded RAG query retrieval (blocked by unavailable hosted embedding endpoints), Cloud Render + Neon staging (Phase 9 Pending), and offline `pytest` / static gates (intentionally not re-run during the `2026-12-27` live campaign).
- **Strict Vector Contract**: Enforces exact 2048-dimensional finite-float embeddings (`input_type="passage"` / `"query"`, explicit `dimensions=2048` forwarding) matching the pgvector schema contract at Alembic revision `0008 (head)` without truncation, padding, or incompatible space mixing.
- **RAG Infrastructure**: In-memory PDF/DOCX parsing, semantic sliding-window chunking, pgvector cosine similarity search + quality-gated lexical RRF fallback, citation provenance engine, ingestion `PromptGuard` quarantine, and grounded policy chatbot (`/policy-chat`).
- **Testing & QA**: Historical offline `pytest` suite (`AI_PROVIDER=mock`) + static gates (`2026-12-18`, not re-run on `2026-12-27`) + `65` OpenAPI operations + `9/9` visible headed Chrome live workflows verified (`2026-12-27`).

---

## 3. Technology Stack (Dependency-Verified)

- **Backend Framework**: FastAPI (`0.139.0` installed; `>=0.115.5`), Uvicorn (`0.49.0`), Python 3.11+ (verified on Python 3.14)
- **Database & Vector Search**: PostgreSQL (`Neon` deployment target; local `talentforge_test` dev/test) + `pgvector` (`0.3.2` / `halfvec(2048)` HNSW) via `psycopg[binary,pool]` (`3.3.4`)
- **Object Relational Mapper (ORM) & Migrations**: SQLAlchemy 2.0 (`2.0.36`, declarative mapping) + Alembic (`1.18.5`, revision `0008 (head)`)
- **Validation & Settings**: Pydantic v2 (`2.13.4`) + `pydantic-settings` (`2.14.2`) + `python-dotenv` (`1.0.1`)
- **AI Gateway**: Native Provider-Neutral AI Engine (`AIEngine`, `ModelRouter`, `OpenAICompatibleAdapter` via `httpx==0.28.1` + `tenacity==9.0.0`) targeting NVIDIA NIM as the exclusive active inference provider (**zero** LangChain or direct vendor SDK imports in `app/`)
- **ML / Analytics**: Pandas (`3.0.5`), NumPy (`2.5.1`), Scikit-learn (`1.9.0`)
- **Document Parsing & PDF Exports**: `PyPDF2` (`3.0.1`), `python-docx` (`1.1.2`), `ReportLab` (`4.2.5`)
- **Security & Rate Limiting**: `passlib` (`1.7.4`) + `bcrypt` (`4.0.1`), `SlowAPI` (`0.1.10`), `python-jose` (Phase 10 JWT deferred)
- **Templating / UI**: Jinja2 (`3.1.4`) + Tailwind CSS (CDN in V1 dev/demo) + Vanilla JavaScript + Fetch API
- **Testing & Quality**: `pytest` (`8.4.2`), `pytest-asyncio` (`1.4.0`), `pytest-httpx` (`0.35.0`), `ruff` (`0.15.20`), `black` (`26.5.1`), `isort` (`8.0.1`)

---

## 4. Architecture Overview

TalentForge AI enforces a strict multi-layered backend flow:

```
Routes (HTTP) ──> Schemas (Pydantic) ──> Services (Business Logic)
                                                  │
                ┌─────────────────────────────────┼──────────────────────────────┐
                ▼                                 ▼                              ▼
    Repositories (SQLAlchemy)               AI Layer (AIEngine/Router)     ML Layer (Scikit-learn)
                │                                 │                              │
                ▼                                 ▼                              ▼
    PostgreSQL (Neon / pgvector)             LLM Cache / In-Flight         Pandas Analytics
```

- **Routes**: Handle request/response mappings. No business logic or DB calls are allowed here.
- **Services**: Orchestrate the workflows, clean data, and call repositories or AI/ML components.
- **Repositories**: Encapsulate all database operations.
  - `BaseRepository[ModelType]`: Low-level database helper functions.
  - `TenantRepository[ModelType]`: Inherits from `BaseRepository` and forces strict `company_id` filtering on all operations.

---

## 5. Project Structure

```text
TalentForge AI/
├── app/
│   ├── main.py                      # FastAPI entrypoint, SecurityHeadersMiddleware, SlowAPI 429 handler
│   ├── core/
│   │   ├── config.py                # Pydantic Settings management (canonical AI_* + legacy NVIDIA_*)
│   │   ├── errors.py                # Normalized exception hierarchy + safe ErrorResponse handlers
│   │   ├── logging_config.py        # Structured JSON logging with secret/PII redaction
│   │   ├── rate_limiter.py          # SlowAPI per-tier limits (public 20/m, ai 10/m, auth 5/m)
│   │   └── security.py              # Password hashing, CSP/security headers, DemoUser dependency
│   ├── db/
│   │   ├── base.py                  # SQLAlchemy declarative Base
│   │   ├── models.py                # Alembic metadata registry
│   │   ├── session.py               # Async engine, sessionmaker & get_db dependency
│   │   ├── models/                  # 21 modular ORM models (companies, users, employees, candidates, resumes, job_descriptions, policy_documents, policy_chunks, onboarding_*, performance_reviews, attrition_*, retention_strategies, learning_plans, training_records, interview_kits, ai_cache, ai_history, audit_logs, export_jobs, app_settings)
│   │   └── repositories/            # 16 repository modules (BaseRepository, TenantRepository, domain repos)
│   ├── schemas/                     # 11 Pydantic v2 request/response DTO modules
│   ├── services/
│   │   ├── ai/                      # AIEngine, ModelRouter, registry, pricing, contracts, errors, cache, single_flight, adapters/, preprocessing/, prompts/, validation/
│   │   ├── attrition/               # Risk scorer & retention strategy service
│   │   ├── dashboard/               # Reserved for Phase 6
│   │   ├── exports/                 # Reserved for Phase 7
│   │   ├── interview_kit/           # Builder, ReportLab PDF export & service
│   │   ├── jd_generator/            # Job description generation service
│   │   ├── learning/                # Skill-gap analyzer & learning service
│   │   ├── onboarding/              # Onboarding plan, ReportLab PDF export & service
│   │   ├── performance/             # Performance review service
│   │   ├── policy_rag/              # Parser, chunker, citation, retrieval, reembedding & RAG service
│   │   └── resume_screening/        # Extractor, local scorer & screening service
│   ├── routes/                      # 11 routers (health, employees, candidates, policy_rag, jobs, onboarding, performance, attrition, training, interviews, pages)
│   ├── templates/                   # 10 Jinja2 HTML templates + partials/ (base, sidebar, header, 8 HR modules)
│   └── static/
│       ├── assets/
│       ├── css/
│       └── js/                      # api_client.js + 8 module JS controllers
├── alembic/
│   ├── env.py
│   └── versions/                    # Revisions 0001 through 0008 (head)
├── docs/                            # 00–19 specs, ENGINEERING_EXECUTION_STANDARD.md, phase_reports/, testing_reports/
├── tests/                           # Offline unit, integration, security, RAG, load & remediation suites
├── scripts/
│   ├── reembed_policy_chunks.py     # Tenant-scoped 2048-dim re-embedding CLI
│   ├── seed_demo_data.py            # Idempotent demo seeder
│   ├── validate_env.py              # Settings validation script
│   ├── validate_live_nvidia_cache.py
│   ├── validate_live_nvidia_nim.py
│   ├── validate_live_nvidia_p3.py
│   ├── validate_live_phase4_rag.py
│   ├── validate_live_release_gate.py
│   └── validate_phase3_ai.py        # Offline Phase 3 AI diagnostic CLI
├── uploads/                         # Temporary file uploads (.gitkeep)
├── exports/                         # Generated export files (.gitkeep)
├── .env.example                     # Placeholder values for environment variables
├── .gitignore                       # Excludes .env, caches, and build artifacts
├── pytest.ini
├── render.yaml                      # Render Web Service Blueprint (Phase 9 Pending validation)
├── requirements.txt                 # Python packages manifest
├── AGENT.md                         # Single source of truth for AI agents
├── PRD.md                           # Product requirements document
├── PROJECT.md                       # Project status and documentation index
└── README.md                        # This file
```

---

## 6. Environment Setup

### Prerequisites
- Python 3.11+
- PostgreSQL database with pgvector extension enabled

### Setup Instructions
1. **Clone the Repository** and navigate to the project directory:
   ```bash
   cd "TalentForge AI"
   ```

2. **Initialize Virtual Environment**:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows use: .venv\Scripts\activate
   ```

3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Setup Environment File**:
   Copy `.env.example` to `.env` and configure your credentials:
   ```bash
   cp .env.example .env
   ```

---

## 7. Configuration (.env.example)

Configure the following variables in your `.env` file:

```env
# ── Application ───────────────────────────────────────────────────────────────
APP_NAME=TalentForge AI
APP_ENV=development
SECRET_KEY=change-me-to-a-random-64-char-string

# ── Database ──────────────────────────────────────────────────────────────────
# Connection string (sslmode=require is mandatory for Neon)
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require

# ── AI Provider & Model Routing (Canonical Settings) ──────────────────────────
AI_PROVIDER=mock
AI_BASE_URL=https://integrate.api.nvidia.com/v1
AI_API_KEY=nvapi-your-key-here

# Model identifiers (strictly nvidia/* defaults resolved centrally via app/core/config.py)
AI_SMALL_MODEL=nvidia/nemotron-3-nano-omni-30b-a3b-reasoning
AI_LARGE_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
AI_ADVANCED_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
AI_EMBEDDING_DIMENSIONS=2048
AI_EMBEDDING_MODEL=nvidia/nemotron-3.5-embed-1b

# AI Client Configuration (provider-agnostic)
AI_TIMEOUT_SECONDS=15
AI_MAX_RETRIES=0
AI_MAX_TOKENS_SMALL=1024
AI_MAX_TOKENS_LARGE=4096
AI_MAX_TOKENS_ADVANCED=4096

# ── CORS ──────────────────────────────────────────────────────────────────────
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

# ── File Upload ───────────────────────────────────────────────────────────────
MAX_UPLOAD_SIZE_MB=10

# ── AI Response Cache ─────────────────────────────────────────────────────────
CACHE_TTL_HOURS=24

# ── Rate Limiting ─────────────────────────────────────────────────────────────
RATE_LIMIT_PUBLIC=20/minute
RATE_LIMIT_AI=10/minute
RATE_LIMIT_AUTH=5/minute

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_LEVEL=INFO

# ── Demo / Multi-Tenant Placeholder ──────────────────────────────────────────
DEMO_COMPANY_ID=00000000-0000-0000-0000-000000000001
DEMO_USER_ID=00000000-0000-0000-0000-000000000001
DEMO_ADMIN_PASSWORD=change-me-to-a-secure-development-password
```

---

## 8. Run Commands

### Environment Variable Verification
Verify that the configuration does not contain missing variables or placeholder values:
```bash
python scripts/validate_env.py
```

### Database Migrations (Alembic)
Run migrations to initialize or upgrade the database:
```bash
# Verify migration heads
PYTHONPATH=. .venv/bin/alembic heads

# Run database upgrades to the head revision
PYTHONPATH=. .venv/bin/alembic upgrade head

# Perform schema downgrade safety validation
PYTHONPATH=. .venv/bin/alembic downgrade e61edd53de79
PYTHONPATH=. .venv/bin/alembic upgrade head
```

### Seeding Demo Data
To seed the database with stable, deterministic mock tenant values:
```bash
# Ordinary seeding
PYTHONPATH=. .venv/bin/python scripts/seed_demo_data.py

# Reseeding / resetting existing data (Safe and idempotent)
PYTHONPATH=. .venv/bin/python scripts/seed_demo_data.py --reset-demo-data

# Seeding to remote database
PYTHONPATH=. .venv/bin/python scripts/seed_demo_data.py --allow-remote-development
```

### Testing Commands
Execute the test suite using `pytest`:
```bash
PYTHONPATH=. .venv/bin/pytest -v
```

### Formatting, Linting, and Sorting
Apply and verify style guidelines across Python files:
```bash
# Programmatic import sorting
.venv/bin/isort app scripts tests alembic
.venv/bin/isort --check-only app scripts tests alembic

# Code formatting
.venv/bin/black app scripts tests alembic
.venv/bin/black --check app scripts tests alembic

# Code linting
.venv/bin/ruff check app scripts tests alembic
```

---

## 9. Security Notes

- **Secrets Management**: Secrets are stored only in the environment or `.env` and are loaded via Pydantic Settings. The `.env` file is explicitly ignored in `.gitignore`.
- **Tenant Partitioning**: All database records (excluding shared settings) are linked to a specific company using `company_id`. Repository queries strictly filter by `company_id` to prevent cross-tenant exposure.
- **Compliance Logging**: System audit logs (`audit_logs`) and AI history (`ai_invocation_histories`) are write-protected (read and create operations only; updates or deletes are forbidden).
- **Password Security**: Password hashes are cryptographically encrypted using bcrypt. Plain-text passwords are never stored in the database.
- **Salary Data**: Confidentially stored salaries utilize SQLAlchemy `deferred` loading to prevent columns from loading unless requested explicitly.
- **No Secrets Committed**: Validated that no development database credentials or sensitive API keys are stored in the codebase or version control.

---

## 10. Deployment Target (Phase 9 Pending — Not Yet Deployed)

The owner-selected deployment target is:
- **FastAPI Backend**: Render Web Service (`render.yaml`) — **not yet deployed** *(Vercel was previously considered and revoked)*
- **Database Layer**: Neon PostgreSQL (`app/db/session.py` async pooling: `pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800`)
- **Vector Search**: Neon `pgvector` extension (`vector(2048)` + `halfvec(2048)` HNSW index, Alembic `0008 (head)`)

See [docs/11_DEPLOYMENT.md](docs/11_DEPLOYMENT.md) for official Render/Neon documentation links and Phase 9 operational considerations.

---

## 11. Roadmap (Official Phase Numbers Preserved)

- [x] **Phase 0** — Architecture & Planning
- [x] **Phase 1** — Project Foundation (FastAPI skeleton, Database configuration)
- [x] **Phase 2** — Database & Multi-Tenant Foundation (Models, Repositories, Seeder)
- [x] **Phase 3** — AI Infrastructure (Model Routing, Cache System, Pricing Registry)
- [x] **Phase 4** — RAG Infrastructure & Provider-Neutral Inference Interface (PDF parsing, Chunks indexing, Policy Chatbot, Generic Adapter, Single-Flight Concurrency)
- [x] **Phase 5** — Core HR Modules (**8/8 Complete** — Subphases 5.1–5.8: Resume Screening, Policy Chat UI, JD Generator, Onboarding, Performance, Attrition, Learning, Interview Kits)
- [ ] **Phase 6** — Dashboard & Analytics (KPI counters, Chart.js integrations)
- [ ] **Phase 7** — Reports & Export System (Excel, PDF, CSV formatting)
- [ ] **Phase 8** — Testing & QA (Full-scope QA recommended after Phases 6, 7, 10 & Module Controls; prior Phases 1–5 offline QA reported `2026-12-18`, canonical `phase_8_*.md` reports missing on disk)
- [ ] **Phase 9** — Deployment (Render + Neon — *Vercel previously considered and revoked*)
- [ ] **Phase 10** — Authentication & RBAC Post-V1 (Deferred JWT; prerequisite for future Owner-Only Module Availability Controls)

> **Recommended Execution Order:** Doc Sync → Owner GitHub Push → Phase 6 → Phase 7 → Phase 10 → Owner-Only Module Availability Controls → Phase 8 (Full QA) → Phase 9 (Render + Neon). See [docs/14_ROADMAP.md](docs/14_ROADMAP.md).

---

## 12. Current Limitations & Provider Configuration

- **Authentication**: JWT token verification and RBAC routes are deferred until Phase 10. The system uses a `DemoUser` context injected via FastAPI `get_current_user` with server-side `company_id` scoping across all repositories.
- **Provider Configuration**: NVIDIA NIM is the exclusive active inference provider (`AI_PROVIDER=openai_compatible` or `nvidia`) routed behind provider-neutral adapters (`allowed_providers = {"mock", "nvidia", "openai_compatible"}`), with `AI_PROVIDER=mock` used for offline testing.
- **External NVIDIA Embedding Blocker & Local NIM Feasibility (`2026-12-27`/`2026-12-28`)**:
  - `LIVE PASS`: `small` (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`), `large` (`nvidia/nemotron-3.5-lightning-30b-a3b`), and `advanced` (`nvidia/nemotron-3.5-super-vl-120b-a12b`) pass live `AIEngine`/`ModelRouter` + `AICache` + `9/9` visible headed Chrome verification against `talentforge_test`.
  - `BLOCKED` for Hosted Inference (NOT Officially Deprecated): `nvidia/nemotron-3.5-embed-1b` (2048-dim, Alembic `0008 (head)`) is blocked because zero free hosted NVIDIA embedding endpoints are currently available and no approved free remote NVIDIA GPU host exists. Nemotron 3.5 Embed 1B/8B are downloadable, while hosted endpoints return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries. Policy RAG upload and chat fail closed (`503 AIModelUnavailableError`, `0` retries, `0` partial chunks) while embedding is unavailable; self-hosted NIM container deployment is `NOT FEASIBLE` on Apple M2 macOS.
  - `NOT VERIFIED`: Live NVIDIA-embedded RAG ingestion/query retrieval, Cloud Render + Neon staging (Phase 9 Pending), and offline `pytest` / static gates (not executed during the `2026-12-27` live campaign).
- **Deferred Phases**: Phase 6 (Dashboard & Analytics), Phase 7 (Reports & Export System), Phase 9 (Render + Neon Deployment), Phase 10 (JWT/RBAC), and future Owner-Only Module Availability Controls (post-Phase 10) are not yet implemented.
