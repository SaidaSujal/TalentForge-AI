"""
TalentForge AI — Candidate & Resume Screening Pydantic Schemas (Subphase 5.1)
=============================================================================
Strict Pydantic v2 request/response contracts for resume upload, screening,
ranked candidate listing, detail inspection, and ATS pipeline status updates.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.candidate import CandidateStatus


def _validate_skills_list(skills: List[str]) -> List[str]:
    """Ensure skill items are non-empty bounded strings without null bytes."""
    cleaned: List[str] = []
    for item in skills:
        stripped = item.strip()
        if not stripped:
            raise ValueError("Skill entries cannot be empty or whitespace-only.")
        if len(stripped) > 100:
            raise ValueError("Each skill entry must not exceed 100 characters.")
        if "\x00" in stripped:
            raise ValueError("Skill entries cannot contain null bytes.")
        cleaned.append(stripped)
    return cleaned


class CandidateScreenRequest(BaseModel):
    """
    Request payload for screening a candidate's uploaded resume against a job description
    or inline role requirements. Never accepts company_id.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    candidate_id: uuid.UUID = Field(..., description="Target candidate UUID")
    job_description_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional saved JobDescription UUID in the tenant company",
    )
    job_title: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=150,
        description="Target role title when screening without a saved JD",
    )
    job_description_text: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=10000,
        repr=False,
        description="Optional inline job description summary",
    )
    required_skills: List[str] = Field(
        default_factory=list,
        max_length=50,
        description="List of required technical/domain skills",
    )
    preferred_skills: List[str] = Field(
        default_factory=list,
        max_length=50,
        description="List of preferred bonus skills",
    )
    experience_required_years: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=50.0,
        description="Optional minimum years of experience required",
    )
    use_ai_reasoning: bool = Field(
        default=True,
        description="Whether to invoke conditional AI reasoning when local match passes threshold",
    )

    @field_validator("required_skills", "preferred_skills")
    @classmethod
    def validate_skills(cls, v: List[str]) -> List[str]:
        return _validate_skills_list(v)

    @field_validator("experience_required_years")
    @classmethod
    def validate_experience_finite(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not math.isfinite(v):
            raise ValueError("experience_required_years must be a finite number.")
        return v


class CandidateStatusUpdateRequest(BaseModel):
    """
    Request payload for manual HR updates to a candidate's ATS pipeline status.
    Never accepts company_id.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    status: CandidateStatus = Field(..., description="Target ATS pipeline status")


class ResumeSummaryResponse(BaseModel):
    """
    Safe metadata summary for an uploaded candidate resume.
    Never prints raw text preview in __repr__.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Resume UUID")
    file_name: str = Field(..., description="Sanitized original filename")
    file_size: int = Field(..., ge=0, description="Uploaded file size in bytes")
    mime_type: str = Field(..., description="Validated MIME type")
    resume_hash: str = Field(..., description="SHA-256 hash of binary upload")
    raw_resume_text_preview: Optional[str] = Field(
        default=None,
        repr=False,
        description="Bounded preview of extracted resume text",
    )
    created_at: datetime = Field(..., description="UTC upload timestamp")
    updated_at: datetime = Field(..., description="UTC last update timestamp")


class ScorecardResponse(BaseModel):
    """
    Advisory AI & deterministic screening scorecard stored for human HR review.
    """

    model_config = ConfigDict(from_attributes=True, extra="allow")

    match_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    deterministic_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    skill_similarity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    experience_bonus: Optional[float] = Field(default=None, ge=0.0, le=20.0)
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    red_flags: List[str] = Field(default_factory=list)
    recommendation: Optional[str] = Field(default=None)
    execution_mode: Optional[str] = Field(default=None)
    model_used: Optional[str] = Field(default=None)
    reason_code: Optional[str] = Field(default=None)
    job_description_id: Optional[uuid.UUID] = Field(default=None)
    job_title: Optional[str] = Field(default=None)
    human_review_required: bool = Field(
        default=True,
        description="Advisory AI safeguard: human HR review is always required",
    )
    advisory_notice: str = Field(
        default="Human review required — AI outputs are advisory only."
    )
    screened_at: Optional[datetime] = Field(default=None)


class CandidateSummaryResponse(BaseModel):
    """
    Summary candidate item used in ranked ATS pipeline lists.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = Field(default=None, repr=False)
    phone: Optional[str] = Field(default=None, repr=False)
    status: CandidateStatus
    experience_years: Optional[float] = None
    education: Optional[str] = None
    current_role: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    match_score: Optional[float] = None
    human_review_required: bool = True
    has_resume: bool = False
    created_at: datetime
    updated_at: datetime


class CandidateDetailResponse(CandidateSummaryResponse):
    """
    Detailed candidate representation including advisory scorecard and resume metadata.
    """

    scorecard: Optional[ScorecardResponse] = None
    scorecard_json: Dict[str, Any] = Field(default_factory=dict)
    resume: Optional[ResumeSummaryResponse] = None


class CandidateListResponse(BaseModel):
    """
    Paginated collection of tenant candidates.
    """

    items: List[CandidateSummaryResponse] = Field(default_factory=list)
    total: int = Field(..., ge=0)
    skip: int = Field(0, ge=0)
    limit: int = Field(20, ge=1, le=100)


class ResumeUploadResponse(BaseModel):
    """
    Summary envelope for uploaded resume details.
    """

    candidate: CandidateDetailResponse
    is_new_candidate: bool = True


__all__ = [
    "CandidateScreenRequest",
    "CandidateStatusUpdateRequest",
    "ResumeSummaryResponse",
    "ScorecardResponse",
    "CandidateSummaryResponse",
    "CandidateDetailResponse",
    "CandidateListResponse",
    "ResumeUploadResponse",
]
