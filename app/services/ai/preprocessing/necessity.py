"""
TalentForge AI — AI Necessity Decision Layer
==============================================
Evaluates whether an incoming HR task requires LLM reasoning or if local computation,
SQL queries, Pandas analytics, NumPy rules, or Scikit-learn similarity algorithms can
answer the task locally to enforce TalentForge's permanent API-efficiency rule.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.core.errors import AIConfigError
from app.services.ai.preprocessing.cleaner import TabularCleaner
from app.services.ai.preprocessing.contracts import AIDecision
from app.services.ai.preprocessing.metrics import TokenMetricsEstimator
from app.services.ai.preprocessing.pipeline import DataPreprocessingPipeline


class AINecessityEvaluator:
    """
    Deterministic AI Necessity Evaluator.
    Bypasses external LLM API calls when local computation can reliably complete the request.
    """

    # Configurable/Policy-driven thresholds (extensible for Phase 5 HR services)
    DEFAULT_RESUME_REJECTION_THRESHOLD: float = 0.15  # 15% similarity
    DEFAULT_ATTRITION_LOW_RISK_THRESHOLD: float = 35.0  # 35% risk score
    DEFAULT_ATTRITION_HIGH_RISK_THRESHOLD: float = 60.0  # 60% risk score
    DEFAULT_EXEMPLARY_RATING_THRESHOLD: float = 4.8

    @classmethod
    def evaluate(
        cls,
        task_type: str,
        task_data: Dict[str, Any],
        custom_thresholds: Optional[Dict[str, Any]] = None,
    ) -> AIDecision:
        """
        Evaluate AI necessity for a given task_type and task_data payload.
        Fails closed safely on unknown or malformed task types.
        """
        if not task_type or not isinstance(task_type, str):
            raise AIConfigError("Task type must be a valid non-empty string.")

        thresholds = custom_thresholds or {}

        # Canonical routing to task-specific necessity checkers
        if task_type == "dashboard_analytics":
            return cls._evaluate_dashboard(task_data)
        elif task_type in ("resume_scoring", "resume_screening"):
            return cls._evaluate_resume_screening(task_data, thresholds)
        elif task_type == "performance_review":
            return cls._evaluate_performance_review(task_data, thresholds)
        elif task_type in ("attrition_prediction", "retention_strategy"):
            return cls._evaluate_attrition(task_data, thresholds)
        elif task_type == "learning_path":
            return cls._evaluate_learning(task_data)
        elif task_type in (
            "jd_generation",
            "jd_draft",
            "onboarding_plan",
            "interview_kit",
            "policy_reasoning",
            "workforce_analysis",
            "welcome_message",
            "email_text",
            "interview_questions",
            "simple_summary",
        ):
            # Known AI tasks that require LLM generation post-preprocessing
            metrics = TokenMetricsEstimator.calculate_metrics(
                raw_payload=task_data,
                reduced_payload=task_data,
                transformations=["input_validation"],
            )
            return AIDecision(
                ai_required=True,
                reason_code="QUALITATIVE_GENERATION_REQUIRED",
                reason_description=f"Task '{task_type}' requires LLM qualitative generation.",
                recommended_task_alias=task_type,
                metrics=metrics,
            )
        else:
            # Unknown / Unsupported task: Fail closed safely
            raise AIConfigError(f"Unknown or unsupported AI task type '{task_type}'.")

    @classmethod
    def _evaluate_dashboard(cls, data: Dict[str, Any]) -> AIDecision:
        """Dashboard metrics are computed 100% locally via SQL/Pandas/NumPy. Zero LLM calls."""
        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=data,
            reduced_payload=data,
            transformations=["local_sql_pandas_aggregation"],
        )
        return AIDecision(
            ai_required=False,
            reason_code="LOCAL_DASHBOARD_COMPUTATION",
            reason_description="Dashboard analytics are computed locally via SQL/Pandas aggregations. Zero LLM calls required.",
            recommended_task_alias=None,
            deterministic_result={"status": "computed_locally", "data": data},
            metrics=metrics,
        )

    @classmethod
    def _evaluate_resume_screening(
        cls, data: Dict[str, Any], thresholds: Dict[str, Any]
    ) -> AIDecision:
        """
        Evaluate candidate resume match against job description locally.
        Bypasses LLM if candidate skill match score falls below the rejection threshold (< 15%).
        """
        cand_skills = data.get("candidate_skills", [])
        req_skills = data.get("required_skills", [])

        # Local skill similarity calculation via Scikit-learn TF-IDF / Jaccard
        similarity_score = DataPreprocessingPipeline.calculate_skill_similarity(
            candidate_skills=cand_skills,
            required_skills=req_skills,
        )

        min_threshold = thresholds.get(
            "resume_rejection_threshold", cls.DEFAULT_RESUME_REJECTION_THRESHOLD
        )
        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=data,
            reduced_payload={"skills": cand_skills, "match_score": similarity_score},
            transformations=["tfidf_skill_similarity_check"],
        )

        if similarity_score < min_threshold:
            return AIDecision(
                ai_required=False,
                reason_code="LOCAL_REJECTION_THRESHOLD",
                reason_description=f"Candidate skill match ({similarity_score * 100:.1f}%) is below minimum threshold ({min_threshold * 100:.1f}%). Rejected locally.",
                recommended_task_alias=None,
                deterministic_result={
                    "score": round(similarity_score * 100.0, 2),
                    "matched_skills": [],
                    "missing_skills": req_skills,
                    "strengths": [],
                    "red_flags": ["Skill match score below threshold"],
                    "recommendation": "reject",
                },
                metrics=metrics,
            )

        return AIDecision(
            ai_required=True,
            reason_code="QUALITATIVE_REASONING_NEEDED",
            reason_description=f"Candidate skill match ({similarity_score * 100:.1f}%) meets threshold. Qualitatively scoring candidate strengths and red flags via LLM.",
            recommended_task_alias="resume_scoring",
            metrics=metrics,
        )

    @classmethod
    def _evaluate_performance_review(
        cls, data: Dict[str, Any], thresholds: Dict[str, Any]
    ) -> AIDecision:
        """
        Evaluate performance review parameters.
        Bypasses LLM for clear boundary cases (100% goals + >95% attendance or critical PIP).
        """
        goals_achieved = int(data.get("goals_achieved", 0))
        total_goals = int(data.get("total_goals", 0))
        attendance_pct = float(data.get("attendance_percent", 0.0) or 0.0)
        manager_rating = float(data.get("manager_rating", 0.0) or 0.0)

        exemplary_threshold = thresholds.get(
            "exemplary_rating_threshold", cls.DEFAULT_EXEMPLARY_RATING_THRESHOLD
        )
        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=data,
            reduced_payload={
                "goals": f"{goals_achieved}/{total_goals}",
                "attendance": attendance_pct,
            },
            transformations=["performance_boundary_check"],
        )

        # Case 1: Exemplary performance
        if (
            total_goals > 0
            and goals_achieved == total_goals
            and attendance_pct >= 95.0
            and manager_rating >= exemplary_threshold
        ):
            return AIDecision(
                ai_required=False,
                reason_code="LOCAL_EXEMPLARY_PERFORMANCE",
                reason_description="Employee achieved 100% goals and >95% attendance with top rating. Summary generated locally.",
                recommended_task_alias=None,
                deterministic_result={
                    "rating_suggestion": "Exceeds Expectations",
                    "review_summary": "Employee achieved all performance goals and maintained exemplary attendance.",
                    "promotion_readiness": True,
                    "human_review_required": True,
                },
                metrics=metrics,
            )

        # Case 2: Critical PIP boundary
        if (
            total_goals > 0
            and (goals_achieved / float(total_goals)) < 0.30
            and attendance_pct < 60.0
        ):
            return AIDecision(
                ai_required=False,
                reason_code="LOCAL_CRITICAL_PIP",
                reason_description="Employee achieved <30% goals and <60% attendance. PIP classification generated locally.",
                recommended_task_alias=None,
                deterministic_result={
                    "rating_suggestion": "Needs Improvement",
                    "review_summary": "Employee did not meet minimal goal threshold and attendance standards. Performance Improvement Plan required.",
                    "promotion_readiness": False,
                    "pip_required": True,
                    "human_review_required": True,
                },
                metrics=metrics,
            )

        return AIDecision(
            ai_required=True,
            reason_code="QUALITATIVE_REVIEW_NEEDED",
            reason_description="Performance review requires qualitative synthesis.",
            recommended_task_alias="performance_review",
            metrics=metrics,
        )

    @classmethod
    def _evaluate_attrition(
        cls, data: Dict[str, Any], thresholds: Dict[str, Any]
    ) -> AIDecision:
        """
        Evaluate employee attrition risk locally.
        Bypasses LLM for low-risk employees (Risk Score < 35%).
        """
        risk_score = float(data.get("risk_score", 0.0) or 0.0)

        low_threshold = thresholds.get(
            "attrition_low_risk_threshold", cls.DEFAULT_ATTRITION_LOW_RISK_THRESHOLD
        )
        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=data,
            reduced_payload={"risk_score": risk_score},
            transformations=["attrition_risk_boundary_check"],
        )

        if risk_score < low_threshold:
            return AIDecision(
                ai_required=False,
                reason_code="LOCAL_LOW_RISK_BYPASS",
                reason_description=f"Employee attrition risk score ({risk_score:.1f}%) is low (<{low_threshold:.1f}%). Retention AI generation bypassed.",
                recommended_task_alias=None,
                deterministic_result={
                    "risk_level": "low",
                    "risk_score": risk_score,
                    "retention_strategy": "No special retention intervention required.",
                    "human_review_required": True,
                },
                metrics=metrics,
            )

        return AIDecision(
            ai_required=True,
            reason_code="HIGH_RISK_RETENTION_PLAN_NEEDED",
            reason_description=f"Employee attrition risk score ({risk_score:.1f}%) requires qualitative retention strategy generation.",
            recommended_task_alias="retention_strategy",
            metrics=metrics,
        )

    @classmethod
    def _evaluate_learning(cls, data: Dict[str, Any]) -> AIDecision:
        """
        Evaluate learning recommendation skill gaps locally.
        Bypasses LLM if employee already possesses all required target skills (zero skill gap).
        """
        current_skills = data.get("current_skills", [])
        target_skills = data.get("target_skills", [])

        norm_current = set(TabularCleaner.normalize_skills(current_skills))
        norm_target = set(TabularCleaner.normalize_skills(target_skills))

        missing_skills = sorted(list(norm_target - norm_current))
        if not norm_target and data.get("skills_gap"):
            raw_gap = data["skills_gap"]
            gap_items = (
                [item.strip() for item in raw_gap.split(",")]
                if isinstance(raw_gap, str)
                else raw_gap
            )
            missing_skills = TabularCleaner.normalize_skills(gap_items)

        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=data,
            reduced_payload={"missing_skills": missing_skills},
            transformations=["skill_gap_set_difference"],
        )

        if not missing_skills:
            return AIDecision(
                ai_required=False,
                reason_code="NO_SKILL_GAP",
                reason_description="Employee possesses all required skills for target role. Learning path generation bypassed.",
                recommended_task_alias=None,
                deterministic_result={
                    "readiness_score": 100.0,
                    "status": "fully_qualified",
                    "missing_skills": [],
                    "learning_path": "Employee is fully qualified for the target role.",
                },
                metrics=metrics,
            )

        return AIDecision(
            ai_required=True,
            reason_code="PERSONALIZED_LEARNING_PATH_NEEDED",
            reason_description=f"Employee missing {len(missing_skills)} target skills. Generating personalized learning path via LLM.",
            recommended_task_alias="learning_path",
            metrics=metrics,
        )
