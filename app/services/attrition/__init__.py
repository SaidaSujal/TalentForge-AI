"""TalentForge AI — attrition service package (Phase 5)"""

from app.services.attrition.scorer import (
    AttritionScoreResult,
    AttritionScorerProtocol,
    LocalAttritionScorer,
)
from app.services.attrition.service import AttritionService, get_attrition_service

__all__ = [
    "AttritionScoreResult",
    "AttritionScorerProtocol",
    "LocalAttritionScorer",
    "AttritionService",
    "get_attrition_service",
]
