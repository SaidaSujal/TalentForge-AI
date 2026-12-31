"""
TalentForge AI — Employee Management Pydantic v2 Schemas (Subphase 5.4)
=======================================================================
Strict request/response DTOs for Employee Management.
Security invariant: Employee.salary is NEVER accepted, loaded, or serialized.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.employee import EmployeeStatus, ExperienceLevel, WorkMode

_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not _EMAIL_REGEX.match(cleaned):
        raise ValueError("Invalid corporate email format.")
    return cleaned


def _clean_skills_list(value: List[str]) -> List[str]:
    cleaned: List[str] = []
    seen: set[str] = set()
    for raw in value:
        if not isinstance(raw, str):
            continue
        item = raw.strip()
        if not item:
            continue
        if len(item) > 60:
            raise ValueError("Each skill must be 60 characters or fewer.")
        key = item.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(item)
    return cleaned


class EmployeeCreateRequest(BaseModel):
    """Strict input payload for creating a tenant employee record."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=5, max_length=255, repr=False)
    phone: Optional[str] = Field(None, max_length=50, repr=False)
    department: str = Field(..., min_length=1, max_length=100)
    role: str = Field(..., min_length=1, max_length=100)
    manager_id: Optional[uuid.UUID] = None
    status: EmployeeStatus = EmployeeStatus.ONBOARDING
    role_enum: Optional[str] = Field(None, max_length=50)
    hire_date: Optional[date] = None
    work_mode: Optional[WorkMode] = None
    experience_level: Optional[ExperienceLevel] = None
    current_skills: List[str] = Field(default_factory=list, max_length=30)
    target_role: Optional[str] = Field(None, max_length=100)

    @field_validator("email")
    @classmethod
    def _validate_email_field(cls, value: str) -> str:
        return _validate_email(value)

    @field_validator("current_skills")
    @classmethod
    def _validate_skills(cls, value: List[str]) -> List[str]:
        return _clean_skills_list(value)


class EmployeeUpdateRequest(BaseModel):
    """Strict partial-update payload for an existing tenant employee record."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[str] = Field(None, min_length=5, max_length=255, repr=False)
    phone: Optional[str] = Field(None, max_length=50, repr=False)
    department: Optional[str] = Field(None, min_length=1, max_length=100)
    role: Optional[str] = Field(None, min_length=1, max_length=100)
    manager_id: Optional[uuid.UUID] = None
    status: Optional[EmployeeStatus] = None
    role_enum: Optional[str] = Field(None, max_length=50)
    hire_date: Optional[date] = None
    work_mode: Optional[WorkMode] = None
    experience_level: Optional[ExperienceLevel] = None
    current_skills: Optional[List[str]] = Field(None, max_length=30)
    target_role: Optional[str] = Field(None, max_length=100)

    @field_validator("email")
    @classmethod
    def _validate_email_field(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _validate_email(value)

    @field_validator("current_skills")
    @classmethod
    def _validate_skills(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        return _clean_skills_list(value)


class EmployeeResponse(BaseModel):
    """Public employee representation (excludes deferred salary and company_id)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: str
    last_name: str
    email: str = Field(..., repr=False)
    phone: Optional[str] = Field(default=None, repr=False)
    department: str
    role: str
    manager_id: Optional[uuid.UUID] = None
    status: EmployeeStatus
    role_enum: Optional[str] = None
    hire_date: Optional[date] = None
    work_mode: Optional[WorkMode] = None
    experience_level: Optional[ExperienceLevel] = None
    current_skills: List[str] = Field(default_factory=list)
    target_role: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class EmployeeListResponse(BaseModel):
    """Paginated employee listing response."""

    items: List[EmployeeResponse]
    total: int
    skip: int
    limit: int


class EmployeeDeleteResponse(BaseModel):
    """Strict response confirming employee soft-deletion."""

    model_config = ConfigDict(extra="forbid")

    deleted: bool
    employee_id: uuid.UUID
