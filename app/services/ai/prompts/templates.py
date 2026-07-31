"""
TalentForge AI — Prompt Templates Library (Subphase 3.4)
=========================================================
Centralized prompt catalog with metadata, formatting, and validation.
"""

from __future__ import annotations

import logging
import warnings
from typing import Any, Dict, Final, List

from app.core.config import settings

logger = logging.getLogger(__name__)


class PromptTemplate:
    """
    Validates inputs and formats text prompts safely without provider SDK coupling.
    """

    def __init__(
        self,
        template_str: str,
        input_variables: List[str],
        version: str = "1.0",
        description: str = "",
        is_hr_sensitive: bool = False,
    ) -> None:
        self.template_str = template_str
        self.input_variables = input_variables
        self.version = version
        self.description = description
        self.is_hr_sensitive = is_hr_sensitive

    def format(self, **kwargs: Any) -> str:
        """
        Validate inputs and compile the prompt.
        Raises ValueError if any required variables are missing.
        """
        # Ensure all required inputs are present
        for var in self.input_variables:
            if var not in kwargs:
                raise ValueError(
                    f"Missing required prompt variable: '{var}' (Expected: {self.input_variables})"
                )

        # Enforce budget/size validation guidelines: prevent huge strings from bloating context
        # (Check character length constraints to ensure compatibility with future preprocessor limits)
        for key, value in kwargs.items():
            if isinstance(value, str) and len(value) > 100000:
                raise ValueError(
                    f"Variable '{key}' exceeds the infrastructure context safety budget of 100,000 characters."
                )

        formatted = self.template_str.format(**kwargs)

        # Enforce character limit based on centralized AI token budget (approx 4 chars per token)
        max_chars = settings.ai_max_tokens_budget * 4
        if len(formatted) > max_chars:
            raise ValueError(
                f"Compiled prompt length ({len(formatted)} characters) exceeds "
                f"the centralized AI safety budget of {max_chars} characters (based on {settings.ai_max_tokens_budget} tokens)."
            )

        # Enforce human-review warning for sensitive HR decisions
        if self.is_hr_sensitive:
            disclaimer = "This is an AI-generated recommendation. Human HR review is required before action."
            if disclaimer not in formatted:
                formatted += f"\n\n{disclaimer}"

        return formatted


# ─── Canonical Prompt Definitions ─────────────────────────────────────────────

JD_GENERATION_TEMPLATE = """You are an expert HR copywriter. Generate a professional, ATS-friendly job description for the following role.

[USER INPUT START]
Job Title: {job_title}
Department: {department}
Key Requirements: {requirements}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "title": "...",
  "department": "...",
  "summary": "...",
  "responsibilities": ["...", "..."],
  "requirements": ["...", "..."]
}}
No markdown.
No extra explanation outside JSON."""

RESUME_SCORING_TEMPLATE = """Compare the candidate's resume against the job description. Evaluate match score (0-100), identify strengths, missing skills, and provide a clear recommendation.

[USER INPUT START]
Job Description: {job_description}
Resume Text: {resume_text}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "score": 85,
  "matched_skills": ["...", "..."],
  "missing_skills": ["...", "..."],
  "strengths": ["...", "..."],
  "red_flags": ["...", "..."],
  "recommendation": "shortlist"
}}
No markdown.
No extra explanation outside JSON."""

POLICY_REASONING_TEMPLATE = """Answer the employee's question strictly using the provided policy context. If the answer cannot be determined from the context, state that they should contact HR.

[CONTEXT START]
{context}
[CONTEXT END]

[USER INPUT START]
Question: {query}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "answer": "...",
  "confidence_score": 0.95,
  "citations": ["...", "..."],
  "requires_hr_review": false
}}
No markdown.
No extra explanation outside JSON."""

PERFORMANCE_REVIEW_TEMPLATE = """Draft a constructive performance review summary based on the provided metrics and feedback.

[USER INPUT START]
Employee: {employee_name}
Metrics Summary: {metrics_summary}
Peer Feedback: {peer_feedback}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "achievements": ["...", "..."],
  "areas_for_improvement": ["...", "..."],
  "review_summary": "..."
}}
No markdown.
No extra explanation outside JSON."""

RETENTION_STRATEGY_TEMPLATE = """Analyze the employee's risk factors and formulate a tailored retention strategy.

[USER INPUT START]
Employee Record: {employee_record}
Risk Factors: {risk_factors}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "risk_level": "High",
  "key_drivers": ["...", "..."],
  "retention_actions": ["...", "..."]
}}
No markdown.
No extra explanation outside JSON."""

LEARNING_PATH_TEMPLATE = """Recommend a detailed learning path and training courses to bridge the specified skills gap for the target role.

[USER INPUT START]
Skills Gap: {skills_gap}
Target Role: {target_role}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "target_role": "...",
  "suggested_courses": ["...", "..."],
  "estimated_timeline_weeks": 8
}}
No markdown.
No extra explanation outside JSON."""

