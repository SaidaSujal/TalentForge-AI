"""
TalentForge AI — Performance Review Repository (Subphase 5.5)
=================================================================
Pure asynchronous SQLAlchemy persistence for PerformanceReview entities.
Enforces tenant isolation, allowlisted sorting/filtering, linear version
chain traversal, row locking for concurrent revisions, and soft deletion.
"""

from __future__ import annotations

import uuid
from typing import List, Optional, Set, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailedError
from app.db.models.performance_review import (
    ApprovalStatus,
    PerformanceReview,
    ReviewStatus,
)
from app.db.repositories.base import TenantRepository, handle_db_errors


class PerformanceReviewRepository(TenantRepository[PerformanceReview]):
    """Tenant-scoped repository for PerformanceReview persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "employee_id",
        "manager_id",
        "status",
        "approval_status",
        "review_period",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "version_number",
        "goals_achieved",
        "attendance_percent",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, PerformanceReview, company_id)

    async def get_for_update(self, review_id: uuid.UUID) -> Optional[PerformanceReview]:
        """Fetch an active review with a row-level FOR UPDATE lock for revisioning."""
        stmt = (
            select(PerformanceReview)
            .where(
                PerformanceReview.id == review_id,
                PerformanceReview.company_id == self.company_id,
                PerformanceReview.is_deleted.is_(False),
            )
            .with_for_update()
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def has_active_child_revision(self, parent_id: uuid.UUID) -> bool:
        """Return True if an active child revision already references parent_id."""
        stmt = select(func.count(PerformanceReview.id)).where(
            PerformanceReview.company_id == self.company_id,
            PerformanceReview.previous_version_id == parent_id,
            PerformanceReview.is_deleted.is_(False),
        )
        count = int((await self.db.execute(stmt)).scalar() or 0)
        return count > 0

    async def list_reviews(
        self,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        manager_id: Optional[uuid.UUID] = None,
        status: Optional[ReviewStatus] = None,
        approval_status: Optional[ApprovalStatus] = None,
        review_period: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[PerformanceReview], int]:
        """Return paginated active performance reviews for the tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            PerformanceReview.company_id == self.company_id,
            PerformanceReview.is_deleted.is_(False),
        ]
        if employee_id is not None:
            filters.append(PerformanceReview.employee_id == employee_id)
        if manager_id is not None:
            filters.append(PerformanceReview.manager_id == manager_id)
        if status is not None:
            filters.append(PerformanceReview.status == status)
        if approval_status is not None:
            filters.append(PerformanceReview.approval_status == approval_status)
        if review_period and review_period.strip():
            escaped = (
                review_period.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            filters.append(
                PerformanceReview.review_period.ilike(f"%{escaped}%", escape="\\")
            )

        count_stmt = select(func.count(PerformanceReview.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(PerformanceReview, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(PerformanceReview)
            .where(*filters)
            .order_by(order_expr, PerformanceReview.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def get_employee_goal_history(
        self,
        employee_id: uuid.UUID,
        exclude_review_period: Optional[str] = None,
        limit: int = 20,
    ) -> List[Tuple[int, int]]:
        """Fetch historical (goals_achieved, total_goals) pairs from prior cycles."""
        filters = [
            PerformanceReview.company_id == self.company_id,
            PerformanceReview.employee_id == employee_id,
            PerformanceReview.is_deleted.is_(False),
        ]
        if exclude_review_period:
            filters.append(PerformanceReview.review_period != exclude_review_period)
        stmt = (
            select(
                PerformanceReview.goals_achieved,
                PerformanceReview.total_goals,
            )
            .where(*filters)
            .order_by(PerformanceReview.created_at.desc())
            .limit(min(max(limit, 1), 50))
        )
        rows = (await self.db.execute(stmt)).all()
        return [(int(r[0]), int(r[1])) for r in rows]

    async def get_version_chain(
        self, review_id: uuid.UUID, max_depth: int = 50
    ) -> List[PerformanceReview]:
        """
        Traverse linear version history (ancestors + descendants) within the
        tenant with cycle protection and deterministic ordering.
        """
        anchor = await self.get(review_id)
        if not anchor:
            return []

        visited: Set[uuid.UUID] = {anchor.id}
        chain: List[PerformanceReview] = [anchor]

        # Walk backward via previous_version_id
        current = anchor
        for _ in range(max_depth):
            prev_id = current.previous_version_id
            if prev_id is None or prev_id in visited:
                break
            prev_row = await self.get(prev_id)
            if prev_row is None:
                break
            visited.add(prev_row.id)
            chain.append(prev_row)
            current = prev_row

        # Walk forward via previous_version_id == current.id
        current = anchor
        for _ in range(max_depth):
            stmt = (
                select(PerformanceReview)
                .where(
                    PerformanceReview.company_id == self.company_id,
                    PerformanceReview.previous_version_id == current.id,
                    PerformanceReview.is_deleted.is_(False),
                )
                .order_by(PerformanceReview.created_at.asc())
                .limit(1)
            )
            child = (await self.db.execute(stmt)).scalar_one_or_none()
            if child is None or child.id in visited:
                break
            visited.add(child.id)
            chain.append(child)
            current = child

        chain.sort(
            key=lambda r: (
                int(r.version_number or 1),
                r.created_at,
                str(r.id),
            )
        )
        return chain

    async def delete(self, id: uuid.UUID) -> bool:
        """Logical soft-deletion of a performance review scoped to the tenant."""
        review = await self.get(id)
        if not review:
            return False
        async with handle_db_errors():
            await self.db.execute(
                update(PerformanceReview)
                .where(
                    PerformanceReview.company_id == self.company_id,
                    PerformanceReview.id == review.id,
                )
                .values(is_deleted=True)
            )
            await self.db.flush()
            return True
