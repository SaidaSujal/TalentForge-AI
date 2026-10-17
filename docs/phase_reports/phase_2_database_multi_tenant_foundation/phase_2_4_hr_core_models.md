# Subphase 2.4 — HR Core Models & Workflows Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 2 — Database and Multi-Tenant Foundation<br>
**Subphase:** 2.4 — HR Core Models & Workflows<br>
**Historical Completion Date:** 2026-07-09<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 2.4 designed and implemented the relational database schemas for secondary HR talent management and organizational workflows in TalentForge AI. The primary objective was to model eight workflow domains—`OnboardingPlan`, `OnboardingTask`, `PerformanceReview`, `AttritionAssessment`, `RetentionStrategy`, `LearningPlan`, `TrainingRecord`, and `InterviewKit`—with comprehensive check constraints, self-referential versioning, manager deletion safeguards (`SET NULL`), SHAP explainability JSONB storage, and strict multi-tenant isolation.

---

## 2. Architectural Responsibilities & System Placement

The workflow models provide the transactional backbone for Phase 5 talent management modules (onboarding, reviews, retention, upskilling, and hiring kits):

```
                               ┌────────────────────────────────────────┐
                               │                Company                 │
                               └───────────────────┬────────────────────┘
                                                   │ 1:N
           ┌─────────────────────┬─────────────────┼──────────────────┬────────────────────┐
           ▼                     ▼                 ▼                  ▼                    ▼
   ┌───────────────┐     ┌───────────────┐  ┌──────────────┐   ┌───────────────┐   ┌───────────────┐
   │OnboardingPlan │     │PerformanceRev │  │AttritionAssmt│   │ LearningPlan  │   │ InterviewKit  │
   └───────┬───────┘     └───────────────┘  └──────┬───────┘   └───────┬───────┘   └───────────────┘
           │ 1:N                                   │ 1:1               │ 1:N
           ▼                                       ▼                   ▼
   ┌───────────────┐                        ┌──────────────┐   ┌───────────────┐
   │OnboardingTask │                        │RetentionStrat│   │TrainingRecord │
   └───────────────┘                        └──────────────┘   └───────────────┘
```

### Module Location & Structure
- **Models:**
  - `app/db/models/onboarding_plan.py` & `onboarding_task.py`
  - `app/db/models/performance_review.py`
  - `app/db/models/attrition_assessment.py` & `retention_strategy.py`
  - `app/db/models/learning_plan.py` & `training_record.py`
  - `app/db/models/interview_kit.py`
- **Model Re-Export:** Centralized in `app/db/models/__init__.py` and `app/db/models.py`.
- **Inheritance:** All models extend `Base`, `UUIDPrimaryKeyMixin`, and `TimestampMixin`.

---

## 3. Database Schema, PostgreSQL Types & Check Constraints

Alembic migration `0006_create_workflow_tables.py` provisioned eight tables and eight PostgreSQL enum types:

### PostgreSQL ENUM Types
1. `onboarding_status_enum`: `'NOT_STARTED'`, `'IN_PROGRESS'`, `'COMPLETED'`, `'BLOCKED'`
2. `onboarding_task_category_enum`: `'DOCUMENTATION'`, `'IT_SETUP'`, `'TRAINING'`, `'MEETING'`, `'HR_POLICY'`
3. `task_status_enum`: `'PENDING'`, `'IN_PROGRESS'`, `'COMPLETED'`, `'SKIPPED'`
4. `review_status_enum`: `'DRAFT'`, `'SUBMITTED'`, `'APPROVED'`, `'REJECTED'`
5. `risk_level_enum`: `'LOW'`, `'MEDIUM'`, `'HIGH'`, `'CRITICAL'`
6. `retention_strategy_status_enum`: `'PROPOSED'`, `'APPROVED'`, `'IN_PROGRESS'`, `'COMPLETED'`, `'REJECTED'`
7. `approval_status_enum`: `'PENDING'`, `'APPROVED'`, `'REJECTED'`
8. `training_status_enum`: `'ENROLLED'`, `'IN_PROGRESS'`, `'COMPLETED'`, `'FAILED'`, `'EXPIRED'`

### Table Specifications & Constraints

#### 1. Onboarding (`onboarding_plans`, `onboarding_tasks`)
- `OnboardingPlan`:
  - `id`: UUID (PK), `company_id`: UUID (FK `companies.id`, ON DELETE CASCADE).
  - `employee_id`: UUID (FK `employees.id`, ON DELETE CASCADE, indexed).
  - `status`: `onboarding_status_enum`, default `'NOT_STARTED'`.
  - `progress_percent`: NUMERIC(5, 2), default 0.00.
  - `check_constraint`: `chk_onboarding_plans_progress` (`progress_percent >= 0.0 AND progress_percent <= 100.0`).
  - Partial unique index: `uq_onboarding_plans_active_employee` on `(company_id, employee_id)` WHERE `status IN ('NOT_STARTED', 'IN_PROGRESS')`.
- `OnboardingTask`:
  - `id`: UUID (PK), `plan_id`: UUID (FK `onboarding_plans.id`, ON DELETE CASCADE).
  - `category`: `onboarding_task_category_enum`, `status`: `task_status_enum`.
  - `due_date`: DATE, nullable.

