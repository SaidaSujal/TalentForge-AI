# Subphase 2.7 — Seed Data Engine Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 2 — Database and Multi-Tenant Foundation<br>
**Subphase:** 2.7 — Seed Data<br>
**Historical Completion Date:** 2026-07-12<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 2.7 designed and implemented the automated, deterministic, and idempotent database seeding framework for TalentForge AI. The primary objective was to build `scripts/seed_demo_data.py` to populate development, staging, and demo environments with realistic multi-tenant data structures (company, administrative user, organizational employee hierarchies, candidates, resumes, job descriptions, policy manuals, and HR workflows), while enforcing strict safeguards against accidental production execution, password exposure, and non-demo data deletion.

---

## 2. Architectural Responsibilities & System Placement

The seeder operates as an administrative CLI utility that interacts directly with the database session layer, bypassing HTTP routes while adhering strictly to ORM model constraints:

```
┌────────────────────────────────────────────────────────┐
│               scripts/seed_demo_data.py                │
│    (CLI Arguments: --reset-demo-data, --allow-remote)  │
└───────────────────────────┬────────────────────────────┘
                            │
               ┌────────────▼────────────┐
               │  Safety Checks & Guards │
               │  - Production Blocking  │
               │  - Credential Masking   │
               └────────────┬────────────┘
                            │
               ┌────────────▼────────────┐
               │ Deterministic Generator │
               │ (uuid.uuid5 namespace)  │
               └────────────┬────────────┘
                            │
               ┌────────────▼────────────┐
               │ Transactional Execution │
               │ (Rollback on exception) │
               └────────────┬────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│      Neon PostgreSQL Database (All Phase 2 Tables)     │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Script Location:** `scripts/seed_demo_data.py`
- **Configuration Dependencies:** Reads `DEMO_ADMIN_PASSWORD`, `DEMO_COMPANY_ID`, and `DEMO_USER_ID` from `app/core/config.py` / `.env`.
- **Namespace Formulation:** Generates UUIDs using `uuid.uuid5(uuid.NAMESPACE_DNS, f"{entity_type}.{identifier}.seed.talentforge.example.com")`.

---

## 3. Seeded Entities & Relational Hierarchy

The seeder generates a cohesive corporate organization within a dedicated demo tenant:
- **Tenant & Identity:** 1 `Company` ("Acme Corporation"), 1 Admin `User`, and system `AppSettings`.
- **Organizational Structure:** 10 `Employee` records structured in a valid manager hierarchy (CEO → Department Leads → Staff) without cyclical reporting loops.
- **Talent Acquisition:** 8 `Candidate` records spanning multiple recruitment stages (`APPLIED`, `SCREENING`, `INTERVIEWING`, `OFFERED`), linked to 8 `Resume` entities with structured `parsed_data` JSONB.
- **Job Requisitions:** 3 `JobDescription` records across Engineering, Product, and Sales, complete with multi-channel social post templates.
- **HR Policies:** 2 `PolicyDocument` records in `UPLOADED` status. *(Note: Chunks and vector embeddings are populated dynamically during Phase 4 ingestion).*
- **Workflows & Analytics:** 1 `OnboardingPlan` with 5 `OnboardingTask` records, 2 `PerformanceReview` evaluations, 2 `AttritionAssessment` records with SHAP risk factors, 1 `RetentionStrategy`, 2 `LearningPlan` roadmaps, 3 `TrainingRecord` items, 2 `InterviewKit` rubrics, and 1 initial `AuditLog`.

---

## 4. Production Safeguards & Idempotency Engineering

1. **Deterministic Primary Keys:** All seeded records use `uuid.uuid5` deterministic hashing. Rerunning the seeder generates the exact same primary keys, ensuring ordinary reruns are completely idempotent without creating duplicate records.
2. **Strict Production Blocking:** The script checks `settings.app_env`. If `app_env == "production"`, execution is immediately halted with a non-zero exit code.
3. **Remote Development Guard:** Remote database URLs (e.g. cloud Neon instances) require explicit confirmation via the `--allow-remote-development` flag, preventing accidental execution against non-local databases.
4. **Credential Masking:** Database connection strings are sanitized in console output, masking passwords (`postgresql+psycopg://user:***@host/db`).
5. **Selective Reset Mode:** Specifying `--reset-demo-data` safely deletes only records whose IDs match the deterministic demo namespace, operating in reverse foreign key order. Non-demo tenant data is untouched.
6. **Atomic Transactional Rollback:** All seeding operations execute within a single SQLAlchemy transaction. Any failure triggers a complete `session.rollback()`, ensuring no partial or corrupted states.

---

## 5. Verification Evidence & Test Results

The seed data engine is verified by `tests/test_phase2_7_seed_data.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase2_7_seed_data.py -v
```

**Results:**
- Tests Executed: **16 passed** (100% success)
- Execution Duration: ~0.45 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_exact_table_counts` | Verifies exact row counts seeded across all 15 tables | ✅ PASS |
| `test_stable_uuids` | Confirms identical UUID generation across independent runs | ✅ PASS |
| `test_ordinary_rerun_idempotence` | Verifies rerun skips existing rows without error | ✅ PASS |
| `test_reset_mode_restores_baseline` | Validates clean teardown and rebuild via `--reset-demo-data` | ✅ PASS |
| `test_reset_removes_only_demo_uuids` | Ensures non-demo tenant rows are preserved during reset | ✅ PASS |
| `test_json_field_types` | Validates JSONB formatting on resumes and social posts | ✅ PASS |
| `test_no_manager_hierarchy_cycle` | Confirms employee reporting trees have zero circular references | ✅ PASS |
| `test_empty_database_seed` | Verifies flawless execution on a fresh, empty database | ✅ PASS |
| `test_rollback_on_forced_failure` | Validates complete transaction rollback on injected exceptions | ✅ PASS |
| `test_missing_password_rejection` | Ensures seeder refuses to run with empty passwords | ✅ PASS |
| `test_production_blocking` | Validates abort when ENVIRONMENT=production | ✅ PASS |
| `test_remote_development_flag_enforcement` | Confirms remote URLs require `--allow-remote-development` | ✅ PASS |
| `test_masked_database_logging` | Verifies database URLs mask secrets in stdout/logs | ✅ PASS |
| `test_password_hash_output_protection` | Ensures bcrypt hashes are never logged to console | ✅ PASS |
| `test_zero_operational_system_rows` | Confirms AI cache and history tables remain clean | ✅ PASS |
| `test_zero_external_api_calls` | Ensures seeder executes offline without external network calls | ✅ PASS |

All 16 unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 2.7 Certification:** Complete, verified, and operational for demo environment seeding.
