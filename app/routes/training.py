"""
TalentForge AI — Learning & Training API Routes (Subphase 5.7)
================================================================
Thin presentation layer exposing tenant-scoped LearningPlan and TrainingRecord
workflows under /api/v1/training:
- POST   /api/v1/training/plans
- POST   /api/v1/training/plans/{plan_id}/revise
- GET    /api/v1/training/plans
- GET    /api/v1/training/plans/{plan_id}
- GET    /api/v1/training/plans/{plan_id}/versions
- PATCH  /api/v1/training/plans/{plan_id}/approval
- DELETE /api/v1/training/plans/{plan_id}
- POST   /api/v1/training/records
- GET    /api/v1/training/records
- PATCH  /api/v1/training/records/{record_id}
- DELETE /api/v1/training/records/{record_id}
"""

from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import ai_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.learning_plan import ApprovalStatus
from app.db.models.training_record import TrainingStatus
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.learning import (
    LearningPlanApprovalRequest,
    LearningPlanCreateRequest,
    LearningPlanDeleteResponse,
    LearningPlanListResponse,
    LearningPlanResponse,
    LearningPlanReviseRequest,
    TrainingRecordCreateRequest,
    TrainingRecordDeleteResponse,
    TrainingRecordListResponse,
    TrainingRecordResponse,
    TrainingRecordUpdateRequest,
)
from app.services.learning import LearningService, get_learning_service

router = APIRouter(tags=["Training"])


@router.post(
    "/plans",
    response_model=SuccessResponse[LearningPlanResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create advisory learning plan and skill-gap analysis",
)
@limiter.limit(ai_limit)
async def create_learning_plan(
    request: Request,
    response: Response,
    body: LearningPlanCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[LearningPlanResponse]:
    """Create version 1 of an advisory learning plan."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.create_learning_plan(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Learning plan created")


@router.post(
    "/plans/{plan_id}/revise",
    response_model=SuccessResponse[LearningPlanResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create linear revision of an existing learning plan",
)
@limiter.limit(ai_limit)
async def revise_learning_plan(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    body: LearningPlanReviseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[LearningPlanResponse]:
    """Create the next linear revision linked via previous_version_id."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.revise_learning_plan(
        db=db, company_id=company_id, plan_id=plan_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Learning plan revised")


@router.get(
    "/plans",
    response_model=SuccessResponse[LearningPlanListResponse],
    summary="List tenant learning plans",
)
@limiter.limit(public_limit)
async def list_learning_plans(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    employee_id: Optional[uuid.UUID] = Query(None),
    approval_status: Optional[ApprovalStatus] = Query(None),
    target_role: Optional[str] = Query(None, max_length=150),
    sort_by: str = Query("created_at"),
    descending: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[LearningPlanListResponse]:
    """List tenant-scoped learning plans."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.list_learning_plans(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        employee_id=employee_id,
        approval_status=approval_status,
        target_role=target_role,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(data=result)


@router.get(
    "/plans/{plan_id}",
    response_model=SuccessResponse[LearningPlanResponse],
    summary="Get a single learning plan",
)
@limiter.limit(public_limit)
async def get_learning_plan(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[LearningPlanResponse]:
    """Get a tenant-scoped learning plan by ID."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.get_learning_plan(
        db=db, company_id=company_id, plan_id=plan_id
    )
    return SuccessResponse(data=result)


@router.get(
    "/plans/{plan_id}/versions",
    response_model=SuccessResponse[List[LearningPlanResponse]],
    summary="Get linear version history for a learning plan",
)
@limiter.limit(public_limit)
async def get_plan_versions(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[List[LearningPlanResponse]]:
    """Return ordered revision history for a learning plan."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.get_plan_versions(
        db=db, company_id=company_id, plan_id=plan_id
    )
    return SuccessResponse(data=result)


@router.patch(
    "/plans/{plan_id}/approval",
    response_model=SuccessResponse[LearningPlanResponse],
    summary="Approve or reject an advisory learning plan",
)
@limiter.limit(public_limit)
async def review_learning_plan(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    body: LearningPlanApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[LearningPlanResponse]:
    """Record human-in-the-loop approval or rejection."""
    company_id = uuid.UUID(str(current_user.company_id))
    reviewer_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.review_learning_plan(
        db=db,
        company_id=company_id,
        plan_id=plan_id,
        payload=body,
        reviewer_id=reviewer_id,
    )
    return SuccessResponse(data=result, message="Learning plan review recorded")


@router.delete(
    "/plans/{plan_id}",
    response_model=SuccessResponse[LearningPlanDeleteResponse],
    summary="Soft-delete a learning plan",
)
@limiter.limit(public_limit)
async def delete_learning_plan(
    request: Request,
    response: Response,
    plan_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[LearningPlanDeleteResponse]:
    """Soft-delete a tenant-scoped learning plan."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.delete_learning_plan(
        db=db, company_id=company_id, plan_id=plan_id, user_id=user_id
    )
    return SuccessResponse(data=result, message="Learning plan deleted")


@router.post(
    "/records",
    response_model=SuccessResponse[TrainingRecordResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Enroll employee in a training course",
)
@limiter.limit(public_limit)
async def create_training_record(
    request: Request,
    response: Response,
    body: TrainingRecordCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[TrainingRecordResponse]:
    """Create a tenant-scoped training enrollment record."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.create_training_record(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Training record created")


@router.get(
    "/records",
    response_model=SuccessResponse[TrainingRecordListResponse],
    summary="List tenant training records",
)
@limiter.limit(public_limit)
async def list_training_records(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    employee_id: Optional[uuid.UUID] = Query(None),
    plan_id: Optional[uuid.UUID] = Query(None),
    record_status: Optional[TrainingStatus] = Query(None, alias="status"),
    skill_targeted: Optional[str] = Query(None, max_length=100),
    sort_by: str = Query("created_at"),
    descending: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[TrainingRecordListResponse]:
    """List tenant-scoped training records."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.list_training_records(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        employee_id=employee_id,
        plan_id=plan_id,
        status=record_status,
        skill_targeted=skill_targeted,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(data=result)


@router.patch(
    "/records/{record_id}",
    response_model=SuccessResponse[TrainingRecordResponse],
    summary="Update training progress, status, or certificate",
)
@limiter.limit(public_limit)
async def update_training_record(
    request: Request,
    response: Response,
    record_id: uuid.UUID,
    body: TrainingRecordUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[TrainingRecordResponse]:
    """Update training progress and status with lifecycle validation."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.update_training_record(
        db=db, company_id=company_id, record_id=record_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Training record updated")


@router.delete(
    "/records/{record_id}",
    response_model=SuccessResponse[TrainingRecordDeleteResponse],
    summary="Soft-delete a training record",
)
@limiter.limit(public_limit)
async def delete_training_record(
    request: Request,
    response: Response,
    record_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: LearningService = Depends(get_learning_service),
) -> SuccessResponse[TrainingRecordDeleteResponse]:
    """Soft-delete a tenant-scoped training record."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.delete_training_record(
        db=db, company_id=company_id, record_id=record_id, user_id=user_id
    )
    return SuccessResponse(data=result, message="Training record deleted")
