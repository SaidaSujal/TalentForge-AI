"""
TalentForge AI — Learning & Training Service (Subphase 5.7)
===========================================================
Domain orchestrator for deterministic skill-gap analysis, honest Decimal
readiness scoring, PromptGuard sanitization, gated ModelAlias.LARGE
learning-path generation via AIEngine, linear plan versioning, human
approval, TrainingRecord lifecycle management, and AuditLog recording.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AIServiceError,
    ConcurrencyError,
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    ValidationFailedError,
)
from app.db.models.learning_plan import ApprovalStatus, LearningPlan
from app.db.models.training_record import TrainingStatus
from app.db.repositories.audit import AuditRepository
from app.db.repositories.employee import EmployeeRepository
from app.db.repositories.learning import (
    LearningPlanRepository,
    TrainingRecordRepository,
)
from app.db.repositories.performance import PerformanceReviewRepository
from app.schemas.learning import (
    ADVISORY_NOTICE_TEXT,
    LearningPlanApprovalRequest,
    LearningPlanCreateRequest,
    LearningPlanDeleteResponse,
    LearningPlanListResponse,
    LearningPlanResponse,
    LearningPlanReviseRequest,
    PlanProgressSummary,
    TrainingRecordCreateRequest,
    TrainingRecordDeleteResponse,
    TrainingRecordListResponse,
    TrainingRecordResponse,
    TrainingRecordUpdateRequest,
)
from app.services.ai.orchestrator import AIEngine
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.preprocessing.necessity import AINecessityEvaluator
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.schemas import LearningPathOutput
from app.services.learning.analyzer import LearningAnalyzer

logger = logging.getLogger(__name__)

MAX_SUGGESTED_COURSES = 15
MAX_COURSE_ITEM_LEN = 255
MAX_REVIEW_SKILL_TAGS = 10
MAX_REVIEW_TAG_LEN = 50


class LearningService:
    """Domain orchestrator for Learning & Training Recommendations (Module 7)."""

    def __init__(self, ai_engine: Optional[AIEngine] = None) -> None:
        self._ai_engine: AIEngine = ai_engine or default_ai_engine

    @staticmethod
    def _scan_and_clean_text(value: Optional[str], field_name: str) -> Optional[str]:
        """Scan untrusted text for prompt injection and sanitize before AI/cache."""
        if value is None:
            return None
        if PromptGuard.scan_injection(value):
            raise PromptInjectionViolationError(
                f"Potential prompt injection detected in {field_name}."
            )
        cleaned = PromptGuard.sanitize(TextCleaner.clean_text(value).strip())
        return cleaned or None

    @classmethod
    def _scan_and_clean_skills(
        cls, skills: Sequence[str], field_name: str
    ) -> List[str]:
        """Scan and sanitize a list of skill strings before gap/AI/cache use."""
        cleaned_list: List[str] = []
        for raw in skills:
            cleaned = cls._scan_and_clean_text(raw, field_name)
            if cleaned:
                cleaned_list.append(cleaned)
        return cleaned_list

    @staticmethod
    def _validate_ai_learning_path(
        parsed_output: Any,
        fallback_target_role: str,
    ) -> Dict[str, Any]:
        """
        Validate LearningPathOutput bounds strictly without silent truncation.
        Raises AIServiceError if output is malformed or exceeds bounds.
        """
        if isinstance(parsed_output, LearningPathOutput):
            validated = parsed_output
        elif isinstance(parsed_output, dict):
            try:
                validated = LearningPathOutput.model_validate(parsed_output)
            except Exception as exc:
                raise AIServiceError(
                    f"Malformed AI learning_path output: {exc}"
                ) from exc
        else:
            raise AIServiceError(
                "Missing or invalid AI learning_path structured output."
            )

        if len(validated.suggested_courses) > MAX_SUGGESTED_COURSES:
            raise AIServiceError(
                f"AI suggested_courses count ({len(validated.suggested_courses)}) exceeds limit {MAX_SUGGESTED_COURSES}."
            )

        clean_courses: List[str] = []
        for item in validated.suggested_courses:
            text = item.strip()
            if not text or len(text) > MAX_COURSE_ITEM_LEN:
                raise AIServiceError(
                    f"AI suggested_courses item length ({len(text)}) invalid (must be 1..{MAX_COURSE_ITEM_LEN})."
                )
            clean_courses.append(text)

        return {
            "target_role": validated.target_role or fallback_target_role,
            "suggested_courses": clean_courses,
            "estimated_timeline_weeks": validated.estimated_timeline_weeks,
            "source": "ai_gateway",
            "advisory_notice": ADVISORY_NOTICE_TEXT,
        }

    async def _extract_allowlisted_review_tags(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        employee_id: uuid.UUID,
    ) -> List[str]:
        """
        Extract ONLY short normalized skill tags from latest PerformanceReview.development_areas.
        Never reads or forwards free-text narratives, ratings, or attendance.
        """
        review_repo = PerformanceReviewRepository(db, company_id)
        reviews, _ = await review_repo.list_reviews(
            skip=0,
            limit=1,
            employee_id=employee_id,
            sort_by="created_at",
            descending=True,
        )
        if not reviews:
            return []
        raw_areas = reviews[0].development_areas
        if isinstance(raw_areas, dict):
            raw_list = raw_areas.get("items", [])
        elif isinstance(raw_areas, list):
            raw_list = raw_areas
        else:
            return []
        if not isinstance(raw_list, list):
            return []
        tags: List[str] = []
        for entry in raw_list[:MAX_REVIEW_SKILL_TAGS]:
            if not isinstance(entry, str):
                continue
            stripped = entry.strip()
            if not stripped or len(stripped) > MAX_REVIEW_TAG_LEN:
                continue
            if PromptGuard.scan_injection(stripped):
                continue
            cleaned = PromptGuard.sanitize(TextCleaner.clean_text(stripped).strip())
            if cleaned:
                tags.append(cleaned)
        return tags

    async def _generate_or_build_path(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        target_role: str,
        current_skills: List[str],
        required_skills: List[str],
        missing_skills: List[str],
        readiness_assessable: bool,
        generate_ai_path: bool,
    ) -> Dict[str, Any]:
        """Route to AIEngine only when explicitly requested and necessity confirms a gap."""
        if not generate_ai_path or not readiness_assessable or not missing_skills:
            return LearningAnalyzer.build_deterministic_learning_path(
                target_role=target_role,
                missing_skills=missing_skills,
                readiness_assessable=readiness_assessable,
            )

        decision = AINecessityEvaluator.evaluate(
            "learning_path",
            {
                "current_skills": current_skills,
                "target_skills": required_skills,
            },
        )
        if not decision.ai_required:
            return LearningAnalyzer.build_deterministic_learning_path(
                target_role=target_role,
                missing_skills=missing_skills,
                readiness_assessable=readiness_assessable,
            )

        engine_result = await self._ai_engine.execute(
            db=db,
            company_id=company_id,
            task_type="learning_path",
            module="learning",
            prompt_variables={
                "skills_gap": ", ".join(missing_skills),
                "target_role": target_role,
            },
            user_id=user_id,
        )
        return self._validate_ai_learning_path(
            engine_result.validated_data, fallback_target_role=target_role
        )

    @staticmethod
    def _to_plan_response(
        plan: LearningPlan,
        employee_name: Optional[str] = None,
        training_summary: Optional[PlanProgressSummary] = None,
    ) -> LearningPlanResponse:
        analysis = plan.skill_gap_analysis or {}
        assessable = bool(analysis.get("readiness_assessable", True))
        assessment_status = str(analysis.get("assessment_status", "assessed"))
        return LearningPlanResponse(
            id=plan.id,
            employee_id=plan.employee_id,
            employee_name=employee_name,
            current_role=plan.current_role,
            target_role=plan.target_role,
            readiness_score=Decimal(str(plan.readiness_score)),
            readiness_assessable=assessable,
            assessment_status=assessment_status,
            skill_gap_analysis=analysis,
            learning_path_json=plan.learning_path_json or {},
            estimated_roi=plan.estimated_roi,
            version_number=plan.version_number or 1,
            previous_version_id=plan.previous_version_id,
            human_review_required=plan.human_review_required,
            approval_status=plan.approval_status,
            reviewed_by=plan.reviewed_by,
            reviewed_at=plan.reviewed_at,
            advisory_notice=ADVISORY_NOTICE_TEXT,
            training_summary=training_summary,
            created_at=plan.created_at,
            updated_at=plan.updated_at,
        )

    async def _build_plan_summary(
        self,
        record_repo: TrainingRecordRepository,
        plan_id: uuid.UUID,
    ) -> PlanProgressSummary:
        total, completed, avg_progress = await record_repo.compute_plan_progress_stats(
            plan_id
        )
        return PlanProgressSummary(
            total_records=total,
            completed_records=completed,
            average_progress_percent=avg_progress,
        )

    async def _record_audit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        action: str,
        entity_type: str,
        entity_id: uuid.UUID,
        metadata: Dict[str, Any],
    ) -> None:
        payload: Dict[str, Any] = {
            "user_id": user_id,
            "module": "learning",
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "metadata_json": metadata,
        }
        try:
            async with db.begin_nested():
                await AuditRepository(db, company_id).create(payload)
        except ForeignKeyViolationError:
            if user_id is not None:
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

    async def create_learning_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: LearningPlanCreateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> LearningPlanResponse:
        """Analyze skill gap locally and optionally generate an AI learning path."""
        emp_repo = EmployeeRepository(db, company_id)
        employee = await emp_repo.get(payload.employee_id)
        if employee is None:
            raise NotFoundError("Employee", payload.employee_id)

        raw_target_role = payload.target_role or employee.target_role or employee.role
        clean_target_role = self._scan_and_clean_text(raw_target_role, "target_role")
        if not clean_target_role:
            raise ValidationFailedError(
                "target_role is required.",
                user_message="A valid target role is required.",
            )

        clean_required = self._scan_and_clean_skills(
            payload.required_skills, "required_skills"
        )
        self._scan_and_clean_text(payload.notes, "notes")

        review_tags: List[str] = []
        if payload.include_review_skill_tags:
            review_tags = await self._extract_allowlisted_review_tags(
                db, company_id, employee.id
            )

        gap = LearningAnalyzer.analyze_skill_gap(
            current_skills=employee.current_skills or [],
            required_skills=clean_required,
            review_skill_tags=review_tags,
        )

        learning_path_json = await self._generate_or_build_path(
            db=db,
            company_id=company_id,
            user_id=user_id,
            target_role=clean_target_role,
            current_skills=gap.current_skills,
            required_skills=gap.required_skills,
            missing_skills=gap.missing_skills,
            readiness_assessable=gap.readiness_assessable,
            generate_ai_path=payload.generate_ai_path,
        )

        plan_repo = LearningPlanRepository(db, company_id)
        plan = await plan_repo.create(
            {
                "employee_id": employee.id,
                "current_role": employee.role,
                "target_role": clean_target_role,
                "readiness_score": gap.readiness_score,
                "skill_gap_analysis": gap.to_analysis_dict(),
                "learning_path_json": learning_path_json,
                "estimated_roi": None,
                "version_number": 1,
                "previous_version_id": None,
                "human_review_required": True,
                "approval_status": ApprovalStatus.PENDING,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="create_learning_plan",
            entity_type="LearningPlan",
            entity_id=plan.id,
            metadata={
                "employee_id": str(employee.id),
                "version_number": 1,
                "assessment_status": gap.assessment_status,
                "ai_requested": payload.generate_ai_path,
            },
        )

        emp_name = f"{employee.first_name} {employee.last_name}".strip()
        return self._to_plan_response(
            plan,
            employee_name=emp_name,
            training_summary=PlanProgressSummary(),
        )

    async def revise_learning_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        payload: LearningPlanReviseRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> LearningPlanResponse:
        """Create the next linear revision of a LearningPlan using FOR UPDATE locking."""
        plan_repo = LearningPlanRepository(db, company_id)
        parent = await plan_repo.get_for_update(plan_id)
        if parent is None:
            raise NotFoundError("LearningPlan", plan_id)

        if await plan_repo.has_active_child_revision(plan_id):
            raise ConcurrencyError(
                f"LearningPlan {plan_id} already has a newer revision."
            )

        emp_repo = EmployeeRepository(db, company_id)
        employee = await emp_repo.get(parent.employee_id)
        if employee is None:
            raise NotFoundError("Employee", parent.employee_id)

        raw_target_role = payload.target_role or parent.target_role
        clean_target_role = self._scan_and_clean_text(raw_target_role, "target_role")
        if not clean_target_role:
            raise ValidationFailedError(
                "target_role is required.",
                user_message="A valid target role is required.",
            )

        parent_required = list(
            (parent.skill_gap_analysis or {}).get("required_skills", [])
        )
        raw_required = (
            payload.required_skills
            if payload.required_skills is not None
            else parent_required
        )
        clean_required = self._scan_and_clean_skills(raw_required, "required_skills")
        self._scan_and_clean_text(payload.notes, "notes")

        review_tags: List[str] = []
        if payload.include_review_skill_tags:
            review_tags = await self._extract_allowlisted_review_tags(
                db, company_id, employee.id
            )

        gap = LearningAnalyzer.analyze_skill_gap(
            current_skills=employee.current_skills or [],
            required_skills=clean_required,
            review_skill_tags=review_tags,
        )

        learning_path_json = await self._generate_or_build_path(
            db=db,
            company_id=company_id,
            user_id=user_id,
            target_role=clean_target_role,
            current_skills=gap.current_skills,
            required_skills=gap.required_skills,
            missing_skills=gap.missing_skills,
            readiness_assessable=gap.readiness_assessable,
            generate_ai_path=payload.generate_ai_path,
        )

        next_version = (parent.version_number or 1) + 1
        revised = await plan_repo.create(
            {
                "employee_id": employee.id,
                "current_role": employee.role,
                "target_role": clean_target_role,
                "readiness_score": gap.readiness_score,
                "skill_gap_analysis": gap.to_analysis_dict(),
                "learning_path_json": learning_path_json,
                "estimated_roi": parent.estimated_roi,
                "version_number": next_version,
                "previous_version_id": parent.id,
                "human_review_required": True,
                "approval_status": ApprovalStatus.PENDING,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="revise_learning_plan",
            entity_type="LearningPlan",
            entity_id=revised.id,
            metadata={
                "previous_version_id": str(parent.id),
                "version_number": next_version,
                "assessment_status": gap.assessment_status,
            },
        )

        emp_name = f"{employee.first_name} {employee.last_name}".strip()
        return self._to_plan_response(
            revised,
            employee_name=emp_name,
            training_summary=PlanProgressSummary(),
        )

    async def get_learning_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
    ) -> LearningPlanResponse:
        """Fetch a single tenant-scoped learning plan with progress summary."""
        plan_repo = LearningPlanRepository(db, company_id)
        plan = await plan_repo.get(plan_id)
        if plan is None:
            raise NotFoundError("LearningPlan", plan_id)

        emp_repo = EmployeeRepository(db, company_id)
        employee = await emp_repo.get(plan.employee_id)
        emp_name = (
            f"{employee.first_name} {employee.last_name}".strip()
            if employee is not None
            else None
        )
        record_repo = TrainingRecordRepository(db, company_id)
        summary = await self._build_plan_summary(record_repo, plan.id)
        return self._to_plan_response(
            plan, employee_name=emp_name, training_summary=summary
        )

    async def list_learning_plans(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        approval_status: Optional[ApprovalStatus] = None,
        target_role: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> LearningPlanListResponse:
        """Return paginated tenant-scoped learning plans."""
        plan_repo = LearningPlanRepository(db, company_id)
        plans, total = await plan_repo.list_plans(
            skip=skip,
            limit=limit,
            employee_id=employee_id,
            approval_status=approval_status,
            target_role=target_role,
            sort_by=sort_by,
            descending=descending,
        )
        emp_repo = EmployeeRepository(db, company_id)
        record_repo = TrainingRecordRepository(db, company_id)

        emp_names: Dict[uuid.UUID, str] = {}
        items: List[LearningPlanResponse] = []
        for plan in plans:
            if plan.employee_id not in emp_names:
                emp = await emp_repo.get(plan.employee_id)
                if emp is not None:
                    emp_names[plan.employee_id] = (
                        f"{emp.first_name} {emp.last_name}".strip()
                    )
            summary = await self._build_plan_summary(record_repo, plan.id)
            items.append(
                self._to_plan_response(
                    plan,
                    employee_name=emp_names.get(plan.employee_id),
                    training_summary=summary,
                )
            )

        return LearningPlanListResponse(
            items=items,
            total=total,
            skip=max(skip, 0),
            limit=min(max(limit, 1), 100),
        )

    async def get_plan_versions(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
    ) -> List[LearningPlanResponse]:
        """Return the linear version history for a tenant-scoped learning plan."""
        plan_repo = LearningPlanRepository(db, company_id)
        chain = await plan_repo.get_version_chain(plan_id)
        if not chain:
            raise NotFoundError("LearningPlan", plan_id)
        return [self._to_plan_response(item) for item in chain]

    async def review_learning_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        payload: LearningPlanApprovalRequest,
        reviewer_id: Optional[uuid.UUID] = None,
    ) -> LearningPlanResponse:
        """Record explicit human approval or rejection for an advisory learning plan."""
        plan_repo = LearningPlanRepository(db, company_id)
        plan = await plan_repo.get_for_update(plan_id)
        if plan is None:
            raise NotFoundError("LearningPlan", plan_id)
        if plan.approval_status != ApprovalStatus.PENDING:
            raise ValidationFailedError(
                f"LearningPlan {plan_id} is already {plan.approval_status.value}.",
                user_message="Only pending learning plans can be reviewed.",
            )

        now = datetime.now(timezone.utc)
        updated = await plan_repo.update(
            plan.id,
            {
                "approval_status": payload.approval_status,
                "human_review_required": False,
                "reviewed_by": reviewer_id,
                "reviewed_at": now,
                "updated_by": reviewer_id,
            },
        )
        if updated is None:
            raise NotFoundError("LearningPlan", plan_id)
        await db.refresh(updated)

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=reviewer_id,
            action="review_learning_plan",
            entity_type="LearningPlan",
            entity_id=updated.id,
            metadata={"approval_status": payload.approval_status.value},
        )

        record_repo = TrainingRecordRepository(db, company_id)
        summary = await self._build_plan_summary(record_repo, updated.id)
        return self._to_plan_response(updated, training_summary=summary)

    async def delete_learning_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> LearningPlanDeleteResponse:
        """Soft-delete a tenant-scoped learning plan."""
        plan_repo = LearningPlanRepository(db, company_id)
        deleted = await plan_repo.delete(plan_id)
        if not deleted:
            raise NotFoundError("LearningPlan", plan_id)

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="delete_learning_plan",
            entity_type="LearningPlan",
            entity_id=plan_id,
            metadata={"soft_deleted": True},
        )
        return LearningPlanDeleteResponse(id=plan_id, deleted=True)

    async def create_training_record(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: TrainingRecordCreateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> TrainingRecordResponse:
        """Enroll an employee in a training course with strict tenant/plan checks."""
        emp_repo = EmployeeRepository(db, company_id)
        employee = await emp_repo.get(payload.employee_id)
        if employee is None:
            raise NotFoundError("Employee", payload.employee_id)

        if payload.plan_id is not None:
            plan_repo = LearningPlanRepository(db, company_id)
            plan = await plan_repo.get(payload.plan_id)
            if plan is None:
                raise NotFoundError("LearningPlan", payload.plan_id)
            if plan.employee_id != payload.employee_id:
                raise ValidationFailedError(
                    "plan_id does not belong to the specified employee_id.",
                    user_message="Learning plan does not belong to the selected employee.",
                )

        initial_status = (
            TrainingStatus.IN_PROGRESS
            if payload.started_at is not None
            else TrainingStatus.NOT_STARTED
        )

        record_repo = TrainingRecordRepository(db, company_id)
        record = await record_repo.create(
            {
                "employee_id": payload.employee_id,
                "plan_id": payload.plan_id,
                "course_name": payload.course_name,
                "provider": payload.provider,
                "skill_targeted": payload.skill_targeted,
                "status": initial_status,
                "progress_percent": Decimal("0.00"),
                "cost": payload.cost,
                "started_at": payload.started_at,
                "completed_at": None,
                "certificate_url": payload.certificate_url,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="create_training_record",
            entity_type="TrainingRecord",
            entity_id=record.id,
            metadata={
                "employee_id": str(payload.employee_id),
                "plan_id": str(payload.plan_id) if payload.plan_id else None,
                "status": initial_status.value,
            },
        )
        return TrainingRecordResponse.model_validate(record)

    async def update_training_record(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        record_id: uuid.UUID,
        payload: TrainingRecordUpdateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> TrainingRecordResponse:
        """Update training record status/progress/dates with lifecycle validation."""
        record_repo = TrainingRecordRepository(db, company_id)
        existing = await record_repo.get(record_id)
        if existing is None:
            raise NotFoundError("TrainingRecord", record_id)

        new_status, new_progress, new_started, new_completed = (
            LearningAnalyzer.reconcile_record_progress(
                current_status=existing.status,
                current_progress=Decimal(str(existing.progress_percent)),
                current_started_at=existing.started_at,
                current_completed_at=existing.completed_at,
                target_status=payload.status,
                target_progress=payload.progress_percent,
                started_at=payload.started_at,
                completed_at=payload.completed_at,
            )
        )

        updates: Dict[str, Any] = {
            "status": new_status,
            "progress_percent": new_progress,
            "started_at": new_started,
            "completed_at": new_completed,
            "updated_by": user_id,
        }
        if payload.cost is not None:
            updates["cost"] = payload.cost
        if "certificate_url" in payload.model_fields_set:
            updates["certificate_url"] = payload.certificate_url

        updated = await record_repo.update(existing.id, updates)
        if updated is None:
            raise NotFoundError("TrainingRecord", record_id)
        await db.refresh(updated)

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="update_training_record",
            entity_type="TrainingRecord",
            entity_id=updated.id,
            metadata={
                "status": new_status.value,
                "progress_percent": str(new_progress),
            },
        )
        return TrainingRecordResponse.model_validate(updated)

    async def list_training_records(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        employee_id: Optional[uuid.UUID] = None,
        plan_id: Optional[uuid.UUID] = None,
        status: Optional[TrainingStatus] = None,
        skill_targeted: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> TrainingRecordListResponse:
        """Return paginated tenant-scoped training records."""
        record_repo = TrainingRecordRepository(db, company_id)
        records, total = await record_repo.list_records(
            skip=skip,
            limit=limit,
            employee_id=employee_id,
            plan_id=plan_id,
            status=status,
            skill_targeted=skill_targeted,
            sort_by=sort_by,
            descending=descending,
        )
        return TrainingRecordListResponse(
            items=[TrainingRecordResponse.model_validate(r) for r in records],
            total=total,
            skip=max(skip, 0),
            limit=min(max(limit, 1), 100),
        )

    async def delete_training_record(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        record_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> TrainingRecordDeleteResponse:
        """Soft-delete a tenant-scoped training record."""
        record_repo = TrainingRecordRepository(db, company_id)
        deleted = await record_repo.delete(record_id)
        if not deleted:
            raise NotFoundError("TrainingRecord", record_id)

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="delete_training_record",
            entity_type="TrainingRecord",
            entity_id=record_id,
            metadata={"soft_deleted": True},
        )
        return TrainingRecordDeleteResponse(id=record_id, deleted=True)


def get_learning_service() -> LearningService:
    """FastAPI dependency provider for LearningService."""
    return LearningService()
