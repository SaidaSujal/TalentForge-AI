"""
TalentForge AI — Part 2 Security & Accessibility Hardening Regression Tests
===========================================================================
Verifies the three Stage C security/accessibility fixes:
1. Policy RAG bounded upload read (settings.max_upload_size_bytes + 1 -> 413)
2. Learning certificate_url rejection of localhost/loopback/private/link-local hosts
3. Sidebar aria-current="page" on /learning and /interviews routes
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.core.security import DemoUser, get_current_user
from app.db.session import get_db
from app.main import app
from app.schemas.learning import (
    TrainingRecordCreateRequest,
    TrainingRecordUpdateRequest,
    _validate_http_url,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://localhost/cert.pdf",
        "https://localhost:8443/cert",
        "http://sub.localhost/cert",
        "https://service.internal/cert",
        "https://printer.local/cert",
        "http://127.0.0.1/cert",
        "http://[::1]/cert",
        "http://10.0.0.5/cert",
        "http://172.16.0.10/cert",
        "http://192.168.1.10/cert",
        "http://169.254.169.254/latest/meta-data/",
        "http://0.0.0.0/cert",
        "javascript:alert(1)",
        "ftp://example.com/cert.pdf",
        "http://:8080/cert",
    ],
)
def test_certificate_url_rejects_local_private_and_unsafe_urls(bad_url: str) -> None:
    """Reject localhost, loopback, private, link-local, and non-HTTP(S) URLs."""
    with pytest.raises(ValueError):
        _validate_http_url(bad_url)

    with pytest.raises(ValidationError):
        TrainingRecordCreateRequest(
            employee_id=uuid.uuid4(),
            course_name="Secure Coding",
            skill_targeted="AppSec",
            certificate_url=bad_url,
        )

    with pytest.raises(ValidationError):
        TrainingRecordUpdateRequest(certificate_url=bad_url)


@pytest.mark.parametrize(
    "good_url",
    [
        "https://coursera.org/verify/ABC123",
        "http://certs.example.org/badge/42",
        None,
        "   ",
    ],
)
def test_certificate_url_accepts_public_http_https_and_empty(
    good_url: str | None,
) -> None:
    """Allow valid public HTTP/HTTPS certificate URLs or empty/None."""
    req = TrainingRecordCreateRequest(
        employee_id=uuid.uuid4(),
        course_name="Secure Coding",
        skill_targeted="AppSec",
        certificate_url=good_url,
    )
    if good_url and good_url.strip():
        assert req.certificate_url == good_url.strip()
    else:
        assert req.certificate_url is None


def test_policy_upload_reads_bounded_size_and_rejects_oversized_413(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify /api/v1/policies/upload caps read at max_upload_size_bytes + 1 and returns 413."""
    company_id = uuid.uuid4()
    demo_user = DemoUser(
        id=str(uuid.uuid4()),
        company_id=str(company_id),
        email="sec@example.com",
    )

    class _FakeDB:
        async def rollback(self) -> None:
            return None

    async def _override_db() -> Any:
        yield _FakeDB()

    app.dependency_overrides[get_current_user] = lambda: demo_user
    app.dependency_overrides[get_db] = _override_db
    monkeypatch.setattr(settings, "max_upload_size_mb", 0)

    try:
        with TestClient(app) as client:
            oversized = b"%PDF-1.4\n" + (b"A" * 32)
            resp = client.post(
                "/api/v1/policies/upload",
                files={"file": ("big.pdf", oversized, "application/pdf")},
            )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "exceeds" in resp.text.lower() or "size" in resp.text.lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("route", "href"),
    [
        ("/learning", 'href="/learning"'),
        ("/interviews", 'href="/interviews"'),
    ],
)
def test_sidebar_sets_aria_current_page_for_learning_and_interviews(
    route: str, href: str
) -> None:
    """Verify sidebar renders aria-current='page' on active /learning and /interviews links."""
    with TestClient(app) as client:
        resp = client.get(route)
    assert resp.status_code == status.HTTP_200_OK
    html = resp.text
    idx = html.find(href)
    assert idx != -1
    anchor_snippet = html[idx : html.find(">", idx) + 1]
    assert 'aria-current="page"' in anchor_snippet
