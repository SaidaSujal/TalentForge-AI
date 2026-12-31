"""
TalentForge AI — Attrition & Retention Schemas (Subphase 5.6)
=============================================================
Strict Pydantic v2 request/response contracts with extra="forbid",
bounded inputs, and repr=False privacy safeguards on sensitive narratives.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.attrition_assessment import ApprovalStatus, RiskLevel
from app.db.models.retention_strategy import ApprovalStatus as StrategyApprovalStatus
from app.db.models.retention_strategy import (
    RetentionStrategyStatus,
)


class AttritionAssessRequest(BaseModel):
    """Request payload to run a deterministic attrition risk assessment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    employee_id: uuid.UUID
    manager_satisfaction_score: Optional[Decimal] = Field(
        default=None,
        ge=Decimal("0.0"),
        le=Decimal("5.0"),
    )
    overtime_hours: Optional[Decimal] = Field(
        default=None,
        ge=Decimal("0.0"),
        le=Decimal("200.0"),
    )
    notes: Optional[str] = Field(
        default=None,
        max_length=2000,
        repr=False,
    )
    generate_strategy: bool = False
    force_regenerate: bool = False


class RetentionGenerateRequest(BaseModel):
    """Request payload to generate or refresh a 1:1 retention strategy."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    notes: Optional[str] = Field(
        default=None,
        max_length=2000,
        repr=False,
    )
    force_regenerate: bool = False


class AttritionApprovalRequest(BaseModel):
    """Request payload for human-in-the-loop assessment approval."""

    model_config = ConfigDict(extra="forbid")

    approval_status: ApprovalStatus


class RetentionStrategyStatusRequest(BaseModel):
    """Request payload for retention strategy lifecycle and approval updates."""

    model_config = ConfigDict(extra="forbid")

    status: Optional[RetentionStrategyStatus] = None
    approval_status: Optional[StrategyApprovalStatus] = None


class RetentionStrategyResponse(BaseModel):
    """Serialized retention strategy response (repr=False on narrative fields)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    employee_id: uuid.UUID
    recommendations: Dict[str, Any] = Field(repr=False)
    action_plan: Optional[str] = Field(default=None, repr=False)
    status: RetentionStrategyStatus
    version_number: Optional[int] = None
    previous_version_id: Optional[uuid.UUID] = None
    human_review_required: bool
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    approval_status: StrategyApprovalStatus
    created_at: datetime
    updated_at: datetime


class AttritionAssessmentResponse(BaseModel):
    """Serialized attrition assessment response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    risk_score: Decimal
    risk_level: RiskLevel
    risk_factors: Optional[Dict[str, Any]] = Field(default=None, repr=False)
    stay_interview_questions: Optional[Dict[str, Any]] = Field(default=None, repr=False)
    manager_satisfaction_score: Optional[Decimal] = None
    overtime_hours: Optional[Decimal] = None
    is_active_assessment: bool
    human_review_required: bool
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    approval_status: ApprovalStatus
    ai_execution_mode: str = "LOCAL"
    retention_strategy: Optional[RetentionStrategyResponse] = None
    created_at: datetime
    updated_at: datetime


class AttritionListResponse(BaseModel):
    """Paginated attrition assessment list response."""

    items: List[AttritionAssessmentResponse]
    total: int
    skip: int
    limit: int


class AttritionDeleteResponse(BaseModel):
    """Strict soft-delete confirmation payload."""

    model_config = ConfigDict(extra="forbid")

    deleted_id: uuid.UUID
    deleted: bool = True
