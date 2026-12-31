"""
TalentForge AI — Performance Reviews Service (Subphase 5.5)
=============================================================
Domain orchestrator for deterministic SQL/Pandas/Decimal KPI preparation,
PromptGuard scanning, ModelAlias.LARGE AI review drafting, linear version
history via previous_version_id, human approval workflows, and AuditLog.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    AIServiceError,
    ConcurrencyError,
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    ValidationFailedError,
)
from app.db.models.employee import Employee
from app.db.models.performance_review import (
    ApprovalStatus,
    PerformanceReview,
    ReviewStatus,
)
from app.db.repositories.audit import AuditRepository
from app.db.repositories.employee import EmployeeRepository
from app.db.repositories.performance import PerformanceReviewRepository
from app.schemas.performance import (
    PerformanceApprovalRequest,
    PerformanceGenerateRequest,
    PerformanceReviewResponse,
    PerformanceRevisionRequest,
    PerformanceUpdateRequest,
)
from app.services.ai.orchestrator import AIEngine
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.schemas import PerformanceReviewOutput

logger = logging.getLogger(__name__)


async def _record_audit_safe(
    db: AsyncSession,
    company_id: uuid.UUID,
    payload: Dict[str, Any],
) -> None:
    """Persist an AuditLog entry inside a savepoint, falling back to user_id=None on FK miss."""
    try:
        async with db.begin_nested():
            await AuditRepository(db, company_id).create(payload)
    except ForeignKeyViolationError:
        if payload.get("user_id") is not None:
            try:
                async with db.begin_nested():
                    fallback_payload = dict(payload)
                    fallback_payload["user_id"] = None
                    await AuditRepository(db, company_id).create(fallback_payload)
            except Exception as fallback_err:
                logger.warning(
                    "AuditLog fallback write failed: %s",
                    type(fallback_err).__name__,
                )
    except Exception as audit_err:
        logger.warning("AuditLog write failed: %s", type(audit_err).__name__)


class PerformanceService:
    """Domain orchestrator for Performance Reviews (Module 5)."""

    def __init__(self, ai_engine: Optional[AIEngine] = None) -> None:
        self._ai_engine: AIEngine = ai_engine or default_ai_engine

    @staticmethod
    def _normalize_json_list(raw: Any) -> List[str]:
        if raw is None:
            return []
        if isinstance(raw, list):
            return [str(x) for x in raw]
        if isinstance(raw, dict):
            items = raw.get("items", [])
            return [str(x) for x in items] if isinstance(items, list) else []
        return []

    @staticmethod
    def _compute_kpi_metrics(
        goals_achieved: int,
        total_goals: int,
        attendance_percent: Optional[Decimal],
        historical_pairs: Sequence[Tuple[int, int]],
    ) -> Dict[str, Any]:
        """
        Deterministically compute quantitative KPI ratios using Decimal & Pandas
        without ever dividing by zero or fabricating missing attendance tiers.
        """
        if goals_achieved < 0 or total_goals < 0 or goals_achieved > total_goals:
            raise ValidationFailedError(
                "Invalid goals: must satisfy 0 <= goals_achieved <= total_goals."
            )

        if total_goals == 0:
            goal_ratio = Decimal("0.00")
            rating_suggestion = "Pending Qualitative Review (No Goals Set)"
        else:
            goal_ratio = (
                Decimal(goals_achieved) * Decimal("100.00") / Decimal(total_goals)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if goal_ratio >= Decimal("90.00"):
                rating_suggestion = "Exceeds Quantitative Goal Target (Advisory)"
            elif goal_ratio >= Decimal("70.00"):
                rating_suggestion = "Meets Quantitative Goal Target (Advisory)"
            else:
                rating_suggestion = "Needs Support on Goal Completion (Advisory)"

        if attendance_percent is None:
            attendance_tier = "Not Recorded"
        elif attendance_percent >= Decimal("95.00"):
            attendance_tier = "High Attendance (>=95%)"
        elif attendance_percent >= Decimal("85.00"):
            attendance_tier = "Standard Attendance (85-94.99%)"
        else:
            attendance_tier = "Low Attendance (<85%)"

        hist_avg: Optional[float] = None
        valid_hist = [(a * 100.0 / t) for a, t in historical_pairs if t > 0]
        if valid_hist:
            hist_avg = round(float(pd.Series(valid_hist).mean()), 2)

        return {
            "goal_completion_ratio": goal_ratio,
            "rating_suggestion": rating_suggestion,
            "attendance_tier": attendance_tier,
            "historical_avg_goal_ratio": hist_avg,
        }

    @staticmethod
    def _build_advisory_artifacts(
        role: str,
        department: str,
        kpi: Dict[str, Any],
        ai_output: PerformanceReviewOutput,
    ) -> Tuple[str, Dict[str, Any], str]:
        """Build deterministic bias-check notes, SMART goals, and development plan."""
        bias_notes = (
            "Advisory Check: Ensure evaluation separates quantitative goal-completion "
            f"ratio ({kpi['goal_completion_ratio']}%) from qualitative behavioral feedback "
            "and uses objective, role-aligned evidence. Human review required."
        )
        first_area = (
            ai_output.areas_for_improvement[0]
            if ai_output.areas_for_improvement
            else f"Core {role} execution"
        )
        smart_goals = {
            "items": [
                f"Specific: Deliver measurable milestone in {first_area} for {department}.",
                "Measurable: Track >=85% milestone completion across next review cycle.",
                "Time-bound: Complete mid-cycle manager check-in within 45 days.",
            ]
        }
        dev_plan = (
            f"Focus next-cycle growth for {role} ({department}) on: "
            + "; ".join(ai_output.areas_for_improvement[:3])
            + ". Advisory draft only — human review required."
        )
        return bias_notes, smart_goals, dev_plan

    @classmethod
    def _to_response(
        cls,
        review: PerformanceReview,
        employee: Optional[Employee] = None,
        execution_mode: str = "AI",
    ) -> PerformanceReviewResponse:
        kpi = cls._compute_kpi_metrics(
            goals_achieved=review.goals_achieved,
            total_goals=review.total_goals,
            attendance_percent=review.attendance_percent,
            historical_pairs=[],
        )
        emp_name = (
            f"{employee.first_name} {employee.last_name}".strip()
            if employee is not None
            else None
        )
        return PerformanceReviewResponse(
            id=review.id,
            employee_id=review.employee_id,
            employee_name=emp_name,
            manager_id=review.manager_id,
            review_period=review.review_period,
            status=review.status,
            goals_achieved=review.goals_achieved,
            total_goals=review.total_goals,
            goal_completion_ratio=kpi["goal_completion_ratio"],
            attendance_percent=review.attendance_percent,
            attendance_tier=kpi["attendance_tier"],
            manager_observations=review.manager_observations,
            peer_feedback=review.peer_feedback,
            review_summary=review.review_summary,
            rating_suggestion=review.rating_suggestion,
            key_achievements=cls._normalize_json_list(review.key_achievements),
            development_areas=cls._normalize_json_list(review.development_areas),
            bias_check_notes=review.bias_check_notes,
            promotion_readiness=review.promotion_readiness,
            smart_goals=cls._normalize_json_list(review.smart_goals),
            development_plan=review.development_plan,
            version_number=int(review.version_number or 1),
            previous_version_id=review.previous_version_id,
            human_review_required=bool(review.human_review_required),
            approval_status=review.approval_status,
            reviewed_by=review.reviewed_by,
            reviewed_at=review.reviewed_at,
            signed_off_at=review.signed_off_at,
            execution_mode=execution_mode,
            created_at=review.created_at,
            updated_at=review.updated_at,
        )

    async def _validate_employee_and_manager(
        self,
        emp_repo: EmployeeRepository,
        employee_id: uuid.UUID,
        manager_id: Optional[uuid.UUID],
    ) -> Employee:
        employee = await emp_repo.get(employee_id)
        if not employee:
            raise NotFoundError("Employee not found.")
        if manager_id is not None:
            if manager_id == employee_id:
                raise ValidationFailedError(
                    "An employee cannot be assigned as their own reviewer."
                )
            manager = await emp_repo.get(manager_id)
            if not manager:
                raise NotFoundError(
                    "Specified manager was not found in the current tenant."
                )
        return employee

    @staticmethod
    def _scan_and_clean_inputs(
        review_period: str,
        manager_observations: Optional[str],
        peer_feedback: Optional[str],
    ) -> Tuple[str, Optional[str], Optional[str]]:
        for val in (review_period, manager_observations, peer_feedback):
            if val and PromptGuard.scan_injection(val):
                raise PromptInjectionViolationError(
                    "Potential prompt injection detected in performance review input."
                )
        clean_period = PromptGuard.sanitize(
            TextCleaner.clean_text(review_period).strip()
        )
        clean_obs = (
            PromptGuard.sanitize(TextCleaner.clean_text(manager_observations).strip())
            if manager_observations
            else None
        )
        clean_peer = (
            PromptGuard.sanitize(TextCleaner.clean_text(peer_feedback).strip())
            if peer_feedback
            else None
        )
        return clean_period, clean_obs, clean_peer

    async def _run_ai_review(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        employee: Employee,
        review_period: str,
        goals_achieved: int,
        total_goals: int,
        kpi: Dict[str, Any],
        clean_obs: Optional[str],
        clean_peer: Optional[str],
        force_regenerate: bool,
    ) -> Tuple[PerformanceReviewOutput, str]:
        metrics_parts = [
            f"Period: {review_period}",
            f"Goals: {goals_achieved}/{total_goals} ({kpi['goal_completion_ratio']}%)",
            f"Attendance Tier: {kpi['attendance_tier']}",
        ]
        if kpi["historical_avg_goal_ratio"] is not None:
            metrics_parts.append(
                f"Prior Cycle Avg Goal Ratio: {kpi['historical_avg_goal_ratio']}%"
            )
        if clean_obs:
            metrics_parts.append(f"Manager Observations: {clean_obs}")

        engine_result = await self._ai_engine.execute(
            db=db,
            company_id=company_id,
            task_type="performance_review",
            module="performance",
            prompt_variables={
                "employee_name": f"{employee.first_name} {employee.last_name}".strip(),
                "metrics_summary": " | ".join(metrics_parts),
                "peer_feedback": clean_peer or "No peer feedback recorded.",
            },
            user_id=user_id,
            bypass_cache=force_regenerate,
            max_tokens=settings.ai_max_tokens_large,
        )

        parsed = engine_result.validated_data
        if parsed is None:
            raise AIServiceError(
                "AI service returned malformed performance review output."
            )
        if isinstance(parsed, PerformanceReviewOutput):
            ai_output = parsed
        else:
            try:
                ai_output = PerformanceReviewOutput.model_validate(parsed)
            except Exception as exc:
                raise AIServiceError(
                    "AI service output failed PerformanceReviewOutput validation."
                ) from exc

        exec_mode = (
            engine_result.execution_mode.value
            if hasattr(engine_result.execution_mode, "value")
            else str(engine_result.execution_mode)
        )
        return ai_output, exec_mode

    async def generate_review(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: PerformanceGenerateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> PerformanceReviewResponse:
        """Create version 1 of an advisory performance review (Large model)."""
        emp_repo = EmployeeRepository(db, company_id)
        rev_repo = PerformanceReviewRepository(db, company_id)

        employee = await self._validate_employee_and_manager(
            emp_repo, payload.employee_id, payload.manager_id
        )
        clean_period, clean_obs, clean_peer = self._scan_and_clean_inputs(
            payload.review_period,
            payload.manager_observations,
            payload.peer_feedback,
        )

        hist_pairs = await rev_repo.get_employee_goal_history(
            employee.id, exclude_review_period=clean_period
        )
        kpi = self._compute_kpi_metrics(
            payload.goals_achieved,
            payload.total_goals,
            payload.attendance_percent,
            hist_pairs,
        )

        ai_output, exec_mode = await self._run_ai_review(
            db=db,
            company_id=company_id,
            user_id=user_id,
            employee=employee,
            review_period=clean_period,
            goals_achieved=payload.goals_achieved,
            total_goals=payload.total_goals,
            kpi=kpi,
            clean_obs=clean_obs,
            clean_peer=clean_peer,
            force_regenerate=payload.force_regenerate,
        )
        bias_notes, smart_goals, dev_plan = self._build_advisory_artifacts(
            employee.role, employee.department, kpi, ai_output
        )

        review = await rev_repo.create(
            {
                "employee_id": employee.id,
                "manager_id": payload.manager_id,
                "review_period": clean_period,
                "status": ReviewStatus.DRAFT,
                "goals_achieved": payload.goals_achieved,
                "total_goals": payload.total_goals,
                "attendance_percent": payload.attendance_percent,
                "manager_observations": clean_obs,
                "peer_feedback": clean_peer,
                "review_summary": ai_output.review_summary,
                "rating_suggestion": kpi["rating_suggestion"],
                "key_achievements": {"items": list(ai_output.achievements)},
                "development_areas": {"items": list(ai_output.areas_for_improvement)},
                "bias_check_notes": bias_notes,
                "promotion_readiness": payload.promotion_readiness,
                "smart_goals": smart_goals,
                "development_plan": dev_plan,
                "version_number": 1,
                "previous_version_id": None,
                "human_review_required": True,
                "approval_status": ApprovalStatus.PENDING,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )
        await db.refresh(review)

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "performance",
                "action": "performance_review_generated",
                "entity_type": "performance_reviews",
                "entity_id": str(review.id),
                "user_id": user_id,
                "metadata_json": {
                    "version_number": 1,
                    "execution_mode": exec_mode,
                },
            },
        )
        return self._to_response(review, employee=employee, execution_mode=exec_mode)

    async def create_revision(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        review_id: uuid.UUID,
        payload: PerformanceRevisionRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> PerformanceReviewResponse:
        """
        Create a strict linear revision linked via previous_version_id.
        Rejects ARCHIVED parents (400), deleted parents (404), and branching/
        concurrent second revisions (409 ConcurrencyError).
        """
        emp_repo = EmployeeRepository(db, company_id)
        rev_repo = PerformanceReviewRepository(db, company_id)

        parent = await rev_repo.get_for_update(review_id)
        if not parent:
            raise NotFoundError("Parent performance review not found.")
        if await rev_repo.has_active_child_revision(parent.id):
            raise ConcurrencyError(
                "A newer revision already exists for this performance review."
            )
        if parent.status == ReviewStatus.ARCHIVED:
            raise ValidationFailedError(
                "Archived performance reviews cannot be revised."
            )

        updates = payload.model_dump(exclude_unset=True)
        goals_achieved = (
            updates["goals_achieved"]
            if "goals_achieved" in updates and updates["goals_achieved"] is not None
            else parent.goals_achieved
        )
        total_goals = (
            updates["total_goals"]
            if "total_goals" in updates and updates["total_goals"] is not None
            else parent.total_goals
        )
        attendance_percent = (
            updates["attendance_percent"]
            if "attendance_percent" in updates
            else parent.attendance_percent
        )
        manager_observations = (
            updates["manager_observations"]
            if "manager_observations" in updates
            else parent.manager_observations
        )
        peer_feedback = (
            updates["peer_feedback"]
            if "peer_feedback" in updates
            else parent.peer_feedback
        )
        promotion_readiness = (
            bool(updates["promotion_readiness"])
            if "promotion_readiness" in updates
            and updates["promotion_readiness"] is not None
            else parent.promotion_readiness
        )

        clean_period, clean_obs, clean_peer = self._scan_and_clean_inputs(
            parent.review_period, manager_observations, peer_feedback
        )
        employee = await emp_repo.get(parent.employee_id)
        if not employee:
            raise NotFoundError("Employee not found.")

        hist_pairs = await rev_repo.get_employee_goal_history(
            employee.id, exclude_review_period=clean_period
        )
        kpi = self._compute_kpi_metrics(
            goals_achieved, total_goals, attendance_percent, hist_pairs
        )

        ai_output, exec_mode = await self._run_ai_review(
            db=db,
            company_id=company_id,
            user_id=user_id,
            employee=employee,
            review_period=clean_period,
            goals_achieved=goals_achieved,
            total_goals=total_goals,
            kpi=kpi,
            clean_obs=clean_obs,
            clean_peer=clean_peer,
            force_regenerate=payload.force_regenerate,
        )
        bias_notes, smart_goals, dev_plan = self._build_advisory_artifacts(
            employee.role, employee.department, kpi, ai_output
        )

        if payload.archive_previous:
            await rev_repo.update(
                parent.id,
                {"status": ReviewStatus.ARCHIVED, "updated_by": user_id},
            )

        new_version = int(parent.version_number or 1) + 1
        child = await rev_repo.create(
            {
                "employee_id": parent.employee_id,
                "manager_id": parent.manager_id,
                "review_period": clean_period,
                "status": ReviewStatus.DRAFT,
                "goals_achieved": goals_achieved,
                "total_goals": total_goals,
                "attendance_percent": attendance_percent,
                "manager_observations": clean_obs,
                "peer_feedback": clean_peer,
                "review_summary": ai_output.review_summary,
                "rating_suggestion": kpi["rating_suggestion"],
                "key_achievements": {"items": list(ai_output.achievements)},
                "development_areas": {"items": list(ai_output.areas_for_improvement)},
                "bias_check_notes": bias_notes,
                "promotion_readiness": promotion_readiness,
                "smart_goals": smart_goals,
                "development_plan": dev_plan,
                "version_number": new_version,
                "previous_version_id": parent.id,
                "human_review_required": True,
                "approval_status": ApprovalStatus.PENDING,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )
        await db.refresh(child)

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "performance",
                "action": "performance_review_revised",
                "entity_type": "performance_reviews",
                "entity_id": str(child.id),
                "user_id": user_id,
                "metadata_json": {
                    "previous_version_id": str(parent.id),
                    "version_number": new_version,
                    "execution_mode": exec_mode,
                },
            },
        )
        return self._to_response(child, employee=employee, execution_mode=exec_mode)

    async def list_reviews(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        manager_id: Optional[uuid.UUID] = None,
        status: Optional[ReviewStatus] = None,
        approval_status: Optional[ApprovalStatus] = None,
        review_period: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[PerformanceReviewResponse], int]:
        """List active tenant performance reviews."""
        rev_repo = PerformanceReviewRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)
        rows, total = await rev_repo.list_reviews(
            skip=skip,
            limit=limit,
            employee_id=employee_id,
            manager_id=manager_id,
            status=status,
            approval_status=approval_status,
            review_period=review_period,
            sort_by=sort_by,
            descending=descending,
        )
        items: List[PerformanceReviewResponse] = []
        for row in rows:
            emp = await emp_repo.get(row.employee_id)
            items.append(self._to_response(row, employee=emp))
        return items, total

    async def get_review(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        review_id: uuid.UUID,
    ) -> PerformanceReviewResponse:
        """Fetch a single active tenant performance review."""
        rev_repo = PerformanceReviewRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)
        review = await rev_repo.get(review_id)
        if not review:
            raise NotFoundError("Performance review not found.")
        emp = await emp_repo.get(review.employee_id)
        return self._to_response(review, employee=emp)

    async def get_version_history(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        review_id: uuid.UUID,
    ) -> List[PerformanceReviewResponse]:
        """Fetch the ordered linear revision chain for a performance review."""
        rev_repo = PerformanceReviewRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)
        chain = await rev_repo.get_version_chain(review_id)
        if not chain:
            raise NotFoundError("Performance review not found.")
        emp = await emp_repo.get(chain[0].employee_id)
        return [self._to_response(item, employee=emp) for item in chain]

    async def update_review(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        review_id: uuid.UUID,
        payload: PerformanceUpdateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> PerformanceReviewResponse:
        """Update a DRAFT or UNDER_REVIEW performance review."""
        rev_repo = PerformanceReviewRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        existing = await rev_repo.get(review_id)
        if not existing:
            raise NotFoundError("Performance review not found.")
        if existing.status in (ReviewStatus.ARCHIVED, ReviewStatus.COMPLETED):
            raise ValidationFailedError(
                f"Cannot modify a {existing.status.value} review; create a revision instead."
            )

        updates = payload.model_dump(exclude_unset=True)
        merged_achieved = (
            updates["goals_achieved"]
            if "goals_achieved" in updates and updates["goals_achieved"] is not None
            else existing.goals_achieved
        )
        merged_total = (
            updates["total_goals"]
            if "total_goals" in updates and updates["total_goals"] is not None
            else existing.total_goals
        )
        self._compute_kpi_metrics(
            merged_achieved,
            merged_total,
            updates.get("attendance_percent", existing.attendance_percent),
            [],
        )

        if "manager_observations" in updates or "peer_feedback" in updates:
            _, clean_obs, clean_peer = self._scan_and_clean_inputs(
                existing.review_period,
                updates.get("manager_observations"),
                updates.get("peer_feedback"),
            )
            if "manager_observations" in updates:
                updates["manager_observations"] = clean_obs
            if "peer_feedback" in updates:
                updates["peer_feedback"] = clean_peer

        if updates.get("status") == ReviewStatus.COMPLETED:
            raise ValidationFailedError(
                "Use the human approval endpoint with sign_off=True to complete a review."
            )

        if user_id is not None:
            updates["updated_by"] = user_id

        updated = await rev_repo.update(existing.id, updates)
        if not updated:
            raise NotFoundError("Performance review not found.")
        await db.refresh(updated)
        emp = await emp_repo.get(updated.employee_id)
        return self._to_response(updated, employee=emp)

    async def update_approval(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        review_id: uuid.UUID,
        payload: PerformanceApprovalRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> PerformanceReviewResponse:
        """Apply human approval or rejection (with optional sign-off completion)."""
        rev_repo = PerformanceReviewRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        existing = await rev_repo.get(review_id)
        if not existing:
            raise NotFoundError("Performance review not found.")
        if existing.status == ReviewStatus.ARCHIVED:
            raise ValidationFailedError(
                "Archived performance reviews cannot be approved or rejected."
            )
        if payload.approval_status == ApprovalStatus.PENDING:
            raise ValidationFailedError(
                "Approval decision must be APPROVED or REJECTED."
            )
        if payload.approval_status == ApprovalStatus.REJECTED and payload.sign_off:
            raise ValidationFailedError("Cannot sign off a rejected review.")

        now = datetime.now(timezone.utc)
        updates: Dict[str, Any] = {
            "approval_status": payload.approval_status,
            "reviewed_by": user_id,
            "reviewed_at": now,
            "updated_by": user_id,
        }
        if payload.approval_status == ApprovalStatus.APPROVED and payload.sign_off:
            updates["status"] = ReviewStatus.COMPLETED
            updates["signed_off_at"] = now

        updated = await rev_repo.update(existing.id, updates)
        if not updated:
            raise NotFoundError("Performance review not found.")
        await db.refresh(updated)

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "performance",
                "action": "performance_review_approval_updated",
                "entity_type": "performance_reviews",
                "entity_id": str(updated.id),
                "user_id": user_id,
                "metadata_json": {
                    "approval_status": updated.approval_status.value,
                    "signed_off": updated.signed_off_at is not None,
                },
            },
        )
        emp = await emp_repo.get(updated.employee_id)
        return self._to_response(updated, employee=emp)

    async def delete_review(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        review_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> bool:
        """Soft-delete an active performance review scoped to the tenant."""
        rev_repo = PerformanceReviewRepository(db, company_id)
        deleted = await rev_repo.delete(review_id)
        if not deleted:
            raise NotFoundError("Performance review not found.")
        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "performance",
                "action": "performance_review_deleted",
                "entity_type": "performance_reviews",
                "entity_id": str(review_id),
                "user_id": user_id,
                "metadata_json": {},
            },
        )
        return True


_performance_service = PerformanceService()


def get_performance_service() -> PerformanceService:
    """FastAPI dependency returning the PerformanceService singleton."""
    return _performance_service