#### 2. Performance Management (`performance_reviews`)
- `id`: UUID (PK), `company_id`: UUID (FK `companies.id`, ON DELETE CASCADE).
- `employee_id`: UUID (FK `employees.id`, ON DELETE CASCADE, indexed).
- `reviewer_id`: UUID (FK `employees.id`, ON DELETE SET NULL, indexed).
- `review_period`: VARCHAR(50), NOT NULL.
- `status`: `review_status_enum`, default `'DRAFT'`.
- `overall_rating`: NUMERIC(3, 2), check constraint `overall_rating >= 1.0 AND overall_rating <= 5.0`.
- `strengths`, `growth_areas`, `goals`: JSONB, nullable.
- `previous_version_id`: UUID (FK `performance_reviews.id`, ON DELETE SET NULL, self-referential audit chain).

#### 3. Attrition & Retention (`attrition_assessments`, `retention_strategies`)
- `AttritionAssessment`:
  - `id`: UUID (PK), `company_id`: UUID (FK `companies.id`, ON DELETE CASCADE).
  - `employee_id`: UUID (FK `employees.id`, ON DELETE CASCADE, indexed).
  - `risk_score`: NUMERIC(5, 2), check constraint `risk_score >= 0.0 AND risk_score <= 100.0`.
  - `risk_level`: `risk_level_enum`, indexed.
  - `risk_factors`: JSONB, nullable (stores machine learning SHAP values and feature weights).
- `RetentionStrategy`:
  - `id`: UUID (PK), `assessment_id`: UUID (FK `attrition_assessments.id`, ON DELETE CASCADE, UNIQUE).
  - `status`: `retention_strategy_status_enum`, `approval_status`: `approval_status_enum`.
  - `recommended_actions`: JSONB, NOT NULL.
  - `approved_by`: UUID (FK `users.id`, ON DELETE SET NULL).

#### 4. Upskilling & Learning (`learning_plans`, `training_records`)
- `LearningPlan`:
  - `id`: UUID (PK), `employee_id`: UUID (FK `employees.id`, ON DELETE CASCADE).
  - `readiness_score`: NUMERIC(5, 2), check constraint `readiness_score >= 0.0 AND readiness_score <= 100.0`.
  - `target_skills`, `milestones`: JSONB.
- `TrainingRecord`:
  - `id`: UUID (PK), `learning_plan_id`: UUID (FK `learning_plans.id`, ON DELETE CASCADE).
  - `status`: `training_status_enum`, `score`: NUMERIC(5, 2).

#### 5. Recruitment Tooling (`interview_kits`)
- `id`: UUID (PK), `job_description_id`: UUID (FK `job_descriptions.id`, ON DELETE CASCADE, indexed).
- `questions`: JSONB, NOT NULL (question text, competency rubric, evaluation criteria).
- `scoring_rubric`: JSONB, NOT NULL.

---

## 4. Security & Tenant Isolation Controls

1. **Review Preservation via `SET NULL`:** When a supervisor or manager departs the organization, `reviewer_id` and `approved_by` keys transition to `NULL`, preventing accidental cascade deletion of historic employee performance evaluations and retention audits.
2. **Explainability Integrity:** The `risk_factors` JSONB column stores feature importances (e.g. SHAP values), enabling human HR review and audit compliance.
3. **Partitioned Roadmaps:** The partial unique index `uq_onboarding_plans_active_employee` guarantees that an employee cannot have multiple conflicting active onboarding tracks within the tenant.

---

## 5. Migration Execution & Chain Progression

- **Migration File:** `alembic/versions/0006_create_workflow_tables.py`
- **Upgrade Path:** Registers the eight ENUM types, creates eight workflow tables, sets up foreign keys with appropriate cascades and SET NULL rules, and generates composite indexes.
- **Downgrade Path:** Drops tables in reverse topological order and cleans up ENUM types.
- **Migration Graph:** Links revision `0005_create_policy_tables` to revision `0007_create_ai_and_system_tables`.

The migration chain progressed to revision **`0008 (head)`** (`alembic/versions/0008_migrate_policy_chunks_to_2048_dimensions.py`), which is verified on both local and live Neon PostgreSQL databases.

---

## 6. Verification Evidence & Test Results

The workflow models, constraints, and relationships are verified in `tests/test_phase2_4_workflow_models.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase2_4_workflow_models.py -v
```

**Results:**
- Tests Executed: **7 passed** (100% success)
- Execution Duration: ~0.25 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_onboarding_plan_and_task_creation` | Verifies plan and task linking with category and status enums | ✅ PASS |
| `test_onboarding_plan_progress_check_constraint` | Tests `progress_percent` check constraint bounds (0.0 to 100.0) | ✅ PASS |
| `test_onboarding_plan_unique_active_employee_index` | Verifies partial unique index on active onboarding roadmaps | ✅ PASS |
| `test_performance_review_lifecycle` | Validates rating constraints, version chains, and manager SET NULL | ✅ PASS |
| `test_attrition_assessment_and_retention_strategy` | Validates risk scores, SHAP JSONB storage, and 1:1 strategy | ✅ PASS |
| `test_learning_plan_and_training_records` | Verifies learning milestones and training completion tracking | ✅ PASS |
| `test_interview_kit_lifecycle` | Validates interview questions JSONB rubrics and job link | ✅ PASS |

All 7 unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 2.4 Certification:** Complete, verified, and foundational to talent intelligence workflows.
