"""
TalentForge AI — Deterministic Interview Kit Builder (Subphase 5.8)
=================================================================
Pure local logic for interview timing allocation, categorized job-related
questions, difficulty mapping, scorecard weights (sum=100), panel guide,
candidate Q&A guide, checklist, and output fairness validation.
Performs zero database I/O and zero AI calls.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

from app.core.errors import ValidationFailedError
from app.db.models.employee import ExperienceLevel
from app.services.ai.preprocessing.cleaner import TextCleaner

_DIFFICULTY_BY_LEVEL: Dict[ExperienceLevel, str] = {
    ExperienceLevel.JUNIOR: "foundational",
    ExperienceLevel.MID: "intermediate",
    ExperienceLevel.SENIOR: "advanced",
    ExperienceLevel.LEAD: "strategic",
    ExperienceLevel.DIRECTOR: "executive",
}

_DEFAULT_WEIGHTS: Dict[str, int] = {
    "technical": 40,
    "behavioral": 20,
    "situational": 25,
    "collaboration": 15,
}

# Prohibited protected-trait, demographic, proxy, and personality-label patterns
_PROHIBITED_PATTERNS: List[re.Pattern[str]] = [
    re.compile(
        r"\b(marital\s+status|married|spouse|husband|wife|pregnant|pregnancy|children|childcare|family\s+plans?)\b",
        re.I,
    ),
    re.compile(
        r"\b(religion|religious|church|mosque|synagogue|temple|faith|beliefs?)\b", re.I
    ),
    re.compile(
        r"\b(racial|ethnicity|ethnic|national\s+origin|citizenship|native\s+language|accent|your\s+race|what\s+race)\b",
        re.I,
    ),
    re.compile(
        r"\b(how\s+old|your\s+age|birth\s*year|date\s+of\s+birth|were\s+you\s+born|graduation\s+year|retire|retirement)\b",
        re.I,
    ),
    re.compile(
        r"\b(disability|disabled|medical\s+condition|health\s+history|chronic\s+illness|medication|mental\s+health)\b",
        re.I,
    ),
    re.compile(
        r"\b(political\s+affiliation|political\s+beliefs?|voting|sexual\s+orientation|gender\s+identity)\b",
        re.I,
    ),
    re.compile(r"\b(mbti|enneagram|personality\s+type|zodiac|astrology)\b", re.I),
]


class InterviewKitBuilder:
    """Pure deterministic builder & fairness validator for Interview Kits."""

    @staticmethod
    def normalize_skills(skills: Sequence[str]) -> List[str]:
        """Normalize and deduplicate skills while preserving order."""
        cleaned = TabularCleaner_safe_normalize(skills)
        if not cleaned:
            raise ValidationFailedError(
                "At least one valid key skill is required.",
                user_message="At least one valid key skill is required.",
            )
        return cleaned

    @staticmethod
    def validate_fairness(text: str, context_label: str = "content") -> None:
        """Reject protected-trait, demographic, proxy, or personality-label text."""
        for pattern in _PROHIBITED_PATTERNS:
            if pattern.search(text):
                raise ValidationFailedError(
                    f"Prohibited protected-trait or proxy pattern detected in {context_label}.",
                    user_message=(
                        "Content contains prohibited personal or protected-trait "
                        "criteria and cannot be accepted."
                    ),
                )

    @staticmethod
    def allocate_duration(duration_minutes: int) -> List[Dict[str, Any]]:
        """Allocate interview phases summing strictly to duration_minutes."""
        if duration_minutes < 15 or duration_minutes > 480:
            raise ValidationFailedError(
                f"duration_minutes ({duration_minutes}) must be between 15 and 480.",
                user_message="Interview duration must be between 15 and 480 minutes.",
            )
        # Proportions: 10% intro, 40% technical, 20% behavioral/collab, 15% situational, 10% candidate Q&A, 5% wrap-up
        raw_ratios = [
            ("Introduction & Role Context", 0.10),
            ("Technical & Core Skill Assessment", 0.40),
            ("Behavioral & Working-Style Collaboration", 0.20),
            ("Role-Specific Situational Scenarios", 0.15),
            ("Candidate Questions & Role Clarity", 0.10),
            ("Wrap-Up & Next Steps", 0.05),
        ]
        allocated: List[int] = []
        for _, ratio in raw_ratios:
            allocated.append(max(1, int(duration_minutes * ratio)))

        diff = duration_minutes - sum(allocated)
        # Adjust the largest block (Technical) so total == duration_minutes exactly
        allocated[1] += diff
        if allocated[1] < 1:
            raise ValidationFailedError(
                "Unable to allocate valid positive phase durations.",
                user_message="Invalid interview duration.",
            )

        return [
            {"phase": name, "minutes": mins}
            for (name, _), mins in zip(raw_ratios, allocated)
        ]

    @classmethod
    def build_deterministic_questions(
        cls,
        job_role: str,
        experience_level: ExperienceLevel,
        skills: Sequence[str],
    ) -> List[Dict[str, Any]]:
        """Build categorized, skill-traceable interview questions deterministically."""
        difficulty = _DIFFICULTY_BY_LEVEL[experience_level]
        questions: List[Dict[str, Any]] = []

        for idx, skill in enumerate(skills[:10]):
            questions.append(
                {
                    "id": f"q-tech-{idx + 1}",
                    "category": "technical",
                    "difficulty": difficulty,
                    "target_skill": skill,
                    "question": (
                        f"Walk through a concrete project where you applied {skill} "
                        f"as a {job_role}, including key trade-offs and verification."
                    ),
                    "expected_answer_points": [
                        f"Explains practical application and constraints of {skill}.",
                        "Describes trade-offs, edge cases, and measurable outcomes.",
                    ],
                    "evaluation_rubric": (
                        f"Evaluation guidance only: assess depth of {skill} reasoning, "
                        "clarity on trade-offs, and verification rigor."
                    ),
                    "caution_notes": (
                        f"Follow up if {skill} examples remain purely theoretical "
                        "without concrete role-relevant evidence."
                    ),
                }
            )

        primary_skill = skills[0]
        questions.append(
            {
                "id": "q-beh-1",
                "category": "behavioral",
                "difficulty": difficulty,
                "target_skill": primary_skill,
                "question": (
                    f"Describe a time you resolved a challenging technical or delivery "
                    f"blocker involving {primary_skill}."
                ),
                "expected_answer_points": [
                    "Clarifies situation, actions taken, and observable outcome.",
                    "Demonstrates structured problem-solving and accountability.",
                ],
                "evaluation_rubric": (
                    "Evaluation guidance only: look for concrete actions and "
                    "lesson integration."
                ),
                "caution_notes": (
                    "Probe further if ownership or specific contribution is unclear."
                ),
            }
        )
        questions.append(
            {
                "id": "q-sit-1",
                "category": "situational",
                "difficulty": difficulty,
                "target_skill": primary_skill,
                "question": (
                    f"Imagine an urgent {job_role} deliverable requires balancing "
                    f"{primary_skill} quality against a tight deadline. How would you proceed?"
                ),
                "expected_answer_points": [
                    "Prioritizes risk, communicates trade-offs, and proposes staged delivery.",
                ],
                "evaluation_rubric": (
                    "Evaluation guidance only: evaluate risk awareness and "
                    "structured decision-making."
                ),
                "caution_notes": (
                    "Follow up if quality or stakeholder communication is omitted."
                ),
            }
        )
        questions.append(
            {
                "id": "q-collab-1",
                "category": "collaboration",
                "difficulty": difficulty,
                "target_skill": "Cross-functional collaboration",
                "question": (
                    f"How do you align with cross-functional peers when reviewing "
                    f"requirements or resolving differing technical approaches in a {job_role} role?"
                ),
                "expected_answer_points": [
                    "Demonstrates constructive communication and evidence-based alignment.",
                ],
                "evaluation_rubric": (
                    "Evaluation guidance only: assess job-related working-style "
                    "and collaboration clarity (not personal similarity)."
                ),
                "caution_notes": (
                    "Follow up if collaboration examples lack concrete peer alignment."
                ),
            }
        )
        return questions

    @staticmethod
    def build_panel_guide(
        panel_members: Sequence[Dict[str, str]],
        questions: Sequence[Dict[str, Any]],
    ) -> str:
        """Build local panel assignment guide (never sent to AI)."""
        if not panel_members:
            members = [
                {"name": "Hiring Manager", "role": "Role & Behavioral Lead"},
                {"name": "Technical Interviewer", "role": "Core Skills Lead"},
            ]
        else:
            members = list(panel_members)

        lines = [
            "ADVISORY PANEL GUIDE (Human Review Required):",
            "Assign clear question ownership and score independently before debrief.",
        ]
        for idx, member in enumerate(members):
            assigned = [
                q.get("id", f"q-{i + 1}")
                for i, q in enumerate(questions)
                if i % len(members) == idx
            ]
            lines.append(
                f"- {member['name']} ({member['role']}): Questions {', '.join(assigned) or 'Debrief & Wrap-Up'}"
            )
        return "\n".join(lines)

    @classmethod
    def assemble_kit(
        cls,
        job_role: str,
        department: str,
        experience_level: ExperienceLevel,
        duration_minutes: int,
        key_skills: Sequence[str],
        panel_members: Sequence[Dict[str, str]],
        ai_questions: Optional[List[Dict[str, Any]]] = None,
        source: str = "deterministic_builder",
    ) -> Dict[str, Any]:
        """Assemble and validate the complete InterviewKit payload before persistence."""
        norm_skills = cls.normalize_skills(key_skills)
        cls.validate_fairness(job_role, "job_role")
        cls.validate_fairness(department, "department")
        for skill in norm_skills:
            cls.validate_fairness(skill, "key_skills")

        phases = cls.allocate_duration(duration_minutes)

        if ai_questions is not None:
            questions = ai_questions
        else:
            questions = cls.build_deterministic_questions(
                job_role=job_role,
                experience_level=experience_level,
                skills=norm_skills,
            )

        if not questions or len(questions) > 20:
            raise ValidationFailedError(
                f"Question count ({len(questions)}) must be between 1 and 20.",
                user_message="Interview kit must contain between 1 and 20 questions.",
            )

        for q in questions:
            cls.validate_fairness(str(q.get("question", "")), "question")
            cls.validate_fairness(
                str(q.get("evaluation_rubric", "")), "evaluation_rubric"
            )

        weights = dict(_DEFAULT_WEIGHTS)
        if sum(weights.values()) != 100:
            raise ValidationFailedError("Scorecard weights must sum to 100.")

        panel_guide = cls.build_panel_guide(panel_members, questions)
        interview_structure = {
            "total_duration_minutes": duration_minutes,
            "phases": phases,
            "candidate_qa_guide": [
                "Reserve dedicated time for candidate questions on role scope, team workflows, and success criteria.",
                "Provide factual, consistent answers regarding team structure and expectations.",
            ],
            "interview_checklist": [
                "Confirm interviewer review and approval of draft kit prior to interview.",
                "Record evidence-based observations against rubric criteria before panel debrief.",
                "Do not use automated scoring or unapproved personal criteria.",
            ],
        }
        evaluation_rubric = {
            "scale": "1-5 (1=No Evidence, 3=Meets Role Bar, 5=Strong Evidence)",
            "scorecard_weights": weights,
            "advisory_note": (
                "Scorecards are structured human-review aids only; expected answer points "
                "are guidance, not mandatory scripts or objective proof."
            ),
        }
        question_bank = {
            "source": source,
            "questions": questions,
        }
        return {
            "key_skills": {"skills": norm_skills},
            "interview_structure": interview_structure,
            "question_bank": question_bank,
            "evaluation_rubric": evaluation_rubric,
            "panel_guide": panel_guide,
        }


def TabularCleaner_safe_normalize(skills: Sequence[str]) -> List[str]:
    """Normalize, clean, and deduplicate skill strings preserving order."""
    seen = set()
    result: List[str] = []
    for raw in skills:
        cleaned = TextCleaner.clean_text(str(raw)).strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result
