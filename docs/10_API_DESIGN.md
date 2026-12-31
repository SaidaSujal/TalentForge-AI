# API Design
## Base
Backend framework: FastAPI  
API prefix: `/api/v1` (plus HTML UI routes via `app/routes/pages.py`)  
Response format: JSON (`SuccessResponse[T]` / `ErrorResponse`, plus raw `application/pdf` binary streams on PDF export endpoints)  
Validation: Pydantic v2 (`ConfigDict(extra="forbid")` on request & delete DTOs)  
Authentication: Authentication and RBAC are deferred until Phase 10 (post-V1). For V1, `get_current_user` injects `DemoUser` with server-derived `company_id`. All services and repositories accept `company_id` so JWT/RBAC can be added later without refactor.

## Response Standard
Success:
`{ "success": true, "data": {}, "message": "OK" }`  
Error:
`{ "success": false, "error": "Safe user message" }`  
Never return stack traces, file paths, SQL errors, or secrets.

## Mounted Route Inventory (`11` Routers — `65` API + `9` HTML = `74` Total Endpoints)
### Mounted API Routers (`10` Routers, `65` Endpoints under `/api/v1`)
- **Health (`/api/v1` — `1`):**
  - `GET /api/v1/health` (public `20/min`, returns `200` when DB connected and `503` when DB unavailable)
- **Employees (`/api/v1/employees` — `5`):**
  - `POST /api/v1/employees`, `GET /api/v1/employees`, `GET /api/v1/employees/{employee_id}`, `PATCH /api/v1/employees/{employee_id}`, `DELETE /api/v1/employees/{employee_id}` (`public 20/min`)
- **Candidates / Resume Screening (`/api/v1/candidates` — `5`):**
  - `POST /api/v1/candidates/upload-resume` (`auth 5/min`), `POST /api/v1/candidates/screen` (`ai 10/min`), `GET /api/v1/candidates`, `GET /api/v1/candidates/{candidate_id}`, `PATCH /api/v1/candidates/{candidate_id}/status` (`public 20/min`)
- **Policy RAG (`/api/v1/policies` — `6`):**
  - `POST /api/v1/policies/upload` (`auth 5/min`), `GET /api/v1/policies` (`status: PolicyDocumentStatus`), `GET /api/v1/policies/unanswered`, `GET /api/v1/policies/{document_id}`, `DELETE /api/v1/policies/{document_id}` (`public 20/min`), `POST /api/v1/policies/chat` (`ai 10/min`)
- **Job Descriptions (`/api/v1/jobs` — `4`):**
  - `POST /api/v1/jobs/generate` (`ai 10/min`), `GET /api/v1/jobs`, `GET /api/v1/jobs/{job_id}`, `DELETE /api/v1/jobs/{job_id}` (`public 20/min`)
- **Onboarding (`/api/v1/onboarding` — `9`):**
  - `POST /api/v1/onboarding/generate` (`ai 10/min`), `GET /api/v1/onboarding`, `GET /api/v1/onboarding/{plan_id}`, `GET /api/v1/onboarding/{plan_id}/export-pdf` (`application/pdf`), `PATCH /api/v1/onboarding/{plan_id}/status`, `DELETE /api/v1/onboarding/{plan_id}`, `POST /api/v1/onboarding/{plan_id}/tasks`, `PATCH /api/v1/onboarding/{plan_id}/tasks/{task_id}`, `DELETE /api/v1/onboarding/{plan_id}/tasks/{task_id}` (`public 20/min`)
- **Performance Reviews (`/api/v1/performance` — `8`):**
  - `POST /api/v1/performance/generate` (`ai 10/min`), `POST /api/v1/performance/{review_id}/revisions` (`ai 10/min`), `GET /api/v1/performance`, `GET /api/v1/performance/{review_id}`, `GET /api/v1/performance/{review_id}/versions`, `PATCH /api/v1/performance/{review_id}`, `PATCH /api/v1/performance/{review_id}/approval`, `DELETE /api/v1/performance/{review_id}` (`public 20/min`)
