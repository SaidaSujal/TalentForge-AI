"""
TalentForge AI — Deterministic Resume Scorer (Subphase 5.1)
============================================================
Computes explainable local candidate-to-JD match scores (0.00 - 100.00)
wrapping AINecessityEvaluator and DataPreprocessingPipeline prior to any
conditional LLM reasoning call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.services.ai.preprocessing.cleaner import TabularCleaner, TextCleaner
from app.services.ai.preprocessing.contracts import AIDecision
from app.services.ai.preprocessing.necessity import AINecessityEvaluator
from app.services.ai.preprocessing.pipeline import DataPreprocessingPipeline
from app.services.resume_screening.extractor import ExtractedResumeProfile


@dataclass(frozen=True)
class DeterministicMatchResult:
    """Result of deterministic skill + experience resume scoring."""

    match_score: float
    skill_similarity: float
    experience_bonus: float
    matched_skills: List[str] = field(default_factory=list)
    missing_skills: List[str] = field(default_factory=list)
    preferred_matched_skills: List[str] = field(default_factory=list)
    ai_decision: Optional[AIDecision] = None


class DeterministicResumeScorer:
    """
    Local-first deterministic matcher combining exact + TF-IDF skill similarity
    (via DataPreprocessingPipeline & AINecessityEvaluator) with preferred skill
    and experience-year calibration.
    """

    @classmethod
    def score(
        cls,
        profile: ExtractedResumeProfile,
        required_skills: List[str],
        preferred_skills: Optional[List[str]] = None,
        min_experience_years: float = 0.0,
    ) -> DeterministicMatchResult:
        """
        Compute deterministic match score in [0.00, 100.00] and evaluate AI necessity.
        """
        norm_cand = TabularCleaner.normalize_skills(profile.skills)
        norm_req = TabularCleaner.normalize_skills(required_skills)
        norm_pref = TabularCleaner.normalize_skills(preferred_skills or [])

        ai_decision = AINecessityEvaluator.evaluate(
            task_type="resume_scoring",
            task_data={
                "candidate_skills": norm_cand,
                "required_skills": norm_req,
            },
        )

        similarity = DataPreprocessingPipeline.calculate_skill_similarity(
            candidate_skills=norm_cand,
            required_skills=norm_req,
        )
        similarity = TextCleaner.sanitize_float(similarity, default=0.0) or 0.0
        similarity = max(0.0, min(1.0, similarity))

        cand_set = set(norm_cand)
        req_set = set(norm_req)
        pref_set = set(norm_pref)

        matched_skills = sorted(cand_set.intersection(req_set))
        missing_skills = sorted(req_set - cand_set)
        preferred_matched = sorted(cand_set.intersection(pref_set))

        # Weighted score calculation (0.00 - 100.00)
        # 80 pts from required skill similarity + up to 10 pts preferred skills + up to 10 pts experience
        skill_points = similarity * 80.0

        if norm_pref:
            preferred_points = (len(preferred_matched) / float(len(norm_pref))) * 10.0
        else:
            preferred_points = similarity * 10.0

        cand_exp = (
            TextCleaner.sanitize_float(profile.experience_years, default=0.0) or 0.0
        )
        min_exp = TextCleaner.sanitize_float(min_experience_years, default=0.0) or 0.0

        if not ai_decision.ai_required:
            # Keep below-threshold matches bounded locally so experience alone cannot inflate noise
            experience_bonus = round(min(5.0, max(0.0, cand_exp * 0.5)), 2)
            preferred_points = min(preferred_points, 5.0)
        elif min_exp > 0.0:
            experience_bonus = round(
                min(10.0, max(0.0, (cand_exp / min_exp) * 10.0)), 2
            )
        else:
            experience_bonus = round(min(10.0, max(0.0, cand_exp * 1.5)), 2)

        raw_score = skill_points + preferred_points + experience_bonus
        clamped_score = round(max(0.0, min(100.0, raw_score)), 2)

        return DeterministicMatchResult(
            match_score=clamped_score,
            skill_similarity=round(similarity, 4),
            experience_bonus=experience_bonus,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            preferred_matched_skills=preferred_matched,
            ai_decision=ai_decision,
        )
