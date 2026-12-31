"""
TalentForge AI — Job Description Generator Domain Service (Subphase 5.3)
========================================================================
Implements the 10-step security-first JD generation pipeline:
1. Pydantic v2 validation (at route/schema boundary)
2. Deterministic normalization
3. PromptGuard scanning BEFORE any hash lookup or AI call
4. Canonical SHA-256 jd_hash computation
5. Tenant-scoped reuse lookup (skip if force_regenerate=True, never reuse soft-deleted)
6. AIEngine execution (task_type="jd_generation" -> Small model) on cache miss
7. Structured output validation (JobDescriptionOutput) & content quality checks
8. Deterministic Markdown, ATS keywords, and variants assembly (0 extra AI calls)
9. Transactional persistence (JobDescription + AuditLog)
10. Safe JDResponse projection with truthful execution_mode & human_review_required=True
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AIServiceError,
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    TalentForgeError,
    ValidationFailedError,
)
from app.db.models.employee import ExperienceLevel
from app.db.models.job_description import EmploymentType, JobDescription
from app.db.repositories.audit import AuditRepository
from app.db.repositories.job_description import JobDescriptionRepository
from app.schemas.job_description import JDGenerateRequest, JDResponse
from app.services.ai.orchestrator import AIEngine, EngineResult
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.contracts import ValidationStatus
from app.services.ai.validation.schemas import JobDescriptionOutput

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


class JDGeneratorService:
    """
    Domain orchestrator for generating, reusing, listing, and soft-deleting
    ATS-friendly job descriptions for a tenant.
    """

    def __init__(self, ai_engine: Optional[AIEngine] = None) -> None:
        self._ai_engine: AIEngine = ai_engine or default_ai_engine

    @staticmethod
    def _normalize_list(items: List[str]) -> List[str]:
        """Deduplicate strings case-insensitively while preserving order."""
        seen: set[str] = set()
        out: List[str] = []
        for raw in items:
            cleaned = TextCleaner.clean_text(raw).strip()
            if not cleaned:
                continue
            key = cleaned.lower()
            if key not in seen:
                seen.add(key)
                out.append(cleaned)
        return out

    @classmethod
    def compute_jd_hash(cls, payload: JDGenerateRequest) -> str:
        """
        Compute a deterministic SHA-256 hash over normalized JD generation inputs.
        """
        canonical = {
            "title": TextCleaner.clean_text(payload.title).strip().lower(),
            "department": TextCleaner.clean_text(payload.department).strip().lower(),
            "experience_level": payload.experience_level.value,
            "required_skills": sorted(
                s.lower() for s in cls._normalize_list(payload.required_skills)
            ),
            "preferred_skills": sorted(
                s.lower() for s in cls._normalize_list(payload.preferred_skills)
            ),
            "location": (
                TextCleaner.clean_text(payload.location).strip().lower()
                if payload.location
                else ""
            ),
            "employment_type": (
                payload.employment_type.value if payload.employment_type else ""
            ),
            "tone": payload.tone,
            "company_summary": (
                TextCleaner.clean_text(payload.company_summary).strip()
                if payload.company_summary
                else ""
            ),
            "benefits": sorted(
                b.lower() for b in cls._normalize_list(payload.benefits)
            ),
            "salary_range": (
                TextCleaner.clean_text(payload.salary_range).strip()
                if payload.salary_range
                else ""
            ),
        }
        encoded = json.dumps(canonical, sort_keys=True, ensure_ascii=True).encode(
            "utf-8"
        )
        return hashlib.sha256(encoded).hexdigest()

    @classmethod
    def _scan_untrusted_inputs(cls, payload: JDGenerateRequest) -> None:
        """
        Scan all untrusted text inputs via PromptGuard BEFORE any hash lookup or AI call.
        """
        fields_to_scan: List[Optional[str]] = [
            payload.title,
            payload.department,
            payload.location,
            payload.company_summary,
            payload.salary_range,
            *payload.required_skills,
            *payload.preferred_skills,
            *payload.benefits,
        ]
        for field_val in fields_to_scan:
            if field_val and PromptGuard.scan_injection(field_val):
                logger.warning("Prompt injection detected in JD generation input.")
                raise PromptInjectionViolationError(
                    "Input contains disallowed instruction-override patterns."
                )

    @staticmethod
    def _build_prompt_requirements(
        payload: JDGenerateRequest,
        req_skills: List[str],
        pref_skills: List[str],
    ) -> str:
        """Compile normalized role context for the registered jd_generation prompt."""
        parts: List[str] = [
            f"Experience Level: {payload.experience_level.value}",
            f"Tone: {payload.tone}",
            f"Required Skills: {', '.join(req_skills)}",
        ]
        if pref_skills:
            parts.append(f"Preferred Skills: {', '.join(pref_skills)}")
        if payload.location:
            parts.append(f"Location: {payload.location}")
        if payload.employment_type:
            parts.append(f"Employment Type: {payload.employment_type.value}")
        if payload.company_summary:
            parts.append(f"Company Context: {payload.company_summary}")
        return PromptGuard.sanitize("\n".join(parts))

    @staticmethod
    def _validate_generated_quality(output: JobDescriptionOutput) -> None:
        """Enforce deterministic quality checks on validated LLM JD output."""
        if len(output.summary.strip()) < 15:
            raise AIServiceError("Generated job description summary is too short.")
        if len(output.responsibilities) < 2 or len(output.requirements) < 2:
            raise AIServiceError(
                "Generated job description lacks sufficient responsibilities or requirements."
            )

    @staticmethod
    def _build_markdown(
        output: JobDescriptionOutput,
        payload: JDGenerateRequest,
        req_skills: List[str],
        pref_skills: List[str],
        benefits: List[str],
    ) -> str:
        """Deterministically assemble polished Markdown without inventing facts."""
        lines: List[str] = [
            f"# {output.title}",
            "",
            f"**Department:** {output.department} | **Level:** {payload.experience_level.value.title()}",
        ]
        meta_bits: List[str] = []
        if payload.location:
            meta_bits.append(f"**Location:** {payload.location}")
        if payload.employment_type:
            meta_bits.append(
                f"**Type:** {payload.employment_type.value.replace('_', ' ').title()}"
            )
        if payload.salary_range:
            meta_bits.append(f"**Compensation:** {payload.salary_range}")
        if meta_bits:
            lines.append(" | ".join(meta_bits))

        lines.extend(["", "## Role Summary", output.summary, ""])
        if payload.company_summary:
            lines.extend(["## About the Team", payload.company_summary, ""])

        lines.append("## Key Responsibilities")
        for item in output.responsibilities:
            lines.append(f"- {item}")

        lines.extend(["", "## Requirements & Qualifications"])
        for item in output.requirements:
            lines.append(f"- {item}")

        lines.extend(["", "## Required Skills", ", ".join(req_skills)])
        if pref_skills:
            lines.extend(["", "## Preferred Skills", ", ".join(pref_skills)])
        if benefits:
            lines.extend(["", "## Benefits"])
            for b in benefits:
                lines.append(f"- {b}")

        lines.extend(
            [
                "",
                "---",
                "*Advisory draft only — human HR review required before publishing.*",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _build_variants(
        output: JobDescriptionOutput,
        payload: JDGenerateRequest,
        req_skills: List[str],
    ) -> Dict[str, str]:
        """Build deterministic copy/export variants without extra AI calls or invented facts."""
        loc = f" ({payload.location})" if payload.location else ""
        top_skills = ", ".join(req_skills[:6])
        top_resp = "; ".join(output.responsibilities[:2])
        linkedin_post = (
            f"We are hiring a {output.title}{loc} in {output.department}!\n\n"
            f"{output.summary}\n\n"
            f"Core skills: {top_skills}.\n"
            f"Key focus: {top_resp}."
        )
        naukri_summary = (
            f"Role: {output.title} | Dept: {output.department} | "
            f"Level: {payload.experience_level.value.title()}{loc} | "
            f"Skills: {top_skills}. {output.summary}"
        )
        internal_note = (
            f"Internal Hiring Note — {output.title} ({output.department}, "
            f"{payload.experience_level.value}). Required skills: {top_skills}. "
            "Human HR review required before external posting."
        )
        return {
            "linkedin_post": linkedin_post,
            "naukri_summary": naukri_summary,
            "internal_note": internal_note,
        }

    @staticmethod
    def _build_ats_keywords(
        payload: JDGenerateRequest,
        req_skills: List[str],
        pref_skills: List[str],
    ) -> List[str]:
        """Extract deduplicated ATS keywords deterministically."""
        raw = [
            payload.title.strip(),
            payload.department.strip(),
            payload.experience_level.value,
            *req_skills,
            *pref_skills,
        ]
        seen: set[str] = set()
        keywords: List[str] = []
        for item in raw:
            key = item.lower()
            if item and key not in seen:
                seen.add(key)
                keywords.append(item)
        return keywords

    async def generate_jd(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        payload: JDGenerateRequest,
        user_id: Optional[uuid.UUID] = None,
    ) -> JDResponse:
        """Execute the 10-step JD generation pipeline scoped to company_id."""
        # Step 2 & 3: Normalize & scan untrusted input BEFORE hash lookup
        self._scan_untrusted_inputs(payload)
        req_skills = self._normalize_list(payload.required_skills)
        pref_skills = self._normalize_list(payload.preferred_skills)
        benefits = self._normalize_list(payload.benefits)
        if not req_skills:
            raise ValidationFailedError("At least one required skill is mandatory.")

        # Step 4 & 5: Compute canonical jd_hash and check tenant-scoped reuse
        jd_hash = self.compute_jd_hash(payload)
        repo = JobDescriptionRepository(db, company_id)

        if not payload.force_regenerate:
            existing = await repo.get_by_jd_hash(jd_hash)
            if existing is not None:
                resp = JDResponse.model_validate(existing)
                return resp.model_copy(
                    update={
                        "reused_from_cache": True,
                        "execution_mode": "REUSED_PERSISTED_JD",
                        "human_review_required": True,
                    }
                )

        # Step 6: Invoke AIEngine routed to Small model via jd_generation
        prompt_vars = {
            "job_title": PromptGuard.sanitize(payload.title),
            "department": PromptGuard.sanitize(payload.department),
            "requirements": self._build_prompt_requirements(
                payload, req_skills, pref_skills
            ),
        }
        try:
            engine_result: EngineResult = await self._ai_engine.execute(
                db=db,
                company_id=company_id,
                task_type="jd_generation",
                module="jd_generator",
                prompt_variables=prompt_vars,
                user_id=user_id,
                bypass_cache=payload.force_regenerate,
            )
        except TalentForgeError:
            raise
        except Exception as exc:
            logger.error("JD generation AI execution failed: %s", exc)
            raise AIServiceError(f"JD generation failed: {exc}") from exc

        # Step 7: Validate structured output & quality
        if (
            engine_result.structured_result is not None
            and engine_result.structured_result.validation_status
            == ValidationStatus.INVALID_FAILED
        ) or not isinstance(engine_result.validated_data, JobDescriptionOutput):
            raise AIServiceError("AI returned invalid structured JobDescriptionOutput.")

        output: JobDescriptionOutput = engine_result.validated_data
        self._validate_generated_quality(output)

        # Step 8: Deterministic post-processing (0 extra AI calls)
        markdown_text = self._build_markdown(
            output=output,
            payload=payload,
            req_skills=req_skills,
            pref_skills=pref_skills,
            benefits=benefits,
        )
        variants = self._build_variants(
            output=output, payload=payload, req_skills=req_skills
        )
        ats_keywords = self._build_ats_keywords(
            payload=payload, req_skills=req_skills, pref_skills=pref_skills
        )

        # Step 9: Persist JobDescription + AuditLog
        created_doc = await repo.create(
            {
                "title": payload.title.strip(),
                "department": payload.department.strip(),
                "experience_level": payload.experience_level,
                "location": payload.location.strip() if payload.location else None,
                "employment_type": payload.employment_type,
                "salary_range": (
                    payload.salary_range.strip() if payload.salary_range else None
                ),
                "job_description_text": markdown_text,
                "required_skills": req_skills,
                "preferred_skills": pref_skills,
                "responsibilities": list(output.responsibilities),
                "requirements": list(output.requirements),
                "benefits": benefits,
                "ats_keywords": ats_keywords,
                "variants": variants,
                "jd_hash": jd_hash,
                "created_by": user_id,
                "updated_by": user_id,
            }
        )

        await _record_audit_safe(
            db,
            company_id,
            {
                "user_id": user_id,
                "module": "jd_generator",
                "action": "generate_job_description",
                "entity_type": "job_description",
                "entity_id": str(created_doc.id),
                "metadata_json": {
                    "jd_hash": jd_hash,
                    "execution_mode": engine_result.execution_mode.value,
                    "force_regenerate": payload.force_regenerate,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            },
        )

        # Step 10: Return safe response with truthful execution_mode
        exec_mode = engine_result.execution_mode.value
        is_cached = exec_mode == "CACHE_HIT"
        resp = JDResponse.model_validate(created_doc)
        return resp.model_copy(
            update={
                "reused_from_cache": is_cached,
                "execution_mode": exec_mode,
                "human_review_required": True,
            }
        )

    async def list_jds(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        department: Optional[str] = None,
        experience_level: Optional[ExperienceLevel] = None,
        employment_type: Optional[EmploymentType] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[JobDescription], int]:
        """List active job descriptions scoped to tenant."""
        repo = JobDescriptionRepository(db, company_id)
        return await repo.list_descriptions(
            skip=skip,
            limit=limit,
            department=department,
            experience_level=experience_level,
            employment_type=employment_type,
            search=search,
        )

    async def get_jd(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> JobDescription:
        """Retrieve a single active job description scoped to tenant."""
        repo = JobDescriptionRepository(db, company_id)
        doc = await repo.get(job_id, include_deleted=False)
        if not doc:
            raise NotFoundError("JobDescription", job_id)
        return doc

    async def delete_jd(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> bool:
        """Soft-delete a job description scoped to tenant."""
        repo = JobDescriptionRepository(db, company_id)
        deleted = await repo.delete(job_id)
        if not deleted:
            raise NotFoundError("JobDescription", job_id)
        return True


def get_jd_generator_service() -> JDGeneratorService:
    """FastAPI dependency provider for JDGeneratorService."""
    return JDGeneratorService()
