# Subphase 2.2 — Employee, Candidate, Resume, Job Description Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 2 — Database and Multi-Tenant Foundation<br>
**Subphase:** 2.2 — Employee, Candidate, Resume, Job Description<br>
**Historical Completion Date:** 2026-07-07<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 2.2 designed and implemented the core HR domain models for TalentForge AI and established the modular package architecture for all database entities under `app/db/models/`. The primary objective was to model the primary talent acquisition and human resource management entities—`Employee`, `Candidate`, `Resume`, and `JobDescription`—with strict multi-tenant isolation, database-level check constraints, composite indexing, sensitive data deferred loading, and self-referential organizational hierarchy safeguards.

---

## 2. Architectural Responsibilities & Package Modularization

Subphase 2.2 transitioned the application from monolithic model definition files into a scalable, domain-driven package structure under `app/db/models/`:

```
app/db/models/
├── __init__.py           # Re-exports all models and enums
├── company.py            # Company tenant anchor
├── user.py               # User identity & authentication
├── employee.py           # Employee master record & hierarchy
├── candidate.py          # Candidate recruitment pipeline
├── resume.py             # Parsed resume text & metadata
└── job_description.py    # Job requisition & hiring criteria
```

`app/db/models.py` acts as the unified re-export bridge so that Alembic's `env.py` autodiscovery seamlessly detects all metadata (`Base.metadata`).

### Entity Relationships & Architectural Boundaries

```
                 ┌────────────────────────────────────────┐
                 │                Company                 │
                 └──────┬────────────┬────────────┬───────┘
                        │            │            │
            ┌───────────┘            │            └───────────┐
            │ 1:N                    │ 1:N                    │ 1:N
            ▼                        ▼                        ▼
     ┌──────────────┐         ┌─────────────┐          ┌──────────────┐
     │   Employee   │         │  Candidate  │          │JobDescription│
     └──────┬───────┘         └──────┬──────┘          └──────────────┘
            │                        │ 1:1
     0..1:N │ self-ref               │
            │ (manager_id)           ▼
            │                 ┌─────────────┐
            └────────────────►│   Resume    │
                              └─────────────┘
```

1. **Self-Referential Manager Hierarchy:** `Employee.manager_id` references `employees.id` with `ondelete="SET NULL"`, allowing organizational restructuring without cascading deletions of subordinates.
2. **Strict 1-to-1 Candidate-Resume Link:** `Candidate.id` has a strict one-to-one relationship with `Resume.candidate_id`, enforcing `ondelete="CASCADE"`.
3. **Tenant-Scoped Unique Constraints:** Employee email uniqueness is enforced per tenant via composite unique constraint on `(company_id, email)`, allowing identical email addresses across distinct corporate tenants.
4. **Deferred Sensitive Attribute Loading:** The `salary` column in `Employee` uses SQLAlchemy's `deferred()` loader, ensuring compensation data is never loaded into memory during standard list or summary queries.

---

## 3. Database Schema, Constraints & PostgreSQL Types

Alembic migration `0004_create_hr_foundation_tables.py` established four tables and five native PostgreSQL enum types:

### PostgreSQL ENUM Types
- `employee_status_enum`: `'ACTIVE'`, `'ON_LEAVE'`, `'TERMINATED'`, `'PROBATION'`
- `work_mode_enum`: `'REMOTE'`, `'HYBRID'`, `'ON_SITE'`
- `experience_level_enum`: `'ENTRY'`, `'MID'`, `'SENIOR'`, `'LEAD'`, `'EXECUTIVE'`
- `candidate_status_enum`: `'APPLIED'`, `'SCREENING'`, `'INTERVIEWING'`, `'OFFERED'`, `'HIRED'`, `'REJECTED'`
- `employment_type_enum`: `'FULL_TIME'`, `'PART_TIME'`, `'CONTRACT'`, `'INTERN'`

### Table Specifications

#### 1. `employees`
- `id`: UUID (PK).
- `company_id`: UUID (FK `companies.id`, ON DELETE CASCADE, indexed).
- `user_id`: UUID (FK `users.id`, ON DELETE SET NULL, nullable, indexed).
- `manager_id`: UUID (FK `employees.id`, ON DELETE SET NULL, nullable, indexed).
- `first_name`, `last_name`: VARCHAR(100), NOT NULL.
- `email`: VARCHAR(255), NOT NULL (unique on `(company_id, email)`).
- `department`: VARCHAR(100), NOT NULL, indexed.
- `title`: VARCHAR(150), NOT NULL.
- `status`: `employee_status_enum`, default `'ACTIVE'`, indexed.
- `work_mode`: `work_mode_enum`, default `'HYBRID'`.
- `salary`: NUMERIC(12, 2), nullable, deferred loading.
- `hire_date`: DATE, NOT NULL.
- `is_deleted`: BOOLEAN, default `FALSE` (soft delete).
- `created_at`, `updated_at`: TIMESTAMPTZ.

