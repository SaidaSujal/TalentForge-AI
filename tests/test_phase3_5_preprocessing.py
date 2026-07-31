"""
TalentForge AI — Subphase 3.5 Unit & Integration Test Suite
============================================================
Comprehensive test suite covering text/tabular cleaning, NaN/Inf floating-point safety,
token metrics estimation, raw payload guarding, Scikit-learn TF-IDF & cosine similarity,
AI-necessity decision rules, tenant context boundaries, and provider independence.
"""

import uuid

import numpy as np
import pandas as pd
import pytest

from app.core.errors import AIConfigError, ValidationFailedError
from app.db.models.employee import Employee
from app.services.ai.preprocessing.blocker import RawPayloadGuard
from app.services.ai.preprocessing.cleaner import TabularCleaner, TextCleaner
from app.services.ai.preprocessing.contracts import (
    AIDecision,
    ApprovedAIContext,
)
from app.services.ai.preprocessing.metrics import TokenMetricsEstimator
from app.services.ai.preprocessing.necessity import AINecessityEvaluator
from app.services.ai.preprocessing.pipeline import DataPreprocessingPipeline

# ─── 1. Text & Tabular Cleaner Tests ──────────────────────────────────────────


class TestTextAndTabularCleaner:
    def test_text_cleaner_normalization(self):
        # Unicode NFKC normalization, control char stripping, whitespace collapse
        raw_text = "  Hello \x00 World!\tThis   is   a   \x07test.\n\nLine 2   "
        cleaned = TextCleaner.clean_text(raw_text)
        assert "\x00" not in cleaned
        assert "\x07" not in cleaned
        assert "Hello World!" in cleaned
        assert "This is a test." in cleaned
        assert cleaned.startswith("Hello World!")

    def test_text_cleaner_empty_and_none(self):
        assert TextCleaner.clean_text(None) == ""
        assert TextCleaner.clean_text("") == ""
        assert TextCleaner.clean_text("   ") == ""

    def test_sanitize_float(self):
        assert TextCleaner.sanitize_float(12.34) == 12.34
        assert TextCleaner.sanitize_float(float("nan")) == 0.0
        assert TextCleaner.sanitize_float(float("inf")) == 0.0
        assert TextCleaner.sanitize_float(float("-inf")) == 0.0
        assert TextCleaner.sanitize_float(np.nan) == 0.0
        assert TextCleaner.sanitize_float(np.inf) == 0.0
        assert TextCleaner.sanitize_float("invalid", default=5.0) == 5.0

    def test_tabular_cleaner_deep_copy_non_mutation(self):
        original_df = pd.DataFrame(
            {
                "name": ["Alice", "Bob", None],
                "score": [90.0, np.nan, 80.0],
            }
        )

        cleaned_df = TabularCleaner.clean_dataframe(
            df=original_df,
            fill_na_cols={"name": "Unknown", "score": 0.0},
        )

        # Assert original DataFrame was NOT mutated
        assert original_df["name"].isna().sum() == 1
        assert np.isnan(original_df["score"].iloc[1])

        # Assert cleaned DataFrame has expected safe values
        assert cleaned_df["name"].iloc[2] == "Unknown"
        assert cleaned_df["score"].iloc[1] == 0.0

    def test_skill_normalization_and_deduplication(self):
        skills = [" Python ", "SQL", "python", "  Machine Learning  ", "sql", "FastAPI"]
        normalized = TabularCleaner.normalize_skills(skills)

        # Should be lowercase, deduplicated, and sorted alphabetically
        assert normalized == ["fastapi", "machine learning", "python", "sql"]

    def test_skill_normalization_empty(self):
        assert TabularCleaner.normalize_skills(None) == []
        assert TabularCleaner.normalize_skills([]) == []
        assert TabularCleaner.normalize_skills(["   ", ""]) == []


# ─── 2. Metrics Estimator Tests ───────────────────────────────────────────────


