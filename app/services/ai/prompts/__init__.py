"""
TalentForge AI — AI Prompts Infrastructure Package
Handles templates, prompt versioning, input sanitization, and injection defense.
"""

from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.prompts.templates import (
    PromptTemplate,
    get_prompt_template,
    list_templates,
)

__all__ = [
    "PromptTemplate",
    "get_prompt_template",
    "list_templates",
    "PromptGuard",
]
