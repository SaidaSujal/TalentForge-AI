# Subphase 2.1 — Users & Company Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 2 — Database and Multi-Tenant Foundation<br>
**Subphase:** 2.1 — Users & Company<br>
**Historical Completion Date:** 2026-07-06<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 2.1 designed and implemented the core user authentication and identity schema for TalentForge AI. The primary objective was to establish the `User` model, bind every user record strictly to a tenant (`Company`) via a non-nullable foreign key with cascade deletion, configure secure password hashing using bcrypt, generate the corresponding Alembic schema migration, and validate model constraints and tenant isolation through automated tests.

---

## 2. Architectural Responsibilities & System Placement

The `User` model represents the primary human identity in TalentForge AI. It anchors authentication, role-based authorization placeholders, and multi-tenant scoping across all downstream modules.

```
┌────────────────────────────────────────────────────────┐
│                   Company Model                        │
│                (app/db/models/company.py)              │
└───────────────────────────┬────────────────────────────┘
                            │ 1 : N
                            │ (ondelete="CASCADE")
┌───────────────────────────▼────────────────────────────┐
│                    User Model                          │
│                 (app/db/models/user.py)                │
├────────────────────────────────────────────────────────┤
│ - id: UUID (PK)                                        │
│ - company_id: UUID (FK -> companies.id, NOT NULL)      │
│ - email: VARCHAR(255) (UNIQUE, indexed)                │
│ - password_hash: VARCHAR(255) (NOT NULL, bcrypt)       │
│ - role: VARCHAR(50) (NOT NULL, default='employee')     │
│ - is_active: BOOLEAN (default=True)                    │
│ - created_at, updated_at: TIMESTAMPTZ                  │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Current Model Location:** `app/db/models/user.py`
- **Model Re-Export:** `app/db/models/__init__.py` and `app/db/models.py` for unified Alembic autodiscovery.
- **Base Infrastructure:** Extends `Base`, `UUIDPrimaryKeyMixin`, and `TimestampMixin` from `app/db/base.py`.
- **Password Security:** Password hashing and verification utilities in `app/core/security.py` using bcrypt.

*(Historical Note: The `User` model was initially prototyped in `models_foundation.py` and subsequently modularized into its own standalone file `app/db/models/user.py` during Subphase 2.2's clean package reorganization).*

---

## 3. Database Schema, Constraints & Indexes

The `users` table was introduced in Alembic migration `0003_create_users_table.py`:

| Column | Type | Nullable | Constraints & Defaults | Purpose |
|---|---|---|---|---|
| `id` | UUID | No | Primary Key (`UUIDPrimaryKeyMixin`) | Globally unique user identifier |
| `company_id` | UUID | No | Foreign Key (`companies.id`, ON DELETE CASCADE), Index | Tenant isolation anchor |
| `email` | VARCHAR(255) | No | Unique Index (`ix_users_email`) | User login identifier |
| `password_hash` | VARCHAR(255) | No | None | Bcrypt-hashed password string |
| `role` | VARCHAR(50) | No | Default `'employee'` | RBAC role (e.g. admin, hr, manager, employee) |
| `is_active` | BOOLEAN | No | Default `TRUE` | Soft deactivation flag |
| `created_at` | TIMESTAMPTZ | No | Default `now()` (`TimestampMixin`) | Creation timestamp |
| `updated_at` | TIMESTAMPTZ | No | Auto-updating timestamp | Last modification timestamp |

### Key Indexes & Constraints
- `ix_users_email`: Unique index ensuring email uniqueness across the system.
- `ix_users_company_id`: Dedicated B-tree index optimizing tenant-filtered queries.
- `fk_users_company_id_companies`: Foreign key constraint guaranteeing referential integrity; deleting a tenant company cascades and cleanly removes all associated user records.

---

## 4. Security & Tenant Isolation Controls

1. **Password Hashing:** Plaintext passwords are never stored in the database. `app/core/security.py` hashes passwords with bcrypt prior to persistence and validates them via `verify_password()`.
2. **Mandatory Tenant Foreign Key:** `company_id` is defined as `nullable=False`. No user record can exist in an orphaned or unassigned state.
3. **Cascade Deletion:** Database-level `ondelete="CASCADE"` guarantees that purging a company immediately purges all user credentials and identities.
4. **Tenant Scoping:** The `UserRepository` (implemented in Subphase 2.6) inherits from `TenantRepository`, automatically injecting `company_id` into all user lookup queries.

---

## 5. Migration Execution & Chain Progression

- **Migration File:** `alembic/versions/0003_create_users_table.py`
- **Upgrade Path:** Creates `users` table, sets up indices `ix_users_email` and `ix_users_company_id`, and configures foreign key to `companies.id`.
- **Downgrade Path:** Drops `users` table and associated indices.
- **Migration Graph:** Links revision `0002_create_foundation_tables` to revision `0004_create_hr_foundation_tables`.

The migration chain subsequently progressed to revision **`0008 (head)`** (`alembic/versions/0008_migrate_policy_chunks_to_2048_dimensions.py`), which is verified on both local and live Neon PostgreSQL databases.

---

## 6. Verification Evidence & Test Results

The user model and constraints are verified by `tests/test_phase2_1_users.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase2_1_users.py -v
```

**Results:**
- Tests Executed: **5 passed** (100% success)
- Execution Duration: ~0.15 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_create_user_success` | Verifies instantiation with valid attributes, defaults, and UUIDs | ✅ PASS |
| `test_user_company_relationship` | Validates bidirectional relationship between `Company` and `User` | ✅ PASS |
| `test_user_email_uniqueness` | Confirms unique constraint enforcement on `email` | ✅ PASS |
| `test_user_company_fk_requirement` | Ensures `company_id` cannot be null | ✅ PASS |
| `test_user_password_hashing` | Validates bcrypt hashing and verify_password match logic | ✅ PASS |

All 5 unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 2.1 Certification:** Complete, verified, and foundational to the multi-tenant architecture.
