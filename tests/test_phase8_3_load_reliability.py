"""
TalentForge AI — Phase 8.3 Load, Concurrency, Rate-Limit & Static Security Suite
================================================================================
Covers TC-PERF-01..04 from implementation_plan.md §§4.1 & 9.5:
- Bounded asyncio + httpx concurrency benchmarks (health, employees, candidates)
- AI rate-limit burst (10/min -> 10x201, 15x429, Retry-After) & recovery
- SingleFlightCoordinator coalescing (5 concurrent identical -> 1 adapter call) + CACHE_HIT
- Static AST & source security invariants (0 vendor SDKs, 0 raw SQL concat, 0 innerHTML/|safe, 0 hardcoded keys, 0008 head)
"""

from __future__ import annotations

import ast
import asyncio
import json
import re
import socket
import statistics
import time
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncGenerator, Counter, Dict, List, Tuple
from unittest.mock import patch

import httpx
import pytest
import pytest_asyncio
from fastapi import status
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limiter import limiter
from app.core.security import DemoUser, get_current_user
from app.db.models import (
    AICache,
    AIHistory,
    AuditLog,
    Company,
    Employee,
    InterviewKit,
    User,
)
from app.db.models.employee import EmployeeStatus, ExperienceLevel, WorkMode
from app.db.session import AsyncSessionLocal
from app.main import app
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter
from app.services.ai.contracts import ProviderConfig
from app.services.ai.model_router import AIClientFactory
from app.services.ai.orchestrator import AIEngine, ExecutionMode
from app.services.ai.single_flight import single_flight_coordinator


@pytest.fixture(autouse=True)
def _reset_state() -> Any:
    limiter.reset()
    single_flight_coordinator.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()
    single_flight_coordinator.reset()


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.rollback()


async def _seed_committed_tenant() -> Tuple[uuid.UUID, uuid.UUID, DemoUser]:
    suffix = uuid.uuid4().hex[:8]
    comp_id = uuid.uuid4()
    user_id = uuid.uuid4()
    emp_id = uuid.uuid4()

    async with AsyncSessionLocal() as s:
        s.add(
            Company(
                id=comp_id,
                name=f"P83Perf-{suffix}",
                slug=f"p83-perf-{suffix}",
                settings_json="{}",
            )
        )
        await s.flush()
        s.add(
            User(
                id=user_id,
                company_id=comp_id,
                email=f"p83-{suffix}@example.com",
                password_hash="x",
                role="admin",
                is_active=True,
            )
        )
        await s.flush()
        s.add(
            Employee(
                id=emp_id,
                company_id=comp_id,
                first_name="Perf",
                last_name="Baseline",
                email=f"emp-p83-{suffix}@example.com",
                department="Engineering",
                role="Engineer",
                experience_level=ExperienceLevel.MID,
                work_mode=WorkMode.REMOTE,
                status=EmployeeStatus.ACTIVE,
                hire_date=date.today() - timedelta(days=90),
                salary=Decimal("120000.00"),
                current_skills=["Python"],
            )
        )
        await s.commit()

    du = DemoUser(
        id=str(user_id), company_id=str(comp_id), email=f"p83-{suffix}@example.com"
    )
    return comp_id, user_id, du


