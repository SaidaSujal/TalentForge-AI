"""
TalentForge AI — AI Client Adapter Base (Subphase 3.2)
======================================================
Provides base class bindings and common imports for adapters.
"""

from __future__ import annotations

from app.services.ai.contracts import BaseAIClient

# We can define custom base behaviors here if needed in the future.
# For now, it re-exports BaseAIClient for clean import boundaries.
__all__ = ["BaseAIClient"]
