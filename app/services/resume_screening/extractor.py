"""
TalentForge AI — Local Deterministic Resume Extractor & PII Redactor (Subphase 5.1)
====================================================================================
Extracts structured candidate profile fields (name, contact info, years of experience,
education, current role, normalized skills) deterministically offline using Regex/Python,
and constructs PII-stripped bounded excerpts safe for conditional LLM reasoning.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Set, Tuple

from app.services.ai.preprocessing.cleaner import TabularCleaner, TextCleaner

# Zero-width Unicode obfuscation characters stripped prior to guard/extraction
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:"
    r"(?:\+\d{1,3}[ \t.-]?)?(?:\(\d{3}\)|\d{3})[ \t.-]?\d{3}[ \t.-]?\d{4}"
    r"|"
    r"\+\d(?:[ \t.\-()]*\d){7,14}"
    r")(?!\d)"
)
_URL_PROFILE_RE = re.compile(
    r"https?://(?:www\.)?(?:linkedin\.com|github\.com|gitlab\.com)/\S+",
    re.IGNORECASE,
)
_ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,40}\s+"
    r"(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Boulevard|Blvd\.?|Lane|Ln\.?|Drive|Dr\.?|Way|Court|Ct\.?)"
    r"(?:,?\s+[A-Za-z\s]{2,30})?(?:,?\s+[A-Z]{2}\s+\d{5}(?:-\d{4})?)?\b",
    re.IGNORECASE,
)

_EXP_PHRASE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+|industry\s+|software\s+|relevant\s+)?(?:experience|exp)\b",
    re.IGNORECASE,
)
_DATE_RANGE_RE = re.compile(
    r"\b((?:19|20)\d{2})\s*[-–—to]+\s*((?:19|20)\d{2}|present|current|now)\b",
    re.IGNORECASE,
)

_DEGREE_RE = re.compile(
    r"\b(?:Ph\.?D\.?|Doctorate|Master(?:'s)?|M\.?S\.?|M\.?Tech\.?|MBA|M\.?Eng\.?|"
    r"Bachelor(?:'s)?|B\.?S\.?|B\.?A\.?|B\.?Tech\.?|B\.?E\.?|Associate(?:'s)?|"
    r"Computer Science|Software Engineering|Information Technology|Data Science|"
    r"University|Institute of Technology|College)\b",
    re.IGNORECASE,
)

_SKILL_HEADER_RE = re.compile(
    r"^(?:technical\s+)?(?:skills|core\s+competencies|technologies|tech\s+stack|tools)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
)
_ROLE_HEADER_RE = re.compile(
    r"^(?:current\s+role|role|title|position|headline)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
)

_NON_NAME_HEADERS: Set[str] = {
    "resume",
    "curriculum vitae",
    "cv",
    "profile",
    "summary",
    "professional summary",
    "experience",
    "work experience",
    "education",
    "skills",
    "technical skills",
    "projects",
    "certifications",
}

_KNOWN_SKILLS_VOCAB: Tuple[str, ...] = (
    "python",
    "fastapi",
    "django",
    "flask",
    "sqlalchemy",
    "alembic",
    "postgresql",
    "postgres",
    "mysql",
    "mongodb",
    "redis",
    "sqlite",
    "docker",
    "kubernetes",
    "aws",
    "gcp",
    "azure",
    "terraform",
    "linux",
    "git",
    "ci/cd",
    "github actions",
    "java",
    "spring boot",
    "javascript",
    "typescript",
    "react",
    "node.js",
    "next.js",
    "vue",
    "go",
    "golang",
    "rust",
    "c++",
    "c#",
    "pandas",
    "numpy",
    "scikit-learn",
    "pytorch",
    "tensorflow",
    "machine learning",
    "deep learning",
    "nlp",
    "rag",
    "pgvector",
    "llm",
    "rest api",
    "graphql",
    "microservices",
    "distributed systems",
    "agile",
    "scrum",
    "jira",
    "excel",
    "tableau",
    "power bi",
    "hris",
    "recruiting",
    "talent acquisition",
    "ats",
    "onboarding",
    "payroll",
    "compliance",
    "tailwind css",
    "html",
    "css",
)


@dataclass
class ExtractedResumeProfile:
    """Structured fields extracted deterministically from a candidate resume."""

    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    experience_years: Optional[float] = None
    education: Optional[str] = None
    current_role: Optional[str] = None
    skills: List[str] = field(default_factory=list)
    summary_lines: List[str] = field(default_factory=list)
    raw_text: str = field(default="", repr=False)


class LocalResumeExtractor:
    """
    Deterministic offline resume parser extracting contact fields, experience,
    education, normalized skills, and PII-redacted LLM excerpts.
    """

    @classmethod
    def strip_zero_width(cls, text: str) -> str:
        """Remove zero-width Unicode characters used to evade regex guards."""
        if not text or not isinstance(text, str):
            return ""
        return _ZERO_WIDTH_RE.sub("", text)

    @classmethod
    def extract(cls, cleaned_text: str) -> ExtractedResumeProfile:
        """
        Deterministically extract structured candidate metadata from cleaned resume text.
        """
        normalized_text = TextCleaner.clean_text(cls.strip_zero_width(cleaned_text))
        lines = [line.strip() for line in normalized_text.splitlines() if line.strip()]

        email = cls._extract_email(normalized_text)
        phone = cls._extract_phone(normalized_text)
        first_name, last_name = cls._extract_name(lines)
        experience_years = cls._extract_experience_years(normalized_text)
        education = cls._extract_education(lines)
        current_role = cls._extract_current_role(lines, first_name, last_name)
        skills = cls._extract_skills(normalized_text, lines)

        return ExtractedResumeProfile(
            first_name=first_name[:100] if first_name else None,
            last_name=last_name[:100] if last_name else None,
            email=email[:255] if email else None,
            phone=phone[:50] if phone else None,
            experience_years=experience_years,
            education=education[:500] if education else None,
            current_role=current_role[:150] if current_role else None,
            skills=skills,
            summary_lines=lines[:30],
            raw_text=normalized_text,
        )

    @classmethod
    def _extract_email(cls, text: str) -> Optional[str]:
        match = _EMAIL_RE.search(text)
        return match.group(0).lower() if match else None

    @classmethod
    def _extract_phone(cls, text: str) -> Optional[str]:
        match = _PHONE_RE.search(text)
        return match.group(0).strip() if match else None

    @classmethod
    def _extract_name(cls, lines: List[str]) -> Tuple[Optional[str], Optional[str]]:
        for line in lines[:5]:
            lower = line.lower().strip(":- ")
            if lower in _NON_NAME_HEADERS:
                continue
            if _EMAIL_RE.search(line) or _PHONE_RE.search(line) or "http" in lower:
                continue
            if any(char in line for char in (":", "|", "/", "•", ",")):
                continue
            if any(char.isdigit() for char in line):
                continue

            # Explicit "Name: First Last" handled below if needed, else 2-3 clean alpha tokens
            tokens = [
                t
                for t in line.split()
                if re.fullmatch(r"[A-Za-z][A-Za-z'\-.]{0,40}", t)
            ]
            if len(tokens) == len(line.split()) and 2 <= len(tokens) <= 4:
                return tokens[0], " ".join(tokens[1:])

        for line in lines[:5]:
            m = re.match(r"^(?:name|candidate)\s*[:\-]\s*(.+)$", line, re.IGNORECASE)
            if m:
                tokens = m.group(1).strip().split()
                if len(tokens) >= 2:
                    return tokens[0], " ".join(tokens[1:])
        return None, None

    @classmethod
    def _extract_experience_years(cls, text: str) -> Optional[float]:
        explicit_matches = _EXP_PHRASE_RE.findall(text)
        candidates: List[float] = []
        for raw_val in explicit_matches:
            val = TextCleaner.sanitize_float(raw_val, default=None)
            if val is not None and 0.0 <= val <= 50.0:
                candidates.append(round(val, 1))

        if candidates:
            return max(candidates)

        # Fallback: inspect employment year ranges
        current_year = datetime.now(timezone.utc).year
        spans: List[Tuple[int, int]] = []
        for start_raw, end_raw in _DATE_RANGE_RE.findall(text):
            start_yr = int(start_raw)
            end_yr = (
                current_year
                if end_raw.lower() in {"present", "current", "now"}
                else int(end_raw)
            )
            if 1970 <= start_yr <= end_yr <= current_year + 1:
                spans.append((start_yr, end_yr))

        if spans:
            min_start = min(s[0] for s in spans)
            max_end = max(s[1] for s in spans)
            total = float(max(0, min(50, max_end - min_start)))
            if total > 0:
                return round(total, 1)
        return None

    @classmethod
    def _extract_education(cls, lines: List[str]) -> Optional[str]:
        matched: List[str] = []
        for line in lines:
            if _DEGREE_RE.search(line) and not _SKILL_HEADER_RE.match(line):
                cleaned_line = _EMAIL_RE.sub("", _PHONE_RE.sub("", line)).strip(" |-")
                if cleaned_line and cleaned_line not in matched:
                    matched.append(cleaned_line)
            if len(matched) >= 2:
                break
        return "; ".join(matched) if matched else None

    @classmethod
    def _extract_current_role(
        cls,
        lines: List[str],
        first_name: Optional[str],
        last_name: Optional[str],
    ) -> Optional[str]:
        for line in lines[:12]:
            m = _ROLE_HEADER_RE.match(line)
            if m:
                return m.group(1).strip()

        full_name = f"{first_name or ''} {last_name or ''}".strip().lower()
        role_keywords = (
            "engineer",
            "developer",
            "architect",
            "manager",
            "analyst",
            "scientist",
            "consultant",
            "specialist",
            "lead",
            "director",
            "recruiter",
            "designer",
            "administrator",
        )
        for line in lines[:8]:
            low = line.lower()
            if full_name and low == full_name:
                continue
            if (
                _EMAIL_RE.search(line)
                or _PHONE_RE.search(line)
                or _SKILL_HEADER_RE.match(line)
            ):
                continue
            if any(kw in low for kw in role_keywords) and len(line) <= 120:
                return line.split("|")[0].strip()
        return None

    @classmethod
    def _extract_skills(cls, text: str, lines: List[str]) -> List[str]:
        raw_skills: List[str] = []

        # 1. Explicit "Skills: a, b, c" lines
        for line in lines:
            m = _SKILL_HEADER_RE.match(line)
            if m:
                parts = re.split(r"[,|;/•]+", m.group(1))
                for part in parts:
                    cleaned_part = part.strip(" .:-")
                    if 1 <= len(cleaned_part) <= 50:
                        raw_skills.append(cleaned_part)

        # 2. Curated vocabulary matching with boundary protection
        lower_text = text.lower()
        for skill in _KNOWN_SKILLS_VOCAB:
            escaped = re.escape(skill)
            if re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", lower_text):
                raw_skills.append(skill)

        return TabularCleaner.normalize_skills(raw_skills)

    @classmethod
    def build_sanitized_llm_excerpt(
        cls, profile: ExtractedResumeProfile, max_chars: int = 3000
    ) -> str:
        """
        Build a bounded, PII-redacted resume excerpt safe for conditional LLM evaluation.
        Strips email, phone, candidate name, profile URLs, and street addresses.
        """
        if max_chars < 100:
            max_chars = 100

        redacted_body = cls.strip_zero_width(profile.raw_text)
        redacted_body = _EMAIL_RE.sub("[EMAIL_REDACTED]", redacted_body)
        redacted_body = _PHONE_RE.sub("[PHONE_REDACTED]", redacted_body)
        redacted_body = _URL_PROFILE_RE.sub("[PROFILE_URL_REDACTED]", redacted_body)
        redacted_body = _ADDRESS_RE.sub("[ADDRESS_REDACTED]", redacted_body)

        if profile.email:
            redacted_body = redacted_body.replace(profile.email, "[EMAIL_REDACTED]")
        if profile.phone:
            redacted_body = redacted_body.replace(profile.phone, "[PHONE_REDACTED]")

        # Strip candidate first & last name tokens (case-insensitive)
        name_tokens: List[str] = []
        if profile.first_name and len(profile.first_name.strip()) >= 2:
            name_tokens.append(profile.first_name.strip())
        if profile.last_name:
            for part in profile.last_name.split():
                if len(part.strip()) >= 2:
                    name_tokens.append(part.strip())

        if profile.first_name and profile.last_name:
            full_name = f"{profile.first_name} {profile.last_name}".strip()
            redacted_body = re.sub(
                re.escape(full_name),
                "[CANDIDATE_REDACTED]",
                redacted_body,
                flags=re.IGNORECASE,
            )
        for token in name_tokens:
            redacted_body = re.sub(
                rf"\b{re.escape(token)}\b",
                "[CANDIDATE_REDACTED]",
                redacted_body,
                flags=re.IGNORECASE,
            )

        # Build compact structured header + sanitized resume highlights
        sections: List[str] = []
        if profile.current_role:
            safe_role = profile.current_role
            for token in name_tokens:
                safe_role = re.sub(
                    rf"\b{re.escape(token)}\b", "", safe_role, flags=re.IGNORECASE
                ).strip()
            if safe_role:
                sections.append(f"Current Role: {safe_role}")
        if profile.experience_years is not None:
            sections.append(f"Experience Years: {profile.experience_years}")
        if profile.education:
            safe_edu = _EMAIL_RE.sub(
                "[EMAIL_REDACTED]",
                _PHONE_RE.sub(
                    "[PHONE_REDACTED]",
                    _ADDRESS_RE.sub("[ADDRESS_REDACTED]", profile.education),
                ),
            )
            for token in name_tokens:
                safe_edu = re.sub(
                    rf"\b{re.escape(token)}\b",
                    "[CANDIDATE_REDACTED]",
                    safe_edu,
                    flags=re.IGNORECASE,
                )
            sections.append(f"Education: {safe_edu}")
        if profile.skills:
            sections.append(f"Normalized Skills: {', '.join(profile.skills[:40])}")

        clean_lines: List[str] = []
        for line in redacted_body.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            # Skip lines that collapsed strictly to redaction tokens
            without_tokens = re.sub(
                r"\[(EMAIL|PHONE|CANDIDATE|PROFILE_URL|ADDRESS)_REDACTED\]",
                "",
                stripped,
            ).strip(" |-,:")
            if not without_tokens:
                continue
            clean_lines.append(stripped)

        if clean_lines:
            sections.append("Sanitized Resume Highlights:\n" + "\n".join(clean_lines))

        excerpt = "\n".join(sections).strip()
        if len(excerpt) > max_chars:
            excerpt = excerpt[: max_chars - 3].rstrip() + "..."
        return excerpt
