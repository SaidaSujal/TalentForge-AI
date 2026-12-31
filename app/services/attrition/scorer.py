"""
TalentForge AI — Deterministic Attrition Scorer (Subphase 5.6)
==============================================================
Transparent, deterministic weighted advisory risk indicator behind
AttritionScorerProtocol. Makes zero AI calls, excludes Employee.salary,
PII, and protected traits, and clearly discloses calibrated=False.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Protocol

from app.core.errors import ValidationFailedError
from app.db.models.attrition_assessment import RiskLevel
from app.db.models.employee import WorkMode


@dataclass(frozen=True)
class AttritionScoreResult:
    """Immutable deterministic advisory attrition score output."""

    risk_score: Decimal
    risk_level: RiskLevel
    risk_factors: Dict[str, Any]


class AttritionScorerProtocol(Protocol):
    """Swappable scoring interface allowing future validated ML replacement."""

    def score_employee(
        self,
        tenure_months: Optional[float],
        overtime_hours: Optional[Decimal],
        manager_satisfaction_score: Optional[Decimal],
        goal_completion_ratio: Optional[Decimal],
        work_mode: Optional[WorkMode],
    ) -> AttritionScoreResult:
        """Compute an explainable advisory attrition risk indicator."""
        ...


class LocalAttritionScorer:
    """
    Transparent deterministic weighted advisory retention indicator (v1).
    Zero historical turnover labels exist in the current repository, so this
    scorer intentionally avoids synthetic ML fitting and discloses calibrated=False.
    """

    MODEL_TYPE = "deterministic_advisory_indicator_v1"
    LIMITATION_NOTICE = (
        "Advisory retention indicator only — not trained or validated on "
        "historical turnover outcomes. Human review required."
    )
    BASE_SCORE = Decimal("15.00")

    def score_employee(
        self,
        tenure_months: Optional[float],
        overtime_hours: Optional[Decimal],
        manager_satisfaction_score: Optional[Decimal],
        goal_completion_ratio: Optional[Decimal],
        work_mode: Optional[WorkMode],
    ) -> AttritionScoreResult:
        """Compute bounded (0.00..100.00) advisory risk score and factor breakdown."""
        factors: List[Dict[str, Any]] = []
        total = self.BASE_SCORE

        # 1. Manager Satisfaction (0.0 .. 5.0)
        if manager_satisfaction_score is None:
            sat_weight = Decimal("0.00")
            sat_detail = "Not recorded — neutral weight"
        else:
            if manager_satisfaction_score < Decimal(
                "0.0"
            ) or manager_satisfaction_score > Decimal("5.0"):
                raise ValidationFailedError(
                    "manager_satisfaction_score must be between 0.0 and 5.0."
                )
            if manager_satisfaction_score < Decimal("2.5"):
                sat_weight = Decimal("30.00")
                sat_detail = (
                    f"Low manager satisfaction ({manager_satisfaction_score}/5.0)"
                )
            elif manager_satisfaction_score < Decimal("3.5"):
                sat_weight = Decimal("18.00")
                sat_detail = (
                    f"Moderate manager satisfaction ({manager_satisfaction_score}/5.0)"
                )
            elif manager_satisfaction_score < Decimal("4.0"):
                sat_weight = Decimal("8.00")
                sat_detail = f"Slightly below target satisfaction ({manager_satisfaction_score}/5.0)"
            else:
                sat_weight = Decimal("0.00")
                sat_detail = (
                    f"Strong manager satisfaction ({manager_satisfaction_score}/5.0)"
                )
        total += sat_weight
        factors.append(
            {
                "factor": "manager_satisfaction",
                "contribution": float(sat_weight),
                "detail": sat_detail,
            }
        )

        # 2. Overtime Hours (0.0 .. 200.0 hrs/month)
        if overtime_hours is None:
            ot_weight = Decimal("0.00")
            ot_detail = "Not recorded — neutral weight"
        else:
            if overtime_hours < Decimal("0.0") or overtime_hours > Decimal("200.0"):
                raise ValidationFailedError(
                    "overtime_hours must be between 0.0 and 200.0."
                )
            if overtime_hours > Decimal("40.0"):
                ot_weight = Decimal("25.00")
                ot_detail = f"Sustained high overtime ({overtime_hours} hrs/mo)"
            elif overtime_hours > Decimal("20.0"):
                ot_weight = Decimal("14.00")
                ot_detail = f"Elevated overtime ({overtime_hours} hrs/mo)"
            elif overtime_hours > Decimal("10.0"):
                ot_weight = Decimal("6.00")
                ot_detail = f"Moderate overtime ({overtime_hours} hrs/mo)"
            else:
                ot_weight = Decimal("0.00")
                ot_detail = f"Balanced workload ({overtime_hours} hrs/mo)"
        total += ot_weight
        factors.append(
            {
                "factor": "overtime_hours",
                "contribution": float(ot_weight),
                "detail": ot_detail,
            }
        )

        # 3. Goal Completion (latest PerformanceReview)
        if goal_completion_ratio is None:
            goal_weight = Decimal("0.00")
            goal_detail = "No goal metrics recorded — neutral weight"
        else:
            if goal_completion_ratio < Decimal(
                "0.0"
            ) or goal_completion_ratio > Decimal("100.0"):
                raise ValidationFailedError(
                    "goal_completion_ratio must be between 0.0 and 100.0."
                )
            if goal_completion_ratio < Decimal("50.00"):
                goal_weight = Decimal("18.00")
                goal_detail = (
                    f"Low recent goal completion ({goal_completion_ratio:.2f}%)"
                )
            elif goal_completion_ratio < Decimal("70.00"):
                goal_weight = Decimal("10.00")
                goal_detail = (
                    f"Moderate recent goal completion ({goal_completion_ratio:.2f}%)"
                )
            else:
                goal_weight = Decimal("0.00")
                goal_detail = (
                    f"On-target goal completion ({goal_completion_ratio:.2f}%)"
                )
        total += goal_weight
        factors.append(
            {
                "factor": "goal_completion",
                "contribution": float(goal_weight),
                "detail": goal_detail,
            }
        )

        # 4. Tenure (bounded non-punitive check-in windows)
        if tenure_months is None:
            tenure_weight = Decimal("0.00")
            tenure_detail = "Hire date not recorded — neutral weight"
        else:
            if tenure_months < 0.0:
                raise ValidationFailedError("tenure_months cannot be negative.")
            if tenure_months < 6.0 or (12.0 <= tenure_months <= 24.0):
                tenure_weight = Decimal("8.00")
                tenure_detail = f"Transition/onboarding check-in window ({tenure_months:.1f} months)"
            else:
                tenure_weight = Decimal("2.00")
                tenure_detail = f"Established tenure ({tenure_months:.1f} months)"
        total += tenure_weight
        factors.append(
            {
                "factor": "tenure",
                "contribution": float(tenure_weight),
                "detail": tenure_detail,
            }
        )

        # 5. Work Mode (contextual outreach signal only)
        if work_mode is None:
            wm_weight = Decimal("0.00")
            wm_detail = "Work mode not recorded — neutral weight"
        elif work_mode == WorkMode.REMOTE:
            wm_weight = Decimal("4.00")
            wm_detail = "Remote work mode — intentional connection check-in suggested"
        else:
            wm_weight = Decimal("1.00")
            wm_detail = f"{work_mode.value.capitalize()} work mode"
        total += wm_weight
        factors.append(
            {
                "factor": "work_mode",
                "contribution": float(wm_weight),
                "detail": wm_detail,
            }
        )

        bounded_score = min(max(total, Decimal("0.00")), Decimal("100.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        if bounded_score >= Decimal("80.00"):
            risk_level = RiskLevel.CRITICAL
        elif bounded_score >= Decimal("60.00"):
            risk_level = RiskLevel.HIGH
        elif bounded_score >= Decimal("30.00"):
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.LOW

        risk_factors: Dict[str, Any] = {
            "model_type": self.MODEL_TYPE,
            "calibrated": False,
            "limitation_notice": self.LIMITATION_NOTICE,
            "base_score": float(self.BASE_SCORE),
            "excluded_fields": [
                "salary",
                "email",
                "phone",
                "protected_characteristics",
            ],
            "factors": factors,
        }
        return AttritionScoreResult(
            risk_score=bounded_score,
            risk_level=risk_level,
            risk_factors=risk_factors,
        )
