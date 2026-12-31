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
        monkeypatch.setattr(settings, "ai_small_model", "poolside/laguna-xs-2.1")
        monkeypatch.setattr(
            settings, "ai_large_model", "nvidia/nemotron-3.5-lightning-30b-a3b"
        )
        monkeypatch.setattr(
            settings, "ai_advanced_model", "nvidia/nemotron-3.5-super-vl-120b-a12b"
        )
        monkeypatch.setattr(
            settings, "ai_embedding_model", "nvidia/nemotron-3.5-embed-1b"
        )
        monkeypatch.setattr(settings, "nvidia_small_model", "poolside/laguna-xs-2.1")
        monkeypatch.setattr(
            settings, "nvidia_large_model", "nvidia/nemotron-3.5-lightning-30b-a3b"
        )
        monkeypatch.setattr(
            settings, "nvidia_advanced_model", "nvidia/nemotron-3.5-super-vl-120b-a12b"
        )
        monkeypatch.setattr(
            settings, "nvidia_embedding_model", "nvidia/nemotron-3.5-embed-1b"
        )
