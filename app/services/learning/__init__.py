"""
TalentForge AI — Learning & Training Service Package (Subphase 5.7)
===================================================================
Exports LearningAnalyzer, LearningService, and get_learning_service.
"""

from app.services.learning.analyzer import LearningAnalyzer, SkillGapResult
from app.services.learning.service import LearningService, get_learning_service

__all__ = [
    "LearningAnalyzer",
    "SkillGapResult",
    "LearningService",
    "get_learning_service",
]
