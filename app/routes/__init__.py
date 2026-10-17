"""
TalentForge AI — Routes Package
================================
FastAPI routers for each feature module.
"""

from app.routes import health, policy_rag

__all__ = [
    "health",
    "policy_rag",
]
