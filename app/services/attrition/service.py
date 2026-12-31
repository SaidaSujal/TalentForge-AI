"""
TalentForge AI — Attrition & Retention Service (Subphase 5.6)
=============================================================
Domain orchestrator for deterministic advisory attrition scoring,
PromptGuard scanning, gated ModelAlias.LARGE retention strategy drafting,
1:1 RetentionStrategy upsert/lifecycle, human approval, and AuditLog.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AIServiceError,
    ConcurrencyError,
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    ValidationFailedError,
)
from app.db.models.attrition_assessment import (
    ApprovalStatus,
    AttritionAssessment,
    RiskLevel,
)
from app.db.models.employee import Employee
from app.db.models.retention_strategy import ApprovalStatus as StrategyApprovalStatus
from app.db.models.retention_strategy import (
    RetentionStrategy,
    RetentionStrategyStatus,
)
from app.db.repositories.attrition import (
    AttritionRepository,
    RetentionStrategyRepository,
)
from app.db.repositories.audit import AuditRepository
from app.db.repositories.employee import EmployeeRepository
from app.db.repositories.performance import PerformanceReviewRepository
from app.schemas.attrition import (
    AttritionApprovalRequest,
    AttritionAssessmentResponse,
    AttritionAssessRequest,
    AttritionDeleteResponse,
    RetentionGenerateRequest,
    RetentionStrategyResponse,
    RetentionStrategyStatusRequest,
)
from app.services.ai.orchestrator import AIEngine, ExecutionMode
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.schemas import RetentionStrategyOutput
from app.services.attrition.scorer import AttritionScorerProtocol, LocalAttritionScorer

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


class AttritionService:
    """Domain orchestrator for Attrition Prediction & Retention Strategy (Module 6)."""

    def __init__(
        self,
        ai_engine: Optional[AIEngine] = None,
        scorer: Optional[AttritionScorerProtocol] = None,
    ) -> None:
        self._ai_engine: AIEngine = ai_engine or default_ai_engine
        self._scorer: AttritionScorerProtocol = scorer or LocalAttritionScorer()

    @staticmethod
    def _scan_and_clean_notes(notes: Optional[str]) -> Optional[str]:
        if not notes:
            return None
        if PromptGuard.scan_injection(notes):
            raise PromptInjectionViolationError(
                "Potential prompt injection detected in attrition notes."
            )
        cleaned = PromptGuard.sanitize(TextCleaner.clean_text(notes).strip())
        return cleaned or None

    @staticmethod
    def _compute_tenure_months(hire_date: Optional[date]) -> Optional[float]:
        if hire_date is None:
            return None
        days = max(0, (date.today() - hire_date).days)
        return round(days / 30.4375, 2)

    @staticmethod
    def _to_strategy_response(
        strategy: Optional[RetentionStrategy],
    ) -> Optional[RetentionStrategyResponse]:
        if strategy is None or strategy.is_deleted:
            return None
        return RetentionStrategyResponse.model_validate(strategy)

    @classmethod
    def _to_assessment_response(
        cls,
        assessment: AttritionAssessment,
        ai_execution_mode: str = "LOCAL",
    ) -> AttritionAssessmentResponse:
        return AttritionAssessmentResponse(
            id=assessment.id,
            employee_id=assessment.employee_id,
            risk_score=assessment.risk_score,
            risk_level=assessment.risk_level,
            risk_factors=assessment.risk_factors,
            stay_interview_questions=assessment.stay_interview_questions,
            manager_satisfaction_score=assessment.manager_satisfaction_score,
            overtime_hours=assessment.overtime_hours,
            is_active_assessment=assessment.is_active_assessment,
            human_review_required=assessment.human_review_required,
            reviewed_by=assessment.reviewed_by,
            reviewed_at=assessment.reviewed_at,
            approval_status=assessment.approval_status,
            ai_execution_mode=ai_execution_mode,
            retention_strategy=cls._to_strategy_response(assessment.retention_strategy),
            created_at=assessment.created_at,
            updated_at=assessment.updated_at,
        )

    @staticmethod
    def _build_safe_employee_context(employee: Employee) -> str:
        """Build non-PII, non-salary context string for retention strategy drafting."""
        work_mode = employee.work_mode.value if employee.work_mode else "unspecified"
        exp = (
            employee.experience_level.value
            if employee.experience_level
            else "unspecified"
        )
        return (
            f"Role: {employee.role}, Department: {employee.department}, "
            f"Work Mode: {work_mode}, Experience Level: {exp}"
        )

    @staticmethod
    def _build_risk_summary(
        assessment: AttritionAssessment,
        clean_notes: Optional[str],
    ) -> str:
        factors = (assessment.risk_factors or {}).get("factors", [])
        details = [
            f"{f.get('factor')}: {f.get('detail')} (+{f.get('contribution')})"
            for f in factors
            if isinstance(f, dict)
        ]
        summary = (
            f"Advisory Risk Level: {assessment.risk_level.value} "
            f"(Score: {assessment.risk_score}/100). " + "; ".join(details)
        )
        if clean_notes:
            summary += f" | Context Notes: {clean_notes}"
        return summary

    async def _generate_and_upsert_strategy(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        employee: Employee,
        assessment: AttritionAssessment,
        clean_notes: Optional[str],
        allow_low_risk_override: bool,
        force_regenerate: bool,
    ) -> Tuple[Optional[RetentionStrategy], str]:
        employee_record = self._build_safe_employee_context(employee)
        risk_summary = self._build_risk_summary(assessment, clean_notes)
        thresholds = (
            {"attrition_low_risk_threshold": 0.0} if allow_low_risk_override else None
        )

        engine_result = await self._ai_engine.execute(
            db=db,
            company_id=company_id,
            task_type="retention_strategy",
            module="attrition",
            prompt_variables={
                "employee_record": employee_record,
                "risk_factors": risk_summary,
                "risk_score": float(assessment.risk_score),
            },
            user_id=user_id,
            custom_thresholds=thresholds,
            bypass_cache=force_regenerate,
        )

        exec_mode = (
            engine_result.execution_mode.value
            if hasattr(engine_result.execution_mode, "value")
            else str(engine_result.execution_mode)
        )
        if engine_result.execution_mode == ExecutionMode.LOCAL:
            return None, exec_mode

        parsed = engine_result.validated_data
        if parsed is None:
            raise AIServiceError(
                "AI service returned malformed retention strategy output."
            )
        if isinstance(parsed, RetentionStrategyOutput):
            ai_output = parsed
        else:
            try:
                ai_output = RetentionStrategyOutput.model_validate(parsed)
            except Exception as exc:
                raise AIServiceError(
                    "AI output failed RetentionStrategyOutput validation."
                ) from exc

        # Normalize TitleCase RiskLevelEnum -> lowercase RiskLevel value
        normalized_risk = RiskLevel(ai_output.risk_level.value.lower()).value
        recommendations_payload: Dict[str, Any] = {
            "risk_level": normalized_risk,
            "key_drivers": list(ai_output.key_drivers),
            "retention_actions": list(ai_output.retention_actions),
            "human_review_required": True,
        }
        action_plan_text = "; ".join(ai_output.retention_actions)

        if assessment.stay_interview_questions is None:
            assessment.stay_interview_questions = {
                "items": [
                    f"Explore support needs around: {driver}"
                    for driver in ai_output.key_drivers[:3]
                ]
            }

        strategy_repo = RetentionStrategyRepository(db, company_id)
        existing = await strategy_repo.get_by_assessment_id(
            assessment.id, include_deleted=True
        )
        if existing is not None:
            if not existing.is_deleted and existing.status in (
                RetentionStrategyStatus.APPROVED,
                RetentionStrategyStatus.IMPLEMENTED,
            ):
                raise ConcurrencyError(
                    "Cannot regenerate a retention strategy that is already approved or implemented."
                )
            existing.recommendations = recommendations_payload
            existing.action_plan = action_plan_text
            existing.status = RetentionStrategyStatus.PROPOSED
            existing.approval_status = StrategyApprovalStatus.PENDING
            existing.human_review_required = True
            existing.reviewed_by = None
            existing.reviewed_at = None
            existing.is_deleted = False
            existing.version_number = (existing.version_number or 1) + 1
            existing.updated_by = user_id
            await db.flush()
            await db.refresh(existing)
            return existing, exec_mode

        strategy = await strategy_repo.create(
            {
                "assessment_id": assessment.id,
                "employee_id": employee.id,
                "recommendations": recommendations_payload,
                "action_plan": action_plan_text,
                "status": RetentionStrategyStatus.PROPOSED,
                "version_number": 1,
                "human_review_required": True,
                "approval_status": StrategyApprovalStatus.PENDING,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )
        await db.refresh(strategy)
        return strategy, exec_mode

    async def assess_employee(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: AttritionAssessRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> AttritionAssessmentResponse:
        """Run deterministic advisory attrition scoring and gated strategy drafting."""
        clean_notes = self._scan_and_clean_notes(payload.notes)

        emp_repo = EmployeeRepository(db, company_id)
        employee = await emp_repo.get(payload.employee_id)
        if employee is None:
            raise NotFoundError("Employee not found.")

        perf_repo = PerformanceReviewRepository(db, company_id)
        reviews, _ = await perf_repo.list_reviews(
            employee_id=employee.id,
            limit=1,
            sort_by="created_at",
            descending=True,
        )
        goal_ratio: Optional[Decimal] = None
        if reviews and reviews[0].total_goals > 0:
            goal_ratio = (
                Decimal(reviews[0].goals_achieved)
                * Decimal("100.00")
                / Decimal(reviews[0].total_goals)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        tenure_months = self._compute_tenure_months(employee.hire_date)
        score_result = self._scorer.score_employee(
            tenure_months=tenure_months,
            overtime_hours=payload.overtime_hours,
            manager_satisfaction_score=payload.manager_satisfaction_score,
            goal_completion_ratio=goal_ratio,
            work_mode=employee.work_mode,
        )

        attrition_repo = AttritionRepository(db, company_id)
        await attrition_repo.deactivate_active_for_employee(
            employee.id, updated_by=user_id
        )

        assessment = await attrition_repo.create(
            {
                "employee_id": employee.id,
                "risk_score": score_result.risk_score,
                "risk_level": score_result.risk_level,
                "risk_factors": score_result.risk_factors,
                "manager_satisfaction_score": payload.manager_satisfaction_score,
                "overtime_hours": payload.overtime_hours,
                "is_active_assessment": True,
                "human_review_required": True,
                "approval_status": ApprovalStatus.PENDING,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )

        ai_exec_mode = ExecutionMode.LOCAL.value
        should_generate = payload.generate_strategy or score_result.risk_level in (
            RiskLevel.HIGH,
            RiskLevel.CRITICAL,
        )
        if should_generate:
            _, ai_exec_mode = await self._generate_and_upsert_strategy(
                db=db,
                company_id=company_id,
                user_id=user_id,
                employee=employee,
                assessment=assessment,
                clean_notes=clean_notes,
                allow_low_risk_override=payload.generate_strategy,
                force_regenerate=payload.force_regenerate,
            )

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "attrition",
                "action": "attrition.assess",
                "entity_type": "AttritionAssessment",
                "entity_id": str(assessment.id),
                "user_id": user_id,
                "metadata_json": {
                    "employee_id": str(employee.id),
                    "risk_level": score_result.risk_level.value,
                    "ai_execution_mode": ai_exec_mode,
                },
            },
        )

        refreshed = await attrition_repo.get_with_strategy(assessment.id)
        return self._to_assessment_response(
            refreshed or assessment, ai_execution_mode=ai_exec_mode
        )

    async def generate_retention_strategy(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        assessment_id: uuid.UUID,
        payload: RetentionGenerateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> RetentionStrategyResponse:
        """Generate or refresh the 1:1 retention strategy for an existing assessment."""
        clean_notes = self._scan_and_clean_notes(payload.notes)

        attrition_repo = AttritionRepository(db, company_id)
        assessment = await attrition_repo.get_with_strategy(assessment_id)
        if assessment is None:
            raise NotFoundError("Attrition assessment not found.")

        employee = await EmployeeRepository(db, company_id).get(assessment.employee_id)
        if employee is None:
            raise NotFoundError("Employee not found.")

        strategy, exec_mode = await self._generate_and_upsert_strategy(
            db=db,
            company_id=company_id,
            user_id=user_id,
            employee=employee,
            assessment=assessment,
            clean_notes=clean_notes,
            allow_low_risk_override=True,
            force_regenerate=payload.force_regenerate,
        )
        if strategy is None:
            raise AIServiceError(
                "Retention strategy generation was bypassed unexpectedly."
            )

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "attrition",
                "action": "attrition.retention_strategy.generate",
                "entity_type": "RetentionStrategy",
                "entity_id": str(strategy.id),
                "user_id": user_id,
                "metadata_json": {
                    "assessment_id": str(assessment.id),
                    "version_number": strategy.version_number,
                    "ai_execution_mode": exec_mode,
                },
            },
        )
        return RetentionStrategyResponse.model_validate(strategy)

    async def list_assessments(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        risk_level: Optional[RiskLevel] = None,
        approval_status: Optional[ApprovalStatus] = None,
        active_only: bool = True,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[AttritionAssessmentResponse], int]:
        """List tenant-scoped attrition assessments."""
        repo = AttritionRepository(db, company_id)
        rows, total = await repo.list_assessments(
            skip=skip,
            limit=limit,
            employee_id=employee_id,
            risk_level=risk_level,
            approval_status=approval_status,
            active_only=active_only,
            sort_by=sort_by,
            descending=descending,
        )
        return [self._to_assessment_response(r) for r in rows], total

    async def get_assessment(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        assessment_id: uuid.UUID,
    ) -> AttritionAssessmentResponse:
        """Retrieve a single tenant-scoped attrition assessment."""
        assessment = await AttritionRepository(db, company_id).get_with_strategy(
            assessment_id
        )
        if assessment is None:
            raise NotFoundError("Attrition assessment not found.")
        return self._to_assessment_response(assessment)

    async def update_assessment_approval(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        assessment_id: uuid.UUID,
        payload: AttritionApprovalRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> AttritionAssessmentResponse:
        """Record human-in-the-loop approval or rejection of an assessment."""
        if payload.approval_status == ApprovalStatus.PENDING:
            raise ValidationFailedError(
                "Approval status must be 'approved' or 'rejected'."
            )

        repo = AttritionRepository(db, company_id)
        assessment = await repo.get_for_update(assessment_id)
        if assessment is None:
            raise NotFoundError("Attrition assessment not found.")

        assessment.approval_status = payload.approval_status
        assessment.human_review_required = False
        assessment.reviewed_by = user_id
        assessment.reviewed_at = datetime.now(timezone.utc)
        assessment.updated_by = user_id
        await db.flush()

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "attrition",
                "action": "attrition.assessment.approval",
                "entity_type": "AttritionAssessment",
                "entity_id": str(assessment.id),
                "user_id": user_id,
                "metadata_json": {
                    "approval_status": payload.approval_status.value,
                },
            },
        )
        refreshed = await repo.get_with_strategy(assessment.id)
        return self._to_assessment_response(refreshed or assessment)

    async def update_strategy_status(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        strategy_id: uuid.UUID,
        payload: RetentionStrategyStatusRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> RetentionStrategyResponse:
        """Enforce lifecycle state transitions and human approval on a strategy."""
        if payload.status is None and payload.approval_status is None:
            raise ValidationFailedError(
                "Provide at least one of 'status' or 'approval_status'."
            )
        if payload.approval_status == StrategyApprovalStatus.PENDING:
            raise ValidationFailedError("Approval status cannot be reset to 'pending'.")

        repo = RetentionStrategyRepository(db, company_id)
        strategy = await repo.get_for_update(strategy_id)
        if strategy is None:
            raise NotFoundError("Retention strategy not found.")

        current_status = strategy.status
        current_approval = strategy.approval_status
        target_approval = payload.approval_status or current_approval
        target_status = payload.status

        if current_status in (
            RetentionStrategyStatus.REJECTED,
            RetentionStrategyStatus.IMPLEMENTED,
        ):
            raise ValidationFailedError(
                f"Cannot modify retention strategy once '{current_status.value}'."
            )

        if payload.approval_status == StrategyApprovalStatus.APPROVED:
            if target_status is None:
                target_status = RetentionStrategyStatus.APPROVED
        elif payload.approval_status == StrategyApprovalStatus.REJECTED:
            if (
                target_status is not None
                and target_status != RetentionStrategyStatus.REJECTED
            ):
                raise ValidationFailedError(
                    "Rejected approval_status requires status='rejected'."
                )
            target_status = RetentionStrategyStatus.REJECTED

        if target_status is None:
            target_status = current_status

        if target_status == RetentionStrategyStatus.PROPOSED:
            if current_status != RetentionStrategyStatus.PROPOSED:
                raise ValidationFailedError(
                    "Cannot transition strategy back to 'proposed'."
                )
        elif target_status == RetentionStrategyStatus.APPROVED:
            if current_status != RetentionStrategyStatus.PROPOSED:
                raise ValidationFailedError(
                    "Only 'proposed' strategies can transition to 'approved'."
                )
            if payload.approval_status is None:
                target_approval = StrategyApprovalStatus.APPROVED
        elif target_status == RetentionStrategyStatus.REJECTED:
            if current_status != RetentionStrategyStatus.PROPOSED:
                raise ValidationFailedError(
                    "Only 'proposed' strategies can transition to 'rejected'."
                )
            target_approval = StrategyApprovalStatus.REJECTED
        elif target_status == RetentionStrategyStatus.IMPLEMENTED:
            if target_approval != StrategyApprovalStatus.APPROVED:
                raise ValidationFailedError(
                    "Strategy must be approved before marking 'implemented'."
                )

        strategy.status = target_status
        strategy.approval_status = target_approval
        if payload.approval_status is not None or target_status in (
            RetentionStrategyStatus.APPROVED,
            RetentionStrategyStatus.REJECTED,
        ):
            strategy.human_review_required = False
            strategy.reviewed_by = user_id
            strategy.reviewed_at = datetime.now(timezone.utc)
        strategy.updated_by = user_id
        await db.flush()
        await db.refresh(strategy)

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "attrition",
                "action": "attrition.strategy.status_update",
                "entity_type": "RetentionStrategy",
                "entity_id": str(strategy.id),
                "user_id": user_id,
                "metadata_json": {
                    "status": strategy.status.value,
                    "approval_status": strategy.approval_status.value,
                },
            },
        )
        return RetentionStrategyResponse.model_validate(strategy)

    async def delete_assessment(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        assessment_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> AttritionDeleteResponse:
        """Soft-delete assessment and linked strategy without triggering delete-orphan."""
        attrition_repo = AttritionRepository(db, company_id)
        existing = await attrition_repo.get(assessment_id)
        if existing is None:
            raise NotFoundError("Attrition assessment not found.")

        await RetentionStrategyRepository(db, company_id).soft_delete_by_assessment_id(
            assessment_id
        )
        await attrition_repo.delete(assessment_id)

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "attrition",
                "action": "attrition.assessment.delete",
                "entity_type": "AttritionAssessment",
                "entity_id": str(assessment_id),
                "user_id": user_id,
                "metadata_json": {"soft_deleted": True},
            },
        )
        return AttritionDeleteResponse(deleted_id=assessment_id, deleted=True)


def get_attrition_service() -> AttritionService:
    """FastAPI dependency returning an AttritionService instance."""
    return AttritionService()
