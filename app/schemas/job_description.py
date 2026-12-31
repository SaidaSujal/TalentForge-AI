"""
TalentForge AI — Job Description Generator Pydantic v2 Schemas (Subphase 5.3)
=============================================================================
Strict request/response contracts with extra="forbid", bounded inputs,
and repr=False privacy protection on long generated content.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.employee import ExperienceLevel
from app.db.models.job_description import EmploymentType


class JDGenerateRequest(BaseModel):
    """Strict input schema for generating an ATS-friendly job description."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(..., min_length=2, max_length=150, description="Job title")
    department: str = Field(
        ..., min_length=2, max_length=100, description="Department name"
    )
    experience_level: ExperienceLevel = Field(
        ..., description="Required experience level"
    )
    required_skills: List[str] = Field(
        ..., min_length=1, max_length=30, description="Required skills"
    )
    preferred_skills: List[str] = Field(
        default_factory=list, max_length=30, description="Optional preferred skills"
    )
    location: Optional[str] = Field(
        None, max_length=100, description="Work location or remote mode"
    )
    employment_type: Optional[EmploymentType] = Field(
        None, description="Employment commitment type"
    )
    tone: Literal["professional", "modern", "concise", "inclusive"] = Field(
        default="professional", description="Copywriting tone"
    )
    company_summary: Optional[str] = Field(
        None, max_length=1000, description="Optional company overview"
    )
    benefits: List[str] = Field(
        default_factory=list, max_length=20, description="Explicit benefits supplied"
    )
    salary_range: Optional[str] = Field(
        None, max_length=100, description="Explicit salary range if supplied"
    )
    force_regenerate: bool = Field(
        default=False, description="Bypass jd_hash reuse and AICache when True"
    )

    @field_validator("required_skills")
    @classmethod
    def _validate_required_skills(cls, value: List[str]) -> List[str]:
        cleaned = [
            item.strip() for item in value if isinstance(item, str) and item.strip()
        ]
        if not cleaned:
            raise ValueError("At least one non-empty required skill is mandatory.")
        for skill in cleaned:
            if len(skill) > 60:
                raise ValueError("Each skill must be 60 characters or fewer.")
        return cleaned

    @field_validator("preferred_skills", "benefits")
    @classmethod
    def _validate_optional_string_lists(cls, value: List[str]) -> List[str]:
        cleaned = [
            item.strip() for item in value if isinstance(item, str) and item.strip()
        ]
        for item in cleaned:
            if len(item) > 100:
                raise ValueError("List items must be 100 characters or fewer.")
        return cleaned


class JDResponse(BaseModel):
    """Public response representation of a generated or persisted job description."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    department: str
    experience_level: ExperienceLevel
    location: Optional[str] = None
    employment_type: Optional[EmploymentType] = None
    salary_range: Optional[str] = None
    job_description_text: str = Field(..., repr=False)
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    responsibilities: List[str] = Field(default_factory=list)
    requirements: List[str] = Field(default_factory=list)
    benefits: List[str] = Field(default_factory=list)
    ats_keywords: List[str] = Field(default_factory=list)
    variants: Dict[str, str] = Field(default_factory=dict)
    jd_hash: str
    reused_from_cache: bool = False
    execution_mode: str = "REUSED_PERSISTED_JD"
    human_review_required: bool = True
    created_at: datetime
    updated_at: datetime


class JDListResponse(BaseModel):
    """Paginated collection of tenant job descriptions."""

    items: List[JDResponse] = Field(default_factory=list)
    total: int = Field(..., ge=0)
    skip: int = Field(0, ge=0)
    limit: int = Field(20, ge=1, le=100)


class JDDeleteResponse(BaseModel):
    """Strict response contract for soft-deleting a job description."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    deleted: bool = True


__all__ = [
    "JDGenerateRequest",
    "JDResponse",
    "JDListResponse",
    "JDDeleteResponse",
]