#### 2. `candidates`
- `id`: UUID (PK).
- `company_id`: UUID (FK `companies.id`, ON DELETE CASCADE, indexed).
- `first_name`, `last_name`: VARCHAR(100), NOT NULL.
- `email`: VARCHAR(255), NOT NULL, indexed.
- `status`: `candidate_status_enum`, default `'APPLIED'`, indexed.
- `match_score`: NUMERIC(5, 2), nullable.
- `check_constraint`: `chk_candidates_match_score` enforcing `match_score >= 0.0 AND match_score <= 100.0`.
- `created_at`, `updated_at`: TIMESTAMPTZ.

#### 3. `resumes`
- `id`: UUID (PK).
- `candidate_id`: UUID (FK `candidates.id`, ON DELETE CASCADE, UNIQUE, indexed).
- `file_url`: VARCHAR(500), nullable.
- `raw_text`: TEXT, nullable.
- `parsed_data`: JSONB, nullable.
- `created_at`, `updated_at`: TIMESTAMPTZ.

#### 4. `job_descriptions`
- `id`: UUID (PK).
- `company_id`: UUID (FK `companies.id`, ON DELETE CASCADE, indexed).
- `title`: VARCHAR(200), NOT NULL.
- `department`: VARCHAR(100), NOT NULL, indexed.
- `employment_type`: `employment_type_enum`, default `'FULL_TIME'`.
- `experience_level`: `experience_level_enum`, default `'MID'`.
- `content`: TEXT, NOT NULL.
- `requirements`: JSONB, nullable.
- `social_posts`: JSONB, nullable (multi-channel social variant templates).
- `created_at`, `updated_at`: TIMESTAMPTZ.

### Composite Indexes for Query Optimization
- `ix_employees_company_status`: `(company_id, status)`
- `ix_employees_company_dept`: `(company_id, department)`
- `ix_candidates_company_status`: `(company_id, status)`
- `ix_job_descriptions_company_dept`: `(company_id, department)`

---

## 4. Security & Tenant Isolation Controls

1. **Tenant-Scoped Email Uniqueness:** An employee's email uniqueness is evaluated strictly within their assigned `company_id`. A multi-tenant environment can host identical email aliases across distinct organizations without conflict.
2. **Compensation Confidentiality:** Marking `salary` as `deferred` ensures that unauthorized data extraction via naive ORM queries is blocked at the ORM compile phase unless explicitly un-deferred.
3. **Data Loss Prevention:** Manager departures trigger `ON DELETE SET NULL` on subordinates rather than destroying organizational tree nodes.
4. **Validation Integrity:** The candidate `match_score` check constraint prevents corrupt AI screening scores outside the 0.00–100.00 percentage interval.

---

## 5. Migration Execution & Chain Progression

- **Migration File:** `alembic/versions/0004_create_hr_foundation_tables.py`
- **Upgrade Path:** Registers the five PostgreSQL enum types, creates tables `employees`, `candidates`, `resumes`, `job_descriptions`, attaches foreign key constraints and check constraints, and generates composite indexes.
- **Downgrade Path:** Drops composite indexes, tables in reverse dependency order, and enum types.
- **Migration Graph:** Links revision `0003_create_users_table` to revision `0005_create_policy_tables`.

The migration chain progressed to revision **`0008 (head)`** (`alembic/versions/0008_migrate_policy_chunks_to_2048_dimensions.py`), which is verified on both local and live Neon PostgreSQL databases.

---

## 6. Verification Evidence & Test Results

The HR models, enums, check constraints, and lifecycle behaviors are verified in `tests/test_phase2_2_hr_models.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase2_2_hr_models.py -v
```

**Results:**
- Tests Executed: **11 passed** (100% success)
- Execution Duration: ~0.20 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_create_employee_success` | Verifies instantiation with default enums and timestamps | ✅ PASS |
| `test_employee_manager_hierarchy` | Verifies self-referential manager relationship and hierarchy | ✅ PASS |
| `test_employee_user_relationship` | Verifies optional linkage between User login and Employee file | ✅ PASS |
| `test_employee_email_uniqueness_per_tenant` | Confirms email uniqueness is scoped to `company_id` | ✅ PASS |
| `test_candidate_resume_one_to_one` | Validates 1:1 Candidate to Resume mapping and cascades | ✅ PASS |
| `test_candidate_match_score_check_constraint` | Tests `chk_candidates_match_score` boundaries (0.0 to 100.0) | ✅ PASS |
| `test_job_description_jsonb_and_enums` | Validates JSONB parsing and EmploymentType enum mapping | ✅ PASS |
| `test_employee_salary_deferred_loading` | Confirms salary column is deferred from basic queries | ✅ PASS |
| `test_employee_soft_delete_lifecycle` | Validates `is_deleted` soft-delete flag preservation | ✅ PASS |
| `test_tenant_isolation_employees` | Ensures strict company partitioning across employee queries | ✅ PASS |
| `test_migration_lifecycle` | Confirms upgrade/downgrade schema validity | ✅ PASS |

All 11 unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 2.2 Certification:** Complete, verified, and foundational to talent and employee workflows.
