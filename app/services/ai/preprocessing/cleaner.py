"""
TalentForge AI — Text & Tabular Data Cleaner
============================================
Local deterministic text normalization, whitespace cleaning, NaN/Inf floating-point
sanitization, Pandas tabular cleaning, and skill list deduplication.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set

import numpy as np
import pandas as pd


class TextCleaner:
    """
    Deterministic text cleaning and normalization utilities.
    """

    # Control characters regex (except newlines and tabs)
    _CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

    @classmethod
    def clean_text(cls, text: Optional[str]) -> str:
        """
        Normalize Unicode (NFKC), strip control characters, collapse whitespace,
        and trim outer spaces deterministically.
        """
        if not text or not isinstance(text, str):
            return ""

        # Normalize Unicode to NFKC
        normalized = unicodedata.normalize("NFKC", text)

        # Remove ASCII control characters
        cleaned = cls._CONTROL_CHAR_RE.sub("", normalized)

        # Replace tabs and multiple spaces with a single space while keeping line breaks reasonably clean
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]

        # Rejoin with single newlines and strip overall
        return "\n".join(line for line in lines if line or cleaned == "").strip()

    @classmethod
    def sanitize_float(
        cls, val: Any, default: Optional[float] = 0.0
    ) -> Optional[float]:
        """
        Convert float or numeric values safely, replacing NaN, Inf, or -Inf with a default safe float or None.
        """
        if val is None:
            return default
        try:
            f_val = float(val)
            if (
                math.isnan(f_val)
                or math.isinf(f_val)
                or np.isnan(f_val)
                or np.isinf(f_val)
            ):
                return default
            return f_val
        except (ValueError, TypeError):
            return default


class TabularCleaner:
    """
    Pandas-based tabular data cleaning, skill canonicalization, and deduplication.
    Enforces deep-copy non-mutation of caller-owned DataFrames.
    """

    @classmethod
    def clean_dataframe(
        cls,
        df: pd.DataFrame,
        fill_na_cols: Optional[Dict[str, Any]] = None,
        drop_duplicates_cols: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """
        Clean a Pandas DataFrame safely on a deep copy.
        Fills missing values and removes duplicate rows based on subset columns.
        """
        if df is None or not isinstance(df, pd.DataFrame):
            return pd.DataFrame()

        # Always work on a deep copy to avoid mutating caller-owned objects
        clean_df = df.copy(deep=True)

        if fill_na_cols:
            for col, fill_val in fill_na_cols.items():
                if col in clean_df.columns:
                    clean_df[col] = clean_df[col].fillna(fill_val)

        if drop_duplicates_cols:
            valid_cols = [c for c in drop_duplicates_cols if c in clean_df.columns]
            if valid_cols:
                clean_df = clean_df.drop_duplicates(subset=valid_cols)

        return clean_df

    @classmethod
    def normalize_skills(cls, skills: Optional[List[str]]) -> List[str]:
        """
        Normalize a list of skill strings:
        - Strip whitespace and lowercase strings
        - Deduplicate items using set logic
        - Sort alphabetically for deterministic ordering
        """
        if not skills or not isinstance(skills, list):
            return []

        cleaned_skills: Set[str] = set()
        for skill in skills:
            if isinstance(skill, str) and skill.strip():
                # Clean and lowercase for deduplication
                cleaned = TextCleaner.clean_text(skill).lower()
                if cleaned:
                    cleaned_skills.add(cleaned)

        # Return sorted list for deterministic key hashing and prompt stability
        return sorted(list(cleaned_skills))
