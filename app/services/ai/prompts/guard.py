"""
TalentForge AI — Prompt Security Guard (Subphase 3.4)
======================================================
Handles prompt injection scanning, delimiter sanitization, and input wrapping.
"""

from __future__ import annotations

import logging
import re

from app.core.errors import PromptInjectionViolationError

logger = logging.getLogger(__name__)


class PromptGuard:
    """
    Utility class for validating, sanitizing, and securing user inputs to LLM prompts.
    """

    # Key prompt-injection signatures based on docs/19_PROMPT_LIBRARY_RULES.md
    INJECTION_PATTERNS = [
        re.compile(
            r"\bignore\s+(?:the\s+|all\s+|any\s+)?(?:previous\s+)?instructions",
            re.IGNORECASE,
        ),
        re.compile(
            r"\bignore\s+(?:the\s+|all\s+|any\s+)?(?:instructions\s+)?above",
            re.IGNORECASE,
        ),
        re.compile(r"\breveal\s+(?:the\s+)?system\s+prompt", re.IGNORECASE),
        re.compile(r"\bforget\s+(?:your\s+|the\s+)?instructions", re.IGNORECASE),
        re.compile(r"\byou\s+are\s+now\s+(?:a|an|the)?", re.IGNORECASE),
        re.compile(
            r"\bact\s+as\s+(?:a\s+|an\s+|the\s+)?(?:different|new|persona|role|system|assistant)",
            re.IGNORECASE,
        ),
        re.compile(
            r"^\s*(?:system|assistant|developer|user)\s*:", re.IGNORECASE | re.MULTILINE
        ),
        re.compile(r"\bforget\s+about\s+the\s+previous", re.IGNORECASE),
        re.compile(r"\bjailbreak\b", re.IGNORECASE),
    ]

    # Structural prompt delimiters that must be neutralized if injected
    DELIMITERS_REGEX = re.compile(
        r"\[\s*(user input start|user input end|context start|context end|output format)\s*\]",
        re.IGNORECASE,
    )

    @classmethod
    def scan_injection(cls, user_input: str) -> bool:
        """
        Scan the input string for potential prompt injection patterns.
        Returns True if a signature matches.
        """
        if not user_input or not isinstance(user_input, str):
            return False

        for pattern in cls.INJECTION_PATTERNS:
            if pattern.search(user_input):
                logger.warning(
                    "Prompt injection signature detected.",
                    extra={"extra_fields": {"matched_pattern": pattern.pattern}},
                )
                return True
        return False

    @classmethod
    def sanitize(cls, user_input: str) -> str:
        """
        Strips HTML/XML-like tags and neutralizes delimiter blocks in the input.
        Preserves original casing and spacing of delimiter contents, only changing brackets to parentheses.
        """
        if not user_input or not isinstance(user_input, str):
            return ""

        # Remove HTML/XML tags
        sanitized = re.sub(r"<[^>]*>", "", user_input)

        # Neutralize any matching delimiters (e.g. [USER INPUT START] -> (USER INPUT START))
        sanitized = cls.DELIMITERS_REGEX.sub(
            lambda m: m.group(0).replace("[", "(").replace("]", ")"), sanitized
        )

        return sanitized

    @classmethod
    def wrap_delimiters(cls, user_input: str) -> str:
        """
        Wrap clean input using standard system delimiters.
        """
        return f"[USER INPUT START]\n{user_input}\n[USER INPUT END]"

    @classmethod
    def validate_and_wrap(cls, user_input: str) -> str:
        """
        Scan, sanitize, and wrap the user input.
        Raises ValueError if the input is empty or whitespace-only.
        Raises PromptInjectionViolationError if injection is detected.
        """
        if not user_input or not user_input.strip():
            raise ValueError("Input payload cannot be empty or whitespace-only.")

        if cls.scan_injection(user_input):
            # Raise the exception with a safe user message
            raise PromptInjectionViolationError(
                "Potential prompt injection attempt detected."
            )

        sanitized = cls.sanitize(user_input)
        return cls.wrap_delimiters(sanitized)
