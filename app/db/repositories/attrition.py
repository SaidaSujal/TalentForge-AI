"""
TalentForge AI — Attrition & Retention Repositories (Subphase 5.6)
==================================================================
Pure asynchronous SQLAlchemy persistence for AttritionAssessment and
RetentionStrategy entities. Enforces tenant isolation, allowlisted
sorting/filtering, row locking, and delete-orphan-safe soft deletion.
"""

from __future__ import annotations

import uuid
from typing import List, Optional, Set, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import ValidationFailedError
from app.db.models.attrition_assessment import (
    ApprovalStatus,
    AttritionAssessment,
    RiskLevel,
)
from app.db.models.retention_strategy import ApprovalStatus as StrategyApprovalStatus
from app.db.models.retention_strategy import (
    RetentionStrategy,
    RetentionStrategyStatus,
)
from app.db.repositories.base import TenantRepository, handle_db_errors


class AttritionRepository(TenantRepository[AttritionAssessment]):
    """Tenant-scoped repository for AttritionAssessment persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "employee_id",
        "risk_level",
        "approval_status",
        "is_active_assessment",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "risk_score",
        "risk_level",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, AttritionAssessment, company_id)

    async def get_with_strategy(
        self, assessment_id: uuid.UUID
    ) -> Optional[AttritionAssessment]:
        """Fetch an active assessment with its active retention strategy if present."""
        stmt = (
            select(AttritionAssessment)
            .options(selectinload(AttritionAssessment.retention_strategy))
            .where(
                AttritionAssessment.id == assessment_id,
                AttritionAssessment.company_id == self.company_id,
                AttritionAssessment.is_deleted.is_(False),
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_for_update(
        self, assessment_id: uuid.UUID
    ) -> Optional[AttritionAssessment]:
        """Fetch an active assessment with a row-level FOR UPDATE lock."""
        stmt = (
            select(AttritionAssessment)
            .where(
                AttritionAssessment.id == assessment_id,
                AttritionAssessment.company_id == self.company_id,
                AttritionAssessment.is_deleted.is_(False),
            )
            .with_for_update()
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def deactivate_active_for_employee(
        self,
        employee_id: uuid.UUID,
        updated_by: Optional[uuid.UUID] = None,
    ) -> int:
        """Mark prior active assessments for an employee as historical (inactive)."""
        values: dict[str, object] = {"is_active_assessment": False}
        if updated_by is not None:
            values["updated_by"] = updated_by

        stmt = (
            update(AttritionAssessment)
            .where(
                AttritionAssessment.company_id == self.company_id,
                AttritionAssessment.employee_id == employee_id,
                AttritionAssessment.is_active_assessment.is_(True),
                AttritionAssessment.is_deleted.is_(False),
            )
            .values(**values)
        )
        async with handle_db_errors():
            result = await self.db.execute(stmt)
            await self.db.flush()
            return int(result.rowcount or 0)

    async def list_assessments(
        self,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        risk_level: Optional[RiskLevel] = None,
        approval_status: Optional[ApprovalStatus] = None,
        active_only: bool = True,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[AttritionAssessment], int]:
        """Return paginated active attrition assessments for the current tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            AttritionAssessment.company_id == self.company_id,
            AttritionAssessment.is_deleted.is_(False),
        ]
        if employee_id is not None:
            filters.append(AttritionAssessment.employee_id == employee_id)
        if risk_level is not None:
            filters.append(AttritionAssessment.risk_level == risk_level)
        if approval_status is not None:
            filters.append(AttritionAssessment.approval_status == approval_status)
        if active_only:
            filters.append(AttritionAssessment.is_active_assessment.is_(True))

        count_stmt = select(func.count(AttritionAssessment.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(AttritionAssessment, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(AttritionAssessment)
            .options(selectinload(AttritionAssessment.retention_strategy))
            .where(*filters)
            .order_by(order_expr, AttritionAssessment.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def delete(self, id: uuid.UUID) -> bool:
        """
        Soft-delete an attrition assessment via SQL UPDATE without mutating
        ORM relationships (preserving RetentionStrategy history under delete-orphan).
        """
        stmt = (
            update(AttritionAssessment)
            .where(
                AttritionAssessment.id == id,
                AttritionAssessment.company_id == self.company_id,
                AttritionAssessment.is_deleted.is_(False),
            )
            .values(is_deleted=True, is_active_assessment=False)
        )
        async with handle_db_errors():
            result = await self.db.execute(stmt)
            await self.db.flush()
            return int(result.rowcount or 0) > 0


class RetentionStrategyRepository(TenantRepository[RetentionStrategy]):
    """Tenant-scoped repository for RetentionStrategy persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "employee_id",
        "assessment_id",
        "status",
        "approval_status",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "version_number",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, RetentionStrategy, company_id)

    async def get_by_assessment_id(
        self,
        assessment_id: uuid.UUID,
        include_deleted: bool = False,
    ) -> Optional[RetentionStrategy]:
        """Fetch the 1:1 RetentionStrategy associated with assessment_id."""
        filters = [
            RetentionStrategy.company_id == self.company_id,
            RetentionStrategy.assessment_id == assessment_id,
        ]
        if not include_deleted:
            filters.append(RetentionStrategy.is_deleted.is_(False))
        stmt = select(RetentionStrategy).where(*filters)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_for_update(
        self, strategy_id: uuid.UUID
    ) -> Optional[RetentionStrategy]:
        """Fetch an active retention strategy with a row-level FOR UPDATE lock."""
        stmt = (
            select(RetentionStrategy)
            .where(
                RetentionStrategy.id == strategy_id,
                RetentionStrategy.company_id == self.company_id,
                RetentionStrategy.is_deleted.is_(False),
            )
            .with_for_update()
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_strategies(
        self,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        status: Optional[RetentionStrategyStatus] = None,
        approval_status: Optional[StrategyApprovalStatus] = None,
    ) -> Tuple[List[RetentionStrategy], int]:
        """Return paginated active retention strategies for the tenant."""
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)
        filters = [
            RetentionStrategy.company_id == self.company_id,
            RetentionStrategy.is_deleted.is_(False),
        ]
        if employee_id is not None:
            filters.append(RetentionStrategy.employee_id == employee_id)
        if status is not None:
            filters.append(RetentionStrategy.status == status)
        if approval_status is not None:
            filters.append(RetentionStrategy.approval_status == approval_status)

        count_stmt = select(func.count(RetentionStrategy.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        stmt = (
            select(RetentionStrategy)
            .where(*filters)
            .order_by(RetentionStrategy.created_at.desc(), RetentionStrategy.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def soft_delete_by_assessment_id(self, assessment_id: uuid.UUID) -> int:
        """Soft-delete any active retention strategy linked to assessment_id."""
        stmt = (
            update(RetentionStrategy)
            .where(
                RetentionStrategy.company_id == self.company_id,
                RetentionStrategy.assessment_id == assessment_id,
                RetentionStrategy.is_deleted.is_(False),
            )
            .values(is_deleted=True)
        )
        async with handle_db_errors():
            result = await self.db.execute(stmt)
            await self.db.flush()
            return int(result.rowcount or 0)

    async def delete(self, id: uuid.UUID) -> bool:
        """Soft-delete a retention strategy via SQL UPDATE."""
        stmt = (
            update(RetentionStrategy)
            .where(
                RetentionStrategy.id == id,
                RetentionStrategy.company_id == self.company_id,
                RetentionStrategy.is_deleted.is_(False),
            )
            .values(is_deleted=True)
        )
        async with handle_db_errors():
            result = await self.db.execute(stmt)
            await self.db.flush()
            return int(result.rowcount or 0) > 0
