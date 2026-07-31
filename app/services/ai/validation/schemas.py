"""
TalentForge AI — Pydantic v2 Schema Registry (Subphase 3.7)
============================================================
Versioned Pydantic v2 schemas for all canonical AI task aliases.
Enforces strict validation rules (extra="forbid", bounded types, enums).
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Type

from pydantic import BaseModel, ConfigDict, Field


class RecommendationEnum(str, Enum):
    SHORTLIST = "shortlist"
    MAYBE = "maybe"
    REJECT = "reject"


class RiskLevelEnum(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


# ─── Pydantic v2 Output Schemas ───────────────────────────────────────────────


class JobDescriptionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=200)
    department: str = Field(..., min_length=1, max_length=100)
    summary: str = Field(..., min_length=1, max_length=2000)
    responsibilities: List[str] = Field(..., min_length=1)
    requirements: List[str] = Field(..., min_length=1)


class ResumeScoringOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    score: float = Field(..., ge=0.0, le=100.0)
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    red_flags: List[str] = Field(default_factory=list)
    recommendation: RecommendationEnum


class PolicyReasoningOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    answer: str = Field(..., min_length=1, max_length=5000)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    citations: List[str] = Field(default_factory=list)
    requires_hr_review: bool = Field(default=False)


class PerformanceReviewOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    achievements: List[str] = Field(..., min_length=1)
    areas_for_improvement: List[str] = Field(..., min_length=1)
    review_summary: str = Field(..., min_length=1, max_length=5000)


class RetentionStrategyOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    risk_level: RiskLevelEnum
    key_drivers: List[str] = Field(..., min_length=1)
    retention_actions: List[str] = Field(..., min_length=1)


class LearningPathOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    target_role: str = Field(..., min_length=1, max_length=200)
    suggested_courses: List[str] = Field(..., min_length=1)
    estimated_timeline_weeks: int = Field(..., ge=1, le=52)


class OnboardingPlanOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    checklist_30_days: List[str] = Field(..., min_length=1)
    checklist_60_days: List[str] = Field(..., min_length=1)
    checklist_90_days: List[str] = Field(..., min_length=1)


class InterviewQuestionItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(..., min_length=1, max_length=1000)
    target_skill: str = Field(..., min_length=1, max_length=200)
    evaluation_rubric: str = Field(..., min_length=1, max_length=2000)


class InterviewKitOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    questions: List[InterviewQuestionItem] = Field(..., min_length=1)


class WorkforceAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    key_trends: List[str] = Field(..., min_length=1)
    areas_of_concern: List[str] = Field(..., min_length=1)
    strategic_recommendations: List[str] = Field(..., min_length=1)


# ─── Schema Registry ─────────────────────────────────────────────────────────

_SCHEMA_REGISTRY: Dict[str, Type[BaseModel]] = {
    "jd_generation": JobDescriptionOutput,
    "resume_scoring": ResumeScoringOutput,
    "policy_reasoning": PolicyReasoningOutput,
    "performance_review": PerformanceReviewOutput,
    "retention_strategy": RetentionStrategyOutput,
    "learning_path": LearningPathOutput,
    "onboarding_plan": OnboardingPlanOutput,
    "interview_kit": InterviewKitOutput,
    "workforce_analysis": WorkforceAnalysisOutput,
}

_SCHEMA_VERSIONS: Dict[str, str] = {
    "jd_generation": "1.0",
    "resume_scoring": "1.0",
    "policy_reasoning": "1.0",
    "performance_review": "1.0",
    "retention_strategy": "1.0",
    "learning_path": "1.0",
    "onboarding_plan": "1.0",
    "interview_kit": "1.0",
    "workforce_analysis": "1.0",
}


class UnknownSchemaTaskError(KeyError):
    """Raised when requesting a schema for an unregistered or unknown task alias."""

    pass


class SchemaRegistry:
    """Registry managing versioned Pydantic schemas for AI tasks."""

    @classmethod
    def get_schema(cls, task_type: str) -> Type[BaseModel]:
        """
        Retrieve registered Pydantic v2 schema for a canonical task alias.
        Supports legacy alias mappings.
        Raises UnknownSchemaTaskError if unregistered.
        """
        # Legacy mapping resolution
        if task_type == "jd_draft":
            task_type = "jd_generation"
        elif task_type == "admin_insight":
            task_type = "workforce_analysis"

        schema_cls = _SCHEMA_REGISTRY.get(task_type)
        if not schema_cls:
            raise UnknownSchemaTaskError(
                f"No registered structured output schema for task alias '{task_type}'."
            )
        return schema_cls

    @classmethod
    def get_schema_version(cls, task_type: str) -> str:
        """Return the current schema version string for a given task alias."""
        if task_type == "jd_draft":
            task_type = "jd_generation"
        elif task_type == "admin_insight":
            task_type = "workforce_analysis"

        return _SCHEMA_VERSIONS.get(task_type, "1.0")

    @classmethod
    def is_registered(cls, task_type: str) -> bool:
        """Check if task alias has a registered output schema."""
        if task_type == "jd_draft":
            task_type = "jd_generation"
        elif task_type == "admin_insight":
            task_type = "workforce_analysis"

        return task_type in _SCHEMA_REGISTRY
