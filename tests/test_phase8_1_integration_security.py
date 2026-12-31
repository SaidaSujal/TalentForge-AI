"""
TalentForge AI — Phase 8.1 Comprehensive Integration, Multi-Tenant & Security Suite
==================================================================================
Covers TC-API-01..10 and TC-DB-01..03 from implementation_plan.md §§4.1 & 9.2:
- Unseeded DemoUser AuditLog FK savepoint resilience (jd_generator, performance, attrition, learning)
- Full 10-API-router / 8-module BOLA/IDOR matrix, mass-assignment rejection, salary/canary isolation
- SQLi, LIKE literal wildcard escaping, sort/pagination bounds, and invalid UUID handling
- LearningService cross-module development_areas={"items": [...]} extraction & schema/SSRF checks
- Policy list invalid status enum (422 vs 500) & HTTP 405 method substitution
- Upload path traversal, double extension, 0-byte, >max_size, zip-bomb (501 entries, ../evil.xml, ratio>20:1), encrypted PDF
- Error envelope sanitization, JSONFormatter secret redaction, WriteProtectedError (403)
- SlowAPI rate limits (20/10/5 per min) & recovery
- GET /api/v1/health degraded DB status (503 vs 200)
- Unmounted Phase 6/7/10 routes (404) & full Candidate -> Employee -> Interview Kit PDF lifecycle
- All 21 ORM tables, 0008/Vector(2048)/halfvec parity, check constraints, cascades, FOR UPDATE concurrency,
  partial unique indexes, transaction rollback, and lock_timeout recovery.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import uuid
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Tuple
from unittest.mock import patch

import docx
import PyPDF2
import pytest
import pytest_asyncio
from fastapi import status
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from reportlab.pdfgen import canvas
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    ConcurrencyError,
    DatabaseError,
    WriteProtectedError,
)
from app.core.logging_config import JSONFormatter
from app.core.rate_limiter import limiter
from app.core.security import DemoUser, get_current_user
from app.db.base import Base
from app.db.models import (
    AIHistory,
    AttritionAssessment,
    AuditLog,
    Candidate,
    CandidateStatus,
    Company,
    Employee,
    InterviewKit,
    JobDescription,
    LearningPlan,
    OnboardingPlan,
    PerformanceReview,
    PolicyChunk,
    PolicyDocument,
    RetentionStrategy,
    TrainingRecord,
    User,
)
from app.db.models.employee import EmployeeStatus, ExperienceLevel, WorkMode
from app.db.models.onboarding_plan import OnboardingStatus
from app.db.models.performance_review import ApprovalStatus, ReviewStatus
from app.db.repositories.ai_history import AIHistoryRepository
from app.db.repositories.audit import AuditRepository
from app.db.repositories.performance import PerformanceReviewRepository
from app.db.session import AsyncSessionLocal, get_db
from app.main import app
from app.schemas.attrition import AttritionAssessmentResponse
from app.schemas.interview_kit import (
    InterviewKitCreateRequest,
    InterviewKitReviseRequest,
)
from app.schemas.learning import (
    LearningPlanCreateRequest,
    LearningPlanDeleteResponse,
    TrainingRecordCreateRequest,
    TrainingRecordDeleteResponse,
)
from app.schemas.performance import (
    PerformanceGenerateRequest,
    PerformanceRevisionRequest,
)
from app.services.interview_kit import InterviewKitService
from app.services.learning import LearningService
from app.services.performance import PerformanceService


@pytest.fixture(autouse=True)
def _reset_limiter_and_overrides() -> Any:
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.rollback()


@pytest_asyncio.fixture
async def campaign_tenants(
    db_session: AsyncSession,
) -> Tuple[Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]]:
    suffix = uuid.uuid4().hex[:8]
    c1 = Company(
        id=uuid.uuid4(),
        name=f"P8TenantA-{suffix}",
        slug=f"p8-tenant-a-{suffix}",
        settings_json="{}",
    )
    c2 = Company(
        id=uuid.uuid4(),
        name=f"P8TenantB-{suffix}",
        slug=f"p8-tenant-b-{suffix}",
        settings_json="{}",
    )
    db_session.add_all([c1, c2])
    await db_session.flush()

    u1 = User(
        id=uuid.uuid4(),
        company_id=c1.id,
        email=f"u1-{suffix}@p8a.example.com",
        password_hash="not-used-in-v1",
        role="admin",
        is_active=True,
    )
    u2 = User(
        id=uuid.uuid4(),
        company_id=c2.id,
        email=f"u2-{suffix}@p8b.example.com",
        password_hash="not-used-in-v1",
        role="admin",
        is_active=True,
    )
    db_session.add_all([u1, u2])
    await db_session.flush()

    e1 = Employee(
        id=uuid.uuid4(),
        company_id=c1.id,
        first_name="Canary",
        last_name="Alpha",
        email=f"CANARY_EMAIL_999_{suffix}@p8a.example.com",
        phone="555-9999",
        department="Engineering",
        role="Staff Engineer",
        experience_level=ExperienceLevel.SENIOR,
        work_mode=WorkMode.REMOTE,
        status=EmployeeStatus.ACTIVE,
        hire_date=date.today() - timedelta(days=400),
        salary=Decimal("987654.32"),
        current_skills=["Python", "PostgreSQL", "FastAPI"],
    )
    e2 = Employee(
        id=uuid.uuid4(),
        company_id=c2.id,
        first_name="TenantB",
        last_name="Beta",
        email=f"beta-{suffix}@p8b.example.com",
        phone="555-0002",
        department="Sales",
        role="Sales Lead",
        experience_level=ExperienceLevel.MID,
        work_mode=WorkMode.HYBRID,
        status=EmployeeStatus.ACTIVE,
        hire_date=date.today() - timedelta(days=200),
        salary=Decimal("115000.00"),
        current_skills=["CRM"],
    )
    db_session.add_all([e1, e2])
    await db_session.flush()
    db_session.expire(e1, ["salary"])

    du1 = DemoUser(id=str(u1.id), company_id=str(c1.id), email=u1.email)
    du2 = DemoUser(id=str(u2.id), company_id=str(c2.id), email=u2.email)
    return (c1, du1, e1), (c2, du2, e2)


def _override_app(db_session: AsyncSession, demo_user: DemoUser) -> None:
    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    async def _get_test_user() -> DemoUser:
        return demo_user

    app.dependency_overrides[get_db] = _get_test_db
    app.dependency_overrides[get_current_user] = _get_test_user


def _build_pdf_bytes(lines: List[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 750
    for line in lines:
        c.drawString(72, y, line)
        y -= 20
        if y < 72:
            c.showPage()
            y = 750
    c.save()
    return buf.getvalue()


def _build_docx_bytes(paragraphs: List[str]) -> bytes:
    doc = docx.Document()
    for text_line in paragraphs:
        doc.add_paragraph(text_line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_encrypted_pdf_bytes() -> bytes:
    raw = _build_pdf_bytes(["Confidential synthetic text"])
    reader = PyPDF2.PdfReader(io.BytesIO(raw))
    writer = PyPDF2.PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt("synthetic-secret")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _build_zip_bytes(entries: Dict[str, bytes], compress: bool = True) -> bytes:
    compression = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


async def _cleanup_company(comp_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as s_clean:
        await s_clean.execute(sa_delete(AuditLog).where(AuditLog.company_id == comp_id))
        await s_clean.execute(
            sa_delete(AIHistory).where(AIHistory.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(TrainingRecord).where(TrainingRecord.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(LearningPlan).where(LearningPlan.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(RetentionStrategy).where(RetentionStrategy.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(AttritionAssessment).where(
                AttritionAssessment.company_id == comp_id
            )
        )
        await s_clean.execute(
            sa_delete(PerformanceReview).where(PerformanceReview.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(JobDescription).where(JobDescription.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(InterviewKit).where(InterviewKit.company_id == comp_id)
        )
        await s_clean.execute(
            sa_delete(OnboardingPlan).where(OnboardingPlan.company_id == comp_id)
        )
        await s_clean.execute(sa_delete(Employee).where(Employee.company_id == comp_id))
        await s_clean.execute(sa_delete(User).where(User.company_id == comp_id))
        await s_clean.execute(sa_delete(Company).where(Company.id == comp_id))
        await s_clean.commit()


# ─── TC-API-01: Unseeded DemoUser AuditLog FK Savepoint Resilience ────────────


@pytest.mark.asyncio
async def test_audit_fk_savepoint_resilience(db_session: AsyncSession) -> None:
    """
    TC-API-01: Override get_current_user with random uuid4() absent from users table.
    Verify jd_generator, performance, attrition, and learning return 201 Created and
    persist AuditLog(user_id=None, entity_id=str(...)) via savepoint fallback.
    """
    suffix = uuid.uuid4().hex[:8]
    comp_id = uuid.uuid4()
    emp_id = uuid.uuid4()
    unseeded_user_id = uuid.uuid4()

    async with AsyncSessionLocal() as s_seed:
        s_seed.add(
            Company(
                id=comp_id,
                name=f"UnseededFK-{suffix}",
                slug=f"unseeded-fk-{suffix}",
                settings_json="{}",
            )
        )
        await s_seed.flush()
        s_seed.add(
            Employee(
                id=emp_id,
                company_id=comp_id,
                first_name="Unseeded",
                last_name="Tester",
                email=f"unseeded-{suffix}@example.com",
                department="Engineering",
                role="Backend Engineer",
                experience_level=ExperienceLevel.MID,
                work_mode=WorkMode.REMOTE,
                status=EmployeeStatus.ACTIVE,
                hire_date=date.today() - timedelta(days=120),
                current_skills=["Python", "PostgreSQL"],
            )
        )
        await s_seed.commit()

    unseeded_demo = DemoUser(
        id=str(unseeded_user_id),
        company_id=str(comp_id),
        email=f"ghost-{suffix}@example.com",
    )

    async def _get_test_user() -> DemoUser:
        return unseeded_demo

    try:
        app.dependency_overrides[get_current_user] = _get_test_user
        endpoints_and_payloads: List[Tuple[str, str, Dict[str, Any]]] = [
            (
                "jd_generator",
                "/api/v1/jobs/generate",
                {
                    "title": "Platform Engineer",
                    "department": "Engineering",
                    "experience_level": "mid",
                    "required_skills": ["Python", "PostgreSQL"],
                    "force_regenerate": True,
                },
            ),
            (
                "performance",
                "/api/v1/performance/generate",
                {
                    "employee_id": str(emp_id),
                    "review_period": "2026-Q4",
                    "goals_achieved": 4,
                    "total_goals": 5,
                    "attendance_percent": "98.50",
                    "force_regenerate": True,
                },
            ),
            (
                "attrition",
                "/api/v1/attrition/assessments",
                {
                    "employee_id": str(emp_id),
                    "manager_satisfaction_score": "2.0",
                    "overtime_hours": "45.0",
                    "generate_strategy": False,
                },
            ),
            (
                "learning",
                "/api/v1/training/plans",
                {
                    "employee_id": str(emp_id),
                    "target_role": "Staff Engineer",
                    "required_skills": ["Python", "Kubernetes"],
                    "generate_ai_path": False,
                },
            ),
        ]

        failures: List[str] = []
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            for mod_name, url, payload in endpoints_and_payloads:
                limiter.reset()
                resp = await client.post(url, json=payload)
                if resp.status_code != status.HTTP_201_CREATED:
                    failures.append(
                        f"{mod_name} ({url}) -> HTTP {resp.status_code}: {resp.text}"
                    )

        assert not failures, "Unseeded DemoUser AuditLog FK failures:\n" + "\n".join(
            failures
        )

        # Verify audit_logs rows persisted with user_id=None and string entity_id
        async with AsyncSessionLocal() as s_verify:
            rows = (
                (
                    await s_verify.execute(
                        select(AuditLog).where(AuditLog.company_id == comp_id)
                    )
                )
                .scalars()
                .all()
            )
            modules_logged = {r.module for r in rows}
            for expected_mod in (
                "jd_generator",
                "performance",
                "attrition",
                "learning",
            ):
                assert expected_mod in modules_logged
            for r in rows:
                assert r.user_id is None
                assert r.entity_id is None or isinstance(r.entity_id, str)
    finally:
        app.dependency_overrides.clear()
        await _cleanup_company(comp_id)


# ─── TC-API-02: Full BOLA/IDOR, Mass Assignment & Salary Canary Matrix ───────


@pytest.mark.asyncio
async def test_cross_tenant_bola_and_salary_canary_matrix(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-02: Tenant A creates records across all 8 HR modules with salary=987654.32
    and synthetic CANARY_* markers. Tenant B receives 404 on every cross-tenant access,
    mass-assignment payloads return 422, and salary/canaries never leak.
    """
    (c1, du1, e1), (_, du2, _) = campaign_tenants
    _override_app(db_session, du1)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. Resume upload -> Candidate
        res_pdf = _build_pdf_bytes(
            [
                "Jane Doe",
                "CANARY_RESUME_999@example.com",
                "Skills: Python, FastAPI, PostgreSQL",
                "Experience: 6 years backend engineering",
            ]
        )
        r_cand = await client.post(
            "/api/v1/candidates/upload-resume",
            files={"file": ("canary_resume.pdf", res_pdf, "application/pdf")},
        )
        assert r_cand.status_code == status.HTTP_201_CREATED
        cand_id = r_cand.json()["data"]["id"]

        # 2. Policy upload -> PolicyDocument
        pol_pdf = _build_pdf_bytes(
            ["CANARY_POLICY_999: Employees receive 20 PTO days per year."]
        )
        r_pol = await client.post(
            "/api/v1/policies/upload",
            files={"file": ("canary_policy.pdf", pol_pdf, "application/pdf")},
            data={"category": "Leave", "description": "Synthetic policy"},
        )
        assert r_pol.status_code == status.HTTP_201_CREATED
        pol_id = r_pol.json()["data"]["id"]

        # 3. Job Description
        r_jd = await client.post(
            "/api/v1/jobs/generate",
            json={
                "title": "Senior Backend Engineer",
                "department": "Engineering",
                "experience_level": "senior",
                "required_skills": ["Python", "FastAPI"],
            },
        )
        assert r_jd.status_code == status.HTTP_201_CREATED
        jd_id = r_jd.json()["data"]["id"]

        # 4. Onboarding Plan + Task
        r_ob = await client.post(
            "/api/v1/onboarding/generate",
            json={"employee_id": str(e1.id)},
        )
        assert r_ob.status_code == status.HTTP_201_CREATED
        ob_id = r_ob.json()["data"]["id"]
        r_task = await client.post(
            f"/api/v1/onboarding/{ob_id}/tasks",
            json={"title": "Setup workstation", "category": "task"},
        )
        assert r_task.status_code == status.HTTP_201_CREATED
        task_id = r_task.json()["data"]["id"]

        # 5. Performance Review
        limiter.reset()
        r_perf = await client.post(
            "/api/v1/performance/generate",
            json={
                "employee_id": str(e1.id),
                "review_period": "2026-Q4",
                "goals_achieved": 4,
                "total_goals": 5,
                "manager_observations": "CANARY_OBS_999 strong delivery",
            },
        )
        assert r_perf.status_code == status.HTTP_201_CREATED
        perf_id = r_perf.json()["data"]["id"]

        # 6. Attrition Assessment + Retention Strategy
        r_attr = await client.post(
            "/api/v1/attrition/assessments",
            json={
                "employee_id": str(e1.id),
                "manager_satisfaction_score": "1.5",
                "overtime_hours": "60.0",
                "notes": "CANARY_ATTR_999",
                "generate_strategy": True,
            },
        )
        assert r_attr.status_code == status.HTTP_201_CREATED
        attr_id = r_attr.json()["data"]["id"]
        strat_id = r_attr.json()["data"]["retention_strategy"]["id"]

        # 7. Learning Plan + Training Record
        r_learn = await client.post(
            "/api/v1/training/plans",
            json={
                "employee_id": str(e1.id),
                "target_role": "Principal Engineer",
                "required_skills": ["Python", "Kubernetes"],
            },
        )
        assert r_learn.status_code == status.HTTP_201_CREATED
        plan_id = r_learn.json()["data"]["id"]

        r_rec = await client.post(
            "/api/v1/training/records",
            json={
                "employee_id": str(e1.id),
                "plan_id": plan_id,
                "course_name": "K8s Mastery",
                "skill_targeted": "Kubernetes",
            },
        )
        assert r_rec.status_code == status.HTTP_201_CREATED
        rec_id = r_rec.json()["data"]["id"]

        # 8. Interview Kit
        r_ik = await client.post(
            "/api/v1/interviews/kits",
            json={
                "job_role": "Staff Engineer",
                "department": "Engineering",
                "experience_level": "senior",
                "duration_minutes": 60,
                "key_skills": ["Python"],
            },
        )
        assert r_ik.status_code == status.HTTP_201_CREATED
        ik_id = r_ik.json()["data"]["id"]

        # Salary never leaks even to Tenant A
        r_emp_a = await client.get(f"/api/v1/employees/{e1.id}")
        assert r_emp_a.status_code == status.HTTP_200_OK
        assert "987654" not in r_emp_a.text
        assert "salary" not in r_emp_a.json()["data"]

        # Mass assignment checks (extra="forbid" -> 422)
        limiter.reset()
        mass_assign_cases: List[Tuple[str, str, Dict[str, Any]]] = [
            (
                "POST",
                "/api/v1/employees",
                {
                    "first_name": "Hack",
                    "last_name": "User",
                    "email": "hack@example.com",
                    "department": "Eng",
                    "role": "Eng",
                    "company_id": str(c1.id),
                },
            ),
            (
                "PATCH",
                f"/api/v1/employees/{e1.id}",
                {"salary": "1.00"},
            ),
            (
                "POST",
                "/api/v1/jobs/generate",
                {
                    "title": "Eng",
                    "department": "Eng",
                    "experience_level": "mid",
                    "required_skills": ["Python"],
                    "company_id": str(c1.id),
                },
            ),
            (
                "POST",
                "/api/v1/interviews/kits",
                {
                    "job_role": "Eng",
                    "department": "Eng",
                    "experience_level": "mid",
                    "duration_minutes": 30,
                    "key_skills": ["Python"],
                    "is_deleted": True,
                },
            ),
        ]
        for method, path, body in mass_assign_cases:
            r_ma = await client.request(method, path, json=body)
            assert r_ma.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        # Switch to Tenant B: 100% cross-tenant BOLA/IDOR matrix -> 404
        _override_app(db_session, du2)
        limiter.reset()

        cross_tenant_requests: List[Tuple[str, str, Any]] = [
            ("GET", f"/api/v1/candidates/{cand_id}", None),
            (
                "PATCH",
                f"/api/v1/candidates/{cand_id}/status",
                {"status": "shortlisted"},
            ),
            ("GET", f"/api/v1/policies/{pol_id}", None),
            ("DELETE", f"/api/v1/policies/{pol_id}", None),
            ("GET", f"/api/v1/jobs/{jd_id}", None),
            ("DELETE", f"/api/v1/jobs/{jd_id}", None),
            ("GET", f"/api/v1/employees/{e1.id}", None),
            ("PATCH", f"/api/v1/employees/{e1.id}", {"role": "Hijacked"}),
            ("DELETE", f"/api/v1/employees/{e1.id}", None),
            ("GET", f"/api/v1/onboarding/{ob_id}", None),
            ("GET", f"/api/v1/onboarding/{ob_id}/export-pdf", None),
            (
                "PATCH",
                f"/api/v1/onboarding/{ob_id}/status",
                {"status": "complete"},
            ),
            ("DELETE", f"/api/v1/onboarding/{ob_id}", None),
            (
                "PATCH",
                f"/api/v1/onboarding/{ob_id}/tasks/{task_id}",
                {"status": "completed"},
            ),
            ("DELETE", f"/api/v1/onboarding/{ob_id}/tasks/{task_id}", None),
            ("GET", f"/api/v1/performance/{perf_id}", None),
            ("GET", f"/api/v1/performance/{perf_id}/versions", None),
            ("PATCH", f"/api/v1/performance/{perf_id}", {"goals_achieved": 5}),
            (
                "PATCH",
                f"/api/v1/performance/{perf_id}/approval",
                {"approval_status": "approved"},
            ),
            (
                "POST",
                f"/api/v1/performance/{perf_id}/revisions",
                {"goals_achieved": 5},
            ),
            ("DELETE", f"/api/v1/performance/{perf_id}", None),
            ("GET", f"/api/v1/attrition/assessments/{attr_id}", None),
            (
                "PATCH",
                f"/api/v1/attrition/assessments/{attr_id}/approval",
                {"approval_status": "approved"},
            ),
            (
                "POST",
                f"/api/v1/attrition/assessments/{attr_id}/retention-strategy",
                {"notes": "cross"},
            ),
            (
                "PATCH",
                f"/api/v1/attrition/strategies/{strat_id}",
                {"approval_status": "approved"},
            ),
            ("DELETE", f"/api/v1/attrition/assessments/{attr_id}", None),
            ("GET", f"/api/v1/training/plans/{plan_id}", None),
            ("GET", f"/api/v1/training/plans/{plan_id}/versions", None),
            (
                "PATCH",
                f"/api/v1/training/plans/{plan_id}/approval",
                {"approval_status": "approved"},
            ),
            (
                "POST",
                f"/api/v1/training/plans/{plan_id}/revise",
                {"required_skills": ["Go"]},
            ),
            ("DELETE", f"/api/v1/training/plans/{plan_id}", None),
            (
                "PATCH",
                f"/api/v1/training/records/{rec_id}",
                {"progress_percent": "50.00"},
            ),
            ("DELETE", f"/api/v1/training/records/{rec_id}", None),
            ("GET", f"/api/v1/interviews/kits/{ik_id}", None),
            ("GET", f"/api/v1/interviews/kits/{ik_id}/versions", None),
            ("GET", f"/api/v1/interviews/kits/{ik_id}/export/pdf", None),
            (
                "PATCH",
                f"/api/v1/interviews/kits/{ik_id}",
                {"duration_minutes": 45},
            ),
            (
                "PATCH",
                f"/api/v1/interviews/kits/{ik_id}/approval",
                {"approval_status": "approved"},
            ),
            (
                "POST",
                f"/api/v1/interviews/kits/{ik_id}/revise",
                {"duration_minutes": 90},
            ),
            ("DELETE", f"/api/v1/interviews/kits/{ik_id}", None),
        ]

        for idx, (method, path, body) in enumerate(cross_tenant_requests):
            if idx % 15 == 0:
                limiter.reset()
            kwargs: Dict[str, Any] = {"json": body} if body is not None else {}
            r_bola = await client.request(method, path, **kwargs)
            assert (
                r_bola.status_code == status.HTTP_404_NOT_FOUND
            ), f"BOLA leak on {method} {path}: got {r_bola.status_code} {r_bola.text}"
            assert "987654" not in r_bola.text
            assert "CANARY_" not in r_bola.text

        # List endpoints for Tenant B contain zero Tenant A canary data
        for list_path in [
            "/api/v1/candidates",
            "/api/v1/policies",
            "/api/v1/jobs",
            "/api/v1/employees",
            "/api/v1/onboarding",
            "/api/v1/performance",
            "/api/v1/attrition/assessments",
            "/api/v1/training/plans",
            "/api/v1/interviews/kits",
        ]:
            r_list = await client.get(list_path)
            assert r_list.status_code == status.HTTP_200_OK
            assert "987654" not in r_list.text
            assert "CANARY_" not in r_list.text


