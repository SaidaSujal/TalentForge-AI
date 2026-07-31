"""
TalentForge AI — Structured Output Validation Package (Subphase 3.7)
======================================================================
Exports validation contracts, schemas, extractor, repair routines, and the
central AIStructuredValidator.
"""

from __future__ import annotations

from app.services.ai.validation.contracts import (
    ConfidenceMetadata,
    ExplainabilityMetadata,
    HumanReviewMetadata,
    RepairAttempt,
    StructuredOutputResult,
    ValidationStatus,
)
from app.services.ai.validation.extractor import SafeJSONExtractor
from app.services.ai.validation.repair import DeterministicJSONRepair
from app.services.ai.validation.schemas import (
    JobDescriptionOutput,
    OnboardingPlanOutput,
    PerformanceReviewOutput,
    PolicyReasoningOutput,
    ResumeScoringOutput,
    RetentionStrategyOutput,
    SchemaRegistry,
    UnknownSchemaTaskError,
)
from app.services.ai.validation.structured import AIStructuredValidator

__all__ = [
    "ValidationStatus",
    "ConfidenceMetadata",
    "ExplainabilityMetadata",
    "HumanReviewMetadata",
    "RepairAttempt",
    "StructuredOutputResult",
    "SafeJSONExtractor",
    "DeterministicJSONRepair",
    "SchemaRegistry",
    "UnknownSchemaTaskError",
    "AIStructuredValidator",
    "JobDescriptionOutput",
    "ResumeScoringOutput",
    "PolicyReasoningOutput",
    "PerformanceReviewOutput",
    "RetentionStrategyOutput",
    "OnboardingPlanOutput",
]
