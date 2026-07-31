"""
TalentForge AI — Safe Deterministic JSON Repair (Subphase 3.7)
================================================================
Offline, zero-cost, deterministic syntax repair routines.
Fixes markdown fences, trailing commas, control characters, and whitespace.
Strictly forbids altering numerical scores, recommendation categories,
free-text fields, or converting single quotes via regex.
Provider-assisted repair is disabled in validation modules.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple, Union

from app.services.ai.validation.contracts import RepairAttempt


class DeterministicJSONRepair:
    """
    Applies safe, bounded, deterministic syntax transformations to JSON text.
    Makes zero network or provider calls.
    """

    MAX_REPAIR_ATTEMPTS: int = 1

    @classmethod
    def repair(
        cls,
        raw_text: str,
        initial_error: str,
    ) -> Tuple[Optional[Union[Dict[str, Any], List[Any]]], List[RepairAttempt]]:
        """
        Attempt safe deterministic repair on raw text.

        Returns:
            Tuple of (repaired_parsed_object_or_None, list_of_repair_attempts)
        """
        attempts: List[RepairAttempt] = []
        if not raw_text or not isinstance(raw_text, str):
            return None, attempts

        text = raw_text.strip()
        current_text = text
        repaired_obj: Optional[Union[Dict[str, Any], List[Any]]] = None

        # Pass 1: Safe Syntax Cleanup (Fence Removal, Trailing Commas, Control Characters)
        attempt_number = 1
        strategies_used: List[str] = []

        # A. Strip Markdown Code Fences
        if "```" in current_text:
            cleaned_fence = re.sub(
                r"```(?:json)?\s*", "", current_text, flags=re.IGNORECASE
            )
            cleaned_fence = re.sub(r"\s*```", "", cleaned_fence).strip()
            if cleaned_fence != current_text:
                current_text = cleaned_fence
                strategies_used.append("deterministic_fence_removal")

        # B. Strip Null Bytes & Control Characters (except standard tabs/newlines)
        cleaned_ctrl = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", current_text)
        if cleaned_ctrl != current_text:
            current_text = cleaned_ctrl
            strategies_used.append("deterministic_control_char_cleanup")

        # C. Remove Trailing Commas in Objects and Arrays
        cleaned_commas = re.sub(r",\s*([\}\]])", r"\1", current_text)
        if cleaned_commas != current_text:
            current_text = cleaned_commas
            strategies_used.append("deterministic_trailing_comma_removal")

        strategy_str = (
            "+".join(strategies_used)
            if strategies_used
            else "deterministic_syntax_cleanup"
        )

        # Try parsing repaired text with standard json.loads
        try:
            # Find candidate bracket substring in repaired text
            start_obj = current_text.find("{")
            start_arr = current_text.find("[")
            if start_obj != -1 or start_arr != -1:
                # Basic bracket extraction
                if start_obj != -1 and (start_arr == -1 or start_obj < start_arr):
                    end_idx = current_text.rfind("}")
                    if end_idx != -1 and end_idx > start_obj:
                        current_text = current_text[start_obj : end_idx + 1]
                else:
                    end_idx = current_text.rfind("]")
                    if end_idx != -1 and end_idx > start_arr:
                        current_text = current_text[start_arr : end_idx + 1]

            repaired_obj = json.loads(current_text)
            attempts.append(
                RepairAttempt(
                    attempt_number=attempt_number,
                    strategy=strategy_str,
                    error_summary=initial_error[:200],
                    success=True,
                )
            )
        except Exception as repair_exc:
            attempts.append(
                RepairAttempt(
                    attempt_number=attempt_number,
                    strategy=strategy_str,
                    error_summary=f"Parse failed after deterministic cleanup: {str(repair_exc)}",
                    success=False,
                )
            )
            repaired_obj = None

        return repaired_obj, attempts