class TestTokenMetricsEstimator:
    def test_estimate_tokens(self):
        assert TokenMetricsEstimator.estimate_tokens("") == 0
        assert TokenMetricsEstimator.estimate_tokens(None) == 0
        # 16 chars -> ceil(16/4) = 4 tokens
        assert TokenMetricsEstimator.estimate_tokens("1234567890123456") == 4

    def test_calculate_metrics_normal_reduction(self):
        raw = "This is a very verbose text with lots of extra details that can be reduced."
        reduced = "Verbose text with key details."

        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=raw,
            reduced_payload=reduced,
            transformations=["summarization"],
        )

        assert metrics.raw_input_size == len(raw)
        assert metrics.reduced_input_size == len(reduced)
        assert metrics.estimated_raw_tokens > metrics.estimated_reduced_tokens
        assert metrics.estimated_tokens_saved > 0
        assert metrics.reduction_percentage > 0.0
        assert "summarization" in metrics.transformations_applied
        assert len(metrics.warnings) == 0

    def test_calculate_metrics_zero_length(self):
        metrics = TokenMetricsEstimator.calculate_metrics("", "")
        assert metrics.raw_input_size == 0
        assert metrics.reduced_input_size == 0
        assert metrics.estimated_raw_tokens == 0
        assert metrics.estimated_tokens_saved == 0
        assert metrics.reduction_percentage == 0.0

    def test_calculate_metrics_payload_expansion(self):
        raw = "Short text"
        reduced = "Short text with very long added structural formatting boilerplate context wrapper"

        metrics = TokenMetricsEstimator.calculate_metrics(raw, reduced)
        assert metrics.estimated_tokens_saved == 0
        assert metrics.reduction_percentage == 0.0
        assert any("expanded" in w.lower() for w in metrics.warnings)


# ─── 3. Raw Payload Guard Tests ───────────────────────────────────────────────


