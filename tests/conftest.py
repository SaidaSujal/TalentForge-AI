"""
TalentForge AI — Pytest Global Configuration & Offline Test Isolation
======================================================================
Guarantees that all automated test executions operate in strictly offline
mode using MockAIClient, preventing accidental external network requests
to NVIDIA NIM or upstream providers and protecting API quota.
"""

from __future__ import annotations

import os

import pytest

# Ensure environment variable defaults to mock provider before any module imports
os.environ["AI_PROVIDER"] = "mock"

from app.core.config import settings


@pytest.fixture(autouse=True)
def enforce_offline_ai_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure the global settings singleton defaults to 'mock' provider
    for every test, unless a test explicitly patches or tests a different provider.
    """
    if os.environ.get("RUN_LIVE_TESTS", "false").lower() != "true":
        monkeypatch.setattr(settings, "ai_provider", "mock")
