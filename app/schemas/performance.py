"""
TalentForge AI — Performance Reviews Pydantic v2 Schemas (Subphase 5.5)
=======================================================================
Strict request/response DTOs enforcing chk_performance_reviews_goals,
chk_performance_reviews_attendance, extra="forbid", and repr=False privacy.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models.performance_review import ApprovalStatus, ReviewStatus


class PerformanceGenerateRequest(BaseModel):
    """Strict input payload for generating an advisory performance review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    employee_id: uuid.UUID
    manager_id: Optional[uuid.UUID] = None
    review_period: str = Field(..., min_length=2, max_length=100)
    goals_achieved: int = Field(..., ge=0, le=1000)
    total_goals: int = Field(..., ge=0, le=1000)
    attendance_percent: Optional[Decimal] = Field(
        None, ge=Decimal("0.00"), le=Decimal("100.00")
    )
    manager_observations: Optional[str] = Field(None, max_length=3000, repr=False)
    peer_feedback: Optional[str] = Field(None, max_length=3000, repr=False)
    promotion_readiness: bool = False
    force_regenerate: bool = False

    @model_validator(mode="after")
    def _validate_goals_ratio(self) -> "PerformanceGenerateRequest":
        if self.goals_achieved > self.total_goals:
            raise ValueError("goals_achieved cannot exceed total_goals.")
        return self


class PerformanceRevisionRequest(BaseModel):
    """
    Strict input payload for creating a linear revision linked via previous_version_id.
    Omitted fields inherit from parent; explicitly passed None clears nullable fields.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    goals_achieved: Optional[int] = Field(None, ge=0, le=1000)
    total_goals: Optional[int] = Field(None, ge=0, le=1000)
    attendance_percent: Optional[Decimal] = Field(
        None, ge=Decimal("0.00"), le=Decimal("100.00")
    )
    manager_observations: Optional[str] = Field(None, max_length=3000, repr=False)
    peer_feedback: Optional[str] = Field(None, max_length=3000, repr=False)
    promotion_readiness: Optional[bool] = None
    archive_previous: bool = True
    force_regenerate: bool = False


class PerformanceUpdateRequest(BaseModel):
    """Strict partial-update payload for draft/under-review records."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Optional[ReviewStatus] = None
    goals_achieved: Optional[int] = Field(None, ge=0, le=1000)
    total_goals: Optional[int] = Field(None, ge=0, le=1000)
    attendance_percent: Optional[Decimal] = Field(
        None, ge=Decimal("0.00"), le=Decimal("100.00")
    )
    manager_observations: Optional[str] = Field(None, max_length=3000, repr=False)
    peer_feedback: Optional[str] = Field(None, max_length=3000, repr=False)
    promotion_readiness: Optional[bool] = None


class PerformanceApprovalRequest(BaseModel):
    """Strict human-in-the-loop approval or rejection payload."""

    model_config = ConfigDict(extra="forbid")

    approval_status: ApprovalStatus
    sign_off: bool = False


class PerformanceReviewResponse(BaseModel):
    """Public advisory performance review DTO (excludes Employee.salary)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: Optional[str] = None
    manager_id: Optional[uuid.UUID] = None
    review_period: str
    status: ReviewStatus
    goals_achieved: int
    total_goals: int
    goal_completion_ratio: Decimal
    attendance_percent: Optional[Decimal] = None
    attendance_tier: str = "Not Recorded"
    manager_observations: Optional[str] = Field(None, repr=False)
    peer_feedback: Optional[str] = Field(None, repr=False)
    review_summary: Optional[str] = Field(None, repr=False)
    rating_suggestion: Optional[str] = None
    key_achievements: List[str] = Field(default_factory=list)
    development_areas: List[str] = Field(default_factory=list)
    bias_check_notes: Optional[str] = None
    promotion_readiness: bool = False
    smart_goals: List[str] = Field(default_factory=list)
    development_plan: Optional[str] = Field(None, repr=False)
    version_number: int = 1
    previous_version_id: Optional[uuid.UUID] = None
    human_review_required: bool = True
    approval_status: ApprovalStatus
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    signed_off_at: Optional[datetime] = None
    execution_mode: str = "AI"
    created_at: datetime
    updated_at: datetime


class PerformanceListResponse(BaseModel):
    """Paginated performance review listing response."""

    items: List[PerformanceReviewResponse]
    total: int
    skip: int
    limit: int


class PerformanceDeleteResponse(BaseModel):
    """Strict response confirming performance review soft-deletion."""

    model_config = ConfigDict(extra="forbid")

    deleted: bool
    review_id: uuid.UUID
