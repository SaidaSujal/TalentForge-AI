"""
TalentForge AI — Resume Screening Service (Subphase 5.1)
========================================================
Orchestrates secure in-memory PDF/DOCX resume upload & parsing, local deterministic
extraction, PII redaction, prompt-injection scanning, deterministic matching,
conditional AIEngine reasoning, ATS status transitions, and savepoint-isolated
compliance audit logging.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    ValidationFailedError,
)
from app.db.models.candidate import Candidate, CandidateStatus
from app.db.repositories.audit import AuditRepository, record_security_audit_event
from app.db.repositories.candidate import CandidateRepository
from app.db.repositories.job_description import JobDescriptionRepository
from app.db.repositories.resume import ResumeRepository
from app.schemas.candidate import (
    CandidateDetailResponse,
    CandidateListResponse,
    CandidateScreenRequest,
    CandidateSummaryResponse,
    ResumeSummaryResponse,
    ScorecardResponse,
)
from app.services.ai.orchestrator import ai_engine
from app.services.ai.preprocessing.cleaner import TabularCleaner, TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.policy_rag.contracts import SupportedDocumentType
from app.services.policy_rag.parser import DocumentParserFacade
from app.services.resume_screening.extractor import (
    ExtractedResumeProfile,
    LocalResumeExtractor,
)
from app.services.resume_screening.scorer import (
    DeterministicMatchResult,
    DeterministicResumeScorer,
)

logger = logging.getLogger(__name__)

_MIME_BY_DOC_TYPE = {
    SupportedDocumentType.PDF: "application/pdf",
    SupportedDocumentType.DOCX: (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
}

_ADVISORY_NOTICE = "Human review required — AI outputs are advisory only."


class ResumeScreeningService:
    """
    Application service for Subphase 5.1 Resume Screening & ATS Pipeline.
    Enforces strict tenant isolation, PII-free AI prompts, and human-in-the-loop decisions.
    """

    async def _record_audit_log(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        module: str,
        action: str,
        entity_type: str,
        entity_id: Optional[str],
        metadata_json: Dict[str, Any],
    ) -> None:
        """
        Persist an append-only AuditLog record inside an isolated savepoint.
        Falls back to user_id=None if user_id does not exist in the users table
        (e.g., unseeded DemoUser contexts) so auditing never breaks transactions.
        """
        payload: Dict[str, Any] = {
            "user_id": user_id,
            "module": module,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "metadata_json": metadata_json,
        }
        try:
            async with db.begin_nested():
                audit_repo = AuditRepository(db, company_id)
                await audit_repo.create(payload)
        except ForeignKeyViolationError:
            if user_id is not None:
                try:
                    async with db.begin_nested():
                        fallback_payload = dict(payload)
                        fallback_payload["user_id"] = None
                        audit_repo = AuditRepository(db, company_id)
                        await audit_repo.create(fallback_payload)
                except Exception as fallback_err:
                    logger.warning(
                        "AuditLog fallback write failed: %s",
                        type(fallback_err).__name__,
                    )
        except Exception as audit_err:
            logger.warning("AuditLog write failed: %s", type(audit_err).__name__)

    @staticmethod
    def _to_float(val: Any) -> Optional[float]:
        if val is None:
            return None
        return float(val)

    @classmethod
    def _to_summary_response(cls, candidate: Candidate) -> CandidateSummaryResponse:
        scorecard_dict = (
            candidate.scorecard_json
            if isinstance(candidate.scorecard_json, dict)
            else {}
        )
        human_review = bool(scorecard_dict.get("human_review_required", True))
        active_resume = (
            candidate.resume
            if (candidate.resume is not None and not candidate.resume.is_deleted)
            else None
        )
        return CandidateSummaryResponse(
            id=candidate.id,
            first_name=candidate.first_name,
            last_name=candidate.last_name,
            email=candidate.email,
            phone=candidate.phone,
            status=candidate.status,
            experience_years=cls._to_float(candidate.experience_years),
            education=candidate.education,
            current_role=candidate.current_role,
            skills=list(candidate.skills or []),
            match_score=cls._to_float(candidate.match_score),
            human_review_required=human_review,
            has_resume=active_resume is not None,
            created_at=candidate.created_at,
            updated_at=candidate.updated_at,
        )

    @classmethod
    def _to_detail_response(cls, candidate: Candidate) -> CandidateDetailResponse:
        summary = cls._to_summary_response(candidate)
        scorecard_dict = (
            dict(candidate.scorecard_json)
            if isinstance(candidate.scorecard_json, dict)
            else {}
        )

        scorecard_obj: Optional[ScorecardResponse] = None
        if scorecard_dict:
            normalized_sc = dict(scorecard_dict)
            normalized_sc["human_review_required"] = bool(
                normalized_sc.get("human_review_required", True)
            )
            if "advisory_notice" not in normalized_sc:
                normalized_sc["advisory_notice"] = _ADVISORY_NOTICE
            if "match_score" not in normalized_sc and candidate.match_score is not None:
                normalized_sc["match_score"] = float(candidate.match_score)
            scorecard_obj = ScorecardResponse(**normalized_sc)

        resume_obj: Optional[ResumeSummaryResponse] = None
        if candidate.resume is not None and not candidate.resume.is_deleted:
            raw_preview = (candidate.resume.raw_text or "")[:500]
            resume_obj = ResumeSummaryResponse(
                id=candidate.resume.id,
                file_name=candidate.resume.file_name,
                file_size=candidate.resume.file_size,
                mime_type=candidate.resume.mime_type,
                resume_hash=candidate.resume.resume_hash,
                raw_resume_text_preview=raw_preview,
                created_at=candidate.resume.created_at,
                updated_at=candidate.resume.updated_at,
            )

        return CandidateDetailResponse(
            **summary.model_dump(),
            scorecard=scorecard_obj,
            scorecard_json=scorecard_dict,
            resume=resume_obj,
        )

    async def upload_and_parse_resume(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        raw_bytes: bytes,
        filename: str,
        declared_mime: Optional[str] = None,
        candidate_id: Optional[uuid.UUID] = None,
    ) -> CandidateDetailResponse:
        """
        Validate & parse PDF/DOCX resume in memory, extract deterministic fields,
        persist Candidate + 1-to-1 Resume (zero disk IO), and emit metadata-only audit log.
        """
        parsed = DocumentParserFacade.parse_document(
            file_input=raw_bytes,
            filename=filename,
            declared_mime=declared_mime,
        )

        cleaned_text = TextCleaner.clean_text(
            LocalResumeExtractor.strip_zero_width(parsed.full_cleaned_text)
        )
        profile = LocalResumeExtractor.extract(cleaned_text)

        candidate_repo = CandidateRepository(db, company_id)
        resume_repo = ResumeRepository(db, company_id)

        exp_decimal = (
            Decimal(str(round(profile.experience_years, 1)))
            if profile.experience_years is not None
            else None
        )

        if candidate_id is not None:
            existing = await candidate_repo.get(candidate_id, include_deleted=False)
            if not existing:
                raise NotFoundError("Candidate", candidate_id)

            update_payload: Dict[str, Any] = {
                "skills": profile.skills,
                "updated_by": user_id,
            }
            if profile.first_name:
                update_payload["first_name"] = profile.first_name[:100]
            if profile.last_name:
                update_payload["last_name"] = profile.last_name[:100]
            if profile.email:
                update_payload["email"] = profile.email[:255]
            if profile.phone:
                update_payload["phone"] = profile.phone[:50]
            if exp_decimal is not None:
                update_payload["experience_years"] = exp_decimal
            if profile.education:
                update_payload["education"] = profile.education
            if profile.current_role:
                update_payload["current_role"] = profile.current_role[:150]

            candidate = await candidate_repo.update(candidate_id, update_payload)
        else:
            candidate = await candidate_repo.create(
                {
                    "first_name": (
                        profile.first_name[:100] if profile.first_name else None
                    ),
                    "last_name": (
                        profile.last_name[:100] if profile.last_name else None
                    ),
                    "email": profile.email[:255] if profile.email else None,
                    "phone": profile.phone[:50] if profile.phone else None,
                    "status": CandidateStatus.APPLIED,
                    "experience_years": exp_decimal,
                    "education": profile.education,
                    "current_role": (
                        profile.current_role[:150] if profile.current_role else None
                    ),
                    "skills": profile.skills,
                    "scorecard_json": {"human_review_required": True},
                    "created_by": user_id,
                    "updated_by": user_id,
                }
            )

        mime_type = _MIME_BY_DOC_TYPE.get(
            parsed.document_type, "application/octet-stream"
        )
        await resume_repo.upsert_for_candidate(
            candidate_id=candidate.id,
            payload={
                "file_name": parsed.safe_filename[:255],
                "file_path": None,
                "file_size": parsed.file_size_bytes,
                "mime_type": mime_type[:100],
                "raw_text": cleaned_text,
                "resume_hash": parsed.file_hash,
                "created_by": user_id,
                "updated_by": user_id,
            },
        )

        await self._record_audit_log(
            db=db,
            company_id=company_id,
            user_id=user_id,
            module="resume_screening",
            action="resume_uploaded",
            entity_type="candidate",
            entity_id=str(candidate.id),
            metadata_json={
                "file_name": parsed.safe_filename,
                "file_size": parsed.file_size_bytes,
                "file_hash": parsed.file_hash[:12],
                "skills_count": len(profile.skills),
            },
        )

        logger.info(
            "Resume uploaded and parsed",
            extra={
                "extra_fields": {
                    "company_id": str(company_id),
                    "candidate_id": str(candidate.id),
                    "file_size": parsed.file_size_bytes,
                    "file_hash": parsed.file_hash[:12],
                }
            },
        )

        loaded = await candidate_repo.get_with_resume(candidate.id)
        if not loaded:
            raise NotFoundError("Candidate", candidate.id)
        return self._to_detail_response(loaded)

    @staticmethod
    def _build_local_strengths_and_flags(
        det: DeterministicMatchResult,
        profile: ExtractedResumeProfile,
        min_exp: float,
    ) -> tuple[List[str], List[str]]:
        strengths: List[str] = []
        red_flags: List[str] = []

        if det.matched_skills:
            strengths.append(
                f"Matched {len(det.matched_skills)} required skill(s): {', '.join(det.matched_skills[:8])}"
            )
        if det.preferred_matched_skills:
            strengths.append(
                f"Matched preferred skill(s): {', '.join(det.preferred_matched_skills[:5])}"
            )
        if (
            profile.experience_years is not None
            and min_exp > 0
            and profile.experience_years >= min_exp
        ):
            strengths.append(
                f"Experience ({profile.experience_years} yrs) meets target ({min_exp} yrs)"
            )

        if det.missing_skills:
            red_flags.append(
                f"Missing required skill(s): {', '.join(det.missing_skills[:8])}"
            )
        if det.ai_decision is not None and not det.ai_decision.ai_required:
            red_flags.append("Skill match score below threshold")
        if (
            min_exp > 0
            and profile.experience_years is not None
            and profile.experience_years < min_exp
        ):
            red_flags.append(
                f"Experience ({profile.experience_years} yrs) below target ({min_exp} yrs)"
            )
        return strengths, red_flags

    async def screen_candidate(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        request: CandidateScreenRequest,
    ) -> CandidateDetailResponse:
        """
        Screen an active candidate's uploaded resume against a saved JobDescription or
        inline role criteria. Enforces PromptGuard, PII redaction, local short-circuit,
        conditional AIEngine execution, and human-review-only status transitions.
        """
        candidate_repo = CandidateRepository(db, company_id)
        jd_repo = JobDescriptionRepository(db, company_id)

        candidate = await candidate_repo.get_with_resume(request.candidate_id)
        if not candidate:
            raise NotFoundError("Candidate", request.candidate_id)
        if candidate.resume is None or candidate.resume.is_deleted:
            raise ValidationFailedError(
                message="Candidate has no active uploaded resume.",
                user_message="Candidate must have an uploaded resume before screening.",
            )

        # Resolve Job Description or inline role requirements
        jd_title: str
        jd_text: str
        req_skills: List[str]
        pref_skills: List[str]

        if request.job_description_id is not None:
            jd = await jd_repo.get(request.job_description_id, include_deleted=False)
            if not jd:
                raise NotFoundError("JobDescription", request.job_description_id)
            jd_title = jd.title
            jd_text = jd.job_description_text
            req_skills = list(
                request.required_skills
                if request.required_skills
                else (jd.required_skills or [])
            )
            pref_skills = list(
                request.preferred_skills
                if request.preferred_skills
                else (jd.preferred_skills or [])
            )
        else:
            if (
                not request.job_title
                and not request.job_description_text
                and not request.required_skills
            ):
                raise ValidationFailedError(
                    message="Screening requires job_description_id or role criteria.",
                    user_message=(
                        "Provide a job_description_id or target role title / required skills."
                    ),
                )
            jd_title = request.job_title or "Target Role"
            req_skills = list(request.required_skills)
            pref_skills = list(request.preferred_skills)
            jd_text = (
                request.job_description_text
                or f"Role: {jd_title}. Required skills: {', '.join(req_skills) or 'General'}."
            )

        # Strip zero-width Unicode and extract profile + PII-redacted excerpt
        clean_resume_raw = TextCleaner.clean_text(
            LocalResumeExtractor.strip_zero_width(candidate.resume.raw_text)
        )
        profile = LocalResumeExtractor.extract(clean_resume_raw)
        merged_skills = TabularCleaner.normalize_skills(
            list(profile.skills or []) + list(candidate.skills or [])
        )
        profile.skills = merged_skills
        if profile.experience_years is None and candidate.experience_years is not None:
            profile.experience_years = float(candidate.experience_years)
        if not profile.first_name and candidate.first_name:
            profile.first_name = candidate.first_name
        if not profile.last_name and candidate.last_name:
            profile.last_name = candidate.last_name
        if not profile.email and candidate.email:
            profile.email = candidate.email
        if not profile.phone and candidate.phone:
            profile.phone = candidate.phone

        sanitized_excerpt = LocalResumeExtractor.build_sanitized_llm_excerpt(
            profile, max_chars=3000
        )

        # Clean zero-width chars on JD fields and scan ALL untrusted inputs via PromptGuard
        clean_jd_title = LocalResumeExtractor.strip_zero_width(jd_title)
        clean_jd_text = LocalResumeExtractor.strip_zero_width(jd_text)
        clean_req_skills = [
            LocalResumeExtractor.strip_zero_width(s) for s in req_skills
        ]
        clean_pref_skills = [
            LocalResumeExtractor.strip_zero_width(s) for s in pref_skills
        ]

        scan_targets = [
            ("resume_raw", clean_resume_raw),
            ("resume_excerpt", sanitized_excerpt),
            ("job_title", clean_jd_title),
            ("job_description", clean_jd_text),
            ("required_skills", "\n".join(clean_req_skills)),
            ("preferred_skills", "\n".join(clean_pref_skills)),
        ]
        for source_name, text_val in scan_targets:
            if text_val and PromptGuard.scan_injection(text_val):
                await record_security_audit_event(
                    db=db,
                    company_id=company_id,
                    payload={
                        "user_id": user_id,
                        "module": "security",
                        "action": "PROMPT_INJECTION_BLOCKED",
                        "entity_type": "candidate",
                        "entity_id": str(candidate.id),
                        "metadata_json": {
                            "reason_code": "PROMPT_INJECTION_DETECTED",
                            "source": source_name,
                        },
                    },
                )
                raise PromptInjectionViolationError(
                    "Potential prompt injection attempt detected."
                )

        safe_excerpt = PromptGuard.sanitize(sanitized_excerpt)
        safe_jd_title = PromptGuard.sanitize(clean_jd_title)
        safe_jd_text = PromptGuard.sanitize(clean_jd_text)
        safe_req_skills = [PromptGuard.sanitize(s) for s in clean_req_skills]
        safe_pref_skills = [PromptGuard.sanitize(s) for s in clean_pref_skills]

        # Deterministic scoring + AI necessity evaluation
        min_exp = request.experience_required_years or 0.0
        det = DeterministicResumeScorer.score(
            profile=profile,
            required_skills=safe_req_skills,
            preferred_skills=safe_pref_skills,
            min_experience_years=min_exp,
        )

        ai_required = bool(det.ai_decision and det.ai_decision.ai_required)
        reason_code = (
            det.ai_decision.reason_code if det.ai_decision else "LOCAL_SCORING"
        )

        execution_mode = "LOCAL"
        model_used = "local_rules_engine"
        final_score = det.match_score
        matched_skills = det.matched_skills
        missing_skills = det.missing_skills
        strengths, red_flags = self._build_local_strengths_and_flags(
            det, profile, min_exp
        )

        if not ai_required:
            recommendation = (
                det.ai_decision.deterministic_result.get("recommendation", "reject")
                if (det.ai_decision and det.ai_decision.deterministic_result)
                else "reject"
            )
        else:
            recommendation = (
                "shortlist"
                if det.match_score >= 75.0
                else "maybe" if det.match_score >= 40.0 else "reject"
            )

        # Conditional AIEngine execution (Path B)
        if request.use_ai_reasoning and ai_required:
            ai_result = await ai_engine.execute(
                db=db,
                company_id=company_id,
                task_type="resume_scoring",
                module="resume_screening",
                user_id=user_id,
                prompt_variables={
                    "job_description": safe_jd_text,
                    "resume_text": safe_excerpt,
                    "candidate_skills": profile.skills,
                    "required_skills": safe_req_skills,
                },
            )
            execution_mode = ai_result.execution_mode.value
            model_used = ai_result.model_used

            validated = ai_result.validated_data
            ai_dict: Dict[str, Any] = {}
            if validated is not None:
                if hasattr(validated, "model_dump"):
                    ai_dict = validated.model_dump()
                elif isinstance(validated, dict):
                    ai_dict = validated

            if ai_dict:
                ai_score = TextCleaner.sanitize_float(
                    ai_dict.get("score"), default=None
                )
                if ai_score is not None:
                    blended = (0.4 * det.match_score) + (0.6 * ai_score)
                    final_score = round(max(0.0, min(100.0, blended)), 2)

                if (
                    isinstance(ai_dict.get("matched_skills"), list)
                    and ai_dict["matched_skills"]
                ):
                    matched_skills = list(
                        dict.fromkeys(
                            matched_skills + [str(s) for s in ai_dict["matched_skills"]]
                        )
                    )
                if (
                    isinstance(ai_dict.get("missing_skills"), list)
                    and not missing_skills
                ):
                    missing_skills = [str(s) for s in ai_dict["missing_skills"]]
                if isinstance(ai_dict.get("strengths"), list) and ai_dict["strengths"]:
                    strengths = [str(s) for s in ai_dict["strengths"]]
                if isinstance(ai_dict.get("red_flags"), list) and ai_dict["red_flags"]:
                    red_flags = [str(s) for s in ai_dict["red_flags"]]
                rec_val = ai_dict.get("recommendation")
                if rec_val is not None:
                    recommendation = (
                        rec_val.value if hasattr(rec_val, "value") else str(rec_val)
                    )

        scorecard_json: Dict[str, Any] = {
            "match_score": final_score,
            "deterministic_score": det.match_score,
            "skill_similarity": det.skill_similarity,
            "experience_bonus": det.experience_bonus,
            "matched_skills": matched_skills,
            "missing_skills": missing_skills,
            "strengths": strengths,
            "red_flags": red_flags,
            "recommendation": recommendation,
            "execution_mode": execution_mode,
            "model_used": model_used,
            "reason_code": reason_code,
            "job_description_id": (
                str(request.job_description_id) if request.job_description_id else None
            ),
            "job_title": safe_jd_title,
            "human_review_required": True,
            "advisory_notice": _ADVISORY_NOTICE,
            "screened_at": datetime.now(timezone.utc).isoformat(),
        }

        # Human-review-only safeguard: screening advances at most APPLIED -> SCREENED (never REJECTED/HIRED)
        next_status = (
            CandidateStatus.SCREENED
            if candidate.status == CandidateStatus.APPLIED
            else candidate.status
        )

        await candidate_repo.update_screening_result(
            candidate_id=candidate.id,
            match_score=Decimal(f"{final_score:.2f}"),
            scorecard_json=scorecard_json,
            skills=profile.skills,
            new_status=next_status,
            updated_by=user_id,
        )

        await self._record_audit_log(
            db=db,
            company_id=company_id,
            user_id=user_id,
            module="resume_screening",
            action="candidate_screened",
            entity_type="candidate",
            entity_id=str(candidate.id),
            metadata_json={
                "execution_mode": execution_mode,
                "match_score": final_score,
                "recommendation": recommendation,
                "human_review_required": True,
                "job_description_id": (
                    str(request.job_description_id)
                    if request.job_description_id
                    else None
                ),
            },
        )

        logger.info(
            "Candidate screened",
            extra={
                "extra_fields": {
                    "company_id": str(company_id),
                    "candidate_id": str(candidate.id),
                    "execution_mode": execution_mode,
                    "match_score": final_score,
                }
            },
        )

        refreshed = await candidate_repo.get_with_resume(candidate.id)
        if not refreshed:
            raise NotFoundError("Candidate", candidate.id)
        return self._to_detail_response(refreshed)

    async def list_candidates(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        status: Optional[CandidateStatus] = None,
        skip: int = 0,
        limit: int = 20,
        sort_by: str = "match_score",
        descending: bool = True,
    ) -> CandidateListResponse:
        """List paginated ranked candidates for the authenticated tenant."""
        candidate_repo = CandidateRepository(db, company_id)
        items, total = await candidate_repo.list_ranked(
            skip=skip,
            limit=limit,
            status=status,
            sort_by=sort_by,
            descending=descending,
        )
        return CandidateListResponse(
            items=[self._to_summary_response(c) for c in items],
            total=total,
            skip=skip,
            limit=limit,
        )

    async def get_candidate_detail(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        candidate_id: uuid.UUID,
    ) -> CandidateDetailResponse:
        """Fetch detailed candidate profile, scorecard, and active resume summary."""
        candidate_repo = CandidateRepository(db, company_id)
        candidate = await candidate_repo.get_with_resume(candidate_id)
        if not candidate:
            raise NotFoundError("Candidate", candidate_id)
        return self._to_detail_response(candidate)

    async def update_candidate_status(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        candidate_id: uuid.UUID,
        new_status: CandidateStatus,
    ) -> CandidateDetailResponse:
        """Manually update an active candidate's ATS pipeline status with audit logging."""
        candidate_repo = CandidateRepository(db, company_id)
        existing = await candidate_repo.get(candidate_id, include_deleted=False)
        if not existing:
            raise NotFoundError("Candidate", candidate_id)
        previous_status = existing.status.value

        await candidate_repo.update_status(
            candidate_id=candidate_id,
            status=new_status,
            updated_by=user_id,
        )

        await self._record_audit_log(
            db=db,
            company_id=company_id,
            user_id=user_id,
            module="resume_screening",
            action="candidate_status_updated",
            entity_type="candidate",
            entity_id=str(candidate_id),
            metadata_json={
                "previous_status": previous_status,
                "new_status": new_status.value,
            },
        )

        logger.info(
            "Candidate status updated",
            extra={
                "extra_fields": {
                    "company_id": str(company_id),
                    "candidate_id": str(candidate_id),
                    "new_status": new_status.value,
                }
            },
        )

        loaded = await candidate_repo.get_with_resume(candidate_id)
        if not loaded:
            raise NotFoundError("Candidate", candidate_id)
        return self._to_detail_response(loaded)


_resume_screening_service = ResumeScreeningService()


def get_resume_screening_service() -> ResumeScreeningService:
    """FastAPI dependency returning singleton ResumeScreeningService."""
    return _resume_screening_service
