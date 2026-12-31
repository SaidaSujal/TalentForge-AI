"""
TalentForge AI — Learning & Training Pydantic v2 Schemas (Subphase 5.7)
=======================================================================
Strict request/response DTOs enforcing extra="forbid", URL scheme validation,
Decimal bounds, repr=False privacy safeguards, and advisory-only framing.
"""

from __future__ import annotations

import ipaddress
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models.learning_plan import ApprovalStatus
from app.db.models.training_record import TrainingStatus

ADVISORY_NOTICE_TEXT = (
    "Advisory only — human review required before employment, "
    "compensation, or promotion decisions."
)


def _validate_skills_list(skills: List[str]) -> List[str]:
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


def _validate_http_url(value: Optional[str]) -> Optional[str]:
    """Allow only public http:// or https:// URLs, rejecting local/private hosts."""
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("certificate_url must be a valid http:// or https:// URL.")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("certificate_url must include a valid hostname.")
    if hostname in {"localhost"} or hostname.endswith(
        (".localhost", ".local", ".internal")
    ):
        raise ValueError("certificate_url cannot target local or internal hosts.")
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        return trimmed
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    ):
        raise ValueError(
            "certificate_url cannot target private, loopback, or link-local IP addresses."
        )
    return trimmed


class LearningPlanCreateRequest(BaseModel):
    """Strict input payload for creating a learning & skill-gap plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    employee_id: uuid.UUID
    target_role: Optional[str] = Field(None, min_length=2, max_length=150)
    required_skills: List[str] = Field(default_factory=list, max_length=50)
    include_review_skill_tags: bool = False
    generate_ai_path: bool = False
    notes: Optional[str] = Field(None, max_length=1000, repr=False)

    @field_validator("required_skills")
    @classmethod
    def _check_required_skills(cls, value: List[str]) -> List[str]:
        return _validate_skills_list(value)


class LearningPlanReviseRequest(BaseModel):
    """Strict input payload for creating a linear revision via previous_version_id."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    target_role: Optional[str] = Field(None, min_length=2, max_length=150)
    required_skills: Optional[List[str]] = Field(None, max_length=50)
    include_review_skill_tags: bool = False
    generate_ai_path: bool = False
    notes: Optional[str] = Field(None, max_length=1000, repr=False)

    @field_validator("required_skills")
    @classmethod
    def _check_required_skills(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        return _validate_skills_list(value)


class LearningPlanApprovalRequest(BaseModel):
    """Strict human-in-the-loop approval or rejection payload."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approval_status: ApprovalStatus
    review_notes: Optional[str] = Field(None, max_length=500, repr=False)

    @model_validator(mode="after")
    def _reject_pending_status(self) -> "LearningPlanApprovalRequest":
        if self.approval_status == ApprovalStatus.PENDING:
            raise ValueError("approval_status must be 'approved' or 'rejected'.")
        return self


class PlanProgressSummary(BaseModel):
    """Deterministic aggregate progress of linked TrainingRecords."""

    model_config = ConfigDict(from_attributes=True)

    total_records: int = 0
    completed_records: int = 0
    average_progress_percent: Decimal = Decimal("0.00")


class LearningPlanResponse(BaseModel):
    """Public advisory learning plan DTO (excludes Employee.salary and PII)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: Optional[str] = None
    current_role: str
    target_role: str
    readiness_score: Decimal
    readiness_assessable: bool = True
    assessment_status: str = "assessed"
    skill_gap_analysis: Dict[str, Any] = Field(..., repr=False)
    learning_path_json: Dict[str, Any] = Field(..., repr=False)
    estimated_roi: Optional[str] = Field(None, repr=False)
    version_number: int = 1
    previous_version_id: Optional[uuid.UUID] = None
    human_review_required: bool = True
    approval_status: ApprovalStatus
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    advisory_notice: str = ADVISORY_NOTICE_TEXT
    training_summary: Optional[PlanProgressSummary] = None
    created_at: datetime
    updated_at: datetime


class LearningPlanListResponse(BaseModel):
    """Paginated list of tenant learning plans."""

    items: List[LearningPlanResponse]
    total: int
    skip: int
    limit: int


class LearningPlanDeleteResponse(BaseModel):
    """Soft-delete confirmation for a learning plan."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    deleted: bool = True


class TrainingRecordCreateRequest(BaseModel):
    """Strict input payload for enrolling an employee in a training course."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    employee_id: uuid.UUID
    plan_id: Optional[uuid.UUID] = None
    course_name: str = Field(..., min_length=1, max_length=255)
    provider: Optional[str] = Field(None, max_length=255)
    skill_targeted: str = Field(..., min_length=1, max_length=100)
    cost: Decimal = Field(
        Decimal("0.00"), ge=Decimal("0.00"), le=Decimal("99999999.99")
    )
    started_at: Optional[date] = None
    certificate_url: Optional[str] = Field(None, max_length=500)

    @field_validator("certificate_url")
    @classmethod
    def _check_certificate_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_url(value)


class TrainingRecordUpdateRequest(BaseModel):
    """Strict partial-update payload for training progress and status."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Optional[TrainingStatus] = None
    progress_percent: Optional[Decimal] = Field(
        None, ge=Decimal("0.00"), le=Decimal("100.00")
    )
    cost: Optional[Decimal] = Field(None, ge=Decimal("0.00"), le=Decimal("99999999.99"))
    started_at: Optional[date] = None
    completed_at: Optional[date] = None
    certificate_url: Optional[str] = Field(None, max_length=500)

    @field_validator("certificate_url")
    @classmethod
    def _check_certificate_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_url(value)


class TrainingRecordResponse(BaseModel):
    """Public training record DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    plan_id: Optional[uuid.UUID] = None
    course_name: str
    provider: Optional[str] = None
    skill_targeted: str
    status: TrainingStatus
    progress_percent: Decimal
    cost: Decimal
    started_at: Optional[date] = None
    completed_at: Optional[date] = None
    certificate_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class TrainingRecordListResponse(BaseModel):
    """Paginated list of tenant training records."""

    items: List[TrainingRecordResponse]
    total: int
    skip: int
    limit: int


class TrainingRecordDeleteResponse(BaseModel):
    """Soft-delete confirmation for a training record."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    deleted: bool = True
