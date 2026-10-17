# TalentForge AI

> **Enterprise-Grade AI-Powered HR Intelligence Platform**
> Multi-tenant SaaS · FastAPI · Neon PostgreSQL · pgvector · Provider-Neutral AI Engine

---

## 1. Project Overview

TalentForge AI is a functionality-first, enterprise-oriented Human Resources intelligence SaaS platform. The system is designed to streamline critical HR operations by combining server-side business rules, local machine learning models, RAG (Retrieval-Augmented Generation) policy search, and provider-neutral AI inference.

This application is designed as a modular monolith optimized for clean separation of concerns, high performance, strict multi-tenant data isolation, and deployment to cloud architectures.

---

## 2. Current Completion Status

The project has completed **Phase 1 (Project Foundation)**, **Phase 2 (Database & Multi-Tenant Foundation)**, **Phase 3 (AI Infrastructure)**, and **Phase 4 (RAG Infrastructure & Provider-Neutral Interface)**.
- **Database Schema**: 17 tables mapped via SQLAlchemy 2.0 Declarative ORM models, with pgvector `halfvec(2048)` HNSW index at Alembic head revision `0008`.
- **Tenant Isolation**: Database-level isolation using `company_id` columns, compound indexes, and dual-tenant pgvector query joins.
- **AI Infrastructure**: Centralized `ModelRouter`, `AIEngine`, single-flight concurrency deduplication, token preprocessing, `PromptGuard` injection protection, `AICache`, structured output validation, and central backup chat fallback.
- **Provider-Neutral Architecture**: Zero vendor lock-in; 4 distinct validated task-specific NVIDIA NIM model roles (`meta/llama-3.2-11b-vision-instruct`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-super-120b-a12b`, `nvidia/nemotron-3-embed-1b`) and interchangeable OpenAI-compatible adapters with zero feature-code rewrites.
- **Strict Vector Contract**: Enforces exact 2048-dimensional embeddings matching the pgvector schema contract at Alembic revision `0008`.
- **RAG Infrastructure**: In-memory PDF/DOCX parsing, semantic sliding-window chunking, pgvector cosine similarity search, citation provenance engine, and grounded policy chatbot.
- **Testing Coverage**: 100% passing test suite across all 4 phases (631 passed offline, all 4 release-gate validation matrix combinations verified).

---

## 3. Technology Stack

- **Backend Framework**: FastAPI (Python 3.11+)
- **Database**: Neon PostgreSQL (Relational) + pgvector (Vector search)
- **Object Relational Mapper (ORM)**: SQLAlchemy 2.0 (declarative mapping)
- **Database Migrations**: Alembic
- **Validation**: Pydantic v2 (Request/Response schemas)
- **AI Integrations**: Provider-Neutral Adapter (OpenAI-compatible, Groq, Together, Ollama; NVIDIA NIM optional)
- **ML / Analytics**: Pandas, NumPy, Scikit-learn
- **Security**: passlib + bcrypt (password hashing), Python-jose (JWT)
- **Templating / UI**: Jinja2 + Tailwind CSS + Vanilla JavaScript (internal dashboard styling)
- **Testing**: pytest (with anyio async backend)
- **Formatting / Linting**: Black, Ruff, isort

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
TalentForge-AI/
├── app/
│   ├── main.py                # FastAPI entrypoint
│   ├── core/
│   │   ├── config.py          # Pydantic Settings management
│   │   ├── security.py        # Password hashing & security headers
│   │   ├── rate_limiter.py    # Request limits middleware
│   │   ├── logging_config.py  # Structured JSON logging
│   │   └── errors.py          # Custom exceptions & handlers
│   ├── db/
│   │   ├── base.py            # SQLAlchemy base class
│   │   ├── session.py         # Sessionmaker & connections
│   │   ├── models.py          # Alembic metadata registry
│   │   ├── models/            # Package containing ORM modular models
│   │   └── repositories/      # Repository layer implementation
│   ├── schemas/               # Input/Output validation schemas
│   ├── services/              # Business logic modules (Resume screening, RAG, JD, etc.)
│   ├── routes/                # FastAPI router endpoints
│   ├── templates/             # Jinja2 HTML templates
│   └── static/                # Compiled CSS, JS, and images
├── alembic/                   # Schema migrations package
├── docs/                      # Technical specifications and reports
│   └── phase_reports/         # Completed subphase reports
├── tests/                     # Unit and integration test suite
├── scripts/
│   ├── seed_demo_data.py      # Idempotent demo seeder
│   └── validate_env.py        # Settings validation script
├── uploads/                   # Temporary file uploads (.gitkeep)
├── exports/                   # Exported CSV, Excel, PDF (.gitkeep)
├── .env.example               # Placeholder values for environment variables
├── .gitignore                 # Excludes .env, caches, and build artifacts
├── requirements.txt           # Python packages manifest
├── render.yaml                # Infrastructure configuration for Render
├── PROJECT.md                 # Index of directories and files
└── README.md                  # This file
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

# ── NVIDIA NIM (or other Model Provider) ──────────────────────────────────────
NVIDIA_API_KEY=nvapi-your-key-here
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1

# Model identifiers
NVIDIA_SMALL_MODEL=openai/gpt-oss-20b
NVIDIA_LARGE_MODEL=openai/gpt-oss-20b
NVIDIA_ADVANCED_MODEL=openai/gpt-oss-20b
NVIDIA_EMBEDDING_MODEL=baai/bge-large-en-v1.5

# AI Client Configuration (provider-agnostic)
AI_TIMEOUT_SECONDS=30
AI_MAX_RETRIES=3
AI_MAX_TOKENS_SMALL=1024
AI_MAX_TOKENS_LARGE=2048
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

## 10. Deployment Target

The platform is designed to be deployed to:
- **FastAPI Backend**: Render Web Service
- **Database Layer**: Neon PostgreSQL (with connection pooling limits configured in `app/db/session.py` to prevent free tier overload)
- **Vector Search**: Neon pgvector extension

---

## 11. Roadmap

- [x] **Phase 0** — Architecture & Planning
- [x] **Phase 1** — Project Foundation (FastAPI skeleton, Database configuration)
- [x] **Phase 2** — Database & Multi-Tenant Foundation (Models, Repositories, Seeder)
- [x] **Phase 3** — AI Infrastructure (Model Routing, Cache System, Pricing Registry)
- [x] **Phase 4** — RAG Infrastructure & Provider-Neutral Inference Interface (PDF parsing, Chunks indexing, Policy Chatbot, Generic Adapter, Single-Flight Concurrency)
- [ ] **Phase 5** — Core HR Modules (Resume Screening, Job Description Generator, Onboarding, etc.)
- [ ] **Phase 6** — Dashboard & Analytics (KPI counters, Chart.js integrations)
- [ ] **Phase 7** — Reports & Export System (Excel, PDF, CSV formatting)
- [ ] **Phase 8** — Testing & QA
- [ ] **Phase 9** — Cloud Deployment
- [ ] **Phase 10** — Authentication & RBAC Post-V1 (Deferred JWT)

---

## 12. Current Limitations & Provider Configuration

- **Authentication**: JWT token verification and RBAC routes are deferred until Phase 10. The system uses a mock `DemoUser` context injected via FastAPI dependencies.
- **Provider-Neutral Interface**: The system does not depend on NVIDIA hosted inference. Any OpenAI-compatible provider (OpenAI, Groq, Together, OpenRouter, Ollama) can be enabled by setting `AI_PROVIDER`, `AI_BASE_URL`, and `AI_API_KEY` in `.env`.
- **Offline Reliability**: Offline testing (`AI_PROVIDER=mock`) is 100% verified (580 tests passing). The single prerequisite for live external calls is providing valid API credentials for any chosen OpenAI-compatible provider.
- **Frontend Pages**: Dashboard and module screens are templates only, pending backend service integration in subsequent roadmap phases.