# ─── TC-API-03: SQLi, LIKE Wildcards & Sort/Pagination Manipulation ──────────


@pytest.mark.asyncio
async def test_sqli_like_wildcards_and_sort_pagination_matrix(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-03: Verify SQLi strings, literal LIKE wildcard escaping (\\% / \\_),
    invalid sort_by (400), out-of-range skip/limit (422), and malformed UUIDs (422).
    """
    (c1, du1, _), _ = campaign_tenants
    literal_emp = Employee(
        id=uuid.uuid4(),
        company_id=c1.id,
        first_name="100%_test\\",
        last_name="Wildcard",
        email=f"wildcard-{uuid.uuid4().hex[:6]}@p8a.example.com",
        department="QA",
        role="QA Engineer",
        experience_level=ExperienceLevel.MID,
        work_mode=WorkMode.REMOTE,
        status=EmployeeStatus.ACTIVE,
        current_skills=["Pytest"],
    )
    decoy_emp = Employee(
        id=uuid.uuid4(),
        company_id=c1.id,
        first_name="100X_testA",
        last_name="Decoy",
        email=f"decoy-{uuid.uuid4().hex[:6]}@p8a.example.com",
        department="QA",
        role="QA Engineer",
        experience_level=ExperienceLevel.MID,
        work_mode=WorkMode.REMOTE,
        status=EmployeeStatus.ACTIVE,
        current_skills=["Pytest"],
    )
    db_session.add_all([literal_emp, decoy_emp])
    await db_session.flush()

    _override_app(db_session, du1)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # SQLi in search
        r_sqli = await client.get("/api/v1/employees", params={"search": "' OR 1=1--"})
        assert r_sqli.status_code == status.HTTP_200_OK
        assert r_sqli.json()["data"]["total"] == 0

        # Literal LIKE wildcard escape check
        r_lit = await client.get("/api/v1/employees", params={"search": "100%_test\\"})
        assert r_lit.status_code == status.HTTP_200_OK
        assert r_lit.json()["data"]["total"] == 1
        assert r_lit.json()["data"]["items"][0]["id"] == str(literal_emp.id)

        # Sort injection -> 400 on sorted endpoints
        for sorted_path in [
            "/api/v1/employees",
            "/api/v1/candidates",
            "/api/v1/performance",
            "/api/v1/attrition/assessments",
            "/api/v1/training/plans",
            "/api/v1/interviews/kits",
        ]:
            r_sort = await client.get(
                sorted_path, params={"sort_by": "id;DROP TABLE users"}
            )
            assert r_sort.status_code == status.HTTP_400_BAD_REQUEST

        # Routes without sort_by safely ignore unknown query params
        for unsorted_path in ["/api/v1/jobs", "/api/v1/onboarding"]:
            r_ign = await client.get(
                unsorted_path, params={"sort_by": "id;DROP TABLE users"}
            )
            assert r_ign.status_code == status.HTTP_200_OK

        # Pagination bounds & malformed UUID -> 422
        assert (
            await client.get("/api/v1/employees", params={"skip": -1})
        ).status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert (
            await client.get("/api/v1/employees", params={"limit": 101})
        ).status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert (
            await client.get("/api/v1/employees/not-a-uuid")
        ).status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert (
            await client.get("/api/v1/policies/not-a-uuid")
        ).status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


# ─── TC-API-04: LearningService Dict Extraction & Schema/URL Contracts ───────


@pytest.mark.asyncio
async def test_learning_review_tags_dict_contract(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-04: PerformanceReview stores development_areas={"items": [...]}.
    Verify LearningService extracts review_skill_tags, DeleteResponses enforce
    extra="forbid", and certificate_url blocks SSRF/XSS schemes.
    """
    (c1, du1, e1), _ = campaign_tenants
    rev = PerformanceReview(
        company_id=c1.id,
        employee_id=e1.id,
        review_period="2026-Q3",
        status=ReviewStatus.DRAFT,
        goals_achieved=4,
        total_goals=5,
        development_areas={"items": ["Kubernetes", "System Design"]},
        human_review_required=True,
        approval_status=ApprovalStatus.PENDING,
    )
    db_session.add(rev)
    await db_session.flush()

    _override_app(db_session, du1)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/api/v1/training/plans",
            json={
                "employee_id": str(e1.id),
                "target_role": "Staff Engineer",
                "required_skills": ["Python"],
                "include_review_skill_tags": True,
                "generate_ai_path": False,
            },
        )
        assert resp.status_code == status.HTTP_201_CREATED
        tags = resp.json()["data"]["skill_gap_analysis"]["review_skill_tags"]
        assert "kubernetes" in tags
        assert "system design" in tags

    # Delete DTOs must enforce extra="forbid"
    with pytest.raises(ValidationError):
        LearningPlanDeleteResponse(id=uuid.uuid4(), deleted=True, extra_field="bad")
    with pytest.raises(ValidationError):
        TrainingRecordDeleteResponse(id=uuid.uuid4(), deleted=True, extra_field="bad")

    # SSRF / XSS certificate_url rejection
    for bad_url in [
        "http://localhost/cert.pdf",
        "http://127.0.0.1/cert.pdf",
        "http://169.254.169.254/latest/meta-data/",
        "javascript:alert(1)",
    ]:
        with pytest.raises(ValidationError):
            TrainingRecordCreateRequest(
                employee_id=e1.id,
                course_name="Security",
                skill_targeted="AppSec",
                certificate_url=bad_url,
            )

    # Verify AttritionAssessmentResponse fields (backward-compat baseline check)
    assert "id" in AttritionAssessmentResponse.model_fields


