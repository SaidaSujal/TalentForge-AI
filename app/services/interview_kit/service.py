"""
TalentForge AI — Interview Kit Service (Subphase 5.8)
======================================================
Domain orchestrator for deterministic InterviewKit assembly, fairness
validation, PromptGuard sanitization, gated ModelAlias.SMALL question
drafting via AIEngine, approved-template cloning, FOR UPDATE linear
versioning, human-in-the-loop approval, ReportLab PDF export, and AuditLog.
"""

from __future__ import annotations

import copy
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AIServiceError,
    ConcurrencyError,
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    ValidationFailedError,
)
from app.db.models.employee import ExperienceLevel
from app.db.models.interview_kit import ApprovalStatus, InterviewKit
from app.db.repositories.audit import AuditRepository
from app.db.repositories.interview_kit import InterviewKitRepository
from app.schemas.interview_kit import (
    ADVISORY_INTERVIEW_NOTICE,
    InterviewKitApprovalRequest,
    InterviewKitCreateRequest,
    InterviewKitDeleteResponse,
    InterviewKitListResponse,
    InterviewKitResponse,
    InterviewKitReviseRequest,
    InterviewKitUpdateRequest,
    PanelMemberInput,
)
from app.services.ai.orchestrator import AIEngine
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.schemas import InterviewKitOutput
from app.services.interview_kit.builder import InterviewKitBuilder
from app.services.interview_kit.pdf_export import build_interview_kit_pdf_bytes

logger = logging.getLogger(__name__)

MAX_AI_QUESTIONS = 20


