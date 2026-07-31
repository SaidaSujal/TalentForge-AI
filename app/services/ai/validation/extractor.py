"""
TalentForge AI — Safe JSON Candidate Extractor (Subphase 3.7)
==============================================================
Extracts candidate JSON blocks from raw LLM output text safely.
Enforces size and nesting depth bounds. Uses standard json parsing only.
Strictly forbids eval, exec, pickle, or unsafe deserializers.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple, Union

# Safety boundaries
MAX_INPUT_CHARS: int = 100_000
MAX_JSON_DEPTH: int = 10


def calculate_json_depth(obj: Any, current_depth: int = 1) -> int:
    """Recursively calculate nesting depth of parsed JSON objects/lists."""
    if current_depth > MAX_JSON_DEPTH:
        return current_depth

    if isinstance(obj, dict):
        if not obj:
            return current_depth
        return max(calculate_json_depth(v, current_depth + 1) for v in obj.values())
    elif isinstance(obj, list):
        if not obj:
            return current_depth
        return max(calculate_json_depth(item, current_depth + 1) for item in obj)
    return current_depth


class SafeJSONExtractor:
    """
    Extracts and parses JSON candidates from raw model response strings.
    """

    @classmethod
    def extract_candidate(
        cls, raw_text: str
    ) -> Tuple[Union[Dict[str, Any], List[Any]], str]:
        """
        Safely extract JSON object or array from raw text.

        Returns:
            Tuple of (parsed_json_object, extracted_json_string)

        Raises:
            ValueError: If input is invalid, oversized, deeply nested, or contains no valid JSON.
        """
        if not raw_text or not isinstance(raw_text, str):
            raise ValueError("Raw text input is empty or not a string.")

        if len(raw_text) > MAX_INPUT_CHARS:
            raise ValueError(
                f"Raw response length ({len(raw_text)} chars) exceeds maximum safety limit of {MAX_INPUT_CHARS} chars."
            )

        text = raw_text.strip()

        # Step 1: Check for Markdown Code Fences (```json ... ``` or ``` ... ```)
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
        candidate_text = fence_match.group(1).strip() if fence_match else text

        # Step 2: Balanced Bracket Scanning for Substring JSON Candidates
        json_str = cls._find_outer_json_substring(candidate_text)
        if not json_str:
            # Fallback to candidate_text directly
            json_str = candidate_text

        # Step 3: Standard json.loads Parsing Only (No eval, exec, pickle)
        try:
            parsed = json.loads(json_str)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Failed to parse JSON content: {exc.msg} at line {exc.lineno} col {exc.colno}"
            ) from exc

        # Step 4: Validate Nesting Depth Boundary
        depth = calculate_json_depth(parsed)
        if depth > MAX_JSON_DEPTH:
            raise ValueError(
                f"Parsed JSON nesting depth ({depth}) exceeds maximum allowable depth limit of {MAX_JSON_DEPTH} levels."
            )

        return parsed, json_str

    @classmethod
    def _find_outer_json_substring(cls, text: str) -> str:
        """
        Find outermost balanced `{ ... }` or `[ ... ]` substring in text.
        If multiple top-level candidates exist, fail-closed if ambiguous.
        """
        start_obj = text.find("{")
        start_arr = text.find("[")

        if start_obj == -1 and start_arr == -1:
            return ""

        # Determine first bracket type
        if start_obj != -1 and (start_arr == -1 or start_obj < start_arr):
            open_char, close_char = "{", "}"
            start_idx = start_obj
        else:
            open_char, close_char = "[", "]"
            start_idx = start_arr

        depth = 0
        in_string = False
        escape = False
        end_idx = -1

        for i in range(start_idx, len(text)):
            char = text[i]

            if escape:
                escape = False
                continue

            if char == "\\":
                escape = True
                continue

            if char == '"':
                in_string = not in_string
                continue

            if not in_string:
                if char == open_char:
                    depth += 1
                elif char == close_char:
                    depth -= 1
                    if depth == 0:
                        end_idx = i + 1
                        break

        if end_idx != -1:
            extracted = text[start_idx:end_idx]

            # Check if there's a second competing valid top-level candidate after this block
            remaining_text = text[end_idx:].strip()
            if "{" in remaining_text or "[" in remaining_text:
                sec_sub = cls._extract_single_bracket_block(remaining_text)
                if sec_sub:
                    try:
                        json.loads(sec_sub)
                        raise ValueError(
                            "Multiple top-level JSON candidates detected in response; failing closed due to ambiguity."
                        )
                    except json.JSONDecodeError:
                        pass  # Tail snippet was not valid JSON

            return extracted

        return ""

    @classmethod
    def _extract_single_bracket_block(cls, text: str) -> str:
        """Extract first balanced `{ ... }` or `[ ... ]` block from snippet without recursion."""
        start_obj = text.find("{")
        start_arr = text.find("[")

        if start_obj == -1 and start_arr == -1:
            return ""

        if start_obj != -1 and (start_arr == -1 or start_obj < start_arr):
            open_char, close_char = "{", "}"
            start_idx = start_obj
        else:
            open_char, close_char = "[", "]"
            start_idx = start_arr

        depth = 0
        in_string = False
        escape = False

        for i in range(start_idx, len(text)):
            char = text[i]
            if escape:
                escape = False
                continue
            if char == "\\":
                escape = True
                continue
            if char == '"':
                in_string = not in_string
                continue
            if not in_string:
                if char == open_char:
                    depth += 1
                elif char == close_char:
                    depth -= 1
                    if depth == 0:
                        return text[start_idx : i + 1]
        return ""