async def _cleanup_committed_tenant(comp_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as s:
        await s.execute(sa_delete(AuditLog).where(AuditLog.company_id == comp_id))
        await s.execute(sa_delete(AIHistory).where(AIHistory.company_id == comp_id))
        await s.execute(sa_delete(AICache).where(AICache.company_id == comp_id))
        await s.execute(
            sa_delete(InterviewKit).where(InterviewKit.company_id == comp_id)
        )
        await s.execute(sa_delete(Employee).where(Employee.company_id == comp_id))
        await s.execute(sa_delete(User).where(User.company_id == comp_id))
        await s.execute(sa_delete(Company).where(Company.id == comp_id))
        await s.commit()


# ─── TC-PERF-01: Bounded Concurrency Latency Benchmarks ──────────────────────


@pytest.mark.asyncio
async def test_bounded_concurrency_health_and_db_endpoints(
    db_session: AsyncSession,
) -> None:
    """
    TC-PERF-01: Execute n=50 requests at conc=10 via asyncio.gather + httpx.AsyncClient
    against /api/v1/health, /api/v1/employees, and /api/v1/candidates.
    Verify 0 5xx errors and calibrated p50/p95 latencies.
    """
    comp_id, _, du = await _seed_committed_tenant()

    async def _get_user() -> DemoUser:
        return du

    app.dependency_overrides[get_current_user] = _get_user

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # Warm up once
            assert (await client.get("/api/v1/health")).status_code == 200

            benchmarks: Dict[str, Tuple[float, float]] = {
                "/api/v1/health": (50.0, 150.0),
                "/api/v1/employees": (100.0, 250.0),
                "/api/v1/candidates": (100.0, 250.0),
            }

            for path, (max_p50_ms, max_p95_ms) in benchmarks.items():
                latencies_ms: List[float] = []
                statuses: Counter[int] = Counter()

                # 5 batches x 10 concurrent = 50 total requests (resetting limiter between batches so DB path is exercised all 50x)
                for _ in range(5):
                    limiter.reset()

                    async def _one_req() -> Tuple[int, float]:
                        t0 = time.perf_counter()
                        r = await client.get(path)
                        elapsed = (time.perf_counter() - t0) * 1000.0
                        return r.status_code, elapsed

                    batch_res = await asyncio.gather(*[_one_req() for _ in range(10)])
                    for sc, dt in batch_res:
                        statuses[sc] += 1
                        latencies_ms.append(dt)

                assert all(sc < 500 for sc in statuses.keys()), f"{path}: {statuses}"
                assert statuses[200] == 50, f"{path}: unexpected statuses {statuses}"
                latencies_ms.sort()
                p50 = statistics.median(latencies_ms)
                p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
                assert p50 < max_p50_ms, f"{path} p50={p50:.1f}ms >= {max_p50_ms}ms"
                assert p95 < max_p95_ms, f"{path} p95={p95:.1f}ms >= {max_p95_ms}ms"
    finally:
        app.dependency_overrides.clear()
        await _cleanup_committed_tenant(comp_id)


# ─── TC-PERF-02: AI Rate-Limit Burst & Recovery ──────────────────────────────


@pytest.mark.asyncio
async def test_ai_rate_limit_burst_and_recovery(
    db_session: AsyncSession,
) -> None:
    """
    TC-PERF-02: Burst 25 rapid POST /api/v1/interviews/kits requests (10/min limit).
    Verify 10 x 201, 15 x 429 with Retry-After, 0 x 500, and clean recovery after reset.
    """
    comp_id, _, du = await _seed_committed_tenant()

    async def _get_user() -> DemoUser:
        return du

    app.dependency_overrides[get_current_user] = _get_user

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            limiter.reset()
            payload = {
                "job_role": "Burst Load Engineer",
                "department": "Engineering",
                "experience_level": "mid",
                "duration_minutes": 45,
                "key_skills": ["Python"],
            }
            responses = [
                await client.post("/api/v1/interviews/kits", json=payload)
                for _ in range(25)
            ]
            counts: Counter[int] = Counter(r.status_code for r in responses)
            assert counts[status.HTTP_201_CREATED] == 10
            assert counts[status.HTTP_429_TOO_MANY_REQUESTS] == 15
            assert all(r.status_code < 500 for r in responses)
            first_429 = next(
                r
                for r in responses
                if r.status_code == status.HTTP_429_TOO_MANY_REQUESTS
            )
            assert "retry-after" in {k.lower() for k in first_429.headers.keys()}

            limiter.reset()
            assert (await client.get("/api/v1/health")).status_code == 200
            assert (
                await client.post("/api/v1/interviews/kits", json=payload)
            ).status_code == status.HTTP_201_CREATED
    finally:
        app.dependency_overrides.clear()
        await _cleanup_committed_tenant(comp_id)


# ─── TC-PERF-03: Single-Flight Coalescing & Cache Hit ────────────────────────


@pytest.mark.asyncio
async def test_single_flight_deduplication_and_cache_hit(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    TC-PERF-03: Launch 5 concurrent identical AIEngine.execute(task_type='jd_generation')
    calls against an async MockTransport -> exactly 1 adapter call (4 followers coalesced).
    Subsequent sequential call returns CACHE_HIT with 0 additional adapter calls.
    """
    comp_id, user_id, _ = await _seed_committed_tenant()
    adapter_calls = 0

    class _DelayedMockTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal adapter_calls
            adapter_calls += 1
            await asyncio.sleep(0.03)
            body = json.dumps(
                {
                    "title": "SingleFlight Engineer",
                    "department": "Engineering",
                    "summary": "Build resilient distributed systems.",
                    "responsibilities": ["Design APIs"],
                    "requirements": ["Python", "PostgreSQL"],
                }
            )
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": body}}],
                    "usage": {
                        "prompt_tokens": 20,
                        "completion_tokens": 25,
                        "total_tokens": 45,
                    },
                },
            )

    transport = _DelayedMockTransport()

    def _build_client(config: ProviderConfig) -> OpenAICompatibleAdapter:
        return OpenAICompatibleAdapter(
            config, client=httpx.AsyncClient(transport=transport)
        )

    monkeypatch.setattr(settings, "ai_provider", "openai_compatible")
    monkeypatch.setattr(settings, "ai_api_key", "nvapi-mock-sf-key")
    monkeypatch.setattr(settings, "ai_base_url", "https://mock.nvidia.local/v1")

    def _forbid_net(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Real outbound socket attempted!")

    engine = AIEngine()
    prompt_vars = {
        "job_title": f"SingleFlight-{uuid.uuid4().hex[:6]}",
        "department": "Engineering",
        "requirements": "Python",
    }

    async def _run_one() -> Any:
        async with AsyncSessionLocal() as s:
            res = await engine.execute(
                db=s,
                company_id=comp_id,
                task_type="jd_generation",
                module="jobs",
                prompt_variables=prompt_vars,
                user_id=user_id,
            )
            await s.commit()
            return res

    try:
        with (
            patch.object(socket, "create_connection", side_effect=_forbid_net),
            patch.object(
                AIClientFactory, "get_active_client", side_effect=_build_client
            ),
        ):
            results = await asyncio.gather(*[_run_one() for _ in range(5)])
            assert len(results) == 5
            assert all(r.validated_data is not None for r in results)
            assert adapter_calls == 1, f"Expected 1 coalesced call, got {adapter_calls}"

            # Sequential repeat -> CACHE_HIT with 0 additional adapter calls
            async with AsyncSessionLocal() as s_seq:
                t0 = time.perf_counter()
                res_hit = await engine.execute(
                    db=s_seq,
                    company_id=comp_id,
                    task_type="jd_generation",
                    module="jobs",
                    prompt_variables=prompt_vars,
                    user_id=user_id,
                )
                hit_ms = (time.perf_counter() - t0) * 1000.0
                assert res_hit.execution_mode == ExecutionMode.CACHE_HIT
                assert res_hit.cache_hit is True
                assert res_hit.avoided_provider_call is True
                assert adapter_calls == 1
                assert hit_ms < 50.0
    finally:
        await _cleanup_committed_tenant(comp_id)


# ─── TC-PERF-04: Static Security, SDK, SQL & XSS Invariants ──────────────────


def test_static_security_sdk_sql_xss_invariants() -> None:
    """
    TC-PERF-04: Verify via AST & source inspection across app/ and alembic/:
    - Zero direct vendor SDK imports (openai, google.generativeai, nvidia_nim, langchain, anthropic, groq, together)
    - Zero raw SQL string concatenation (f-strings or + with SELECT/INSERT/UPDATE/DELETE)
    - Zero .innerHTML / .outerHTML / .insertAdjacentHTML / document.write in JS
    - Zero |safe filter in Jinja2 templates
    - Zero hardcoded provider API keys (nvapi-, sk-)
    - Alembic head migration revision is 0008.
    """
    forbidden_sdk_roots = {
        "openai",
        "google",
        "nvidia_nim",
        "langchain",
        "langchain_core",
        "langchain_community",
        "anthropic",
        "groq",
        "together",
    }
    raw_sql_re = re.compile(
        r"""(?:f["']|["']\s*\+)\s*(?:SELECT|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b""",
        re.IGNORECASE,
    )
    hardcoded_key_re = re.compile(
        r"""(?<![a-zA-Z0-9])(?:nvapi|sk)-[A-Za-z0-9_\-]{16,}"""
    )

    sdk_violations: List[str] = []
    sql_violations: List[str] = []
    key_violations: List[str] = []

    for py_file in sorted(Path("app").rglob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in forbidden_sdk_roots:
                        sdk_violations.append(
                            f"{py_file}:{node.lineno} import {alias.name}"
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                if root in forbidden_sdk_roots:
                    sdk_violations.append(
                        f"{py_file}:{node.lineno} from {node.module} import ..."
                    )

        if raw_sql_re.search(src):
            sql_violations.append(str(py_file))
        if hardcoded_key_re.search(src):
            key_violations.append(str(py_file))

    assert not sdk_violations, f"Forbidden SDK imports: {sdk_violations}"
    assert not sql_violations, f"Raw SQL concatenation found: {sql_violations}"
    assert not key_violations, f"Hardcoded API keys found: {key_violations}"

    # Frontend XSS sinks
    js_sinks = (".innerHTML", ".outerHTML", ".insertAdjacentHTML", "document.write(")
    js_violations: List[str] = []
    for js_file in sorted(Path("app/static/js").rglob("*.js")):
        js_src = js_file.read_text(encoding="utf-8")
        for sink in js_sinks:
            if sink in js_src:
                js_violations.append(f"{js_file}: {sink}")
    assert not js_violations, f"Unsafe DOM sinks in JS: {js_violations}"

    tpl_violations: List[str] = []
    for html_file in sorted(Path("app/templates").rglob("*.html")):
        html_src = html_file.read_text(encoding="utf-8")
        if "|safe" in html_src or "| safe" in html_src:
            tpl_violations.append(str(html_file))
    assert not tpl_violations, f"Unsafe |safe filter in templates: {tpl_violations}"

    # Alembic head revision check
    versions = sorted(p.name for p in Path("alembic/versions").glob("*.py"))
    assert versions[-1].startswith(
        "0008_"
    ), f"Unexpected Alembic head file: {versions[-1]}"