class TestRawPayloadGuard:
    def test_reject_pandas_dataframe(self):
        df = pd.DataFrame({"col": [1, 2]})
        with pytest.raises(TypeError, match="Pandas DataFrame"):
            RawPayloadGuard.validate_and_approve(
                payload=df,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_numpy_array(self):
        arr = np.array([1, 2, 3])
        with pytest.raises(TypeError, match="NumPy ndarray"):
            RawPayloadGuard.validate_and_approve(
                payload=arr,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_orm_entity(self):
        emp = Employee()
        with pytest.raises(TypeError, match="SQLAlchemy ORM entity"):
            RawPayloadGuard.validate_and_approve(
                payload=emp,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_raw_bytes(self):
        b_data = b"PDF raw binary contents"
        with pytest.raises(TypeError, match="binary bytes"):
            RawPayloadGuard.validate_and_approve(
                payload=b_data,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_oversized_dict(self):
        large_dict = {f"key_{i}": i for i in range(105)}
        with pytest.raises(TypeError, match="exceeds maximum allowed size key limit"):
            RawPayloadGuard.validate_and_approve(
                payload=large_dict,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_oversized_context_string(self):
        # Default budget 4096 * 4 = 16384 chars
        oversized_str = "x" * 17000
        with pytest.raises(
            ValueError, match="exceeds dynamic token context budget limit"
        ):
            RawPayloadGuard.validate_and_approve(
                payload={"context": oversized_str},
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
                max_token_budget_override=1024,  # Limit 4096 chars
            )

    def test_reject_deeply_nested_raw_dataframe(self):
        nested_payload = {
            "outer": {
                "records": [
                    {"name": "Alice"},
                    {
                        "df": pd.DataFrame({"col": [1, 2]})
                    },  # At index 1 inside nested list
                ]
            }
        }
        with pytest.raises(TypeError, match="contains forbidden payload"):
            RawPayloadGuard.validate_and_approve(
                payload=nested_payload,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_deeply_nested_orm_model(self):
        nested_payload = {"user_data": {"items": [Employee()]}}
        with pytest.raises(TypeError, match="contains forbidden payload"):
            RawPayloadGuard.validate_and_approve(
                payload=nested_payload,
                metrics=TokenMetricsEstimator.calculate_metrics("", ""),
                tenant_context=uuid.uuid4(),
            )

    def test_reject_cross_tenant_mismatched_company_id(self):
        tenant_a = uuid.uuid4()
        tenant_b = uuid.uuid4()
        payload = {"company_id": tenant_b, "data": "sample"}

        with pytest.raises(ValidationFailedError, match="Cross-tenant data violation"):
            RawPayloadGuard.validate_and_approve(
                payload=payload,
                metrics=TokenMetricsEstimator.calculate_metrics(payload, payload),
                tenant_context=tenant_a,
            )

    def test_approve_valid_clean_payload(self):
        tenant_id = uuid.uuid4()
        clean_payload = {
            "company_id": tenant_id,
            "job_title": "Backend Engineer",
            "skills": ["python", "sql"],
        }
        metrics = TokenMetricsEstimator.calculate_metrics(clean_payload, clean_payload)

        approved = RawPayloadGuard.validate_and_approve(
            payload=clean_payload,
            metrics=metrics,
            tenant_context=tenant_id,
        )

        assert isinstance(approved, ApprovedAIContext)
        assert approved.approved_payload == clean_payload
        assert approved.tenant_context == tenant_id


# ─── 4. Pipeline & Scikit-learn TF-IDF Similarity Tests ───────────────────────


class TestDataPreprocessingPipeline:
    def test_calculate_text_similarity_identical(self):
        score = DataPreprocessingPipeline.calculate_text_similarity(
            "Experienced Python FastAPI Developer",
            "Experienced Python FastAPI Developer",
        )
        assert score == 1.0

    def test_calculate_text_similarity_disjoint(self):
        score = DataPreprocessingPipeline.calculate_text_similarity(
            "Python Backend Developer",
            "Civil Construction Heavy Machinery Operator",
        )
        assert score == 0.0

    def test_calculate_text_similarity_empty(self):
        assert DataPreprocessingPipeline.calculate_text_similarity("", "Python") == 0.0
        assert DataPreprocessingPipeline.calculate_text_similarity("Python", "") == 0.0

    def test_calculate_skill_similarity(self):
        cand_skills = ["Python", "SQL", "FastAPI", "Docker"]
        req_skills = ["Python", "SQL", "PostgreSQL"]

        score = DataPreprocessingPipeline.calculate_skill_similarity(
            cand_skills, req_skills
        )
        assert 0.0 < score <= 1.0
        assert score >= 0.5  # High match ratio expected


# ─── 5. AI Necessity Decision Layer Tests ──────────────────────────────────────


class TestAINecessityEvaluator:
    def test_dashboard_analytics_always_bypasses_ai(self):
        data = {"metric": "employee_count", "value": 150}
        decision = AINecessityEvaluator.evaluate("dashboard_analytics", data)

        assert isinstance(decision, AIDecision)
        assert decision.ai_required is False
        assert decision.reason_code == "LOCAL_DASHBOARD_COMPUTATION"
        assert decision.deterministic_result is not None
        assert decision.recommended_task_alias is None

    def test_resume_screening_low_match_local_rejection(self):
        # Disjoint skills -> score < 0.15
        data = {
            "candidate_skills": ["Cooking", "Painting"],
            "required_skills": ["Python", "FastAPI", "SQL", "Docker", "Kubernetes"],
        }

        decision = AINecessityEvaluator.evaluate("resume_scoring", data)
        assert decision.ai_required is False
        assert decision.reason_code == "LOCAL_REJECTION_THRESHOLD"
        assert decision.deterministic_result["recommendation"] == "reject"

    def test_resume_screening_high_match_requires_ai(self):
        data = {
            "candidate_skills": ["Python", "FastAPI", "SQL"],
            "required_skills": ["Python", "FastAPI", "SQL"],
        }

        decision = AINecessityEvaluator.evaluate("resume_scoring", data)
        assert decision.ai_required is True
        assert decision.reason_code == "QUALITATIVE_REASONING_NEEDED"
        assert decision.recommended_task_alias == "resume_scoring"

    def test_performance_review_exemplary_bypass(self):
        data = {
            "goals_achieved": 5,
            "total_goals": 5,
            "attendance_percent": 98.0,
            "manager_rating": 4.9,
        }

        decision = AINecessityEvaluator.evaluate("performance_review", data)
        assert decision.ai_required is False
        assert decision.reason_code == "LOCAL_EXEMPLARY_PERFORMANCE"
        assert (
            decision.deterministic_result["rating_suggestion"] == "Exceeds Expectations"
        )

    def test_performance_review_critical_pip_bypass(self):
        data = {
            "goals_achieved": 1,
            "total_goals": 5,
            "attendance_percent": 50.0,
            "manager_rating": 1.5,
        }

        decision = AINecessityEvaluator.evaluate("performance_review", data)
        assert decision.ai_required is False
        assert decision.reason_code == "LOCAL_CRITICAL_PIP"
        assert decision.deterministic_result["pip_required"] is True

    def test_attrition_low_risk_bypass(self):
        data = {"risk_score": 20.0}

        decision = AINecessityEvaluator.evaluate("attrition_prediction", data)
        assert decision.ai_required is False
        assert decision.reason_code == "LOCAL_LOW_RISK_BYPASS"
        assert decision.deterministic_result["risk_level"] == "low"

    def test_attrition_high_risk_requires_ai(self):
        data = {"risk_score": 75.0}

        decision = AINecessityEvaluator.evaluate("attrition_prediction", data)
        assert decision.ai_required is True
        assert decision.reason_code == "HIGH_RISK_RETENTION_PLAN_NEEDED"
        assert decision.recommended_task_alias == "retention_strategy"

    def test_learning_zero_skill_gap_bypass(self):
        data = {
            "current_skills": ["Python", "SQL", "FastAPI"],
            "target_skills": ["Python", "SQL"],
        }

        decision = AINecessityEvaluator.evaluate("learning_path", data)
        assert decision.ai_required is False
        assert decision.reason_code == "NO_SKILL_GAP"
        assert decision.deterministic_result["status"] == "fully_qualified"

    def test_learning_missing_skills_requires_ai(self):
        data = {
            "current_skills": ["Python"],
            "target_skills": ["Python", "Kubernetes", "AWS"],
        }

        decision = AINecessityEvaluator.evaluate("learning_path", data)
        assert decision.ai_required is True
        assert decision.reason_code == "PERSONALIZED_LEARNING_PATH_NEEDED"

    def test_unknown_task_fails_closed(self):
        with pytest.raises(AIConfigError, match="Unknown or unsupported AI task type"):
            AINecessityEvaluator.evaluate("unknown_malformed_task", {})


# ─── 6. Determinism, Tenant & Provider Independence Tests ─────────────────────


class TestDeterminismAndDecoupling:
    def test_deterministic_repeated_execution(self):
        data = {
            "candidate_skills": ["Python", "SQL", "FastAPI"],
            "required_skills": ["Python", "SQL"],
        }

        res1 = DataPreprocessingPipeline.calculate_skill_similarity(
            data["candidate_skills"], data["required_skills"]
        )
        res2 = DataPreprocessingPipeline.calculate_skill_similarity(
            data["candidate_skills"], data["required_skills"]
        )
        assert res1 == res2

    def test_tenant_context_preservation(self):
        tenant_id = uuid.uuid4()
        res = DataPreprocessingPipeline.clean_text_payload(
            text="Clean me",
            tenant_context=tenant_id,
        )
        assert res.tenant_context == tenant_id

    def test_zero_network_or_provider_calls(self, monkeypatch):
        # Ensure preprocessing makes zero HTTP calls or low-level socket connections
        def _forbidden_connect(*args, **kwargs):
            pytest.fail("Preprocessing attempted a live network connection!")

        monkeypatch.setattr("httpx.AsyncClient.send", _forbidden_connect)
        monkeypatch.setattr("socket.socket.connect", _forbidden_connect)

        # Run preprocessing & necessity evaluation
        res = DataPreprocessingPipeline.clean_text_payload("Sample text")
        decision = AINecessityEvaluator.evaluate(
            "resume_scoring",
            {"candidate_skills": ["Python"], "required_skills": ["Python"]},
        )

        assert res.cleaned_payload == "Sample text"
        assert decision.ai_required is True
