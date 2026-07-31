"""
TalentForge AI — Data Preprocessing Pipeline
=============================================
Reusable, multi-stage data preprocessing pipeline combining text cleaning, Pandas
tabular reduction, NumPy numerical safety, Scikit-learn TF-IDF vector similarity,
and reduction metrics estimation.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.ai.preprocessing.cleaner import TabularCleaner, TextCleaner
from app.services.ai.preprocessing.contracts import PreprocessingResult
from app.services.ai.preprocessing.metrics import TokenMetricsEstimator


class DataPreprocessingPipeline:
    """
    Unified local data preprocessing pipeline for talent datasets.
    """

    @classmethod
    def clean_text_payload(
        cls,
        text: Optional[str],
        tenant_context: Optional[uuid.UUID] = None,
    ) -> PreprocessingResult:
        """
        Clean text payload, apply Unicode NFKC, strip control characters,
        and calculate reduction metrics.
        """
        raw_text = text if text is not None else ""
        cleaned = TextCleaner.clean_text(raw_text)

        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=raw_text,
            reduced_payload=cleaned,
            transformations=[
                "unicode_nfkc_normalization",
                "control_character_stripping",
                "whitespace_trimming",
            ],
        )

        return PreprocessingResult(
            cleaned_payload=cleaned,
            metrics=metrics,
            safe_metadata={"char_length": len(cleaned)},
            tenant_context=tenant_context,
        )

    @classmethod
    def calculate_text_similarity(cls, text_a: str, text_b: str) -> float:
        """
        Compute deterministic TF-IDF cosine similarity between two text strings.
        Returns a float score between 0.00 and 1.00.
        Handles empty inputs and disjoint vocabularies cleanly.
        """
        clean_a = TextCleaner.clean_text(text_a)
        clean_b = TextCleaner.clean_text(text_b)

        if not clean_a or not clean_b:
            return 0.0

        try:
            vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
            tfidf_matrix = vectorizer.fit_transform([clean_a, clean_b])
            sim_matrix = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])
            score = float(sim_matrix[0][0])
            return round(max(0.0, min(1.0, score)), 4)
        except Exception:
            return 0.0

    @classmethod
    def calculate_skill_similarity(
        cls, candidate_skills: List[str], required_skills: List[str]
    ) -> float:
        """
        Compute similarity score between candidate skills and required skills using set Jaccard & TF-IDF.
        """
        norm_cand = TabularCleaner.normalize_skills(candidate_skills)
        norm_req = TabularCleaner.normalize_skills(required_skills)

        if not norm_req:
            return 1.0  # Zero requirements needed implies 100% fit

        if not norm_cand:
            return 0.0

        # Exact normalized match ratio
        cand_set = set(norm_cand)
        req_set = set(norm_req)

        exact_matches = cand_set.intersection(req_set)
        exact_ratio = len(exact_matches) / float(len(req_set))

        # Text TF-IDF similarity between joined skill strings
        text_cand = " ".join(norm_cand)
        text_req = " ".join(norm_req)
        tfidf_score = cls.calculate_text_similarity(text_cand, text_req)

        # Weighted combination: 70% exact skill match + 30% TF-IDF text similarity
        final_score = (0.7 * exact_ratio) + (0.3 * tfidf_score)
        return round(max(0.0, min(1.0, final_score)), 4)

    @classmethod
    def process_tabular_dataset(
        cls,
        df: pd.DataFrame,
        fill_na_cols: Optional[Dict[str, Any]] = None,
        drop_duplicates_cols: Optional[List[str]] = None,
        tenant_context: Optional[uuid.UUID] = None,
    ) -> PreprocessingResult:
        """
        Clean, fill missing values, and deduplicate a tabular DataFrame safely.
        """
        raw_dict = df.to_dict(orient="records") if df is not None else []
        clean_df = TabularCleaner.clean_dataframe(
            df=df,
            fill_na_cols=fill_na_cols,
            drop_duplicates_cols=drop_duplicates_cols,
        )

        reduced_dict = clean_df.to_dict(orient="records")
        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=raw_dict,
            reduced_payload=reduced_dict,
            transformations=["deep_copy", "fill_missing_values", "drop_duplicates"],
        )

        return PreprocessingResult(
            cleaned_payload=reduced_dict,
            metrics=metrics,
            safe_metadata={"record_count": len(reduced_dict)},
            tenant_context=tenant_context,
        )