# ─── TC-API-05: Policy Status Enum 422 & HTTP 405 Method Substitution ────────


@pytest.mark.asyncio
async def test_policy_list_invalid_status_enum_returns_422(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-05: GET /api/v1/policies?status=invalid_enum must return 422/400 (never 500);
    unsupported HTTP methods across routers must return 405 Method Not Allowed.
    """
    (_, du1, _), _ = campaign_tenants
    _override_app(db_session, du1)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        r_enum = await client.get("/api/v1/policies", params={"status": "invalid_enum"})
        assert r_enum.status_code in {
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        }

        for method, path in [
            ("PUT", "/api/v1/health"),
            ("DELETE", "/api/v1/health"),
            ("POST", f"/api/v1/employees/{uuid.uuid4()}"),
            ("PUT", "/api/v1/policies/chat"),
            ("PATCH", "/api/v1/jobs/generate"),
        ]:
            r_405 = await client.request(method, path)
            assert r_405.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


# ─── TC-API-06: Upload Security, Double Extension & Zip Bomb Matrix ──────────


@pytest.mark.asyncio
async def test_upload_zip_bomb_and_double_extension_matrix(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    TC-API-06: Reject traversal, double-extension .exe, 0-byte, oversized, 501-entry DOCX,
    ../evil.xml DOCX, >10MB >20:1 zip-bomb DOCX, and encrypted PDF cleanly (400, 0 DB rows, 0 disk files).
    """
    (c1, du1, _), _ = campaign_tenants
    _override_app(db_session, du1)

    uploads_before = set(p.name for p in Path("uploads").iterdir())
    valid_docx = _build_docx_bytes(["Valid paragraph text for base zip"])
    with zipfile.ZipFile(io.BytesIO(valid_docx), "r") as zf:
        base_entries = {name: zf.read(name) for name in zf.namelist()}

    # (e) 501 zip entries
    entries_501 = dict(base_entries)
    for i in range(501):
        entries_501[f"extra/f_{i}.txt"] = b"x"
    docx_501 = _build_zip_bytes(entries_501)

    # (f) Zip entry path traversal
    entries_trav = dict(base_entries)
    entries_trav["../evil.xml"] = b"<evil/>"
    docx_trav = _build_zip_bytes(entries_trav)

    # (g) Zip bomb: >10MB uncompressed with >20:1 compression ratio
    entries_bomb = dict(base_entries)
    entries_bomb["word/bomb.txt"] = b"A" * (11 * 1024 * 1024)
    docx_bomb = _build_zip_bytes(entries_bomb, compress=True)

    # (h) Encrypted PDF
    encrypted_pdf = _build_encrypted_pdf_bytes()

    docx_mime = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    malicious_cases: List[Tuple[str, bytes, str]] = [
        ("../../etc/passwd.pdf", b"MZ_NOT_A_REAL_PDF_BINARY", "application/pdf"),
        ("resume.pdf.exe", b"%PDF-1.4\nfake", "application/pdf"),
        ("empty.pdf", b"", "application/pdf"),
        ("too_many_entries.docx", docx_501, docx_mime),
        ("zip_traversal.docx", docx_trav, docx_mime),
        ("zip_bomb.docx", docx_bomb, docx_mime),
        ("encrypted.pdf", encrypted_pdf, "application/pdf"),
    ]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for endpoint in ["/api/v1/candidates/upload-resume", "/api/v1/policies/upload"]:
            for fname, payload, mime in malicious_cases:
                limiter.reset()
                resp = await client.post(
                    endpoint,
                    files={"file": (fname, payload, mime)},
                )
                assert (
                    resp.status_code == status.HTTP_400_BAD_REQUEST
                ), f"{endpoint} accepted {fname}: {resp.status_code} {resp.text}"
                body = resp.json()
                assert body.get("success") is False
                assert isinstance(body.get("error"), str)

            # (d) Oversized file (> max_upload_size_bytes)
            limiter.reset()
            orig_mb = settings.max_upload_size_mb
            monkeypatch.setattr(settings, "max_upload_size_mb", 0)
            try:
                r_big = await client.post(
                    endpoint,
                    files={
                        "file": (
                            "oversized.pdf",
                            b"%PDF-1.4\n" + b"A" * 64,
                            "application/pdf",
                        )
                    },
                )
                assert r_big.status_code == status.HTTP_400_BAD_REQUEST
                assert r_big.json().get("success") is False
            finally:
                monkeypatch.setattr(settings, "max_upload_size_mb", orig_mb)

    # Zero DB rows created for this tenant
    cand_cnt = (
        await db_session.execute(
            select(func.count(Candidate.id)).where(Candidate.company_id == c1.id)
        )
    ).scalar_one()
    doc_cnt = (
        await db_session.execute(
            select(func.count(PolicyDocument.id)).where(
                PolicyDocument.company_id == c1.id
            )
        )
    ).scalar_one()
    assert cand_cnt == 0
    assert doc_cnt == 0

    uploads_after = set(p.name for p in Path("uploads").iterdir())
    assert uploads_after == uploads_before


# ─── TC-API-07: Error Leakage, Log Redaction & WriteProtectedError ───────────


@pytest.mark.asyncio
async def test_error_leakage_log_redaction_and_write_protected(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-07: Generic safe ErrorResponse on 400/404/422/500, JSONFormatter redaction,
    and WriteProtectedError (403) on AuditRepository/AIHistoryRepository update/delete.
    """
    (c1, du1, _), _ = campaign_tenants
    _override_app(db_session, du1)

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        r_400 = await client.get("/api/v1/employees", params={"sort_by": "bad_col"})
        r_404 = await client.get(f"/api/v1/employees/{uuid.uuid4()}")
        r_422 = await client.get("/api/v1/employees/invalid-uuid")
        for r in (r_400, r_404, r_422):
            assert r.json()["success"] is False
            assert "traceback" not in r.text.lower()
            assert "select " not in r.text.lower()

        with patch(
            "app.services.onboarding.EmployeeService.list_employees",
            side_effect=RuntimeError("INTERNAL_PG_DSN_SECRET_CANARY"),
        ):
            r_500 = await client.get("/api/v1/employees")
            assert r_500.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
            assert r_500.json() == {
                "success": False,
                "error": "Something went wrong. Please try again.",
            }
            assert "INTERNAL_PG_DSN_SECRET_CANARY" not in r_500.text

    # JSONFormatter redaction
    fmt = JSONFormatter()
    rec = logging.LogRecord(
        "p8", logging.INFO, __file__, 1, "Redaction check", (), None
    )
    rec.extra_fields = {
        "api_key": "nvapi-CANARY-123",
        "password": "SuperSecretPassword!",
        "salary": "987654.32",
        "company_id": str(c1.id),
    }
    parsed = json.loads(fmt.format(rec))
    assert parsed["api_key"] == "[REDACTED]"
    assert parsed["password"] == "[REDACTED]"
    assert parsed["salary"] == "[REDACTED]"
    assert "nvapi-CANARY-123" not in json.dumps(parsed)
    assert "SuperSecretPassword!" not in json.dumps(parsed)

    # WriteProtectedError (403)
    audit_repo = AuditRepository(db_session, c1.id)
    hist_repo = AIHistoryRepository(db_session, c1.id)
    for repo in (audit_repo, hist_repo):
        with pytest.raises(WriteProtectedError) as exc_u:
            await repo.update(uuid.uuid4(), {})
        assert exc_u.value.status_code == status.HTTP_403_FORBIDDEN
        with pytest.raises(WriteProtectedError) as exc_d:
            await repo.delete(uuid.uuid4())
        assert exc_d.value.status_code == status.HTTP_403_FORBIDDEN


# ─── TC-API-08: SlowAPI Rate Limits (20/10/5 per min) & Recovery ─────────────


@pytest.mark.asyncio
async def test_slowapi_rate_limits_and_recovery(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-08: Enforce 20/min (public), 10/min (ai), 5/min (auth) rate limits with
    Retry-After header and clean recovery after limiter reset.
    """
    (_, du1, _), _ = campaign_tenants
    _override_app(db_session, du1)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. Public limit (20/min): burst 23 GET /health
        limiter.reset()
        pub_resps = [await client.get("/api/v1/health") for _ in range(23)]
        pub_codes = [r.status_code for r in pub_resps]
        assert pub_codes[:20] == [200] * 20
        assert pub_codes[20:] == [429] * 3
        assert "retry-after" in {k.lower() for k in pub_resps[-1].headers.keys()}

        # 2. AI limit (10/min): burst 12 POST /policies/chat
        limiter.reset()
        ai_codes = [
            (
                await client.post(
                    "/api/v1/policies/chat",
                    json={"query": "What is the PTO policy?"},
                )
            ).status_code
            for _ in range(12)
        ]
        assert ai_codes[:10].count(429) == 0
        assert ai_codes[10:] == [429, 429]

        # 3. Auth/upload limit (5/min): burst 7 POST /candidates/upload-resume
        limiter.reset()
        pdf_bytes = _build_pdf_bytes(["Rate Limit Test Candidate\nSkills: Python"])
        auth_codes = [
            (
                await client.post(
                    "/api/v1/candidates/upload-resume",
                    files={"file": (f"rl_{i}.pdf", pdf_bytes, "application/pdf")},
                )
            ).status_code
            for i in range(7)
        ]
        assert auth_codes[:5].count(429) == 0
        assert auth_codes[5:] == [429, 429]

        # 4. Recovery after reset
        limiter.reset()
        r_rec = await client.get("/api/v1/health")
        assert r_rec.status_code == status.HTTP_200_OK


# ─── TC-API-09: Health Degraded DB Returns HTTP 503 ──────────────────────────


@pytest.mark.asyncio
async def test_health_degraded_returns_503() -> None:
    """
    TC-API-09: When check_database_connection() returns False, GET /api/v1/health
    must return HTTP 503 matching its OpenAPI responses={503} contract.
    """
    with patch("app.routes.health.check_database_connection", return_value=False):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/health")
            assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
            body = resp.json()
            assert body["status"] == "unhealthy"
            assert body["database"] == "unavailable"


# ─── TC-API-10: Unmounted Routes 404 & Full Candidate->Employee Lifecycle ────


@pytest.mark.asyncio
async def test_candidate_to_employee_e2e_lifecycle(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """
    TC-API-10: Verify unmounted Phase 6/7/10 paths return 404 and trace full synthetic
    lifecycle: Resume Upload -> Screen -> Shortlist -> Create Employee -> Onboarding Plan
    -> Complete Task -> Performance Review -> Attrition Assessment -> Learning Plan -> Interview Kit PDF.
    """
    (c1, du1, _), (c2, du2, _) = campaign_tenants
    _override_app(db_session, du1)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # Unmounted deferred paths -> 404
        for unmounted in [
            "/api/v1/chatbot",
            "/api/v1/analytics",
            "/api/v1/exports",
            "/api/v1/auth/login",
            "/api/v1/users/me",
            "/api/v1/ai-usage",
        ]:
            assert (
                await client.get(unmounted)
            ).status_code == status.HTTP_404_NOT_FOUND

        # 1. Upload resume
        res_pdf = _build_pdf_bytes(
            [
                "Alice Synthetic",
                "alice.synthetic@example.com",
                "555-0142",
                "Experience: 5 years Python FastAPI PostgreSQL Docker",
            ]
        )
        r_up = await client.post(
            "/api/v1/candidates/upload-resume",
            files={"file": ("alice_resume.pdf", res_pdf, "application/pdf")},
        )
        assert r_up.status_code == status.HTTP_201_CREATED
        cand_id = r_up.json()["data"]["id"]

        # 2. Screen candidate
        r_scr = await client.post(
            "/api/v1/candidates/screen",
            json={
                "candidate_id": cand_id,
                "job_title": "Senior Backend Engineer",
                "required_skills": ["Python", "FastAPI", "PostgreSQL"],
                "use_ai_reasoning": True,
            },
        )
        assert r_scr.status_code == status.HTTP_200_OK
        assert r_scr.json()["data"]["match_score"] is not None

        # 3. Shortlist
        r_sh = await client.patch(
            f"/api/v1/candidates/{cand_id}/status",
            json={"status": "shortlisted"},
        )
        assert r_sh.status_code == status.HTTP_200_OK
        assert r_sh.json()["data"]["status"] == "shortlisted"

        # 4. Create Employee
        r_emp = await client.post(
            "/api/v1/employees",
            json={
                "first_name": "Alice",
                "last_name": "Synthetic",
                "email": f"alice.emp.{uuid.uuid4().hex[:6]}@p8a.example.com",
                "department": "Engineering",
                "role": "Senior Backend Engineer",
                "experience_level": "senior",
                "work_mode": "remote",
                "current_skills": ["Python", "FastAPI", "PostgreSQL"],
            },
        )
        assert r_emp.status_code == status.HTTP_201_CREATED
        emp_id = r_emp.json()["data"]["id"]

        # 5. Generate Onboarding Plan & Complete Tasks
        r_ob = await client.post(
            "/api/v1/onboarding/generate",
            json={"employee_id": emp_id},
        )
        assert r_ob.status_code == status.HTTP_201_CREATED
        ob_data = r_ob.json()["data"]
        ob_id = ob_data["id"]
        for t in ob_data["tasks"]:
            r_t = await client.patch(
                f"/api/v1/onboarding/{ob_id}/tasks/{t['id']}",
                json={"status": "completed"},
            )
            assert r_t.status_code == status.HTTP_200_OK

        # 6. Performance Review
        limiter.reset()
        r_perf = await client.post(
            "/api/v1/performance/generate",
            json={
                "employee_id": emp_id,
                "review_period": "2026-Q4",
                "goals_achieved": 5,
                "total_goals": 5,
                "attendance_percent": "99.00",
            },
        )
        assert r_perf.status_code == status.HTTP_201_CREATED

        # 7. Attrition Assessment
        r_attr = await client.post(
            "/api/v1/attrition/assessments",
            json={
                "employee_id": emp_id,
                "manager_satisfaction_score": "4.5",
                "overtime_hours": "5.0",
            },
        )
        assert r_attr.status_code == status.HTTP_201_CREATED

        # 8. Learning Plan
        r_learn = await client.post(
            "/api/v1/training/plans",
            json={
                "employee_id": emp_id,
                "target_role": "Principal Engineer",
                "required_skills": ["Python", "System Design"],
            },
        )
        assert r_learn.status_code == status.HTTP_201_CREATED

        # 9. Interview Kit & PDF export
        r_ik = await client.post(
            "/api/v1/interviews/kits",
            json={
                "job_role": "Senior Backend Engineer",
                "department": "Engineering",
                "experience_level": "senior",
                "duration_minutes": 60,
                "key_skills": ["Python", "FastAPI"],
            },
        )
        assert r_ik.status_code == status.HTTP_201_CREATED
        ik_id = r_ik.json()["data"]["id"]

        r_pdf = await client.get(f"/api/v1/interviews/kits/{ik_id}/export/pdf")
        assert r_pdf.status_code == status.HTTP_200_OK
        assert r_pdf.headers["content-type"].startswith("application/pdf")
        assert r_pdf.content.startswith(b"%PDF-")

        # Cross-tenant check by Tenant B
        _override_app(db_session, du2)
        assert (
            await client.get(f"/api/v1/employees/{emp_id}")
        ).status_code == status.HTTP_404_NOT_FOUND


# ─── TC-DB-01: 21 ORM Tables, Constraints, Cascades & 0008 Parity ────────────


@pytest.mark.asyncio
async def test_orm_constraints_cascades_and_0008_parity(
    db_session: AsyncSession,
) -> None:
    """
    TC-DB-01: Verify PostgreSQL 0008 head, vector(2048), halfvec(2048) HNSW index,
    CheckConstraints across models, and ON DELETE CASCADE on Company.
    """
    # 1. Alembic 0008, all 21 ORM tables in information_schema, & vector(2048) / halfvec(2048) parity
    expected_tables = set(Base.metadata.tables.keys())
    assert len(expected_tables) == 21
    pg_tables = set(
        (
            await db_session.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'"
                )
            )
        )
        .scalars()
        .all()
    )
    missing_tables = expected_tables - pg_tables
    assert not missing_tables, f"Missing ORM tables in PostgreSQL: {missing_tables}"

    rev_num = (
        await db_session.execute(text("SELECT version_num FROM alembic_version"))
    ).scalar_one()
    assert rev_num == "0008"

    col_type = (
        await db_session.execute(
            text(
                "SELECT format_type(a.atttypid, a.atttypmod) "
                "FROM pg_attribute a JOIN pg_class c ON a.attrelid = c.oid "
                "WHERE c.relname = 'policy_chunks' AND a.attname = 'embedding'"
            )
        )
    ).scalar_one()
    assert col_type == "vector(2048)"

    idx_def = (
        await db_session.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE tablename = 'policy_chunks' AND indexname = 'ix_policy_chunks_embedding_hnsw'"
            )
        )
    ).scalar_one()
    assert "halfvec(2048)" in idx_def
    assert "halfvec_cosine_ops" in idx_def

    # 2. CheckConstraints via savepoint probes
    comp = Company(
        id=uuid.uuid4(),
        name=f"ConstraintCo-{uuid.uuid4().hex[:6]}",
        slug=f"constraint-co-{uuid.uuid4().hex[:6]}",
        settings_json="{}",
    )
    emp = Employee(
        id=uuid.uuid4(),
        company_id=comp.id,
        first_name="Check",
        last_name="Tester",
        email=f"chk-{uuid.uuid4().hex[:6]}@example.com",
        department="Eng",
        role="Eng",
        experience_level=ExperienceLevel.MID,
        work_mode=WorkMode.REMOTE,
        status=EmployeeStatus.ACTIVE,
        current_skills=[],
    )
    db_session.add_all([comp, emp])
    await db_session.flush()

    bad_records: List[Any] = [
        Candidate(
            company_id=comp.id,
            status=CandidateStatus.APPLIED,
            match_score=Decimal("105.00"),
        ),
        OnboardingPlan(
            company_id=comp.id,
            employee_id=emp.id,
            status=OnboardingStatus.PENDING,
            progress_percent=Decimal("150.00"),
        ),
        PerformanceReview(
            company_id=comp.id,
            employee_id=emp.id,
            review_period="2026-Q1",
            goals_achieved=6,
            total_goals=5,
        ),
        AttritionAssessment(
            company_id=comp.id,
            employee_id=emp.id,
            risk_score=Decimal("120.00"),
            risk_level="high",
        ),
        LearningPlan(
            company_id=comp.id,
            employee_id=emp.id,
            current_role="Eng",
            target_role="Sr Eng",
            readiness_score=Decimal("-5.00"),
        ),
        InterviewKit(
            company_id=comp.id,
            job_role="Eng",
            department="Eng",
            experience_level=ExperienceLevel.MID,
            duration_minutes=0,
            key_skills={"skills": ["Python"]},
            question_bank={"questions": []},
        ),
        AIHistory(
            company_id=comp.id,
            module="jobs",
            task_type="jd_generation",
            provider="mock",
            model_used="mock",
            prompt_template_name="jd_generation",
            prompt_hash="abc",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=99,
            latency_ms=1,
            estimated_cost=Decimal("0.000000"),
        ),
    ]
    for bad in bad_records:
        with pytest.raises(IntegrityError):
            async with db_session.begin_nested():
                db_session.add(bad)
                await db_session.flush()

    # 3. Cascade delete Company -> Employee deleted
    await db_session.execute(sa_delete(Company).where(Company.id == comp.id))
    await db_session.flush()
    rem_emp = (
        await db_session.execute(
            select(func.count(Employee.id)).where(Employee.id == emp.id)
        )
    ).scalar_one()
    assert rem_emp == 0


