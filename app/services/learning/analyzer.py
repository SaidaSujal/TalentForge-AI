"""
TalentForge AI — Deterministic Learning & Skill-Gap Analyzer (Subphase 5.7)
===========================================================================
Pure local logic for skill normalization, set-difference gap analysis,
Decimal readiness scoring, and TrainingRecord status/progress lifecycle
validation. Performs zero database I/O and zero AI calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.core.errors import ValidationFailedError
from app.db.models.training_record import TrainingStatus
from app.services.ai.preprocessing.cleaner import TabularCleaner

_QUANT = Decimal("0.01")
_HUNDRED = Decimal("100.00")
_ZERO = Decimal("0.00")

_ALLOWED_TRANSITIONS: Dict[TrainingStatus, Set[TrainingStatus]] = {
    TrainingStatus.NOT_STARTED: {
        TrainingStatus.NOT_STARTED,
        TrainingStatus.IN_PROGRESS,
        TrainingStatus.COMPLETED,
        TrainingStatus.EXPIRED,
    },
    TrainingStatus.IN_PROGRESS: {
        TrainingStatus.IN_PROGRESS,
        TrainingStatus.COMPLETED,
        TrainingStatus.EXPIRED,
    },
    TrainingStatus.COMPLETED: {
        TrainingStatus.COMPLETED,
        TrainingStatus.EXPIRED,
    },
    TrainingStatus.EXPIRED: {
        TrainingStatus.EXPIRED,
        TrainingStatus.IN_PROGRESS,
    },
}


@dataclass(frozen=True)
class SkillGapResult:
    """Deterministic skill-gap evaluation outcome."""

    current_skills: List[str]
    required_skills: List[str]
    matched_skills: List[str]
    missing_skills: List[str]
    review_skill_tags: List[str]
    readiness_score: Decimal
    readiness_assessable: bool
    assessment_status: str

    def to_analysis_dict(self) -> Dict[str, Any]:
        """Serialize into LearningPlan.skill_gap_analysis JSONB shape."""
        return {
            "current_skills": self.current_skills,
            "required_skills": self.required_skills,
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "review_skill_tags": self.review_skill_tags,
            "gap_count": len(self.missing_skills),
            "readiness_assessable": self.readiness_assessable,
            "assessment_status": self.assessment_status,
        }


class LearningAnalyzer:
    """Pure deterministic calculator for skill gaps and training progress."""

    @staticmethod
    def calculate_readiness_score(
        matched_count: int, total_required: int
    ) -> Tuple[Decimal, bool, str]:
        """
        Compute readiness percentage using pure Decimal arithmetic.
        Returns (Decimal("0.00"), False, "insufficient_data") when total_required <= 0
        so empty requirements are never misrepresented as 100.00% readiness.
        """
        if total_required <= 0:
            return _ZERO, False, "insufficient_data"
        ratio = (Decimal(matched_count) * _HUNDRED) / Decimal(total_required)
        score = ratio.quantize(_QUANT, rounding=ROUND_HALF_UP)
        score = min(max(score, _ZERO), _HUNDRED)
        return score, True, "assessed"

    @classmethod
    def analyze_skill_gap(
        cls,
        current_skills: Sequence[str],
        required_skills: Sequence[str],
        review_skill_tags: Sequence[str] = (),
    ) -> SkillGapResult:
        """Normalize skills and compute deterministic set-difference gap."""
        norm_current = TabularCleaner.normalize_skills(list(current_skills))
        norm_required = TabularCleaner.normalize_skills(list(required_skills))
        norm_review_tags = TabularCleaner.normalize_skills(list(review_skill_tags))

        current_set = set(norm_current)
        required_set = set(norm_required)

        matched = sorted(current_set & required_set)
        missing = sorted(required_set - current_set)

        score, assessable, status = cls.calculate_readiness_score(
            matched_count=len(matched),
            total_required=len(required_set),
        )
        return SkillGapResult(
            current_skills=norm_current,
            required_skills=norm_required,
            matched_skills=matched,
            missing_skills=missing,
            review_skill_tags=norm_review_tags,
            readiness_score=score,
            readiness_assessable=assessable,
            assessment_status=status,
        )

    @staticmethod
    def build_deterministic_learning_path(
        target_role: str,
        missing_skills: Sequence[str],
        readiness_assessable: bool,
    ) -> Dict[str, Any]:
        """Build a deterministic learning path without invoking any LLM."""
        if not readiness_assessable:
            return {
                "target_role": target_role,
                "suggested_courses": [],
                "estimated_timeline_weeks": 0,
                "source": "deterministic_insufficient_data",
                "summary": (
                    "Insufficient required-skill data to assess readiness or "
                    "recommend courses. Provide required skills to evaluate."
                ),
            }
        if not missing_skills:
            return {
                "target_role": target_role,
                "suggested_courses": [],
                "estimated_timeline_weeks": 0,
                "source": "deterministic_no_gap",
                "summary": "Employee possesses all specified target skills.",
            }
        courses = [
            f"Foundations & Applied Practice: {skill}" for skill in missing_skills
        ]
        timeline = min(max(len(missing_skills) * 2, 1), 52)
        return {
            "target_role": target_role,
            "suggested_courses": courses[:15],
            "estimated_timeline_weeks": timeline,
            "source": "deterministic_gap_plan",
            "summary": (
                f"Deterministic skill-gap plan covering {len(missing_skills)} "
                f"missing skill(s) for {target_role}."
            ),
        }

    @staticmethod
    def reconcile_record_progress(
        current_status: TrainingStatus,
        current_progress: Decimal,
        current_started_at: Optional[date],
        current_completed_at: Optional[date],
        target_status: Optional[TrainingStatus] = None,
        target_progress: Optional[Decimal] = None,
        started_at: Optional[date] = None,
        completed_at: Optional[date] = None,
    ) -> Tuple[TrainingStatus, Decimal, Optional[date], Optional[date]]:
        """
        Validate TrainingRecord status transitions, progress bounds (0.00..100.00),
        and start/completion date consistency.
        """
        new_progress = (
            target_progress.quantize(_QUANT, rounding=ROUND_HALF_UP)
            if target_progress is not None
            else current_progress.quantize(_QUANT, rounding=ROUND_HALF_UP)
        )
        if new_progress < _ZERO or new_progress > _HUNDRED:
            raise ValidationFailedError(
                "progress_percent must be between 0.00 and 100.00.",
                user_message="Progress percentage must be between 0 and 100.",
            )

        new_started_at = started_at if started_at is not None else current_started_at
        new_completed_at = (
            completed_at if completed_at is not None else current_completed_at
        )

        # Infer target status when only progress_percent is supplied
        if target_status is None:
            if new_progress == _HUNDRED and current_status in {
                TrainingStatus.NOT_STARTED,
                TrainingStatus.IN_PROGRESS,
            }:
                new_status = TrainingStatus.COMPLETED
            elif new_progress > _ZERO and current_status == TrainingStatus.NOT_STARTED:
                new_status = TrainingStatus.IN_PROGRESS
            else:
                new_status = current_status
        else:
            new_status = target_status

        if new_status not in _ALLOWED_TRANSITIONS[current_status]:
            raise ValidationFailedError(
                f"Invalid training status transition: {current_status.value} -> {new_status.value}.",
                user_message=(
                    f"Cannot transition training from '{current_status.value}' "
                    f"to '{new_status.value}'."
                ),
            )

        # Re-enrollment from EXPIRED -> IN_PROGRESS clears prior completion
        if (
            current_status == TrainingStatus.EXPIRED
            and new_status == TrainingStatus.IN_PROGRESS
        ):
            if target_progress is None and new_progress >= _HUNDRED:
                new_progress = _ZERO
            new_completed_at = None
            new_started_at = started_at or date.today()

        # State-specific invariants
        if new_status == TrainingStatus.NOT_STARTED:
            if new_progress != _ZERO:
                raise ValidationFailedError(
                    "NOT_STARTED training record must have progress_percent == 0.00.",
                    user_message="Not-started training must have 0% progress.",
                )
            if new_completed_at is not None:
                raise ValidationFailedError(
                    "NOT_STARTED training record cannot have completed_at.",
                    user_message="Not-started training cannot have a completion date.",
                )
        elif new_status == TrainingStatus.IN_PROGRESS:
            if new_progress >= _HUNDRED:
                raise ValidationFailedError(
                    "IN_PROGRESS training record must have progress_percent < 100.00.",
                    user_message="In-progress training must have progress below 100%.",
                )
            if (
                new_completed_at is not None
                and current_status != TrainingStatus.EXPIRED
            ):
                raise ValidationFailedError(
                    "IN_PROGRESS training record cannot have completed_at.",
                    user_message="In-progress training cannot have a completion date.",
                )
            if new_started_at is None:
                new_started_at = date.today()
        elif new_status == TrainingStatus.COMPLETED:
            if target_progress is not None and new_progress != _HUNDRED:
                raise ValidationFailedError(
                    "COMPLETED training record must have progress_percent == 100.00.",
                    user_message="Completed training must have 100% progress.",
                )
            new_progress = _HUNDRED
            if new_completed_at is None:
                new_completed_at = date.today()
            if new_started_at is None:
                new_started_at = new_completed_at
        elif new_status == TrainingStatus.EXPIRED:
            if (
                current_status == TrainingStatus.EXPIRED
                and target_progress is not None
                and target_progress != current_progress
            ):
                raise ValidationFailedError(
                    "Cannot update progress on an EXPIRED record without re-enrolling to IN_PROGRESS.",
                    user_message="Re-enroll expired training to in-progress before updating progress.",
                )

        if (
            new_started_at is not None
            and new_completed_at is not None
            and new_completed_at < new_started_at
        ):
            raise ValidationFailedError(
                "completed_at cannot precede started_at.",
                user_message="Completion date cannot be earlier than start date.",
            )

        return new_status, new_progress, new_started_at, new_completed_at
