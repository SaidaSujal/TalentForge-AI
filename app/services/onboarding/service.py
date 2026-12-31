"""
TalentForge AI — Employee Management & Onboarding Services (Subphase 5.4)
=========================================================================
Domain orchestration for tenant-scoped Employee CRUD, AI-assisted Onboarding
Plan generation (ModelAlias.SMALL), deterministic task/draft generation,
server-side Decimal progress & status calculation, and safe PDF export.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AIServiceError,
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    RecordAlreadyExistsError,
    ValidationFailedError,
)
from app.db.models.employee import Employee, EmployeeStatus, ExperienceLevel, WorkMode
from app.db.models.onboarding_plan import OnboardingPlan, OnboardingStatus
from app.db.models.onboarding_task import (
    OnboardingTask,
    OnboardingTaskCategory,
    TaskStatus,
)
from app.db.repositories.audit import AuditRepository
from app.db.repositories.employee import EmployeeRepository
from app.db.repositories.onboarding import (
    OnboardingPlanRepository,
    OnboardingTaskRepository,
)
from app.schemas.employee import EmployeeCreateRequest, EmployeeUpdateRequest
from app.schemas.onboarding import (
    OnboardingGenerateRequest,
    OnboardingPlanResponse,
    OnboardingPlanStatusUpdateRequest,
    OnboardingTaskCreateRequest,
    OnboardingTaskResponse,
    OnboardingTaskUpdateRequest,
)
from app.services.ai.orchestrator import AIEngine
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.schemas import OnboardingPlanOutput
from app.services.onboarding.pdf_export import build_onboarding_pdf_bytes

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


class EmployeeService:
    """Domain orchestrator for tenant-scoped Employee Management."""

    async def _validate_manager(
        self,
        repo: EmployeeRepository,
        manager_id: Optional[uuid.UUID],
        self_employee_id: Optional[uuid.UUID] = None,
    ) -> None:
        if manager_id is None:
            return
        if self_employee_id is not None and manager_id == self_employee_id:
            raise ValidationFailedError("An employee cannot be their own manager.")
        manager = await repo.get(manager_id)
        if not manager:
            raise NotFoundError(
                "Specified manager was not found in the current tenant."
            )

    async def create_employee(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: EmployeeCreateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> Employee:
        """Create a new tenant employee after validating uniqueness and manager."""
        repo = EmployeeRepository(db, company_id)
        normalized_email = str(payload.email).strip().lower()
        existing = await repo.get_by_email(normalized_email, include_deleted=True)
        if existing:
            raise RecordAlreadyExistsError(
                "An employee with this corporate email already exists."
            )
        await self._validate_manager(repo, payload.manager_id)

        data = payload.model_dump()
        data["email"] = normalized_email
        if user_id is not None:
            data["created_by"] = user_id
            data["updated_by"] = user_id

        employee = await repo.create(data)
        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "employees",
                "action": "employee_created",
                "entity_type": "employees",
                "entity_id": str(employee.id),
                "user_id": user_id,
                "metadata_json": {"status": employee.status.value},
            },
        )
        return employee

    async def list_employees(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        department: Optional[str] = None,
        status: Optional[EmployeeStatus] = None,
        work_mode: Optional[WorkMode] = None,
        experience_level: Optional[ExperienceLevel] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[Employee], int]:
        """List active employees scoped to the current tenant."""
        repo = EmployeeRepository(db, company_id)
        return await repo.list_employees(
            skip=skip,
            limit=limit,
            department=department,
            status=status,
            work_mode=work_mode,
            experience_level=experience_level,
            search=search,
            sort_by=sort_by,
            descending=descending,
        )

    async def get_employee(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        employee_id: uuid.UUID,
    ) -> Employee:
        """Retrieve a single active tenant employee or raise NotFoundError."""
        repo = EmployeeRepository(db, company_id)
        employee = await repo.get(employee_id)
        if not employee:
            raise NotFoundError("Employee not found.")
        return employee

    async def update_employee(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        employee_id: uuid.UUID,
        payload: EmployeeUpdateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> Employee:
        """Update an active employee after validating active state, email, and manager."""
        repo = EmployeeRepository(db, company_id)
        existing = await repo.get(employee_id)
        if not existing:
            raise NotFoundError("Employee not found.")

        updates = payload.model_dump(exclude_unset=True)
        if "email" in updates and updates["email"] is not None:
            normalized_email = str(updates["email"]).strip().lower()
            updates["email"] = normalized_email
            if normalized_email != existing.email.lower():
                dup = await repo.get_by_email(normalized_email, include_deleted=True)
                if dup and dup.id != employee_id:
                    raise RecordAlreadyExistsError(
                        "An employee with this corporate email already exists."
                    )

        if "manager_id" in updates:
            await self._validate_manager(
                repo, updates["manager_id"], self_employee_id=employee_id
            )

        if user_id is not None:
            updates["updated_by"] = user_id

        updated = await repo.update(employee_id, updates)
        if not updated:
            raise NotFoundError("Employee not found.")
        await db.refresh(updated)

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "employees",
                "action": "employee_updated",
                "entity_type": "employees",
                "entity_id": str(updated.id),
                "user_id": user_id,
                "metadata_json": {"updated_fields": sorted(updates.keys())},
            },
        )
        return updated

    async def delete_employee(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        employee_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> bool:
        """
        Soft-delete an active employee and orchestrate cascade soft-deletion
        of any active OnboardingPlan and child tasks in the same transaction.
        """
        emp_repo = EmployeeRepository(db, company_id)
        plan_repo = OnboardingPlanRepository(db, company_id)

        employee = await emp_repo.get(employee_id)
        if not employee:
            raise NotFoundError("Employee not found.")

        active_plan = await plan_repo.get_active_by_employee(employee_id)
        if active_plan is not None:
            await plan_repo.delete(active_plan.id)

        deleted = await emp_repo.delete(employee_id)
        if not deleted:
            raise NotFoundError("Employee not found.")

        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "employees",
                "action": "employee_deleted",
                "entity_type": "employees",
                "entity_id": str(employee_id),
                "user_id": user_id,
                "metadata_json": {"cascaded_plan": active_plan is not None},
            },
        )
        return True


class OnboardingService:
    """Domain orchestrator for Onboarding Plan generation, tasks, and PDF export."""

    def __init__(self, ai_engine: Optional[AIEngine] = None) -> None:
        self._ai_engine: AIEngine = ai_engine or default_ai_engine

    @staticmethod
    def _recalculate_plan_progress(
        plan: OnboardingPlan,
        active_tasks: Sequence[OnboardingTask],
    ) -> None:
        """
        Deterministically compute server-side Decimal progress (0.00..100.00)
        and derive OnboardingStatus from active tasks without special-case overrides.
        """
        total = len(active_tasks)
        if total == 0:
            plan.progress_percent = Decimal("0.00")
            plan.status = OnboardingStatus.PENDING
            return

        completed = sum(1 for t in active_tasks if t.status == TaskStatus.COMPLETED)
        in_progress = sum(1 for t in active_tasks if t.status == TaskStatus.IN_PROGRESS)
        progress = (Decimal(completed) * Decimal("100.00") / Decimal(total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        progress = max(Decimal("0.00"), min(Decimal("100.00"), progress))
        plan.progress_percent = progress

        today = date.today()
        has_overdue = any(
            t.status != TaskStatus.COMPLETED
            and t.due_date is not None
            and t.due_date < today
            for t in active_tasks
        )

        if completed == total:
            plan.status = OnboardingStatus.COMPLETE
        elif has_overdue:
            plan.status = OnboardingStatus.BEHIND
        elif progress == Decimal("0.00") and in_progress == 0:
            plan.status = OnboardingStatus.PENDING
        else:
            plan.status = OnboardingStatus.IN_PROGRESS

    @staticmethod
    def _build_deterministic_roadmap_and_tasks(
        employee: Employee,
        role: str,
        department: str,
        manager_name: str,
        start_date: date,
        work_mode: WorkMode,
        experience_level: ExperienceLevel,
        ai_output: OnboardingPlanOutput,
    ) -> Tuple[Dict[str, Any], str, str, List[Dict[str, Any]]]:
        """Build structured roadmap, drafts, and checklist tasks locally (0 AI calls)."""
        full_name = f"{employee.first_name} {employee.last_name}".strip()
        mode_label = work_mode.value.title()
        level_label = experience_level.value.title()

        day_1_schedule = [
            f"09:00 AM - Welcome & {mode_label} workstation/account verification",
            "10:30 AM - HR compliance orientation & policy handbook review",
            f"01:30 PM - Intro 1:1 with {manager_name} ({department})",
            "03:30 PM - Team meet-and-greet & first-week goals walkthrough",
        ]
        week_1_tasks = [
            f"Complete {department} security & tool access onboarding",
            f"Review {role} architecture/process documentation",
            "Schedule recurring weekly 1:1 sync with manager",
        ]
        month_1_roadmap = [
            f"Shadow core {department} workflows and ship initial scoped deliverable",
            f"Complete 30-day check-in tailored to {level_label} expectations",
        ]
        document_checklist = [
            "Signed offer letter & employment agreement",
            "Government ID & tax withholding forms",
            "Employee handbook & confidentiality acknowledgement",
        ]
        tools_access_checklist = [
            "Corporate email & SSO authentication",
            f"{department} collaboration & issue-tracking workspace",
            f"{mode_label} hardware/VPN access verification",
        ]
        people_to_meet = [
            f"{manager_name} (Direct Manager)",
            "HR People Operations Partner",
            f"{department} Onboarding Buddy & Peer Team",
        ]
        manager_guidance = [
            f"Prepare Week 1 starter task calibrated for {level_label} ({mode_label}).",
            "Hold 15-minute daily check-ins during Week 1, then weekly 1:1s.",
            "Review 30/60/90-day milestones before Day 30 feedback checkpoint.",
        ]

        plan_data_json: Dict[str, Any] = {
            "role": role,
            "department": department,
            "manager": manager_name,
            "start_date": start_date.isoformat(),
            "work_mode": work_mode.value,
            "experience_level": experience_level.value,
            "day_1_schedule": day_1_schedule,
            "week_1_tasks": week_1_tasks,
            "month_1_roadmap": month_1_roadmap,
            "checklist_30_days": list(ai_output.checklist_30_days),
            "checklist_60_days": list(ai_output.checklist_60_days),
            "checklist_90_days": list(ai_output.checklist_90_days),
            "document_checklist": document_checklist,
            "tools_access_checklist": tools_access_checklist,
            "people_to_meet": people_to_meet,
            "manager_guidance": manager_guidance,
            "human_review_required": True,
        }

        welcome_email_text = (
            f"Subject: Welcome to {department}, {full_name}!\n\n"
            f"Hi {employee.first_name},\n\n"
            f"We are excited to welcome you as {role} in {department} starting {start_date.isoformat()} "
            f"({mode_label}). Your manager {manager_name} has prepared your Day 1 schedule and "
            f"30/60/90-day onboarding roadmap.\n\n"
            "Advisory Draft - Human review required before sending."
        )
        team_announcement_text = (
            f"Please join us in welcoming {full_name}, joining {department} as {role} "
            f"on {start_date.isoformat()} ({mode_label}), reporting to {manager_name}.\n\n"
            "Advisory Draft - Human review required before posting."
        )

        tasks_data: List[Dict[str, Any]] = [
            {
                "title": day_1_schedule[0][:255],
                "description": "Day 1 kickoff",
                "category": OnboardingTaskCategory.SCHEDULE,
                "status": TaskStatus.PENDING,
                "due_date": start_date,
            },
            {
                "title": document_checklist[0][:255],
                "description": "Verify required HR onboarding paperwork",
                "category": OnboardingTaskCategory.DOCUMENT,
                "status": TaskStatus.PENDING,
                "due_date": start_date + timedelta(days=2),
            },
            {
                "title": tools_access_checklist[0][:255],
                "description": "Confirm SSO, email, and workspace access",
                "category": OnboardingTaskCategory.TOOL,
                "status": TaskStatus.PENDING,
                "due_date": start_date + timedelta(days=3),
            },
            {
                "title": f"Intro 1:1 with {manager_name}"[:255],
                "description": "Align on Week 1 priorities and expectations",
                "category": OnboardingTaskCategory.MEETING,
                "status": TaskStatus.PENDING,
                "due_date": start_date + timedelta(days=5),
            },
            {
                "title": week_1_tasks[0][:255],
                "description": "Week 1 core operational onboarding",
                "category": OnboardingTaskCategory.TASK,
                "status": TaskStatus.PENDING,
                "due_date": start_date + timedelta(days=7),
            },
        ]
        for idx, goal in enumerate(ai_output.checklist_30_days[:3], start=1):
            tasks_data.append(
                {
                    "title": f"30-Day Goal {idx}: {goal}"[:255],
                    "description": goal[:500],
                    "category": OnboardingTaskCategory.GOAL,
                    "status": TaskStatus.PENDING,
                    "due_date": start_date + timedelta(days=30),
                }
            )
        for idx, goal in enumerate(ai_output.checklist_60_days[:2], start=1):
            tasks_data.append(
                {
                    "title": f"60-Day Goal {idx}: {goal}"[:255],
                    "description": goal[:500],
                    "category": OnboardingTaskCategory.GOAL,
                    "status": TaskStatus.PENDING,
                    "due_date": start_date + timedelta(days=60),
                }
            )
        for idx, goal in enumerate(ai_output.checklist_90_days[:2], start=1):
            tasks_data.append(
                {
                    "title": f"90-Day Goal {idx}: {goal}"[:255],
                    "description": goal[:500],
                    "category": OnboardingTaskCategory.GOAL,
                    "status": TaskStatus.PENDING,
                    "due_date": start_date + timedelta(days=90),
                }
            )

        return plan_data_json, welcome_email_text, team_announcement_text, tasks_data

    @staticmethod
    def _to_plan_response(
        plan: OnboardingPlan,
        tasks: Sequence[OnboardingTask],
        employee: Optional[Employee] = None,
        execution_mode: str = "AI",
    ) -> OnboardingPlanResponse:
        emp_name = (
            f"{employee.first_name} {employee.last_name}".strip()
            if employee is not None
            else None
        )
        return OnboardingPlanResponse(
            id=plan.id,
            employee_id=plan.employee_id,
            employee_name=emp_name,
            status=plan.status,
            progress_percent=plan.progress_percent,
            welcome_email_text=plan.welcome_email_text,
            team_announcement_text=plan.team_announcement_text,
            plan_data_json=plan.plan_data_json or {},
            tasks=[OnboardingTaskResponse.model_validate(t) for t in tasks],
            execution_mode=execution_mode,
            human_review_required=True,
            created_at=plan.created_at,
            updated_at=plan.updated_at,
        )

    async def generate_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: OnboardingGenerateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> OnboardingPlanResponse:
        """
        Generate an advisory onboarding plan for a tenant employee:
        1. Verify active employee & manager context.
        2. Run PromptGuard & TextCleaner BEFORE active-plan overwrite or AI call.
        3. Enforce active-plan conflict BEFORE AI call when replace_existing=False.
        4. Call AIEngine("onboarding_plan") (Small model, saves AIHistory).
        5. Validate OnboardingPlanOutput; soft-delete prior plan only on success.
        6. Persist plan + tasks inside SAVEPOINT-protected DB operations + AuditLog.
        """
        emp_repo = EmployeeRepository(db, company_id)
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)

        employee = await emp_repo.get(payload.employee_id)
        if not employee:
            raise NotFoundError("Employee not found.")

        raw_role = payload.role or employee.role
        raw_dept = payload.department or employee.department
        raw_manager = payload.manager
        if not raw_manager and employee.manager_id is not None:
            mgr = await emp_repo.get(employee.manager_id)
            if mgr is not None:
                raw_manager = f"{mgr.first_name} {mgr.last_name}".strip()
        raw_manager = raw_manager or "Assigned Hiring Manager"

        for field_val in (raw_role, raw_dept, raw_manager):
            if PromptGuard.scan_injection(field_val):
                raise PromptInjectionViolationError(
                    "Potential prompt injection detected in onboarding input."
                )

        clean_role = PromptGuard.sanitize(TextCleaner.clean_text(raw_role).strip())
        clean_dept = PromptGuard.sanitize(TextCleaner.clean_text(raw_dept).strip())
        clean_manager = PromptGuard.sanitize(
            TextCleaner.clean_text(raw_manager).strip()
        )

        resolved_start = payload.start_date or employee.hire_date or date.today()
        resolved_mode = payload.work_mode or employee.work_mode or WorkMode.HYBRID
        resolved_level = (
            payload.experience_level or employee.experience_level or ExperienceLevel.MID
        )

        existing_plan = await plan_repo.get_active_by_employee(employee.id)
        if existing_plan is not None and not payload.replace_existing:
            raise RecordAlreadyExistsError(
                "An active onboarding plan already exists for this employee."
            )

        engine_result = await self._ai_engine.execute(
            db=db,
            company_id=company_id,
            task_type="onboarding_plan",
            module="onboarding",
            prompt_variables={
                "job_title": clean_role,
                "department": clean_dept,
                "start_date": resolved_start.isoformat(),
            },
            user_id=user_id,
            bypass_cache=payload.force_regenerate,
        )

        parsed = engine_result.validated_data
        if parsed is None:
            raise AIServiceError(
                "AI service returned malformed onboarding plan output."
            )
        if isinstance(parsed, OnboardingPlanOutput):
            ai_output = parsed
        else:
            try:
                ai_output = OnboardingPlanOutput.model_validate(parsed)
            except Exception as exc:
                raise AIServiceError(
                    "AI service output failed OnboardingPlanOutput validation."
                ) from exc

        plan_data_json, welcome_email, team_announcement, tasks_data = (
            self._build_deterministic_roadmap_and_tasks(
                employee=employee,
                role=clean_role,
                department=clean_dept,
                manager_name=clean_manager,
                start_date=resolved_start,
                work_mode=resolved_mode,
                experience_level=resolved_level,
                ai_output=ai_output,
            )
        )

        if existing_plan is not None and payload.replace_existing:
            await plan_repo.delete(existing_plan.id)

        async with db.begin_nested():
            plan = await plan_repo.create(
                {
                    "employee_id": employee.id,
                    "status": OnboardingStatus.PENDING,
                    "progress_percent": Decimal("0.00"),
                    "welcome_email_text": welcome_email,
                    "team_announcement_text": team_announcement,
                    "plan_data_json": plan_data_json,
                    "created_by": user_id,
                    "updated_by": user_id,
                }
            )
            created_tasks = await task_repo.bulk_create_tasks(plan.id, tasks_data)
            self._recalculate_plan_progress(plan, created_tasks)
            await db.flush()
            await db.refresh(plan)

        exec_mode = (
            engine_result.execution_mode.value
            if hasattr(engine_result.execution_mode, "value")
            else str(engine_result.execution_mode)
        )
        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "onboarding",
                "action": "onboarding_plan_generated",
                "entity_type": "onboarding_plans",
                "entity_id": str(plan.id),
                "user_id": user_id,
                "metadata_json": {
                    "execution_mode": exec_mode,
                    "task_count": len(created_tasks),
                    "replaced_existing": existing_plan is not None,
                },
            },
        )
        return self._to_plan_response(
            plan,
            created_tasks,
            employee=employee,
            execution_mode=exec_mode,
        )

    async def list_plans(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        status: Optional[OnboardingStatus] = None,
        employee_id: Optional[uuid.UUID] = None,
    ) -> Tuple[List[OnboardingPlanResponse], int]:
        """List active onboarding plans scoped to the tenant."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        plans, total = await plan_repo.list_plans(
            skip=skip,
            limit=limit,
            status=status,
            employee_id=employee_id,
        )
        items: List[OnboardingPlanResponse] = []
        for plan in plans:
            tasks = await task_repo.list_by_plan(plan.id)
            emp = await emp_repo.get(plan.employee_id)
            items.append(self._to_plan_response(plan, tasks, employee=emp))
        return items, total

    async def get_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
    ) -> OnboardingPlanResponse:
        """Retrieve an active onboarding plan with its ordered active tasks."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        plan = await plan_repo.get(plan_id)
        if not plan:
            raise NotFoundError("Onboarding plan not found.")
        tasks = await task_repo.list_by_plan(plan.id)
        emp = await emp_repo.get(plan.employee_id)
        return self._to_plan_response(plan, tasks, employee=emp)

    async def update_plan_status(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        payload: OnboardingPlanStatusUpdateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> OnboardingPlanResponse:
        """Apply a validated point-in-time status update on an active plan."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        plan = await plan_repo.get(plan_id)
        if not plan:
            raise NotFoundError("Onboarding plan not found.")

        if (
            payload.status == OnboardingStatus.COMPLETE
            and plan.progress_percent < Decimal("100.00")
        ):
            raise ValidationFailedError(
                "Cannot mark onboarding plan COMPLETE while progress is below 100.00%."
            )

        updated = await plan_repo.update(
            plan.id,
            {"status": payload.status, "updated_by": user_id},
        )
        if not updated:
            raise NotFoundError("Onboarding plan not found.")
        await db.refresh(updated)

        tasks = await task_repo.list_by_plan(updated.id)
        emp = await emp_repo.get(updated.employee_id)
        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "onboarding",
                "action": "onboarding_plan_status_updated",
                "entity_type": "onboarding_plans",
                "entity_id": str(updated.id),
                "user_id": user_id,
                "metadata_json": {"status": updated.status.value},
            },
        )
        return self._to_plan_response(updated, tasks, employee=emp)

    async def delete_plan(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> bool:
        """Soft-delete an active onboarding plan and its child tasks."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        deleted = await plan_repo.delete(plan_id)
        if not deleted:
            raise NotFoundError("Onboarding plan not found.")
        await _record_audit_safe(
            db,
            company_id,
            {
                "module": "onboarding",
                "action": "onboarding_plan_deleted",
                "entity_type": "onboarding_plans",
                "entity_id": str(plan_id),
                "user_id": user_id,
                "metadata_json": {},
            },
        )
        return True

    async def add_task(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        payload: OnboardingTaskCreateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> OnboardingTaskResponse:
        """Add a task to an active onboarding plan and recalculate progress/status."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)

        plan = await plan_repo.get(plan_id)
        if not plan:
            raise NotFoundError("Onboarding plan not found.")

        created = await task_repo.create(
            {
                "plan_id": plan.id,
                "title": payload.title,
                "description": payload.description,
                "category": payload.category,
                "status": TaskStatus.PENDING,
                "due_date": payload.due_date,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )
        active_tasks = await task_repo.list_by_plan(plan.id)
        self._recalculate_plan_progress(plan, active_tasks)
        await db.flush()
        await db.refresh(plan)
        return OnboardingTaskResponse.model_validate(created)

    async def update_task(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        task_id: uuid.UUID,
        payload: OnboardingTaskUpdateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> OnboardingTaskResponse:
        """Update or reopen a task and recalculate plan progress/status."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)

        plan = await plan_repo.get(plan_id)
        if not plan:
            raise NotFoundError("Onboarding plan not found.")

        task = await task_repo.get_for_plan(plan.id, task_id)
        if not task:
            raise NotFoundError("Onboarding task not found.")

        updates = payload.model_dump(exclude_unset=True)
        if "status" in updates and updates["status"] is not None:
            if updates["status"] == TaskStatus.COMPLETED:
                updates["completed_at"] = datetime.now(timezone.utc)
            else:
                updates["completed_at"] = None
        if user_id is not None:
            updates["updated_by"] = user_id

        updated_task = await task_repo.update(task.id, updates)
        if not updated_task:
            raise NotFoundError("Onboarding task not found.")

        active_tasks = await task_repo.list_by_plan(plan.id)
        self._recalculate_plan_progress(plan, active_tasks)
        await db.flush()
        await db.refresh(plan)
        await db.refresh(updated_task)
        return OnboardingTaskResponse.model_validate(updated_task)

    async def delete_task(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
        task_id: uuid.UUID,
    ) -> OnboardingPlanResponse:
        """Soft-delete a task from an active plan and return recalculated plan."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        plan = await plan_repo.get(plan_id)
        if not plan:
            raise NotFoundError("Onboarding plan not found.")

        task = await task_repo.get_for_plan(plan.id, task_id)
        if not task:
            raise NotFoundError("Onboarding task not found.")

        await task_repo.delete(task.id)
        active_tasks = await task_repo.list_by_plan(plan.id)
        self._recalculate_plan_progress(plan, active_tasks)
        await db.flush()
        await db.refresh(plan)

        emp = await emp_repo.get(plan.employee_id)
        return self._to_plan_response(plan, active_tasks, employee=emp)

    async def export_plan_pdf(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        plan_id: uuid.UUID,
    ) -> Tuple[bytes, str]:
        """Generate an in-memory PDF export for a tenant onboarding plan."""
        plan_repo = OnboardingPlanRepository(db, company_id)
        task_repo = OnboardingTaskRepository(db, company_id)
        emp_repo = EmployeeRepository(db, company_id)

        plan = await plan_repo.get(plan_id)
        if not plan:
            raise NotFoundError("Onboarding plan not found.")
        employee = await emp_repo.get(plan.employee_id)
        if not employee:
            raise NotFoundError("Employee not found.")

        active_tasks = await task_repo.list_by_plan(plan.id)
        pdf_bytes = build_onboarding_pdf_bytes(plan, employee, active_tasks)
        filename = f"onboarding-plan-{plan.id}.pdf"
        return pdf_bytes, filename


_employee_service = EmployeeService()
_onboarding_service = OnboardingService()


def get_employee_service() -> EmployeeService:
    """FastAPI dependency returning the EmployeeService singleton."""
    return _employee_service


def get_onboarding_service() -> OnboardingService:
    """FastAPI dependency returning the OnboardingService singleton."""
    return _onboarding_service
