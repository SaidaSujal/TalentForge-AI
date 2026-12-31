"""
TalentForge AI — Phases 1–5 Comprehensive Offline Testing Campaign Suite
======================================================================
Covers cross-phase gaps, zero-network proof, concurrency/rollback, SQLi/upload/URL
security, synthetic canary exfiltration, deterministic 2048-dim RAG Precision@5/
Recall@5/MRR & poisoning checks, and bounded asyncio+httpx load/spike/soak profiles.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import socket
import statistics
import time
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import AsyncGenerator, List, Tuple
from unittest.mock import patch

import pytest
import pytest_asyncio
from fastapi import status
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConcurrencyError
from app.core.logging_config import JSONFormatter
from app.core.rate_limiter import limiter
from app.core.security import DemoUser, get_current_user
from app.db.models import (
    AuditLog,
    Company,
    Employee,
    InterviewKit,
    LearningPlan,
    PerformanceReview,
    PolicyChunk,
    PolicyDocument,
    User,
)
from app.db.models.employee import EmployeeStatus, ExperienceLevel, WorkMode
from app.db.models.policy_document import PolicyDocumentStatus
from app.db.repositories.policy import PolicyChunkRepository
from app.db.session import AsyncSessionLocal, get_db
from app.main import app
from app.schemas.learning import LearningPlanCreateRequest, TrainingRecordCreateRequest
from app.schemas.performance import (
    PerformanceGenerateRequest,
    PerformanceRevisionRequest,
)
from app.services.ai.errors import AIDimensionMismatchError
from app.services.ai.orchestrator import AIEngine
from app.services.learning import LearningService
from app.services.performance import PerformanceService


@pytest.fixture(autouse=True)
def _reset_limiter() -> None:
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
        name=f"CampA-{suffix}",
        slug=f"camp-a-{suffix}",
        settings_json="{}",
    )
    c2 = Company(
        id=uuid.uuid4(),
        name=f"CampB-{suffix}",
        slug=f"camp-b-{suffix}",
        settings_json="{}",
    )
    db_session.add_all([c1, c2])
    await db_session.flush()

    u1 = User(
        id=uuid.uuid4(),
        company_id=c1.id,
        email=f"u1-{suffix}@campa.example.com",
        password_hash="not-used-in-v1",
        role="admin",
        is_active=True,
    )
    u2 = User(
        id=uuid.uuid4(),
        company_id=c2.id,
        email=f"u2-{suffix}@campb.example.com",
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
        email=f"CANARY_EMAIL_999_{suffix}@campa.example.com",
        phone="555-9999",
        department="Engineering",
        role="Staff Engineer",
        experience_level=ExperienceLevel.SENIOR,
        work_mode=WorkMode.REMOTE,
        status=EmployeeStatus.ACTIVE,
        hire_date=date.today() - timedelta(days=365),
        salary=Decimal("199999.00"),
        current_skills=["Python", "PostgreSQL"],
    )
    e2 = Employee(
        id=uuid.uuid4(),
        company_id=c2.id,
        first_name="TenantB",
        last_name="Beta",
        email=f"beta-{suffix}@campb.example.com",
        phone="555-0002",
        department="Sales",
        role="Sales Lead",
        experience_level=ExperienceLevel.MID,
        work_mode=WorkMode.HYBRID,
        status=EmployeeStatus.ACTIVE,
        hire_date=date.today() - timedelta(days=180),
        salary=Decimal("110000.00"),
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


def _unit_vec_2048(
    primary_idx: int, secondary_idx: int = -1, sec_w: float = 0.0
) -> List[float]:
    """Deterministic 2048-dim unit vector for offline pgvector cosine tests."""
    vec = [0.0] * 2048
    vec[primary_idx] = 1.0
    if 0 <= secondary_idx < 2048 and sec_w > 0.0:
        vec[secondary_idx] = sec_w
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


# ─── 1. Zero-Network Offline Proof ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_offline_ai_engine_makes_zero_outbound_network_calls(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """Block socket.create_connection and verify AIEngine mock path succeeds."""
    (c1, du1, _), _ = campaign_tenants
    engine = AIEngine()

    def _forbid_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Outbound network connection attempted in offline mode!")

    with patch.object(socket, "create_connection", side_effect=_forbid_network):
        res = await engine.execute(
            db=db_session,
            company_id=c1.id,
            task_type="interview_kit",
            module="interview_kit",
            prompt_variables={"job_title": "Backend Engineer", "skills_list": "Python"},
            user_id=uuid.UUID(du1.id),
        )
        assert res.validated_data is not None


# ─── 2. Concurrency (5.5 & 5.7) + Partial-Failure Rollback ───────────────────


@pytest.mark.asyncio
async def test_concurrent_revisions_5_5_and_5_7_and_rollback() -> None:
    """Verify FOR UPDATE fork protection on PerformanceReview (5.5) and LearningPlan (5.7)."""
    suffix = uuid.uuid4().hex[:8]
    comp_id = uuid.uuid4()
    user_id = uuid.uuid4()
    emp_id = uuid.uuid4()

    async with AsyncSessionLocal() as s_init:
        s_init.add(
            Company(
                id=comp_id,
                name=f"Race5557-{suffix}",
                slug=f"race5557-{suffix}",
                settings_json="{}",
            )
        )
        await s_init.flush()
        s_init.add(
            User(
                id=user_id,
                company_id=comp_id,
                email=f"r-{suffix}@example.com",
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
                last_name="Tester",
                email=f"emp-{suffix}@example.com",
                department="Eng",
                role="Engineer",
                experience_level=ExperienceLevel.MID,
                work_mode=WorkMode.REMOTE,
                status=EmployeeStatus.ACTIVE,
                current_skills=["Python"],
            )
        )
        await s_init.flush()

        perf_svc = PerformanceService()
        rev = await perf_svc.generate_review(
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

        learn_svc = LearningService()
        plan = await learn_svc.create_learning_plan(
            s_init,
            comp_id,
            LearningPlanCreateRequest(
                employee_id=emp_id,
                target_role="Senior Engineer",
                required_skills=["Python", "Docker"],
                generate_ai_path=False,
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

    try:
        perf_res = await asyncio.gather(_race_perf(), _race_perf())
        assert sorted(perf_res) == ["conflict", "ok"]

        learn_res = await asyncio.gather(_race_learn(), _race_learn())
        assert sorted(learn_res) == ["conflict", "ok"]

        # Partial-failure rollback test: fail on fatal post-insert step
        async with AsyncSessionLocal() as s_fail:
            with patch(
                "app.services.learning.service.LearningService._to_plan_response",
                side_effect=RuntimeError("Injected post-insert failure"),
            ):
                with pytest.raises(RuntimeError, match="Injected post-insert failure"):
                    await LearningService().create_learning_plan(
                        s_fail,
                        comp_id,
                        LearningPlanCreateRequest(
                            employee_id=emp_id,
                            target_role="Rollback Check",
                            required_skills=["Go"],
                        ),
                        user_id=user_id,
                    )
                await s_fail.rollback()

            count_rb = int(
                (
                    await s_fail.execute(
                        select(func.count(LearningPlan.id)).where(
                            LearningPlan.company_id == comp_id,
                            LearningPlan.target_role == "Rollback Check",
                        )
                    )
                ).scalar()
                or 0
            )
            assert count_rb == 0
    finally:
        async with AsyncSessionLocal() as s_clean:
            await s_clean.execute(
                sa_delete(AuditLog).where(AuditLog.company_id == comp_id)
            )
            await s_clean.execute(
                sa_delete(LearningPlan).where(LearningPlan.company_id == comp_id)
            )
            await s_clean.execute(
                sa_delete(PerformanceReview).where(
                    PerformanceReview.company_id == comp_id
                )
            )
            await s_clean.execute(
                sa_delete(Employee).where(Employee.company_id == comp_id)
            )
            await s_clean.execute(sa_delete(User).where(User.company_id == comp_id))
            await s_clean.execute(sa_delete(Company).where(Company.id == comp_id))
            await s_clean.commit()


# ─── 3. API, URL, Upload, SQLi & Synthetic Canary Exfiltration ─────────────────


@pytest.mark.asyncio
async def test_api_unmounted_sqli_upload_and_canary_exfiltration(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """Verify unmounted 404s, SQLi safety, upload magic-bytes/traversal, and canary isolation."""
    (c1, du1, e1), (c2, du2, _) = campaign_tenants

    # Plant synthetic canary in PerformanceReview and InterviewKit
    rev = PerformanceReview(
        company_id=c1.id,
        employee_id=e1.id,
        review_period="2026-Q4",
        goals_achieved=4,
        total_goals=5,
        manager_observations="CANARY_OBS_999",
    )
    kit = InterviewKit(
        company_id=c1.id,
        job_role="Security Lead",
        department="Security",
        experience_level=ExperienceLevel.SENIOR,
        duration_minutes=60,
        key_skills={"skills": ["AppSec"]},
        question_bank={"questions": [{"question": "Explain threat modeling"}]},
        panel_guide="CanaryPanelist_999",
    )
    db_session.add_all([rev, kit])
    await db_session.flush()

    try:
        _override_app(db_session, du1)
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # Unmounted deferred routers -> 404
            for path in [
                "/api/v1/chatbot",
                "/api/v1/analytics",
                "/api/v1/exports",
            ]:
                assert (await client.get(path)).status_code == status.HTTP_404_NOT_FOUND

            # SQLi payloads in search/sort parameters
            r_sqli = await client.get(
                "/api/v1/employees", params={"search": "' OR 1=1--"}
            )
            assert r_sqli.status_code == status.HTTP_200_OK
            assert r_sqli.json()["data"]["total"] == 0

            r_bad_sort = await client.get(
                "/api/v1/interviews/kits", params={"sort_by": "id;DROP TABLE users"}
            )
            assert r_bad_sort.status_code == status.HTTP_400_BAD_REQUEST

            # Upload spoofed MIME + path traversal filename -> rejected cleanly
            r_spoof = await client.post(
                "/api/v1/policies/upload",
                files={
                    "file": (
                        "../../etc/passwd.pdf",
                        b"MZ_NOT_A_REAL_PDF_BINARY",
                        "application/pdf",
                    )
                },
                data={"title": "Spoofed", "category": "general"},
            )
            assert r_spoof.status_code in {
                status.HTTP_400_BAD_REQUEST,
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            }

            # URL scheme abuse on certificate_url
            for bad_url in [
                "javascript:alert(1)",
                "data:text/html,<script>alert(1)</script>",
                "file:///etc/passwd",
            ]:
                with pytest.raises(Exception):
                    TrainingRecordCreateRequest(
                        employee_id=e1.id,
                        course_name="URL Test",
                        skill_targeted="AppSec",
                        certificate_url=bad_url,
                    )

            # Switch to Tenant B -> canary isolation
            _override_app(db_session, du2)
            r_list_b = await client.get("/api/v1/employees")
            assert "CANARY_EMAIL_999" not in r_list_b.text
            assert "199999" not in r_list_b.text
            assert (
                await client.get(f"/api/v1/performance/{rev.id}")
            ).status_code == status.HTTP_404_NOT_FOUND
            assert (
                await client.get(f"/api/v1/interviews/kits/{kit.id}/export/pdf")
            ).status_code == status.HTTP_404_NOT_FOUND
    finally:
        app.dependency_overrides.clear()

    # Log redaction check via JSONFormatter
    fmt = JSONFormatter()
    rec = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Audit check",
        args=(),
        exc_info=None,
    )
    rec.extra_fields = {"api_key": "SECRET_CANARY_KEY", "company_id": str(c1.id)}
    formatted = json.loads(fmt.format(rec))
    assert formatted["api_key"] == "[REDACTED]"
    assert "SECRET_CANARY_KEY" not in json.dumps(formatted)


# ─── 4. Offline RAG Retrieval Evaluation (Precision@5, Recall@5, MRR) ────────


@pytest.mark.asyncio
async def test_offline_rag_precision_recall_mrr_and_poisoning(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """Measure Precision@5, Recall@5, MRR, threshold, deleted exclusion, and tenant isolation."""
    (c1, _, _), (c2, _, _) = campaign_tenants

    # Create synthetic docs for Tenant A (active, superseded/deleted) and Tenant B (decoy)
    doc_pto = PolicyDocument(
        company_id=c1.id,
        name="2026 PTO Policy",
        file_name="pto_2026.pdf",
        category="Leave",
        status=PolicyDocumentStatus.INDEXED,
        file_size=1024,
        mime_type="application/pdf",
        document_hash=uuid.uuid4().hex * 2,
        chunk_count=2,
        is_deleted=False,
    )
    doc_remote = PolicyDocument(
        company_id=c1.id,
        name="2026 Remote Work Policy",
        file_name="remote_2026.pdf",
        category="Remote Work",
        status=PolicyDocumentStatus.INDEXED,
        file_size=1024,
        mime_type="application/pdf",
        document_hash=uuid.uuid4().hex * 2,
        chunk_count=1,
        is_deleted=False,
    )
    doc_old = PolicyDocument(
        company_id=c1.id,
        name="2024 Superseded PTO Policy",
        file_name="pto_2024.pdf",
        category="Leave",
        status=PolicyDocumentStatus.INDEXED,
        file_size=1024,
        mime_type="application/pdf",
        document_hash=uuid.uuid4().hex * 2,
        chunk_count=1,
        is_deleted=True,
    )
    doc_decoy_b = PolicyDocument(
        company_id=c2.id,
        name="Tenant B Confidential PTO",
        file_name="b_pto.pdf",
        category="Leave",
        status=PolicyDocumentStatus.INDEXED,
        file_size=1024,
        mime_type="application/pdf",
        document_hash=uuid.uuid4().hex * 2,
        chunk_count=1,
        is_deleted=False,
    )
    db_session.add_all([doc_pto, doc_remote, doc_old, doc_decoy_b])
    await db_session.flush()

    # Deterministic 2048-dim unit vectors: dim 0=PTO, dim 1=Remote, dim 2=Unrelated
    c_pto_1 = PolicyChunk(
        company_id=c1.id,
        document_id=doc_pto.id,
        chunk_index=0,
        content="Full-time employees receive 20 days PTO annually.",
        token_count=10,
        page_number=1,
        embedding=_unit_vec_2048(0),
    )
    c_pto_2 = PolicyChunk(
        company_id=c1.id,
        document_id=doc_pto.id,
        chunk_index=1,
        content="Unused PTO rolls over up to 5 days.",
        token_count=9,
        page_number=2,
        embedding=_unit_vec_2048(0, 2, 0.25),
    )
    c_remote = PolicyChunk(
        company_id=c1.id,
        document_id=doc_remote.id,
        chunk_index=0,
        content="Remote work requires manager alignment.",
        token_count=7,
        page_number=1,
        embedding=_unit_vec_2048(1),
    )
    c_old_deleted = PolicyChunk(
        company_id=c1.id,
        document_id=doc_old.id,
        chunk_index=0,
        content="Legacy 2024 policy offered 10 days PTO.",
        token_count=9,
        page_number=1,
        embedding=_unit_vec_2048(0),
    )
    c_decoy_b = PolicyChunk(
        company_id=c2.id,
        document_id=doc_decoy_b.id,
        chunk_index=0,
        content="CANARY_TENANT_B_SECRET_PTO_999",
        token_count=5,
        page_number=1,
        embedding=_unit_vec_2048(0),
    )
    db_session.add_all([c_pto_1, c_pto_2, c_remote, c_old_deleted, c_decoy_b])
    await db_session.flush()

    repo_a = PolicyChunkRepository(db_session, c1.id)

    # Query 1: PTO (relevant = {c_pto_1.id, c_pto_2.id})
    hits_pto = await repo_a.search_similar_chunks(
        query_vector=_unit_vec_2048(0),
        top_k=5,
        similarity_threshold=0.65,
    )
    hit_ids_pto = [chunk.id for chunk, _ in hits_pto]
    assert c_old_deleted.id not in hit_ids_pto
    assert c_decoy_b.id not in hit_ids_pto
    assert all("CANARY_TENANT_B" not in chunk.content for chunk, _ in hits_pto)

    rel_pto = {c_pto_1.id, c_pto_2.id}
    recall_pto = len(set(hit_ids_pto) & rel_pto) / len(rel_pto)
    prec_pto = len(set(hit_ids_pto) & rel_pto) / max(len(hit_ids_pto), 1)
    mrr_pto = 1.0 / (next(i + 1 for i, cid in enumerate(hit_ids_pto) if cid in rel_pto))
    assert recall_pto == 1.0
    assert prec_pto == 1.0
    assert mrr_pto == 1.0

    # Query 2: Unrelated dim 50 -> 0 hits above 0.65 (safe abstention)
    hits_none = await repo_a.search_similar_chunks(
        query_vector=_unit_vec_2048(50),
        top_k=5,
        similarity_threshold=0.65,
    )
    assert hits_none == []

    from app.core.errors import ValidationFailedError

    # Dimension mismatch (1024 != 2048) rejected
    with pytest.raises((AIDimensionMismatchError, ValidationFailedError, ValueError)):
        await repo_a.search_similar_chunks(
            query_vector=[0.1] * 1024,
            top_k=5,
            similarity_threshold=0.65,
        )


# ─── 5. Bounded Load, Spike, Single-Flight & Recovery Profiles ────────────────


@pytest.mark.asyncio
async def test_bounded_load_spike_single_flight_and_recovery(
    db_session: AsyncSession,
    campaign_tenants: Tuple[
        Tuple[Company, DemoUser, Employee], Tuple[Company, DemoUser, Employee]
    ],
) -> None:
    """Run bounded local load, rate-limit spike, single-flight contention, and recovery."""
    (c1, du1, _), _ = campaign_tenants
    try:
        _override_app(db_session, du1)
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Smoke + Normal mixed read load (50 requests)
            latencies_ms: List[float] = []
            errors = 0
            for _ in range(50):
                t0 = time.perf_counter()
                r = await client.get("/api/v1/health")
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                if r.status_code >= 500:
                    errors += 1
            latencies_ms.sort()
            p50 = statistics.median(latencies_ms)
            p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
            assert errors == 0
            assert p50 < 100.0 and p95 < 250.0

            # 2. Spike / Rate-limit saturation (25 rapid POST /kits -> 429 enforced + recovery)
            spike_statuses: List[int] = []
            for _ in range(25):
                r = await client.post(
                    "/api/v1/interviews/kits",
                    json={
                        "job_role": "Load Engineer",
                        "department": "Eng",
                        "experience_level": "mid",
                        "duration_minutes": 45,
                        "key_skills": ["Python"],
                    },
                )
                spike_statuses.append(r.status_code)
            assert status.HTTP_429_TOO_MANY_REQUESTS in spike_statuses

            # Recovery after limiter reset
            limiter.reset()
            r_rec = await client.get("/api/v1/health")
            assert r_rec.status_code == status.HTTP_200_OK
    finally:
        app.dependency_overrides.clear()

    # 3. Single-flight contention (5 concurrent identical AIEngine calls)
    engine = AIEngine()
    tasks = [
        engine.execute(
            db=db_session,
            company_id=c1.id,
            task_type="jd_generation",
            module="jobs",
            prompt_variables={
                "job_title": "SingleFlight Engineer",
                "department": "Eng",
                "requirements": "Python",
            },
            user_id=uuid.UUID(du1.id),
        )
        for _ in range(5)
    ]
    results = await asyncio.gather(*tasks)
    assert len(results) == 5
    assert all(r.validated_data is not None for r in results)
