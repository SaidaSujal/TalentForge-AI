"""
TalentForge AI — Onboarding Plans & Tasks API Routes (Subphase 5.4)
=====================================================================
Thin presentation layer exposing tenant-scoped Onboarding management:
- POST   /api/v1/onboarding/generate
- GET    /api/v1/onboarding
- GET    /api/v1/onboarding/{plan_id}
- GET    /api/v1/onboarding/{plan_id}/export-pdf
- PATCH  /api/v1/onboarding/{plan_id}/status
- DELETE /api/v1/onboarding/{plan_id}
- POST   /api/v1/onboarding/{plan_id}/tasks
- PATCH  /api/v1/onboarding/{plan_id}/tasks/{task_id}
- DELETE /api/v1/onboarding/{plan_id}/tasks/{task_id}
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import ai_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.onboarding_plan import OnboardingStatus
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.onboarding import (
    OnboardingGenerateRequest,
    OnboardingPlanDeleteResponse,
    OnboardingPlanListResponse,
    OnboardingPlanResponse,
    OnboardingPlanStatusUpdateRequest,
    OnboardingTaskCreateRequest,
    OnboardingTaskResponse,
    OnboardingTaskUpdateRequest,
)
from app.services.onboarding import OnboardingService, get_onboarding_service

router = APIRouter(tags=["Onboarding"])


@router.post(
    "/generate",
    response_model=SuccessResponse[OnboardingPlanResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate an advisory onboarding plan",
)
@limiter.limit(ai_limit)
async def generate_onboarding_plan(
    request: Request,
    response: Response,
    body: OnboardingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingPlanResponse]:
    """Generate an advisory onboarding plan and checklist tasks for an employee."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    plan = await service.generate_plan(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=plan, message="Onboarding plan generated")


@router.get(
    "",
    response_model=SuccessResponse[OnboardingPlanListResponse],
    summary="List tenant onboarding plans",
)
@limiter.limit(public_limit)
async def list_onboarding_plans(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status_filter: Optional[OnboardingStatus] = Query(None, alias="status"),
    employee_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingPlanListResponse]:
    """List active onboarding plans for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    items, total = await service.list_plans(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        status=status_filter,
        employee_id=employee_id,
    )
    return SuccessResponse(
        data=OnboardingPlanListResponse(
            items=items, total=total, skip=skip, limit=limit
        ),
        message="Onboarding plans retrieved",
    )


@router.get(
    "/{plan_id}",
    response_model=SuccessResponse[OnboardingPlanResponse],
    summary="Get a single onboarding plan",
)
@limiter.limit(public_limit)
async def get_onboarding_plan(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingPlanResponse]:
    """Retrieve an active onboarding plan and its tasks for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    plan = await service.get_plan(db=db, company_id=company_id, plan_id=plan_id)
    return SuccessResponse(data=plan, message="Onboarding plan retrieved")


@router.get(
    "/{plan_id}/export-pdf",
    summary="Export onboarding plan as PDF",
)
@limiter.limit(public_limit)
async def export_onboarding_plan_pdf(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> Response:
    """Download an in-memory PDF summary of the tenant's onboarding plan."""
    company_id = uuid.UUID(str(current_user.company_id))
    pdf_bytes, filename = await service.export_plan_pdf(
        db=db, company_id=company_id, plan_id=plan_id
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch(
    "/{plan_id}/status",
    response_model=SuccessResponse[OnboardingPlanResponse],
    summary="Update onboarding plan status",
)
@limiter.limit(public_limit)
async def update_onboarding_plan_status(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    body: OnboardingPlanStatusUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingPlanResponse]:
    """Apply a point-in-time status update on an active onboarding plan."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    plan = await service.update_plan_status(
        db=db,
        company_id=company_id,
        plan_id=plan_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=plan, message="Onboarding plan status updated")


@router.delete(
    "/{plan_id}",
    response_model=SuccessResponse[OnboardingPlanDeleteResponse],
    summary="Soft-delete an onboarding plan",
)
@limiter.limit(public_limit)
async def delete_onboarding_plan(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingPlanDeleteResponse]:
    """Soft-delete an onboarding plan and its child tasks."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    deleted = await service.delete_plan(
        db=db, company_id=company_id, plan_id=plan_id, user_id=user_id
    )
    return SuccessResponse(
        data=OnboardingPlanDeleteResponse(deleted=deleted, plan_id=plan_id),
        message="Onboarding plan deleted",
    )


@router.post(
    "/{plan_id}/tasks",
    response_model=SuccessResponse[OnboardingTaskResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add a task to an onboarding plan",
)
@limiter.limit(public_limit)
async def add_onboarding_task(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    body: OnboardingTaskCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingTaskResponse]:
    """Add a checklist task and recalculate plan progress."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    task = await service.add_task(
        db=db,
        company_id=company_id,
        plan_id=plan_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=task, message="Onboarding task added")


@router.patch(
    "/{plan_id}/tasks/{task_id}",
    response_model=SuccessResponse[OnboardingTaskResponse],
    summary="Update or reopen an onboarding task",
)
@limiter.limit(public_limit)
async def update_onboarding_task(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    task_id: uuid.UUID,
    body: OnboardingTaskUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingTaskResponse]:
    """Update or reopen a checklist task and recalculate plan progress."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    task = await service.update_task(
        db=db,
        company_id=company_id,
        plan_id=plan_id,
        task_id=task_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=task, message="Onboarding task updated")


@router.delete(
    "/{plan_id}/tasks/{task_id}",
    response_model=SuccessResponse[OnboardingPlanResponse],
    summary="Soft-delete an onboarding task",
)
@limiter.limit(public_limit)
async def delete_onboarding_task(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: OnboardingService = Depends(get_onboarding_service),
) -> SuccessResponse[OnboardingPlanResponse]:
    """Soft-delete a task and return updated plan progress."""
    company_id = uuid.UUID(str(current_user.company_id))
    plan = await service.delete_task(
        db=db, company_id=company_id, plan_id=plan_id, task_id=task_id
    )
    return SuccessResponse(data=plan, message="Onboarding task deleted")
