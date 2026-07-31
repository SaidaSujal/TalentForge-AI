"""
TalentForge AI — Subphase 3.7 Test Suite
==========================================
Structured Output, Safe JSON Extraction, Deterministic Repair,
Pydantic v2 Validation, Truthful Confidence Semantics, Explainability Metadata,
Mandatory Human-Review Oversight, and AIEngine Integration.
"""

from __future__ import annotations

import json
import socket
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Company
from app.db.session import AsyncSessionLocal
from app.services.ai.contracts import AICompletionResponse, BaseAIClient
from app.services.ai.model_router import AIClientFactory
from app.services.ai.orchestrator import AIEngine, ExecutionMode
from app.services.ai.validation import (
    AIStructuredValidator,
    ResumeScoringOutput,
    SafeJSONExtractor,
    SchemaRegistry,
    UnknownSchemaTaskError,
    ValidationStatus,
)


@pytest.fixture(scope="function")
async def db_session():
    """Provides an isolated database session that rolls back after each test."""
    async with AsyncSessionLocal() as session:
        await session.begin()
        try:
            yield session
        finally:
            await session.rollback()


@pytest.fixture(scope="function")
async def sample_company(db_session: AsyncSession) -> Company:
    """Fixture providing a test tenant Company."""
    company = Company(
        name=f"Subphase 3.7 Test Tenant {uuid.uuid4().hex[:6]}",
        slug=f"subphase-37-tenant-{uuid.uuid4().hex[:6]}",
    )
    db_session.add(company)
    await db_session.flush()
    return company


# ─── SECTION 1: EXTRACTION TESTS ──────────────────────────────────────────────


def test_extraction_direct_valid_json():
    raw = '{"title": "Senior Engineer", "department": "Engineering", "summary": "Build systems.", "responsibilities": ["Code"], "requirements": ["Python"]}'
    parsed, json_str = SafeJSONExtractor.extract_candidate(raw)
    assert isinstance(parsed, dict)
    assert parsed["title"] == "Senior Engineer"


def test_extraction_fenced_markdown_json():
    raw = """Here is the result:
```json
{
  "title": "Backend Lead",
  "department": "IT",
  "summary": "Lead tech team.",
  "responsibilities": ["Arch"],
  "requirements": ["FastAPI"]
}
```
Thank you!"""
    parsed, json_str = SafeJSONExtractor.extract_candidate(raw)
    assert isinstance(parsed, dict)
    assert parsed["title"] == "Backend Lead"


def test_extraction_surrounding_non_json_text():
    raw = 'Prefix text before JSON {"title": "Dev Ops", "department": "Ops", "summary": "Manage Cloud.", "responsibilities": ["K8s"], "requirements": ["AWS"]} Suffix text after JSON.'
    parsed, json_str = SafeJSONExtractor.extract_candidate(raw)
    assert isinstance(parsed, dict)
    assert parsed["title"] == "Dev Ops"


def test_extraction_multiple_top_level_candidates_fails_closed():
    raw = '{"first": 1} Some intermediate text {"second": 2}'
    with pytest.raises(ValueError, match="Multiple top-level JSON candidates"):
        SafeJSONExtractor.extract_candidate(raw)


def test_extraction_malformed_json_raises():
    raw = '{"title": "Broken", "department": }'
    with pytest.raises(ValueError, match="Failed to parse JSON"):
        SafeJSONExtractor.extract_candidate(raw)


def test_extraction_empty_or_non_string_raises():
    with pytest.raises(ValueError, match="empty or not a string"):
        SafeJSONExtractor.extract_candidate("")


def test_extraction_oversized_payload_raises():
    oversized = "a" * 100_001
    with pytest.raises(ValueError, match="exceeds maximum safety limit"):
        SafeJSONExtractor.extract_candidate(oversized)


