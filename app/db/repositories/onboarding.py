"""
TalentForge AI — Onboarding Plan & Task Repositories (Subphase 5.4)
====================================================================
Tenant-scoped async SQLAlchemy data access for OnboardingPlan and
OnboardingTask entities. Pure persistence layer — business orchestration
belongs in OnboardingService / EmployeeService.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, with_loader_criteria

from app.core.errors import ValidationFailedError
from app.db.models.onboarding_plan import OnboardingPlan, OnboardingStatus
from app.db.models.onboarding_task import OnboardingTask
from app.db.repositories.base import TenantRepository, handle_db_errors


class OnboardingPlanRepository(TenantRepository[OnboardingPlan]):
    """Tenant-scoped repository for OnboardingPlan persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {"status", "employee_id"}
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "progress_percent",
        "status",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, OnboardingPlan, company_id)

    async def get_active_by_employee(
        self, employee_id: uuid.UUID
    ) -> Optional[OnboardingPlan]:
        """Return the active (non-deleted) onboarding plan for an employee, if any."""
        stmt = select(OnboardingPlan).where(
            OnboardingPlan.company_id == self.company_id,
            OnboardingPlan.employee_id == employee_id,
            OnboardingPlan.is_deleted.is_(False),
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_with_tasks(self, plan_id: uuid.UUID) -> Optional[OnboardingPlan]:
        """
        Fetch an active onboarding plan with active child tasks preloaded.
        Uses with_loader_criteria rather than mutating plan.tasks so SQLAlchemy
        delete-orphan cascade never physically deletes soft-deleted tasks.
        """
        stmt = (
            select(OnboardingPlan)
            .options(
                selectinload(OnboardingPlan.tasks),
                with_loader_criteria(
                    OnboardingTask,
                    OnboardingTask.is_deleted.is_(False),
                    include_aliases=True,
                ),
            )
            .where(
                OnboardingPlan.id == plan_id,
                OnboardingPlan.company_id == self.company_id,
                OnboardingPlan.is_deleted.is_(False),
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_plans(
        self,
        skip: int = 0,
        limit: int = 20,
        status: Optional[OnboardingStatus] = None,
        employee_id: Optional[uuid.UUID] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[OnboardingPlan], int]:
        """Return paginated active onboarding plans for the tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            OnboardingPlan.company_id == self.company_id,
            OnboardingPlan.is_deleted.is_(False),
        ]
        if status is not None:
            filters.append(OnboardingPlan.status == status)
        if employee_id is not None:
            filters.append(OnboardingPlan.employee_id == employee_id)

        count_stmt = select(func.count(OnboardingPlan.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(OnboardingPlan, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(OnboardingPlan)
            .where(*filters)
            .order_by(order_expr, OnboardingPlan.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def delete(self, id: uuid.UUID) -> bool:
        """Soft-delete an onboarding plan and its child tasks for the tenant."""
        plan = await self.get(id)
        if not plan:
            return False

        async with handle_db_errors():
            await self.db.execute(
                update(OnboardingTask)
                .where(
                    OnboardingTask.company_id == self.company_id,
                    OnboardingTask.plan_id == plan.id,
                    OnboardingTask.is_deleted.is_(False),
                )
                .values(is_deleted=True)
            )
            await self.db.execute(
                update(OnboardingPlan)
                .where(
                    OnboardingPlan.company_id == self.company_id,
                    OnboardingPlan.id == plan.id,
                )
                .values(is_deleted=True)
            )
            await self.db.flush()
            return True


class OnboardingTaskRepository(TenantRepository[OnboardingTask]):
    """Tenant-scoped repository for OnboardingTask persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {"plan_id", "status", "category"}
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "due_date",
        "status",
        "category",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, OnboardingTask, company_id)

    async def list_by_plan(self, plan_id: uuid.UUID) -> List[OnboardingTask]:
        """Return active onboarding tasks for a plan in deterministic order."""
        stmt = (
            select(OnboardingTask)
            .where(
                OnboardingTask.company_id == self.company_id,
                OnboardingTask.plan_id == plan_id,
                OnboardingTask.is_deleted.is_(False),
            )
            .order_by(OnboardingTask.created_at.asc(), OnboardingTask.id.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_for_plan(
        self, plan_id: uuid.UUID, task_id: uuid.UUID
    ) -> Optional[OnboardingTask]:
        """Fetch an active task verifying both tenant and parent plan ownership."""
        stmt = select(OnboardingTask).where(
            OnboardingTask.id == task_id,
            OnboardingTask.plan_id == plan_id,
            OnboardingTask.company_id == self.company_id,
            OnboardingTask.is_deleted.is_(False),
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def bulk_create_tasks(
        self, plan_id: uuid.UUID, tasks_data: Sequence[Dict[str, Any]]
    ) -> List[OnboardingTask]:
        """Persist a batch of onboarding tasks for a plan within caller transaction."""
        if not tasks_data:
            return []
        async with handle_db_errors():
            created: List[OnboardingTask] = []
            for item in tasks_data:
                task = OnboardingTask(
                    company_id=self.company_id,
                    plan_id=plan_id,
                    **item,
                )
                self.db.add(task)
                created.append(task)
            await self.db.flush()
            for task in created:
                await self.db.refresh(task)
            return created

    async def delete(self, id: uuid.UUID) -> bool:
        """Soft-delete a single onboarding task scoped to the tenant."""
        task = await self.get(id)
        if not task:
            return False
        async with handle_db_errors():
            await self.db.execute(
                update(OnboardingTask)
                .where(
                    OnboardingTask.company_id == self.company_id,
                    OnboardingTask.id == task.id,
                )
                .values(is_deleted=True)
            )
            await self.db.flush()
            return True
