"""
TalentForge AI — AI Client Adapters Package (Subphase 3.2)
==========================================================
Exports the concrete Mock and OpenAICompatible adapters.
"""

from __future__ import annotations

from app.services.ai.adapters.base import BaseAIClient
from app.services.ai.adapters.mock import MockAIClient
from app.services.ai.adapters.openai_compatible import OpenAICompatibleAdapter

__all__ = [
    "BaseAIClient",
    "MockAIClient",
    "OpenAICompatibleAdapter",
]
