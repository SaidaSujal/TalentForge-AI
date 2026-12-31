"""
TalentForge AI — Interview Kit Pydantic v2 Schemas (Subphase 5.8)
=================================================================
Strict request/response DTOs enforcing extra="forbid", duration bounds
(15..480), skill/panel bounds, explicit response allowlisting, and
advisory human-review framing.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models.employee import ExperienceLevel
from app.db.models.interview_kit import ApprovalStatus

ADVISORY_INTERVIEW_NOTICE = (
    "AI-assisted draft interview kit — human interviewer review and approval "
    "required before use. Expected answer points are evaluation guidance only."
)


def _validate_skills(skills: List[str]) -> List[str]:
    """Strip, bound, and reject blank skill entries."""
    cleaned: List[str] = []
    for item in skills:
        text = item.strip()
        if not text:
            raise ValueError("Skill entries cannot be blank.")
        if len(text) > 100:
            raise ValueError("Each skill entry must be at most 100 characters.")
        cleaned.append(text)
    return cleaned


class PanelMemberInput(BaseModel):
    """Structured interviewer panel member input (never sent to AI)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(..., min_length=1, max_length=100)
    role: str = Field(..., min_length=1, max_length=100)


class InterviewKitCreateRequest(BaseModel):
    """Strict input payload for creating an advisory interview kit."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    job_role: str = Field(..., min_length=2, max_length=150)
    department: str = Field(..., min_length=2, max_length=100)
    experience_level: ExperienceLevel
    duration_minutes: int = Field(..., ge=15, le=480)
    key_skills: List[str] = Field(..., min_length=1, max_length=25)
    panel_members: List[PanelMemberInput] = Field(default_factory=list, max_length=10)
    template_id: Optional[uuid.UUID] = None
    is_template: bool = False
    generate_ai_questions: bool = False

    @field_validator("key_skills")
    @classmethod
    def _check_key_skills(cls, value: List[str]) -> List[str]:
        return _validate_skills(value)


class InterviewKitReviseRequest(BaseModel):
    """Strict input payload for creating a linear revision via previous_version_id."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    job_role: Optional[str] = Field(None, min_length=2, max_length=150)
    department: Optional[str] = Field(None, min_length=2, max_length=100)
    experience_level: Optional[ExperienceLevel] = None
    duration_minutes: Optional[int] = Field(None, ge=15, le=480)
    key_skills: Optional[List[str]] = Field(None, min_length=1, max_length=25)
    panel_members: Optional[List[PanelMemberInput]] = Field(None, max_length=10)
    is_template: Optional[bool] = None
    generate_ai_questions: bool = False

    @field_validator("key_skills")
    @classmethod
    def _check_key_skills(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        return _validate_skills(value)


class InterviewKitUpdateRequest(BaseModel):
    """Strict partial-update payload allowed only while kit is PENDING."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    duration_minutes: Optional[int] = Field(None, ge=15, le=480)
    panel_members: Optional[List[PanelMemberInput]] = Field(None, max_length=10)
    is_template: Optional[bool] = None


class InterviewKitApprovalRequest(BaseModel):
    """Strict human-in-the-loop approval or rejection payload."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approval_status: ApprovalStatus
    review_notes: Optional[str] = Field(None, max_length=500, repr=False)

    @model_validator(mode="after")
    def _reject_pending_status(self) -> "InterviewKitApprovalRequest":
        if self.approval_status == ApprovalStatus.PENDING:
            raise ValueError("approval_status must be 'approved' or 'rejected'.")
        return self


class InterviewKitResponse(BaseModel):
    """Explicit allowlisted public InterviewKit DTO (no internal/audit leakage)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_role: str
    department: str
    experience_level: ExperienceLevel
    duration_minutes: int
    key_skills: Dict[str, Any]
    interview_structure: Optional[Dict[str, Any]] = None
    question_bank: Dict[str, Any] = Field(..., repr=False)
    evaluation_rubric: Optional[Dict[str, Any]] = Field(None, repr=False)
    panel_guide: Optional[str] = Field(None, repr=False)
    is_template: bool = False
    version_number: int = 1
    previous_version_id: Optional[uuid.UUID] = None
    human_review_required: bool = True
    approval_status: ApprovalStatus
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    advisory_notice: str = ADVISORY_INTERVIEW_NOTICE
    created_at: datetime
    updated_at: datetime


class InterviewKitListResponse(BaseModel):
    """Paginated list of tenant interview kits and templates."""

    items: List[InterviewKitResponse]
    total: int
    skip: int
    limit: int


class InterviewKitDeleteResponse(BaseModel):
    """Soft-delete confirmation for an interview kit."""

    id: uuid.UUID
    deleted: bool = True