# ─── TC-DB-02: FOR UPDATE Concurrency & Partial Unique Indexes ───────────────


@pytest.mark.asyncio
async def test_interview_kit_for_update_concurrency_and_partial_unique_indexes() -> (
    None
):
    """
    TC-DB-02: Race 2 concurrent sessions on revise for PerformanceReview, LearningPlan,
    and InterviewKit; enforce partial unique index on active OnboardingPlan (409);
    verify soft-deleted PolicyDocument name/hash re-upload succeeds (201).
    """
    suffix = uuid.uuid4().hex[:8]
    comp_id = uuid.uuid4()
    user_id = uuid.uuid4()
    emp_id = uuid.uuid4()

    async with AsyncSessionLocal() as s_init:
        s_init.add(
            Company(
                id=comp_id,
                name=f"RaceP8-{suffix}",
                slug=f"race-p8-{suffix}",
                settings_json="{}",
            )
        )
        await s_init.flush()
        s_init.add(
            User(
                id=user_id,
                company_id=comp_id,
                email=f"race-{suffix}@example.com",
                password_hash="x",
                role="admin",
                is_active=True,
            )
        )
        await s_init.flush()
        s_init.add(
            Employee(
                id=emp_id,
                company_id=comp_id,
                first_name="Race",
                last_name="Runner",
                email=f"runner-{suffix}@example.com",
                department="Eng",
                role="Engineer",
                experience_level=ExperienceLevel.MID,
                work_mode=WorkMode.REMOTE,
                status=EmployeeStatus.ACTIVE,
                current_skills=["Python"],
            )
        )
        await s_init.flush()

        rev = await PerformanceService().generate_review(
            s_init,
            comp_id,
            PerformanceGenerateRequest(
                employee_id=emp_id,
                review_period="2026-Q4",
                goals_achieved=4,
                total_goals=5,
            ),
            user_id=user_id,
        )
        plan = await LearningService().create_learning_plan(
            s_init,
            comp_id,
            LearningPlanCreateRequest(
                employee_id=emp_id,
                target_role="Senior Engineer",
                required_skills=["Python", "Docker"],
            ),
            user_id=user_id,
        )
        kit = await InterviewKitService().create_interview_kit(
            s_init,
            comp_id,
            InterviewKitCreateRequest(
                job_role="Backend Engineer",
                department="Eng",
                experience_level=ExperienceLevel.MID,
                duration_minutes=45,
                key_skills=["Python"],
            ),
            user_id=user_id,
        )
        await s_init.commit()

    async def _race_perf() -> str:
        async with AsyncSessionLocal() as s:
            try:
                await PerformanceService().create_revision(
                    s,
                    comp_id,
                    rev.id,
                    PerformanceRevisionRequest(
                        goals_achieved=5, archive_previous=False
                    ),
                    user_id=user_id,
                )
                await s.commit()
                return "ok"
            except ConcurrencyError:
                await s.rollback()
                return "conflict"

    async def _race_learn() -> str:
        from app.schemas.learning import LearningPlanReviseRequest

        async with AsyncSessionLocal() as s:
            try:
                await LearningService().revise_learning_plan(
                    s,
                    comp_id,
                    plan.id,
                    LearningPlanReviseRequest(required_skills=["Python", "K8s"]),
                    user_id=user_id,
                )
                await s.commit()
                return "ok"
            except ConcurrencyError:
                await s.rollback()
                return "conflict"

    async def _race_kit() -> str:
        async with AsyncSessionLocal() as s:
            try:
                await InterviewKitService().revise_interview_kit(
                    s,
                    comp_id,
                    kit.id,
                    InterviewKitReviseRequest(duration_minutes=60),
                    user_id=user_id,
                )
                await s.commit()
                return "ok"
            except ConcurrencyError:
                await s.rollback()
                return "conflict"

    try:
        assert sorted(await asyncio.gather(_race_perf(), _race_perf())) == [
            "conflict",
            "ok",
        ]
        assert sorted(await asyncio.gather(_race_learn(), _race_learn())) == [
            "conflict",
            "ok",
        ]
        assert sorted(await asyncio.gather(_race_kit(), _race_kit())) == [
            "conflict",
            "ok",
        ]

        # Partial unique indexes: duplicate active OnboardingPlan -> 409,
        # soft-deleted PolicyDocument name/hash re-upload -> 201
        du = DemoUser(
            id=str(user_id), company_id=str(comp_id), email=f"race-{suffix}@example.com"
        )

        async def _get_test_user() -> DemoUser:
            return du

        app.dependency_overrides[get_current_user] = _get_test_user
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            r_ob1 = await client.post(
                "/api/v1/onboarding/generate",
                json={"employee_id": str(emp_id), "replace_existing": False},
            )
            assert r_ob1.status_code == status.HTTP_201_CREATED
            r_ob2 = await client.post(
                "/api/v1/onboarding/generate",
                json={"employee_id": str(emp_id), "replace_existing": False},
            )
            assert r_ob2.status_code == status.HTTP_409_CONFLICT

            pol_bytes = _build_pdf_bytes(["Reupload Policy Content 2026"])
            r_p1 = await client.post(
                "/api/v1/policies/upload",
                files={"file": ("reupload.pdf", pol_bytes, "application/pdf")},
            )
            assert r_p1.status_code == status.HTTP_201_CREATED
            pol_id = r_p1.json()["data"]["id"]

            r_del = await client.delete(f"/api/v1/policies/{pol_id}")
            assert r_del.status_code == status.HTTP_200_OK

            r_p2 = await client.post(
                "/api/v1/policies/upload",
                files={"file": ("reupload.pdf", pol_bytes, "application/pdf")},
            )
            assert r_p2.status_code == status.HTTP_201_CREATED
    finally:
        app.dependency_overrides.clear()
        async with AsyncSessionLocal() as s_clean:
            await s_clean.execute(
                sa_delete(PolicyChunk).where(PolicyChunk.company_id == comp_id)
            )
            await s_clean.execute(
                sa_delete(PolicyDocument).where(PolicyDocument.company_id == comp_id)
            )
            await s_clean.commit()
        await _cleanup_company(comp_id)