class InterviewKitService:
    """Domain orchestrator for Interview Kit Generator (Module 8)."""

    def __init__(self, ai_engine: Optional[AIEngine] = None) -> None:
        self._ai_engine: AIEngine = ai_engine or default_ai_engine

    @staticmethod
    def _scan_and_clean(value: str, field_name: str) -> str:
        """Scan untrusted text for prompt injection and sanitize before AI/cache."""
        if PromptGuard.scan_injection(value):
            raise PromptInjectionViolationError(
                f"Potential prompt injection detected in {field_name}."
            )
        cleaned = PromptGuard.sanitize(TextCleaner.clean_text(value).strip())
        if not cleaned:
            raise ValidationFailedError(
                f"{field_name} cannot be empty after sanitization.",
                user_message=f"{field_name} cannot be empty.",
            )
        return cleaned

    @classmethod
    def _scan_and_clean_skills(cls, skills: Sequence[str]) -> List[str]:
        return [cls._scan_and_clean(s, "key_skills") for s in skills]

    @staticmethod
    def _validate_and_map_ai_questions(
        parsed_output: Any,
        experience_level: ExperienceLevel,
    ) -> List[Dict[str, Any]]:
        """
        Validate InterviewKitOutput bounds (1..20) and fairness without silent truncation.
        Preserves valid AI question, target_skill, and evaluation_rubric content.
        """
        if isinstance(parsed_output, InterviewKitOutput):
            validated = parsed_output
        elif isinstance(parsed_output, dict):
            try:
                validated = InterviewKitOutput.model_validate(parsed_output)
            except Exception as exc:
                raise AIServiceError(
                    f"Malformed AI interview_kit output: {exc}"
                ) from exc
        else:
            raise AIServiceError(
                "Missing or invalid AI interview_kit structured output."
            )

        if len(validated.questions) > MAX_AI_QUESTIONS:
            raise AIServiceError(
                f"AI interview_kit returned {len(validated.questions)} questions, exceeding limit {MAX_AI_QUESTIONS}."
            )

        difficulty_map = {
            ExperienceLevel.JUNIOR: "foundational",
            ExperienceLevel.MID: "intermediate",
            ExperienceLevel.SENIOR: "advanced",
            ExperienceLevel.LEAD: "strategic",
            ExperienceLevel.DIRECTOR: "executive",
        }
        difficulty = difficulty_map[experience_level]

        mapped: List[Dict[str, Any]] = []
        for idx, item in enumerate(validated.questions, start=1):
            try:
                InterviewKitBuilder.validate_fairness(item.question, "ai_question")
                InterviewKitBuilder.validate_fairness(
                    item.target_skill, "ai_target_skill"
                )
                InterviewKitBuilder.validate_fairness(
                    item.evaluation_rubric, "ai_evaluation_rubric"
                )
            except ValidationFailedError as exc:
                raise AIServiceError(
                    f"AI output rejected by fairness validator: {exc.message}"
                ) from exc

            mapped.append(
                {
                    "id": f"q-ai-{idx}",
                    "category": "technical",
                    "difficulty": difficulty,
                    "target_skill": item.target_skill,
                    "question": item.question,
                    "expected_answer_points": [
                        "Evaluation guidance only: verify concrete, role-relevant evidence."
                    ],
                    "evaluation_rubric": item.evaluation_rubric,
                    "caution_notes": (
                        f"Follow up if {item.target_skill} explanation lacks concrete evidence."
                    ),
                }
            )
        return mapped

    async def _generate_ai_questions(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        job_role: str,
        experience_level: ExperienceLevel,
        skills: Sequence[str],
    ) -> List[Dict[str, Any]]:
        """
        Invoke AIEngine (ModelAlias.SMALL) with minimal non-PII role/skill/level inputs.
        Never sends panel_members or candidate info.
        """
        skills_with_level = f"{', '.join(skills)} | level: {experience_level.value}"
        engine_result = await self._ai_engine.execute(
            db=db,
            company_id=company_id,
            task_type="interview_kit",
            module="interview_kit",
            prompt_variables={
                "job_title": job_role,
                "skills_list": skills_with_level,
            },
            user_id=user_id,
        )
        return self._validate_and_map_ai_questions(
            engine_result.validated_data, experience_level
        )

    @staticmethod
    def _to_response(kit: InterviewKit) -> InterviewKitResponse:
        return InterviewKitResponse(
            id=kit.id,
            job_role=kit.job_role,
            department=kit.department,
            experience_level=kit.experience_level,
            duration_minutes=kit.duration_minutes,
            key_skills=kit.key_skills or {},
            interview_structure=kit.interview_structure,
            question_bank=kit.question_bank or {},
            evaluation_rubric=kit.evaluation_rubric,
            panel_guide=kit.panel_guide,
            is_template=kit.is_template,
            version_number=kit.version_number or 1,
            previous_version_id=kit.previous_version_id,
            human_review_required=kit.human_review_required,
            approval_status=kit.approval_status,
            reviewed_by=kit.reviewed_by,
            reviewed_at=kit.reviewed_at,
            advisory_notice=ADVISORY_INTERVIEW_NOTICE,
            created_at=kit.created_at,
            updated_at=kit.updated_at,
        )

    async def _record_audit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        action: str,
        entity_id: uuid.UUID,
        metadata: Dict[str, Any],
    ) -> None:
        payload: Dict[str, Any] = {
            "user_id": user_id,
            "module": "interview_kit",
            "action": action,
            "entity_type": "InterviewKit",
            "entity_id": entity_id,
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

    @staticmethod
    def _panel_dicts(panel: Sequence[PanelMemberInput]) -> List[Dict[str, str]]:
        return [{"name": m.name, "role": m.role} for m in panel]

    async def create_interview_kit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: InterviewKitCreateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> InterviewKitResponse:
        """Create version 1 of an interview kit (deterministic, cloned, or explicit AI)."""
        clean_role = self._scan_and_clean(payload.job_role, "job_role")
        clean_dept = self._scan_and_clean(payload.department, "department")
        clean_skills = self._scan_and_clean_skills(payload.key_skills)

        repo = InterviewKitRepository(db, company_id)
        cloned_questions: Optional[List[Dict[str, Any]]] = None
        source = "deterministic_builder"

        if payload.template_id is not None:
            tpl = await repo.get(payload.template_id)
            if tpl is None:
                raise NotFoundError("InterviewKit", payload.template_id)
            if not tpl.is_template or tpl.approval_status != ApprovalStatus.APPROVED:
                raise ValidationFailedError(
                    "Only approved reusable templates can be cloned.",
                    user_message="Only approved reusable templates can be cloned.",
                )
            raw_qs = (tpl.question_bank or {}).get("questions", [])
            if not isinstance(raw_qs, list) or not raw_qs:
                raise ValidationFailedError(
                    "Source template has no valid questions to clone.",
                    user_message="Source template has no valid questions to clone.",
                )
            cloned_questions = copy.deepcopy(raw_qs)
            source = f"cloned_template:{tpl.id}"
        elif payload.generate_ai_questions:
            cloned_questions = await self._generate_ai_questions(
                db=db,
                company_id=company_id,
                user_id=user_id,
                job_role=clean_role,
                experience_level=payload.experience_level,
                skills=clean_skills,
            )
            source = "ai_gateway"

        assembled = InterviewKitBuilder.assemble_kit(
            job_role=clean_role,
            department=clean_dept,
            experience_level=payload.experience_level,
            duration_minutes=payload.duration_minutes,
            key_skills=clean_skills,
            panel_members=self._panel_dicts(payload.panel_members),
            ai_questions=cloned_questions,
            source=source,
        )

        kit = await repo.create(
            {
                "job_role": clean_role,
                "department": clean_dept,
                "experience_level": payload.experience_level,
                "duration_minutes": payload.duration_minutes,
                "key_skills": assembled["key_skills"],
                "interview_structure": assembled["interview_structure"],
                "question_bank": assembled["question_bank"],
                "evaluation_rubric": assembled["evaluation_rubric"],
                "panel_guide": assembled["panel_guide"],
                "is_template": payload.is_template,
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
            action="create_interview_kit",
            entity_id=kit.id,
            metadata={
                "version_number": 1,
                "is_template": payload.is_template,
                "source": source,
            },
        )
        return self._to_response(kit)

    async def revise_interview_kit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
        payload: InterviewKitReviseRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> InterviewKitResponse:
        """Create next linear revision using FOR UPDATE lock and active-child check."""
        repo = InterviewKitRepository(db, company_id)
        parent = await repo.get_for_update(kit_id)
        if parent is None:
            raise NotFoundError("InterviewKit", kit_id)

        if await repo.has_active_child_revision(kit_id):
            raise ConcurrencyError(
                f"InterviewKit {kit_id} already has an active child revision."
            )

        clean_role = self._scan_and_clean(
            payload.job_role or parent.job_role, "job_role"
        )
        clean_dept = self._scan_and_clean(
            payload.department or parent.department, "department"
        )
        level = payload.experience_level or parent.experience_level
        duration = payload.duration_minutes or parent.duration_minutes
        parent_skills = list((parent.key_skills or {}).get("skills", []))
        clean_skills = self._scan_and_clean_skills(
            payload.key_skills if payload.key_skills is not None else parent_skills
        )
        is_template = (
            payload.is_template
            if payload.is_template is not None
            else parent.is_template
        )

        ai_questions: Optional[List[Dict[str, Any]]] = None
        source = "deterministic_builder"
        if payload.generate_ai_questions:
            ai_questions = await self._generate_ai_questions(
                db=db,
                company_id=company_id,
                user_id=user_id,
                job_role=clean_role,
                experience_level=level,
                skills=clean_skills,
            )
            source = "ai_gateway"

        panel_dicts = (
            self._panel_dicts(payload.panel_members)
            if payload.panel_members is not None
            else []
        )
        assembled = InterviewKitBuilder.assemble_kit(
            job_role=clean_role,
            department=clean_dept,
            experience_level=level,
            duration_minutes=duration,
            key_skills=clean_skills,
            panel_members=panel_dicts,
            ai_questions=ai_questions,
            source=source,
        )

        next_version = (parent.version_number or 1) + 1
        revised = await repo.create(
            {
                "job_role": clean_role,
                "department": clean_dept,
                "experience_level": level,
                "duration_minutes": duration,
                "key_skills": assembled["key_skills"],
                "interview_structure": assembled["interview_structure"],
                "question_bank": assembled["question_bank"],
                "evaluation_rubric": assembled["evaluation_rubric"],
                "panel_guide": assembled["panel_guide"],
                "is_template": is_template,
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
            action="revise_interview_kit",
            entity_id=revised.id,
            metadata={
                "previous_version_id": str(parent.id),
                "version_number": next_version,
                "source": source,
            },
        )
        return self._to_response(revised)

    async def get_interview_kit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
    ) -> InterviewKitResponse:
        """Fetch a single tenant-scoped interview kit."""
        repo = InterviewKitRepository(db, company_id)
        kit = await repo.get(kit_id)
        if kit is None:
            raise NotFoundError("InterviewKit", kit_id)
        return self._to_response(kit)

    async def list_interview_kits(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        job_role: Optional[str] = None,
        department: Optional[str] = None,
        experience_level: Optional[ExperienceLevel] = None,
        approval_status: Optional[ApprovalStatus] = None,
        is_template: Optional[bool] = None,
        skill_query: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> InterviewKitListResponse:
        """Return paginated tenant-scoped interview kits and templates."""
        repo = InterviewKitRepository(db, company_id)
        kits, total = await repo.list_kits(
            skip=skip,
            limit=limit,
            job_role=job_role,
            department=department,
            experience_level=experience_level,
            approval_status=approval_status,
            is_template=is_template,
            skill_query=skill_query,
            sort_by=sort_by,
            descending=descending,
        )
        return InterviewKitListResponse(
            items=[self._to_response(k) for k in kits],
            total=total,
            skip=max(skip, 0),
            limit=min(max(limit, 1), 100),
        )

    async def get_kit_versions(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
    ) -> List[InterviewKitResponse]:
        """Return linear version history for a tenant-scoped interview kit."""
        repo = InterviewKitRepository(db, company_id)
        chain = await repo.get_version_chain(kit_id)
        if not chain:
            raise NotFoundError("InterviewKit", kit_id)
        return [self._to_response(item) for item in chain]

    async def update_interview_kit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
        payload: InterviewKitUpdateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> InterviewKitResponse:
        """Update draft metadata ONLY while kit is PENDING."""
        repo = InterviewKitRepository(db, company_id)
        kit = await repo.get_for_update(kit_id)
        if kit is None:
            raise NotFoundError("InterviewKit", kit_id)
        if kit.approval_status != ApprovalStatus.PENDING:
            raise ValidationFailedError(
                "Approved or rejected interview kits cannot be mutated directly.",
                user_message="Approved or rejected kits are immutable; create a revision instead.",
            )

        updates: Dict[str, Any] = {"updated_by": user_id}
        if payload.is_template is not None:
            updates["is_template"] = payload.is_template
        if payload.duration_minutes is not None:
            phases = InterviewKitBuilder.allocate_duration(payload.duration_minutes)
            structure = copy.deepcopy(kit.interview_structure or {})
            structure["total_duration_minutes"] = payload.duration_minutes
            structure["phases"] = phases
            updates["duration_minutes"] = payload.duration_minutes
            updates["interview_structure"] = structure
        if payload.panel_members is not None:
            questions = (kit.question_bank or {}).get("questions", [])
            updates["panel_guide"] = InterviewKitBuilder.build_panel_guide(
                self._panel_dicts(payload.panel_members), questions
            )

        updated = await repo.update(kit.id, updates)
        if updated is None:
            raise NotFoundError("InterviewKit", kit_id)
        await db.refresh(updated)

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="update_interview_kit",
            entity_id=updated.id,
            metadata={"updated_fields": sorted(updates.keys())},
        )
        return self._to_response(updated)

    async def review_interview_kit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
        payload: InterviewKitApprovalRequest,
        reviewer_id: Optional[uuid.UUID] = None,
    ) -> InterviewKitResponse:
        """Record explicit human approval or rejection for a PENDING interview kit."""
        repo = InterviewKitRepository(db, company_id)
        kit = await repo.get_for_update(kit_id)
        if kit is None:
            raise NotFoundError("InterviewKit", kit_id)
        if kit.approval_status != ApprovalStatus.PENDING:
            raise ValidationFailedError(
                f"InterviewKit {kit_id} is already {kit.approval_status.value}.",
                user_message="Only pending interview kits can be reviewed.",
            )

        now = datetime.now(timezone.utc)
        updated = await repo.update(
            kit.id,
            {
                "approval_status": payload.approval_status,
                "human_review_required": False,
                "reviewed_by": reviewer_id,
                "reviewed_at": now,
                "updated_by": reviewer_id,
            },
        )
        if updated is None:
            raise NotFoundError("InterviewKit", kit_id)
        await db.refresh(updated)

        audit_meta: Dict[str, Any] = {"approval_status": payload.approval_status.value}
        if payload.review_notes:
            audit_meta["review_notes"] = payload.review_notes

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=reviewer_id,
            action="review_interview_kit",
            entity_id=updated.id,
            metadata=audit_meta,
        )
        return self._to_response(updated)

    async def delete_interview_kit(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> InterviewKitDeleteResponse:
        """Soft-delete a tenant-scoped interview kit."""
        repo = InterviewKitRepository(db, company_id)
        deleted = await repo.delete(kit_id)
        if not deleted:
            raise NotFoundError("InterviewKit", kit_id)

        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="delete_interview_kit",
            entity_id=kit_id,
            metadata={"soft_deleted": True},
        )
        return InterviewKitDeleteResponse(id=kit_id, deleted=True)

    async def export_interview_kit_pdf(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        kit_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> Tuple[bytes, str]:
        """Render an in-memory PDF for a tenant-scoped interview kit."""
        repo = InterviewKitRepository(db, company_id)
        kit = await repo.get(kit_id)
        if kit is None:
            raise NotFoundError("InterviewKit", kit_id)

        pdf_bytes = build_interview_kit_pdf_bytes(kit)
        await self._record_audit(
            db=db,
            company_id=company_id,
            user_id=user_id,
            action="export_interview_kit_pdf",
            entity_id=kit.id,
            metadata={"approval_status": kit.approval_status.value},
        )
        filename = f"interview-kit-{kit.id}.pdf"
        return pdf_bytes, filename


def get_interview_kit_service() -> InterviewKitService:
    """FastAPI dependency provider for InterviewKitService."""
    return InterviewKitService()
