# Phase 10 — Authentication & RBAC (Post-V1)

## Phase Objective
Replace the mock/DemoUser framework with production token-based Authentication and Role-Based Access Control (RBAC). Implement secure JWT token emission, refresh tokens, active session tracking, multi-tenant company isolation validation at the router level, and admin portal utilities.

## Current Progress
- **Current Completion Percentage:** 0% (Pending)

---

## Completed Subphases
- None.

---

## Remaining Subphases

### [Subphase 10.1] JWT Auth Handlers & Middleware
- **Objective:** Implement access token generation, validation, refresh tokens, and cookies/headers extraction.
- **Status:** ⏳ PENDING

### [Subphase 10.2] Router RBAC Guards
- **Objective:** Add role verification decorator/dependency (e.g. require admin, manager) on FastAPI routers.
- **Status:** ⏳ PENDING

### [Subphase 10.3] Tenant Cross-Access Prevention
- **Objective:** Implement request-level company validation to ensure users can never query data of another company.
- **Status:** ⏳ PENDING

---

## Future Follow-On Requirement — Owner-Only Module Availability Controls
- **Status:** **PROPOSED / RECOMMENDED** *(NOT implemented or designed; no official Phase 11 invented.)*
- **Hard Dependency:** Phase 10 Authentication & RBAC MUST establish secure server-side owner identity and authorization **before** owner-only module availability controls are implemented.
- **Placement Decision:** Owner decides during Phase 10 planning whether to scope this as an explicit follow-on under Phase 10 or as a separately approved enhancement. See [PRD.md](../../../PRD.md) and [docs/14_ROADMAP.md](../../14_ROADMAP.md).

---

## Phase Final Report
Upon completion of Phase 10, a final summary report will be generated.
- **Phase Report Link:** (Pending overall phase completion)
