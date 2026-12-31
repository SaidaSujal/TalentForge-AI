# Tech Stack
## Core (Dependency-Verified against `app/` & `.venv`)
Backend: FastAPI (`0.139.0` installed in `.venv`; `>=0.115.5` in `requirements.txt`), Uvicorn (`0.49.0`), Starlette
Language: Python 3.11+ (verified on Python 3.14 in `.venv`)
Frontend: HTML, Tailwind CSS (CDN in V1 dev/demo), Vanilla JavaScript + Fetch API, Jinja2 templates
Database: PostgreSQL (Neon target; `talentforge_test` local dev/test) via `psycopg[binary,pool]` (`3.3.4`)
Vector DB: PostgreSQL `pgvector` (`0.3.2` client / `halfvec(2048)` HNSW cosine index)
AI Provider: NVIDIA NIM (exclusive active inference provider behind provider-neutral adapters)
AI Gateway / Framework: Native Provider-Neutral AI Engine (`AIEngine`, `ModelRouter`, `OpenAICompatibleAdapter` using `httpx==0.28.1` + `tenacity==9.0.0`) — **zero** LangChain or direct vendor SDK imports in `app/`
ML/Data: Pandas (`3.0.5`), NumPy (`2.5.1`), Scikit-learn (`1.9.0`)
File Parsing: PyPDF2 (`3.0.1`), python-docx (`1.1.2`), `zipfile` + magic-byte signature validation
PDF Exports (Module Exports): ReportLab (`4.2.5`) — Phase 7 Export Center remains Pending
Charts: Chart.js or Plotly.js (deferred to Phase 6 Dashboard & Analytics)
Deployment: Render (Web Service) + Neon (PostgreSQL + pgvector) — owner-selected target, Phase 9 Pending *(Vercel previously considered and revoked)*
## Backend
Use FastAPI only. Do not use Flask or Streamlit.  
Use Pydantic v2 (`pydantic==2.13.4`, `pydantic-settings==2.14.2`) for request validation and settings.  
Use SQLAlchemy 2.x (`2.0.36`) for database access.  
Use Alembic (`1.18.5`, head revision `0008`) for migrations.
## AI Models (Four Distinct Strictly `nvidia/*` Roles)
Small tasks: `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (`LIVE PASS` `2026-12-27` via `AIEngine`/`ModelRouter` & headed Chrome `/jobs`, `/onboarding`, `/interviews`; `OpenAICompatibleAdapter` sets `chat_template_kwargs={"enable_thinking": False}` by default; replaced `poolside/laguna-xs-2.1` for strict NVIDIA-only compliance after `nvidia/nemotron-3.5-bolt-e4b` `ReadTimeout > 45s`)
Complex HR reasoning: `nvidia/nemotron-3.5-lightning-30b-a3b` (`ai_max_tokens_large=4096`; `LIVE PASS` `2026-12-27` via `AIEngine`/`ModelRouter` & headed Chrome `/candidates`, `/performance`, `/attrition`, `/learning`)
Advanced admin reasoning: `nvidia/nemotron-3.5-super-vl-120b-a12b` (`LIVE PASS` `2026-12-27` via `AIEngine`/`ModelRouter` & temporary `/_diag/workforce-analysis`)
Embeddings: `nvidia/nemotron-3.5-embed-1b` (2048-dim, Alembic `0008 (head)`; **`BLOCKED` for hosted inference** — NOT officially deprecated/retired; `2026-12-28` check found zero free hosted NVIDIA embedding endpoints and no approved free remote NVIDIA GPU host; Nemotron 3.5 Embed 1B/8B are downloadable, while hosted endpoints return NVCF `400 DEGRADED` -> fail-closed `503` with `0` retries; self-hosted NIM `NOT FEASIBLE` on Apple M2 macOS; Cloud Render + Neon `NOT VERIFIED`)
## RAG
Use NVIDIA 2048-dim compatible embeddings (`nvidia/nemotron-3.5-embed-1b`) to embed policy chunks.
Store vectors in PostgreSQL pgvector (`vector(2048)` + `halfvec(2048)` HNSW index).
Retrieve top relevant chunks only.
Never send full documents to LLM.
## Security Libraries
Use `python-dotenv` / `pydantic-settings` for environment variables.  
Use `passlib` + `bcrypt` (`4.0.1`) for password hashing.  
Use `python-jose` for JWT (deferred to Phase 10).  
Use `slowapi` (`0.1.10`) for rate limiting.
## Testing & Code Quality
Testing: `pytest` (`8.4.2`), `pytest-asyncio` (`1.4.0`), `pytest-httpx` (`0.35.0`)
Static Gates: `ruff` (`0.15.20`), `black` (`26.5.1`), `isort` (`8.0.1`), `compileall`
## Rules
No hardcoded secrets.  
No raw user input to LLM.  
Use Pandas before LLM.  
Cache all repeated AI outputs.  
Use small model by default, large model only when required.