- **Attrition & Retention (`/api/v1/attrition` — `7`):**
  - `POST /api/v1/attrition/assessments` (`ai 10/min`), `POST /api/v1/attrition/assessments/{assessment_id}/retention-strategy` (`ai 10/min`), `GET /api/v1/attrition/assessments`, `GET /api/v1/attrition/assessments/{assessment_id}`, `PATCH /api/v1/attrition/assessments/{assessment_id}/approval`, `PATCH /api/v1/attrition/strategies/{strategy_id}`, `DELETE /api/v1/attrition/assessments/{assessment_id}` (`public 20/min`)
- **Learning & Training (`/api/v1/training` — `11`):**
  - `POST /api/v1/training/plans` (`ai 10/min`), `POST /api/v1/training/plans/{plan_id}/revise` (`ai 10/min`), `GET /api/v1/training/plans`, `GET /api/v1/training/plans/{plan_id}`, `GET /api/v1/training/plans/{plan_id}/versions`, `PATCH /api/v1/training/plans/{plan_id}/approval`, `DELETE /api/v1/training/plans/{plan_id}`, `POST /api/v1/training/records`, `GET /api/v1/training/records`, `PATCH /api/v1/training/records/{record_id}`, `DELETE /api/v1/training/records/{record_id}` (`public 20/min`)
- **Interview Kits (`/api/v1/interviews` — `9`):**
  - `POST /api/v1/interviews/kits` (`ai 10/min`), `POST /api/v1/interviews/kits/{kit_id}/revise` (`ai 10/min`), `GET /api/v1/interviews/kits`, `GET /api/v1/interviews/kits/{kit_id}`, `GET /api/v1/interviews/kits/{kit_id}/versions`, `PATCH /api/v1/interviews/kits/{kit_id}`, `PATCH /api/v1/interviews/kits/{kit_id}/approval`, `DELETE /api/v1/interviews/kits/{kit_id}`, `GET /api/v1/interviews/kits/{kit_id}/export/pdf` (`application/pdf`, `public 20/min`)

### Mounted HTML UI Router (`app/routes/pages.py` — `9` Routes)
- `GET /` (`302 -> /candidates`), `GET /candidates`, `GET /policy-chat`, `GET /jobs`, `GET /onboarding`, `GET /performance`, `GET /attrition`, `GET /learning`, `GET /interviews`

### Unmounted / Deferred Routes (Phases 6, 7 & 10 — Return `404` in V1)
- `/api/v1/chatbot` (superseded by `/api/v1/policies/chat`)
- `/api/v1/analytics`, `/api/v1/ai-usage`, `/api/v1/dashboard/summary` (Phase 6 — Dashboard & Analytics, Pending)
- `/api/v1/exports` (Phase 7 — Reports & Export System, Pending)
- `/api/v1/auth/signup`, `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/users/me` (Phase 10 — Authentication & RBAC, Deferred)

## API Rules
All inputs must be validated.  
All protected APIs derive `company_id` exclusively from server-side `get_current_user` (JWT/RBAC deferred to Phase 10; pre-wired with `company_id`).  
All LLM and file upload APIs enforce SlowAPI rate limiting (`public: 20/min`, `ai: 10/min`, `auth: 5/min`).  
All file APIs validate file type (magic bytes), size, traversal, and archive bomb bounds.  
Routes must call services, not database or LLM directly.

## Status Codes
200: success  
201: created  
400: bad request / domain validation / prompt injection  
401: unauthenticated  
403: forbidden / write-protected audit or history mutation  
404: not found (including cross-tenant BOLA/IDOR probes and unmounted deferred routes)  
405: method not allowed  
409: conflict / concurrency (`with_for_update()` race)  
422: schema or enum validation error (`extra="forbid"`, query/body bounds)  
429: rate limited (`Retry-After` header)  
500: generic server error  
503: service or database unavailable (`/api/v1/health` degraded readiness or AI provider outage)

## Security
Use CORS allowlist (`ALLOWED_ORIGINS`).  
Use `SecurityHeadersMiddleware` (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, hardened `Content-Security-Policy` with `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, and HSTS in production).  
Use safe generic error messages (`ErrorResponse`).  
Log detailed errors server-side only with PII/secret redaction.  
Never expose internal tenant IDs (`company_id`) or `Employee.salary` in public response DTOs.