ONBOARDING_PLAN_TEMPLATE = """Generate a 30-60-90 day onboarding checklist for a new employee.

[USER INPUT START]
Job Title: {job_title}
Department: {department}
Start Date: {start_date}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "checklist_30_days": ["...", "..."],
  "checklist_60_days": ["...", "..."],
  "checklist_90_days": ["...", "..."]
}}
No markdown.
No extra explanation outside JSON."""

INTERVIEW_KIT_TEMPLATE = """Create a structured interview kit containing key questions and evaluation rubrics for the given role and skills.

[USER INPUT START]
Job Title: {job_title}
Required Skills: {skills_list}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "questions": [
    {{
      "question": "...",
      "target_skill": "...",
      "evaluation_rubric": "..."
    }}
  ]
}}
No markdown.
No extra explanation outside JSON."""

WORKFORCE_ANALYSIS_TEMPLATE = """Analyze the aggregated workforce statistics to identify key talent trends, retention issues, or skill distribution insights.

[USER INPUT START]
Workforce Data Summary: {workforce_data_summary}
[USER INPUT END]

[OUTPUT FORMAT]
Return valid JSON only with the following structure:
{{
  "key_trends": ["...", "..."],
  "areas_of_concern": ["...", "..."],
  "strategic_recommendations": ["...", "..."]
}}
No markdown.
No extra explanation outside JSON."""


# ─── Catalog Registry ─────────────────────────────────────────────────────────

_TEMPLATES_REGISTRY: Final[Dict[str, PromptTemplate]] = {
    "jd_generation": PromptTemplate(
        template_str=JD_GENERATION_TEMPLATE,
        input_variables=["job_title", "department", "requirements"],
        version="1.0",
        description="Generates ATS-friendly job descriptions.",
        is_hr_sensitive=False,
    ),
    "resume_scoring": PromptTemplate(
        template_str=RESUME_SCORING_TEMPLATE,
        input_variables=["job_description", "resume_text"],
        version="1.0",
        description="Scores candidate resumes against a job description.",
        is_hr_sensitive=True,
    ),
    "policy_reasoning": PromptTemplate(
        template_str=POLICY_REASONING_TEMPLATE,
        input_variables=["query", "context"],
        version="1.0",
        description="RAG policy question answering.",
        is_hr_sensitive=False,
    ),
    "performance_review": PromptTemplate(
        template_str=PERFORMANCE_REVIEW_TEMPLATE,
        input_variables=["employee_name", "metrics_summary", "peer_feedback"],
        version="1.0",
        description="Generates constructive performance summaries.",
        is_hr_sensitive=True,
    ),
    "retention_strategy": PromptTemplate(
        template_str=RETENTION_STRATEGY_TEMPLATE,
        input_variables=["employee_record", "risk_factors"],
        version="1.0",
        description="Formulates employee retention strategies.",
        is_hr_sensitive=True,
    ),
    "learning_path": PromptTemplate(
        template_str=LEARNING_PATH_TEMPLATE,
        input_variables=["skills_gap", "target_role"],
        version="1.0",
        description="Generates learning courses plans.",
        is_hr_sensitive=False,
    ),
    "onboarding_plan": PromptTemplate(
        template_str=ONBOARDING_PLAN_TEMPLATE,
        input_variables=["job_title", "department", "start_date"],
        version="1.0",
        description="Generates new hire 30-60-90 checklists.",
        is_hr_sensitive=False,
    ),
    "interview_kit": PromptTemplate(
        template_str=INTERVIEW_KIT_TEMPLATE,
        input_variables=["job_title", "skills_list"],
        version="1.0",
        description="Generates structured interview kits.",
        is_hr_sensitive=False,
    ),
    "workforce_analysis": PromptTemplate(
        template_str=WORKFORCE_ANALYSIS_TEMPLATE,
        input_variables=["workforce_data_summary"],
        version="1.0",
        description="Aggregates and analyzes workforce trends.",
        is_hr_sensitive=False,
    ),
}


def get_prompt_template(task_type: str) -> PromptTemplate:
    """
    Retrieve the PromptTemplate instance registered for the given task_type.
    Raises ValueError for unknown task types.

    Args:
        task_type: Canonical task alias.

    Returns:
        PromptTemplate instance.
    """
    if task_type == "embedding":
        raise ValueError(
            "Embeddings do not use prompt templates. Pass raw or reduced strings directly to the embedding adapter."
        )

    # Legacy Compatibility Mappings
    if task_type == "jd_draft":
        warnings.warn(
            "Task alias 'jd_draft' is deprecated. Use 'jd_generation' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        task_type = "jd_generation"
    elif task_type == "admin_insight":
        warnings.warn(
            "Task alias 'admin_insight' is deprecated. Use 'workforce_analysis' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        task_type = "workforce_analysis"

    template = _TEMPLATES_REGISTRY.get(task_type)
    if not template:
        raise ValueError(f"No prompt template registered for task alias '{task_type}'")

    return template


def list_templates() -> List[str]:
    """Return list of all registered canonical template task aliases."""
    return list(_TEMPLATES_REGISTRY.keys())
