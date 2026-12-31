"""
TalentForge AI — Employee Onboarding Pydantic v2 Schemas (Subphase 5.4)
========================================================================
Strict request/response DTOs for onboarding plan generation, status overrides,
task lifecycle management, and soft-deletion.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.employee import ExperienceLevel, WorkMode
from app.db.models.onboarding_plan import OnboardingStatus
from app.db.models.onboarding_task import OnboardingTaskCategory, TaskStatus


class OnboardingGenerateRequest(BaseModel):
    """Strict input payload for generating a tenant onboarding plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    employee_id: uuid.UUID
    role: Optional[str] = Field(None, min_length=2, max_length=100)
    department: Optional[str] = Field(None, min_length=2, max_length=100)
    manager: Optional[str] = Field(None, min_length=2, max_length=100)
    start_date: Optional[date] = None
    work_mode: Optional[WorkMode] = None
    experience_level: Optional[ExperienceLevel] = None
    replace_existing: bool = False
    force_regenerate: bool = False


class OnboardingPlanStatusUpdateRequest(BaseModel):
    """Strict input payload for manual point-in-time onboarding status updates."""

    model_config = ConfigDict(extra="forbid")

    status: OnboardingStatus


class OnboardingTaskCreateRequest(BaseModel):
    """Strict input payload for adding a task to an onboarding plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    category: OnboardingTaskCategory = OnboardingTaskCategory.TASK
    due_date: Optional[date] = None


class OnboardingTaskUpdateRequest(BaseModel):
    """Strict input payload for updating or reopening an onboarding task."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[OnboardingTaskCategory] = None
    status: Optional[TaskStatus] = None
    due_date: Optional[date] = None


class OnboardingTaskResponse(BaseModel):
    """Public representation of an onboarding checklist task."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_id: uuid.UUID
    title: str
    description: Optional[str] = None
    category: OnboardingTaskCategory
    status: TaskStatus
    due_date: Optional[date] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class OnboardingPlanResponse(BaseModel):
    """Public representation of an advisory onboarding plan and its tasks."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: Optional[str] = None
    status: OnboardingStatus
    progress_percent: Decimal = Field(..., ge=Decimal("0.00"), le=Decimal("100.00"))
    welcome_email_text: Optional[str] = Field(None, repr=False)
    team_announcement_text: Optional[str] = Field(None, repr=False)
    plan_data_json: Dict[str, Any] = Field(default_factory=dict)
    tasks: List[OnboardingTaskResponse] = Field(default_factory=list)
    execution_mode: str = "AI"
    human_review_required: bool = True
    created_at: datetime
    updated_at: datetime


class OnboardingPlanListResponse(BaseModel):
    """Paginated onboarding plan listing response."""

    items: List[OnboardingPlanResponse]
    total: int
    skip: int
    limit: int


class OnboardingPlanDeleteResponse(BaseModel):
    """Strict response confirming onboarding plan soft-deletion."""

    model_config = ConfigDict(extra="forbid")

    deleted: bool
    plan_id: uuid.UUID