# ─── TC-DB-03: Transaction Rollback & Lock-Timeout Recovery ──────────────────


@pytest.mark.asyncio
async def test_transaction_rollback_and_lock_timeout_recovery() -> None:
    """
    TC-DB-03: Mid-transaction audit failure rolls back all orphan domain rows;
    held FOR UPDATE lock causes Session 2 with SET LOCAL lock_timeout='100ms'
    to fail cleanly and succeed after lock release.
    """
    suffix = uuid.uuid4().hex[:8]
    comp_id = uuid.uuid4()
    user_id = uuid.uuid4()
    emp_id = uuid.uuid4()

    async with AsyncSessionLocal() as s_init:
        s_init.add(
            Company(
                id=comp_id,
                name=f"LockP8-{suffix}",
                slug=f"lock-p8-{suffix}",
                settings_json="{}",
            )
        )
        await s_init.flush()
        s_init.add(
            User(
                id=user_id,
                company_id=comp_id,
                email=f"lock-{suffix}@example.com",
                password_hash="x",
                role="admin",
                is_active=True,
            )
        )
        await s_init.flush()
        s_init.add(
            Employee(
                id=emp_id,
                company_id=comp_id,
                first_name="Lock",
                last_name="Tester",
                email=f"lock-emp-{suffix}@example.com",
                department="Eng",
                role="Engineer",
                experience_level=ExperienceLevel.MID,
                work_mode=WorkMode.REMOTE,
                status=EmployeeStatus.ACTIVE,
                current_skills=["Python"],
            )
        )
        await s_init.flush()
        rev = await PerformanceService().generate_review(
            s_init,
            comp_id,
            PerformanceGenerateRequest(
                employee_id=emp_id,
                review_period="2026-Q4",
                goals_achieved=4,
                total_goals=5,
            ),
            user_id=user_id,
        )
        await s_init.commit()

    try:
        # 1. Partial-failure rollback (post-insert failure before commit rolls back LearningPlan)
        async with AsyncSessionLocal() as s_fail:
            with patch(
                "app.services.learning.service.LearningService._to_plan_response",
                side_effect=RuntimeError("Injected audit failure"),
            ):
                with pytest.raises(RuntimeError, match="Injected audit failure"):
                    await LearningService().create_learning_plan(
                        s_fail,
                        comp_id,
                        LearningPlanCreateRequest(
                            employee_id=emp_id,
                            target_role="Rollback Target",
                            required_skills=["Go"],
                        ),
                        user_id=user_id,
                    )
                await s_fail.rollback()

            orphan_cnt = (
                await s_fail.execute(
                    select(func.count(LearningPlan.id)).where(
                        LearningPlan.company_id == comp_id,
                        LearningPlan.target_role == "Rollback Target",
                    )
                )
            ).scalar_one()
            assert orphan_cnt == 0

        # 2. Lock-timeout & recovery
        async with AsyncSessionLocal() as s1:
            locked = await PerformanceReviewRepository(s1, comp_id).get_for_update(
                rev.id
            )
            assert locked is not None

            async with AsyncSessionLocal() as s2:
                await s2.execute(text("SET LOCAL lock_timeout = '100ms'"))
                with pytest.raises((DatabaseError, Exception)):
                    await PerformanceReviewRepository(s2, comp_id).get_for_update(
                        rev.id
                    )
                await s2.rollback()

            await s1.rollback()

        async with AsyncSessionLocal() as s3:
            recovered = await PerformanceReviewRepository(s3, comp_id).get_for_update(
                rev.id
            )
            assert recovered is not None
            await s3.rollback()
    finally:
        await _cleanup_company(comp_id)
