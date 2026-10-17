# Phase 2 — Database & Multi-Tenant Foundation

**Phase:** 2 — Database and Multi-Tenant Foundation<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`<br>
**Phase Report Link:** [phase_2_database_foundation_report.md](phase_2_database_foundation_report.md)

---

## 1. Phase Objective & Overview

Phase 2 established the core multi-tenant relational and vector database foundation for TalentForge AI. The primary goal was to construct a scalable, strictly isolated schema supporting all downstream HR workflows, RAG knowledge stores, and AI operations prior to implementing user-facing features.

Phase 2 delivered:
- Modular SQLAlchemy 2.0 ORM models for all platform entities.
- Non-negotiable multi-tenant isolation anchored on `company_id`.
- Alembic database migration chain (`0003` through `0007`, later extended to `0008 (head)`).
- Layered repository pattern guaranteeing tenant boundary enforcement.
- Deterministic, idempotent seed data generator for testing and demo environments.
- Comprehensive automated test suite with 76 unit tests (all passing within the 631 cumulative regression suite).

---

## 2. Subphase Registry & Deliverables

| Subphase | Focus & Scope | Primary Deliverables | Subphase Report |
|---|---|---|---|
| **Subphase 2.1** | Users & Company | `User` model, bcrypt hashing, foreign key to `Company`, migration `0003` | [Report](phase_2_1_users_company.md) |
| **Subphase 2.2** | Core HR Entities | `Employee`, `Candidate`, `Resume`, `JobDescription`, soft delete, migration `0004` | [Report](phase_2_2_employee_candidate_resume_job_description.md) |
| **Subphase 2.3** | Policy Models | `PolicyDocument`, `PolicyChunk`, pgvector vector storage, migration `0005` | [Report](phase_2_3_policy_models.md) |
| **Subphase 2.4** | HR Workflow Models | Onboarding, Performance, Attrition, Learning, Interview Kit, migration `0006` | [Report](phase_2_4_hr_core_models.md) |
| **Subphase 2.5** | AI Infrastructure Models | `AICache`, `AIHistory`, `AuditLog`, `ExportJob`, check constraints, migration `0007` | [Report](phase_2_5_ai_cache_audit_export.md) |
| **Subphase 2.6** | Repository Layer | `BaseRepository`, `TenantRepository`, entity repositories with tenant scoping | [Report](phase_2_6_repository_layer.md) |
| **Subphase 2.7** | Seed Data Engine | Idempotent CLI seeder (`scripts/seed_demo_data.py`), `uuid5` deterministic UUIDs | [Report](phase_2_7_seed_data.md) |

---

## 3. Database Schema & Entity Architecture

The Phase 2 schema modularizes all entities under `app/db/models/`, uniformly extending `Base`, `UUIDPrimaryKeyMixin`, and `TimestampMixin`. Every tenant-scoped entity enforces `company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False)`.

### Entity Groups

1. **Foundational & Tenant Management (`app/db/models/`):**
   - `Company` (`companies`): Tenant anchor with unique `slug`, `is_active` status.
   - `User` (`users`): Multi-tenant user identity with bcrypt hash, role enum, company foreign key.
   - `AppSettings` (`app_settings`): Tenant-specific system configurations and feature flags.

2. **Core Talent Acquisition & Employee Records:**
   - `Employee` (`employees`): Employee master record, department, title, manager relationship (`SET NULL`).
   - `Candidate` (`candidates`): Candidate records with recruitment pipeline stages.
   - `Resume` (`resumes`): Raw parsed resume text, metadata JSONB, candidate FK.
   - `JobDescription` (`job_descriptions`): Role descriptions, required skills, hiring manager FK.

3. **Knowledge Base & Policy RAG:**
   - `PolicyDocument` (`policy_documents`): HR policy metadata, file path, active status, company FK.
   - `PolicyChunk` (`policy_chunks`): Semantic policy chunks with chunk index, page number, token count, and vector embedding column (originally created in `0005`, upgraded in Phase 4 via migration `0008` to `Vector(2048)` with `halfvec(2048)` HNSW cosine index).

4. **HR Workflow & Talent Intelligence:**
   - `OnboardingPlan`, `OnboardingTask`: Employee onboarding checklists with dependencies and deadlines.
   - `PerformanceReview`: Structured cycle evaluations with review ratings and manager feedback.
   - `AttritionAssessment`, `RetentionStrategy`: Risk factor predictions, SHAP feature importance JSONB.
   - `LearningPlan`, `TrainingRecord`: Upskilling pathways, completion tracking, credentialing.
   - `InterviewKit`: Structured role questions, scoring rubrics, competency indicators.

5. **AI System Controls & Observability:**
   - `AICache` (`ai_responses_cache`): Semantic and prompt response cache with SHA-256 key and TTL.
   - `AIHistory` (`ai_invocation_histories`): Execution history, model identifier, latency, token metrics, cost tracking.
   - `AuditLog` (`audit_logs`): Immutable audit trail recording user actions, IP address, and payload diffs.
   - `ExportJob` (`export_jobs`): Asynchronous export status tracking, file URLs, expiration lifecycle.

All models are re-exported through `app/db/models.py` for centralized Alembic autodiscovery.

---

## 4. Migration History & Evolution

Phase 2 generated and verified 5 sequential Alembic migrations:
- `0003_create_users_table.py`: Created `users` table with composite indexes on `(company_id, email)`.
- `0004_create_hr_foundation_tables.py`: Created `employees`, `candidates`, `resumes`, and `job_descriptions`.
- `0005_create_policy_tables.py`: Created `policy_documents` and `policy_chunks` with pgvector integration.
- `0006_create_workflow_tables.py`: Created workflow and talent intelligence tables with self-referential keys.
- `0007_create_ai_and_system_tables.py`: Created AI cache, history, audit log, and export job tables.

### Subsequent Migration Chain Progression
The migration chain concluded Phase 2 at revision `0007`. In Phase 4, migration `0008_migrate_policy_chunks_to_2048_dimensions.py` was introduced to upgrade the embedding column to 2048 dimensions and establish the `halfvec(2048)` HNSW index to match the hosted `nvidia/nemotron-3-embed-1b` model. Both local Alembic and the live Neon PostgreSQL database are at revision **`0008 (head)`**.

---

## 5. Repository Layer Architecture

To prevent data leaks between tenants, application services never interact with SQLAlchemy session queries directly. Instead, all data access flows through dedicated repositories under `app/db/repositories/`:

- **`BaseRepository[ModelT]`:** Provides standard CRUD primitives with generic type safety.
- **`TenantRepository[ModelT]`:** Subclasses `BaseRepository` to enforce automatic filtering by `company_id` on all `get_by_id`, `list`, `update`, and `delete` operations.
- **Entity Repositories:**
  - `UserRepository`: Role lookup, email uniqueness validation.
  - `EmployeeRepository`: Department filtering, manager hierarchy queries.
  - `CandidateRepository`: Pipeline stage transitions, candidate search.
  - `AuditRepository`: High-throughput audit log creation.
  - `AICacheRepository`: Cache lookup by hash key with TTL invalidation.
  - `AIHistoryRepository`: Token usage aggregations and audit queries.
  - `ExportJobRepository`: Tenant-scoped export job lifecycle management.
  - `PolicyDocumentRepository` & `PolicyChunkRepository` (Phase 4): Document lifecycle and pgvector cosine similarity search.

---

## 6. Seed Data Engine (`scripts/seed_demo_data.py`)

A fully deterministic database seeder populates demo environments with realistic multi-tenant data:
- Uses `uuid.uuid5` with a dedicated namespace to guarantee identical UUID generation across runs.
- Populates realistic companies (Acme Corp demo tenant), users across roles, departments, employees, candidates, and sample HR policies.
- Idempotent execution: Safely skips existing records or performs a clean reset when `--reset` is specified.
- Production safeguard: Refuses execution when `ENVIRONMENT=production`.

---

## 7. Verification Evidence & Test Results

Phase 2 verified all schemas, constraints, cascades, repositories, and seeder logic through 7 dedicated test modules containing **76 unit tests**:

| Test Module | Tests | Focus Area | Status |
|---|---|---|---|
| `tests/test_phase2_1_users.py` | 5 | User model, company FK, email uniqueness, password hashing | ✅ PASS |
| `tests/test_phase2_2_hr_models.py` | 11 | Employee, Candidate, Resume, JobDescription models & constraints | ✅ PASS |
| `tests/test_phase2_3_policy_models.py` | 11 | PolicyDocument, PolicyChunk, vector column, status transitions | ✅ PASS |
| `tests/test_phase2_4_hr_core_models.py` | 7 | Onboarding, reviews, attrition, learning, interview models | ✅ PASS |
| `tests/test_phase2_5_ai_cache_audit_export.py` | 11 | AICache, AIHistory, AuditLog, ExportJob models & enums | ✅ PASS |
| `tests/test_phase2_6_repositories.py` | 16 | TenantRepository query isolation, CRUD operations, transactions | ✅ PASS |
| `tests/test_phase2_7_seeder.py` | 15 | Seeder idempotency, deterministic UUIDs, reset logic | ✅ PASS |

All 76 Phase 2 tests continuously pass within the cumulative 631-test regression suite:
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase2* -v
# 76 passed in 1.42s
```

**Phase 2 Certification:** Certified complete, verified against live schema, and fully operational as the database foundation for TalentForge AI.
