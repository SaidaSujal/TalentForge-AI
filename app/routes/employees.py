"""
TalentForge AI — Employee Management API Routes (Subphase 5.4)
================================================================
Thin presentation layer exposing tenant-scoped Employee CRUD:
- POST   /api/v1/employees              - Create employee
- GET    /api/v1/employees              - List tenant employees (paginated)
- GET    /api/v1/employees/{id}         - Get single employee
- PATCH  /api/v1/employees/{id}         - Update employee
- DELETE /api/v1/employees/{id}         - Soft-delete employee (+ active plan)
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.employee import EmployeeStatus, ExperienceLevel, WorkMode
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.employee import (
    EmployeeCreateRequest,
    EmployeeDeleteResponse,
    EmployeeListResponse,
    EmployeeResponse,
    EmployeeUpdateRequest,
)
from app.services.onboarding import EmployeeService, get_employee_service

router = APIRouter(tags=["Employees"])


@router.post(
    "",
    response_model=SuccessResponse[EmployeeResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a tenant employee record",
)
@limiter.limit(public_limit)
async def create_employee(
    request: Request,
    response: Response,
    body: EmployeeCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: EmployeeService = Depends(get_employee_service),
) -> SuccessResponse[EmployeeResponse]:
    """Create an employee scoped to the authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    emp = await service.create_employee(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(
        data=EmployeeResponse.model_validate(emp),
        message="Employee created",
    )


@router.get(
    "",
    response_model=SuccessResponse[EmployeeListResponse],
    summary="List tenant employees",
)
@limiter.limit(public_limit)
async def list_employees(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    department: Optional[str] = Query(None, max_length=100),
    status_filter: Optional[EmployeeStatus] = Query(None, alias="status"),
    work_mode: Optional[WorkMode] = Query(None),
    experience_level: Optional[ExperienceLevel] = Query(None),
    search: Optional[str] = Query(None, max_length=100),
    sort_by: str = Query("created_at"),
    descending: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: EmployeeService = Depends(get_employee_service),
) -> SuccessResponse[EmployeeListResponse]:
    """List active employees for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    items, total = await service.list_employees(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        department=department,
        status=status_filter,
        work_mode=work_mode,
        experience_level=experience_level,
        search=search,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(
        data=EmployeeListResponse(
            items=[EmployeeResponse.model_validate(i) for i in items],
            total=total,
            skip=skip,
            limit=limit,
        ),
        message="Employees retrieved",
    )


@router.get(
    "/{employee_id}",
    response_model=SuccessResponse[EmployeeResponse],
    summary="Get a single tenant employee",
)
@limiter.limit(public_limit)
async def get_employee(
    request: Request,
    response: Response,
    employee_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: EmployeeService = Depends(get_employee_service),
) -> SuccessResponse[EmployeeResponse]:
    """Fetch an active employee belonging to the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    emp = await service.get_employee(
        db=db, company_id=company_id, employee_id=employee_id
    )
    return SuccessResponse(
        data=EmployeeResponse.model_validate(emp),
        message="Employee retrieved",
    )


@router.patch(
    "/{employee_id}",
    response_model=SuccessResponse[EmployeeResponse],
    summary="Update a tenant employee",
)
@limiter.limit(public_limit)
async def update_employee(
    request: Request,
    response: Response,
    employee_id: uuid.UUID,
    body: EmployeeUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: EmployeeService = Depends(get_employee_service),
) -> SuccessResponse[EmployeeResponse]:
    """Update an active employee scoped to the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    emp = await service.update_employee(
        db=db,
        company_id=company_id,
        employee_id=employee_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(
        data=EmployeeResponse.model_validate(emp),
        message="Employee updated",
    )


@router.delete(
    "/{employee_id}",
    response_model=SuccessResponse[EmployeeDeleteResponse],
    summary="Soft-delete a tenant employee",
)
@limiter.limit(public_limit)
async def delete_employee(
    request: Request,
    response: Response,
    employee_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: EmployeeService = Depends(get_employee_service),
) -> SuccessResponse[EmployeeDeleteResponse]:
    """Soft-delete an active employee and any active onboarding plan."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    deleted = await service.delete_employee(
        db=db, company_id=company_id, employee_id=employee_id, user_id=user_id
    )
    return SuccessResponse(
        data=EmployeeDeleteResponse(deleted=deleted, employee_id=employee_id),
        message="Employee deleted",
    )
