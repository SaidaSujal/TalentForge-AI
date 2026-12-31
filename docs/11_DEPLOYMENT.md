# Deployment
## Goal
Deploy TalentForge AI with minimum complexity and no local-only dependencies.

> **Status (`2026-12-31`):** Owner-selected deployment target is **Render (Web Service) + Neon (PostgreSQL + pgvector)**. Vercel + Neon was previously considered and documented, then **revoked** because Render is a better fit for the substantial FastAPI backend. **NOT yet deployed or production-verified.** All deployment execution and configuration updates belong to **Phase 9**.

## Official Render & Neon Documentation References
- Render Docs: https://render.com/docs
- Render Web Services: https://render.com/docs/web-services
- Deploy FastAPI on Render: https://render.com/docs/deploy-fastapi
- Render Databases: https://render.com/docs/databases
- Neon Docs: https://neon.tech/docs

## Services (Target — Phase 9 Pending)
Backend: Render Web Service (`render.yaml`, `runtime: python`, Uvicorn ASGI server)  
Database: Neon managed PostgreSQL (external database, existing provider retained)  
Vector Store: PostgreSQL `pgvector` on Neon (`vector(2048)` + `halfvec(2048)` HNSW index, Alembic `0008 (head)`)  
AI: NVIDIA NIM API (`small`, `large`, `advanced` `LIVE PASS`; `embedding` currently `BLOCKED` for hosted inference)  
Frontend: Jinja2 server-rendered templates, Tailwind CSS & Vanilla JavaScript served by FastAPI

## Render + Neon Architecture & Phase 9 Considerations
1. **Render Web Service & Process Model:** `render.yaml` defines `type: web`, `name: talentforge-ai`, `runtime: python`. `requirements.txt` pins `uvicorn[standard]==0.32.1` (does **not** currently include `gunicorn`).
2. **Build, Start & Release / Migration Strategy:** Current `render.yaml` uses `buildCommand: pip install -r requirements.txt && alembic upgrade head` and `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`. In Phase 9, evaluate separating `alembic upgrade head` from `buildCommand` into a dedicated release/pre-deploy command using a **direct (non-pooled)** Neon connection string.
3. **Neon Managed PostgreSQL & Async Pooling:** `app/db/session.py` creates a SQLAlchemy 2.x async engine with `psycopg` (v3), enforcing `sslmode=require` if omitted from `DATABASE_URL`, with `pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800`, `echo=False`. Use Neon's pooled endpoint (`-pooler`, PgBouncer transaction mode) for runtime traffic where appropriate, and direct non-pooled URL for migrations.
4. **Python Version & Dependencies:** `requirements.txt` lists FastAPI (`0.115.5`), Uvicorn (`0.32.1`), SQLAlchemy (`2.0.36`), Alembic (`1.14.0`), Pydantic (`2.9.2`), `psycopg[binary,pool]>=3.2.10`, and `pgvector==0.3.2` *(note: `.venv` runs newer installed versions — verify reproducible pinning on Render in Phase 9)*.
5. **Health Check Endpoint:** `render.yaml` sets `healthCheckPath: /api/v1/health`. `app/routes/health.py` returns `200` (`{"status": "healthy", "version": "1.0", "environment": ..., "database": "connected"}`) when DB is reachable and `503` otherwise. Note `/api/v1/health` is currently decorated with `public_limit` (SlowAPI) — assess probe frequency during Phase 9.
6. **Persistent File / Upload Storage:** Do not assume ephemeral Render instance disk (`uploads/`, `exports/`) is permanent. Process uploads in-memory/temp storage purged immediately, and evaluate object storage in Phase 9 if persisted exports/files are required.
7. **Background Jobs & Long-Running Work:** Do not rely on in-process background threads surviving deploys/restarts. Evaluate external job/worker architecture in Phase 9 for scheduled exports or re-embedding jobs.
8. **Static Assets & Jinja2 Templates:** Served directly by FastAPI (`app/static/`, `app/templates/`). Verify path resolution and caching headers under Render production runtime.
9. **Environment Separation & Secret Management:** Configure secrets (`DATABASE_URL`, `SECRET_KEY`, `AI_API_KEY` / `NVIDIA_API_KEY`, `ALLOWED_ORIGINS`) via Render dashboard environment variables (`sync: false` in `render.yaml`). Never commit `.env`.
10. **External NVIDIA API Connectivity & Resilience:** Preserve `AI_MAX_RETRIES=0`, timeout bounds (`AI_TIMEOUT_SECONDS`, `ModelRouter` min timeouts), single-flight deduplication, caching, and fail-closed `503` behavior while hosted embedding endpoints remain `BLOCKED`.
11. **Multi-Worker State Caveat:** SlowAPI rate limiting and `SingleFlightCoordinator` are currently process-local; if scaling beyond 1 worker/instance, plan shared backing store (e.g., Redis) in Phase 9.
12. **Logs, Observability & HTTPS:** Render terminates TLS/HTTPS automatically and captures stdout/stderr structured JSON logs (ensure PII/secret redaction). Return safe generic error messages to clients (`ErrorResponse`).

