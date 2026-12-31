"""
TalentForge AI — Learning & Training Repositories (Subphase 5.7)
================================================================
Pure asynchronous SQLAlchemy persistence for LearningPlan and TrainingRecord.
Enforces tenant isolation, allowlisted sorting/filtering, linear version
chain traversal, row locking for concurrent revisions, and soft deletion.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import List, Optional, Set, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailedError
from app.db.models.learning_plan import ApprovalStatus, LearningPlan
from app.db.models.training_record import TrainingRecord, TrainingStatus
from app.db.repositories.base import TenantRepository, handle_db_errors


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards for safe parameterized ILIKE queries."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class LearningPlanRepository(TenantRepository[LearningPlan]):
    """Tenant-scoped repository for LearningPlan persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "employee_id",
        "approval_status",
        "target_role",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "readiness_score",
        "version_number",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, LearningPlan, company_id)

    async def get_for_update(self, plan_id: uuid.UUID) -> Optional[LearningPlan]:
        """Fetch an active learning plan with a row-level FOR UPDATE lock."""
        stmt = (
            select(LearningPlan)
            .where(
                LearningPlan.id == plan_id,
                LearningPlan.company_id == self.company_id,
                LearningPlan.is_deleted.is_(False),
            )
            .with_for_update()
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def has_active_child_revision(self, parent_id: uuid.UUID) -> bool:
        """Return True if an active child revision already references parent_id."""
        stmt = select(func.count(LearningPlan.id)).where(
            LearningPlan.company_id == self.company_id,
            LearningPlan.previous_version_id == parent_id,
            LearningPlan.is_deleted.is_(False),
        )
        count = int((await self.db.execute(stmt)).scalar() or 0)
        return count > 0

    async def list_plans(
        self,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        approval_status: Optional[ApprovalStatus] = None,
        target_role: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[LearningPlan], int]:
        """Return paginated active learning plans for the tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            LearningPlan.company_id == self.company_id,
            LearningPlan.is_deleted.is_(False),
        ]
        if employee_id is not None:
            filters.append(LearningPlan.employee_id == employee_id)
        if approval_status is not None:
            filters.append(LearningPlan.approval_status == approval_status)
        if target_role and target_role.strip():
            escaped = _escape_like(target_role.strip())
            filters.append(LearningPlan.target_role.ilike(f"%{escaped}%", escape="\\"))

        count_stmt = select(func.count(LearningPlan.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(LearningPlan, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(LearningPlan)
            .where(*filters)
            .order_by(order_expr, LearningPlan.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def get_version_chain(self, plan_id: uuid.UUID) -> List[LearningPlan]:
        """Traverse ancestor and descendant versions of a learning plan (tenant-scoped)."""
        anchor = await self.get(plan_id)
        if anchor is None:
            return []

        chain: List[LearningPlan] = [anchor]
        seen: Set[uuid.UUID] = {anchor.id}

        curr_prev_id = anchor.previous_version_id
        while curr_prev_id is not None and curr_prev_id not in seen:
            prev_obj = await self.get(curr_prev_id)
            if prev_obj is None:
                break
            seen.add(prev_obj.id)
            chain.append(prev_obj)
            curr_prev_id = prev_obj.previous_version_id

        chain.reverse()

        curr_id = anchor.id
        while True:
            stmt = (
                select(LearningPlan)
                .where(
                    LearningPlan.company_id == self.company_id,
                    LearningPlan.previous_version_id == curr_id,
                    LearningPlan.is_deleted.is_(False),
                )
                .order_by(LearningPlan.version_number.asc(), LearningPlan.id.asc())
                .limit(1)
            )
            child = (await self.db.execute(stmt)).scalar_one_or_none()
            if child is None or child.id in seen:
                break
            seen.add(child.id)
            chain.append(child)
            curr_id = child.id

        return chain

    async def delete(self, id: uuid.UUID) -> bool:
        """Soft-delete a learning plan via SQL UPDATE without triggering ORM cascades."""
        async with handle_db_errors():
            stmt = (
                update(LearningPlan)
                .where(
                    LearningPlan.id == id,
                    LearningPlan.company_id == self.company_id,
                    LearningPlan.is_deleted.is_(False),
                )
                .values(is_deleted=True)
            )
            result = await self.db.execute(stmt)
            await self.db.flush()
            return (result.rowcount or 0) > 0


class TrainingRecordRepository(TenantRepository[TrainingRecord]):
    """Tenant-scoped repository for TrainingRecord persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "employee_id",
        "plan_id",
        "status",
        "skill_targeted",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "progress_percent",
        "started_at",
        "completed_at",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, TrainingRecord, company_id)

    async def list_records(
        self,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        plan_id: Optional[uuid.UUID] = None,
        status: Optional[TrainingStatus] = None,
        skill_targeted: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[TrainingRecord], int]:
        """Return paginated active training records for the tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            TrainingRecord.company_id == self.company_id,
            TrainingRecord.is_deleted.is_(False),
        ]
        if employee_id is not None:
            filters.append(TrainingRecord.employee_id == employee_id)
        if plan_id is not None:
            filters.append(TrainingRecord.plan_id == plan_id)
        if status is not None:
            filters.append(TrainingRecord.status == status)
        if skill_targeted and skill_targeted.strip():
            escaped = _escape_like(skill_targeted.strip())
            filters.append(
                TrainingRecord.skill_targeted.ilike(f"%{escaped}%", escape="\\")
            )

        count_stmt = select(func.count(TrainingRecord.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(TrainingRecord, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(TrainingRecord)
            .where(*filters)
            .order_by(order_expr, TrainingRecord.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def compute_plan_progress_stats(
        self, plan_id: uuid.UUID
    ) -> Tuple[int, int, Decimal]:
        """Return (total_records, completed_records, average_progress_percent) for a plan."""
        stmt = select(
            func.count(TrainingRecord.id),
            func.count(TrainingRecord.id).filter(
                TrainingRecord.status == TrainingStatus.COMPLETED
            ),
            func.coalesce(func.avg(TrainingRecord.progress_percent), 0),
        ).where(
            TrainingRecord.company_id == self.company_id,
            TrainingRecord.plan_id == plan_id,
            TrainingRecord.is_deleted.is_(False),
        )
        row = (await self.db.execute(stmt)).one()
        total = int(row[0] or 0)
        completed = int(row[1] or 0)
        avg_progress = Decimal(str(row[2] or "0.00")).quantize(Decimal("0.01"))
        return total, completed, avg_progress

    async def delete(self, id: uuid.UUID) -> bool:
        """Soft-delete a training record via SQL UPDATE."""
        async with handle_db_errors():
            stmt = (
                update(TrainingRecord)
                .where(
                    TrainingRecord.id == id,
                    TrainingRecord.company_id == self.company_id,
                    TrainingRecord.is_deleted.is_(False),
                )
                .values(is_deleted=True)
            )
            result = await self.db.execute(stmt)
            await self.db.flush()
            return (result.rowcount or 0) > 0