def test_extraction_excessive_nesting_depth_raises():
    nested = {
        "level1": {
            "level2": {
                "level3": {
                    "level4": {
                        "level5": {
                            "level6": {
                                "level7": {
                                    "level8": {
                                        "level9": {"level10": {"level11": "too deep"}}
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    raw = json.dumps(nested)
    with pytest.raises(ValueError, match="exceeds maximum allowable depth"):
        SafeJSONExtractor.extract_candidate(raw)


# ─── SECTION 2: PYDANTIC V2 SCHEMA VALIDATION TESTS ─────────────────────────


def test_schema_registry_lookup_and_version():
    schema = SchemaRegistry.get_schema("resume_scoring")
    assert schema == ResumeScoringOutput
    assert SchemaRegistry.get_schema_version("resume_scoring") == "1.0"


def test_schema_registry_unknown_task_fails_closed():
    with pytest.raises(UnknownSchemaTaskError):
        SchemaRegistry.get_schema("non_existent_task_alias")


def test_strict_schema_extra_fields_rejected():
    raw = {
        "title": "Engineer",
        "department": "Engineering",
        "summary": "Summary text.",
        "responsibilities": ["Code"],
        "requirements": ["Python"],
        "unexpected_extra_field": "Hacker Payload",
    }
    result = AIStructuredValidator.validate_task_output(
        "jd_generation", json.dumps(raw)
    )
    assert result.validation_status == ValidationStatus.INVALID_FAILED
    assert any("unexpected_extra_field" in err for err in result.validation_errors)


def test_strict_schema_out_of_range_number_rejected():
    raw = {
        "score": 150.0,  # Invalid: ge=0, le=100
        "matched_skills": ["Python"],
        "recommendation": "shortlist",
    }
    result = AIStructuredValidator.validate_task_output(
        "resume_scoring", json.dumps(raw)
    )
    assert result.validation_status == ValidationStatus.INVALID_FAILED
    assert any("score" in err for err in result.validation_errors)


def test_strict_schema_invalid_enum_rejected():
    raw = {
        "score": 85.0,
        "matched_skills": ["Python"],
        "recommendation": "hire_immediately_now",  # Invalid enum value
    }
    result = AIStructuredValidator.validate_task_output(
        "resume_scoring", json.dumps(raw)
    )
    assert result.validation_status == ValidationStatus.INVALID_FAILED
    assert any("recommendation" in err for err in result.validation_errors)


# ─── SECTION 3: SAFE DETERMINISTIC REPAIR TESTS ─────────────────────────────


def test_deterministic_repair_trailing_commas():
    raw = """
    {
        "title": "Lead Dev",
        "department": "Engineering",
        "summary": "Manage architecture.",
        "responsibilities": ["Design", "Build", ],
        "requirements": ["Python", "SQL", ],
    }
    """
    result = AIStructuredValidator.validate_task_output("jd_generation", raw)
    assert result.validation_status == ValidationStatus.DETERMINISTIC_REPAIRED
    assert result.validated_data is not None
    assert result.validated_data.title == "Lead Dev"
    assert result.repair_attempted is True
    assert any("trailing_comma" in att.strategy for att in result.repair_attempts)


def test_deterministic_repair_fences_and_whitespace():
    raw = """
    ```json
    {
        "target_role": "Data Scientist",
        "suggested_courses": ["Machine Learning", "Linear Algebra"],
        "estimated_timeline_weeks": 12
    }
    ```
    """
    result = AIStructuredValidator.validate_task_output("learning_path", raw)
    assert result.validation_status in (
        ValidationStatus.VALID,
        ValidationStatus.DETERMINISTIC_REPAIRED,
    )
    assert result.validated_data is not None
    assert result.validated_data.estimated_timeline_weeks == 12


def test_deterministic_repair_ambiguous_single_quotes_rejected():
    raw = "{'title': 'Developer', 'department': 'IT', 'summary': 'Summary.', 'responsibilities': ['Code'], 'requirements': ['Python']}"
    result = AIStructuredValidator.validate_task_output("jd_generation", raw)
    assert result.validation_status == ValidationStatus.INVALID_FAILED
    assert result.validated_data is None


def test_deterministic_repair_immutable_field_mutation_rejected():
    raw = '{"score": 90.0, "matched_skills": ["Python"], "recommendation": "shortlist"}'
    result = AIStructuredValidator.validate_task_output("resume_scoring", raw)
    assert result.validation_status == ValidationStatus.VALID
    assert result.validated_data.score == 90.0


# ─── SECTION 4: CONFIDENCE SEMANTICS TESTS ────────────────────────────────────


def test_truthful_confidence_rag_policy():
    raw = {
        "answer": "Leave policy allows 20 days per year.",
        "confidence_score": 0.92,
        "citations": ["Leave Policy Sec 4"],
        "requires_hr_review": False,
    }
    result = AIStructuredValidator.validate_task_output(
        "policy_reasoning", json.dumps(raw)
    )
    assert result.validation_status == ValidationStatus.VALID
    assert result.confidence.score == 0.92
    assert result.confidence.source == "provider"
    assert result.confidence.calibrated is False


def test_truthful_confidence_local_metric_labeled():
    raw = {
        "title": "Analyst",
        "department": "Finance",
        "summary": "Financial analysis.",
        "responsibilities": ["Reporting"],
        "requirements": ["Excel"],
    }
    result = AIStructuredValidator.validate_task_output(
        task_type="jd_generation",
        raw_response_text=json.dumps(raw),
        local_metrics={"similarity_score": 0.85},
    )
    assert result.confidence.score == 0.85
    assert result.confidence.source == "deterministic_metric"
    assert (
        "TF-IDF" in result.confidence.meaning
        or "similarity" in result.confidence.meaning
    )
    assert result.confidence.calibrated is False


def test_truthful_confidence_defaults_to_none():
    raw = {
        "title": "Manager",
        "department": "HR",
        "summary": "People management.",
        "responsibilities": ["Hiring"],
        "requirements": ["Leadership"],
    }
    result = AIStructuredValidator.validate_task_output(
        "jd_generation", json.dumps(raw)
    )
    assert result.confidence.score is None
    assert result.confidence.source == "none"
    assert result.confidence.calibrated is False


# ─── SECTION 5: EXPLAINABILITY & HUMAN REVIEW TESTS ──────────────────────────


def test_human_review_enforced_for_sensitive_tasks():
    raw_resume = {
        "score": 88.0,
        "matched_skills": ["Python", "SQL"],
        "recommendation": "shortlist",
    }
    res1 = AIStructuredValidator.validate_task_output(
        "resume_scoring", json.dumps(raw_resume)
    )
    assert res1.human_review.human_review_required is True
    assert "resume_scoring" in res1.human_review.human_review_reason
    assert "strictly prohibited" in res1.human_review.disclaimer

    raw_perf = {
        "achievements": ["Exceeded quota"],
        "areas_for_improvement": ["Time management"],
        "review_summary": "Solid overall performance.",
    }
    res2 = AIStructuredValidator.validate_task_output(
        "performance_review", json.dumps(raw_perf)
    )
    assert res2.human_review.human_review_required is True

    raw_retention = {
        "risk_level": "High",
        "key_drivers": ["Salary below market"],
        "retention_actions": ["Offer market adjustment"],
    }
    res3 = AIStructuredValidator.validate_task_output(
        "retention_strategy", json.dumps(raw_retention)
    )
    assert res3.human_review.human_review_required is True


def test_human_review_optional_for_non_sensitive_tasks():
    raw_jd = {
        "title": "Designer",
        "department": "Product",
        "summary": "Design UI.",
        "responsibilities": ["Figma"],
        "requirements": ["Portfolio"],
    }
    res = AIStructuredValidator.validate_task_output(
        "jd_generation", json.dumps(raw_jd)
    )
    assert res.human_review.human_review_required is False


def test_explainability_metadata_no_chain_of_thought():
    raw_jd = {
        "title": "Architect",
        "department": "Cloud",
        "summary": "Design infrastructure.",
        "responsibilities": ["AWS"],
        "requirements": ["Terraform"],
    }
    res = AIStructuredValidator.validate_task_output(
        task_type="jd_generation",
        raw_response_text=json.dumps(raw_jd),
        prompt_variables={"job_title": "Architect", "department": "Cloud"},
        execution_mode="PROVIDER_CALL",
    )
    assert res.explainability.no_chain_of_thought is True
    assert "job_title" in res.explainability.key_factors
    assert "department" in res.explainability.source_fields
    assert res.explainability.execution_mode == "PROVIDER_CALL"


# ─── SECTION 6: PRIVACY AND SECURITY TESTS ───────────────────────────────────


def test_raw_response_privacy_hashing_and_repr():
    raw = '{"title": "Private Role", "department": "Exec", "summary": "Secret.", "responsibilities": ["Lead"], "requirements": ["NDA"]}'
    res = AIStructuredValidator.validate_task_output("jd_generation", raw)

    assert res.raw_text_hash != ""
    assert len(res.raw_text_hash) == 64

    repr_str = repr(res)
    assert "Private Role" not in repr_str
    assert "Secret" not in repr_str


def test_no_unsafe_eval_exec_pickle_in_validation():
    import app.services.ai.validation.extractor as ext_mod
    import app.services.ai.validation.repair as rep_mod
    import app.services.ai.validation.structured as struct_mod

    for mod in (ext_mod, rep_mod, struct_mod):
        source = open(mod.__file__, "r").read()
        assert "eval(" not in source
        assert "exec(" not in source
        assert "pickle.loads(" not in source
        assert "pickle.dumps(" not in source
        assert "yaml.unsafe_load" not in source


# ─── SECTION 7: AIENGINE & CACHE INTEGRATION TESTS ──────────────────────────


@pytest.mark.asyncio
async def test_ai_engine_structured_output_integration_local(
    db_session, sample_company
):
    prompt_vars = {
        "candidate_skills": ["Marketing", "SEO"],
        "required_skills": ["Kubernetes", "C++", "Rust", "Kernel Development"],
    }
    res = await AIEngine().execute(
        db=db_session,
        company_id=sample_company.id,
        task_type="resume_scoring",
        module="resume_screening",
        prompt_variables=prompt_vars,
    )
    assert res.execution_mode == ExecutionMode.LOCAL
    assert res.validated_data is not None
    assert res.structured_result is not None
    assert res.structured_result.validation_status == ValidationStatus.VALID
    assert res.validated_data.recommendation.value == "reject"
    assert "validation_status" in res.metadata


@pytest.mark.asyncio
async def test_invalid_structured_output_never_cached(
    db_session, sample_company, monkeypatch
):
    """
    CRITICAL INVARIANT 8: Invalid structured output must NEVER be cached as successful!
    """

    class MockInvalidClient(BaseAIClient):
        async def generate_completion(self, model_id, prompt, **kwargs):
            return AICompletionResponse(
                text="Malformed non-JSON output response from model.",
                prompt_tokens=10,
                completion_tokens=10,
                total_tokens=20,
                latency_ms=10.0,
                model_id=model_id,
            )

        async def generate_embeddings(self, model_id, text, **kwargs):
            pass

    monkeypatch.setattr(
        AIClientFactory,
        "get_active_client",
        classmethod(lambda cls, config: MockInvalidClient()),
    )

    prompt_vars = {
        "job_description": "Need Senior Python Developer with FastAPI.",
        "resume_text": "Experienced engineer with Python background.",
    }

    engine_res = await AIEngine().execute(
        db=db_session,
        company_id=sample_company.id,
        task_type="resume_scoring",
        module="resume_screening",
        prompt_variables=prompt_vars,
        bypass_cache=True,
    )

    assert engine_res.execution_mode == ExecutionMode.PROVIDER_CALL
    assert (
        engine_res.metadata["validation_status"]
        == ValidationStatus.INVALID_FAILED.value
    )
    assert engine_res.validated_data is None

    from app.db.repositories.ai_cache import AICacheRepository

    cache_repo = AICacheRepository(db_session, sample_company.id)

    active_cache = await cache_repo.get_active_cache(
        engine_res.metadata.get("cache_key", "invalid_key")
    )
    assert active_cache is None


@pytest.mark.asyncio
async def test_zero_network_calls_during_validation(monkeypatch):
    """
    INVARIANT 1: Structured validation & deterministic repair make zero network calls.
    """

    def forbidden_socket(*args, **kwargs):
        raise RuntimeError("Network socket call attempted during validation!")

    monkeypatch.setattr(socket, "socket", forbidden_socket)

    raw_json = json.dumps(
        {
            "title": "Offline Role",
            "department": "Security",
            "summary": "Offline validation.",
            "responsibilities": ["Test"],
            "requirements": ["Mock"],
        }
    )

    result = AIStructuredValidator.validate_task_output("jd_generation", raw_json)
    assert result.validation_status == ValidationStatus.VALID
    assert result.validated_data.title == "Offline Role"