## Current `render.yaml` Reference (Untouched During Doc Sync)
- `buildCommand`: `pip install -r requirements.txt && alembic upgrade head`
- `startCommand`: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- `healthCheckPath`: `/api/v1/health`
- `envVars`: `DATABASE_URL`, `NVIDIA_API_KEY`, `SECRET_KEY`, `ALLOWED_ORIGINS` (`sync: false`); `APP_ENV=production`, `LOG_LEVEL=INFO`, `MAX_UPLOAD_SIZE_MB=10`, `CACHE_TTL_HOURS=24`, `AI_PROVIDER=nvidia`, and strictly `nvidia/*` model defaults (`2048`-dim).
## Production Rules
Do not use SQLite in production.  
Do not store uploads permanently on server disk.  
Do not hardcode secrets.  
Do not enable debug mode.  
Do not use wildcard CORS.
## Environment Variables
- `DATABASE_URL` (PostgreSQL connection string)
- `AI_PROVIDER` (e.g. `openai_compatible`, `nvidia`, `mock`)
- `AI_API_KEY` (Unified API key for provider; fallback `NVIDIA_API_KEY`)
- `AI_BASE_URL` (Provider endpoint; fallback `NVIDIA_BASE_URL`)
- `AI_SMALL_MODEL` (default `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`), `AI_LARGE_MODEL` (`nvidia/nemotron-3.5-lightning-30b-a3b`), `AI_ADVANCED_MODEL` (`nvidia/nemotron-3.5-super-vl-120b-a12b`), `AI_EMBEDDING_MODEL` (`nvidia/nemotron-3.5-embed-1b`) — strictly `nvidia/*` models
- `AI_BACKUP_SMALL_MODEL`, `AI_BACKUP_LARGE_MODEL`, `AI_BACKUP_ADVANCED_MODEL`, `AI_ENABLE_BACKUP_CHAT_FALLBACK`
- `AI_EMBEDDING_DIMENSIONS` (default: 2048)
- `AI_TIMEOUT_SECONDS` (default: 15)
- `AI_MAX_RETRIES` (default: 0)
- `JWT_SECRET_KEY`
- `APP_ENV` (development / test / production)
- `FRONTEND_URL`
- `CORS_ORIGINS`
- `MAX_UPLOAD_MB` (default: 10)
- `LLM_RATE_LIMIT` (e.g. 10/minute)
## Build & Start Commands (from `render.yaml`)
Build: `pip install -r requirements.txt && alembic upgrade head`  
Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`  
*(Phase 9: review separating `alembic upgrade head` into a dedicated release step with a direct non-pooled Neon URL.)*
## Database Setup
Create Neon database.  
Enable pgvector extension.  
Add `DATABASE_URL` to deployment environment.  
Run Alembic migrations before production use.
## File Handling
Uploaded resumes and policies are saved temporarily.  
Files are validated before parsing.  
Temporary files are deleted after processing.  
Only extracted required text and metadata are stored.
## Security Checklist
HTTPS enabled.  
CORS allowlist configured.  
Rate limiting enabled.  
Security headers enabled.  
Debug disabled.  
Secrets set in dashboard environment variables.  
Logs do not contain PII or API keys.
## Deployment Flow (Target — Phase 9 Pending)
Push code to GitHub.  
Connect repository to Render (Web Service via `render.yaml`).  
Set environment variables in Render Dashboard (`sync: false` secrets).  
Provision/verify Neon PostgreSQL (`pgvector`, Alembic `0008 (head)`).  
Run database migrations (direct non-pooled Neon URL recommended).  
Deploy FastAPI Web Service via Uvicorn.  
Test health endpoint (`/api/v1/health`).  
Test auth (Phase 10 JWT/RBAC; demo user only prior to Phase 10).  
Test one AI endpoint.  
Test file upload (and confirm ephemeral storage handling).  
Test RAG chatbot (requires available embedding endpoint or GPU host).
## Health Check
Endpoint: `/api/v1/health`  
Expected: `{ "status": "healthy" }`
## Staging Verification Boundary (`2026-12-31`)
- Cloud **Render + Neon** deployment remains **`NOT VERIFIED`** (Phase 9 Pending; not yet deployed; Vercel + Neon previously considered and revoked).
- Self-hosted NVIDIA NIM embedding containers require Linux (`x86_64` or supported enterprise ARM64) + NVIDIA CUDA GPU + Docker + NVIDIA Container Toolkit (not feasible on Apple M2 macOS).
## Failure Rules
If deployment fails, check logs.  
Do not expose logs publicly.  
Fix one error at a time.  
Never paste secrets into GitHub issues or public chats.