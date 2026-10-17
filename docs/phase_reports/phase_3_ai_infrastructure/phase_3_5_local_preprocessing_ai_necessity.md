# Subphase 3.5 — Local Preprocessing & AI-Necessity Decision Layer Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 3 — AI Infrastructure<br>
**Subphase:** 3.5 — Local Preprocessing & AI-Necessity Decision Layer<br>
**Historical Completion Date:** 2026-07-23<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 3.5 designed and implemented the local preprocessing engine, token reduction metrics calculator, raw payload security boundary, and deterministic AI-necessity decision layer for TalentForge AI. The primary objective was to enforce the system's foundational **API-saving rule**: maximizing local data reduction via Pandas, NumPy, and Scikit-learn algorithms, calculating input reduction ratios and token savings, and deterministically bypassing expensive external LLM invocations whenever queries can be resolved using local business logic.

---

## 2. Architectural Responsibilities & Pipeline Flow

The preprocessing layer sits immediately upstream of prompt formatting and adapter dispatch, filtering and refining inputs before any model call is considered:

```
┌────────────────────────────────────────────────────────┐
│                   Raw Task Context                     │
│          (Database entities, candidate records)        │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│              Tenant & Boundary Verification            │
│               (Validates company_id context)           │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│               DataPreprocessingPipeline                │
│    (app/services/ai/preprocessing/pipeline.py)         │
├────────────────────────────────────────────────────────┤
│ 1. TextCleaner: NFKC normalization, whitespace strip   │
│ 2. TabularCleaner: Pandas deduplication & imputation   │
│ 3. NumPy Safety: Coerces NaN/Inf, bounds score ranges  │
│ 4. Scikit-learn: TF-IDF & Cosine Similarity matching   │
│ 5. TokenMetricsEstimator: Estimates saved tokens       │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                 AINecessityEvaluator                   │
│    (app/services/ai/preprocessing/necessity.py)        │
├────────────────────────────────────────────────────────┤
│ Evaluates deterministic bypass rules:                  │
│ - Dashboard analytics -> 100% Local Resolution         │
│ - Low-match screening (<15% similarity) -> Fast Reject │
│ - Clear performance / attrition / learning boundaries  │
└─────────────┬────────────────────────────┬─────────────┘
              │                            │
   [Decision: False (Bypass)]   [Decision: True (Proceed)]
              │                            │
              ▼                            ▼
   ┌──────────────────────┐     ┌──────────────────────┐
   │ Local Resolution     │     │ RawPayloadGuard      │
   │ Returns deterministic│     │ (Blocks DataFrames,  │
   │ output immediately   │     │  raw ORMs, binaries) │
   └──────────────────────┘     └──────────┬───────────┘
                                           │
                                ┌──────────▼───────────┐
                                │ ApprovedAIContext    │
                                │ -> Passed to Prompt  │
                                └──────────────────────┘
```

### Module Location & Structure
- **Contracts & Data Structures:** `app/services/ai/preprocessing/contracts.py` (`ReductionMetrics`, `PreprocessingResult`, `AIDecision`, `ApprovedAIContext`).
- **Data Cleaners:** `app/services/ai/preprocessing/cleaner.py` (`TextCleaner`, `TabularCleaner`).
- **Token Metrics Estimator:** `app/services/ai/preprocessing/metrics.py` (`TokenMetricsEstimator`).
- **Payload Guard:** `app/services/ai/preprocessing/blocker.py` (`RawPayloadGuard`).
- **Preprocessing Pipeline:** `app/services/ai/preprocessing/pipeline.py` (`DataPreprocessingPipeline`).
- **AI-Necessity Evaluator:** `app/services/ai/preprocessing/necessity.py` (`AINecessityEvaluator`).
- **Package Exports:** Centralized in `app/services/ai/preprocessing/__init__.py`.

---

## 3. Data Cleaning, TF-IDF Matching & Token Metrics

1. **`TextCleaner`:**
   - Normalizes text via Unicode NFKC normalization.
   - Collapses irregular multi-line whitespace and removes ASCII control characters.
   - Converts `NaN` and `Inf` float occurrences into safe zeros.
2. **`TabularCleaner`:**
   - Performs copy-safe operations on Pandas DataFrames, preventing `SettingWithCopyWarning`.
   - Deduplicates tabular records and normalizes skill arrays into deduplicated, alphabetically sorted lists.
3. **Local Text & Skill Matching (`DataPreprocessingPipeline`):**
   - Utilizes Scikit-learn's `TfidfVectorizer` and `cosine_similarity` to calculate mathematical candidate-to-job similarity scores locally without LLM calls.
4. **Token Reduction Metrics (`TokenMetricsEstimator`):**
   - Calculates character-based token estimates: $\text{tokens} \approx \lceil \text{length} / 4 \rceil$.
   - Tracks `raw_input_size`, `reduced_input_size`, and `estimated_tokens_saved`, feeding metrics directly into downstream invocation history records.

---

## 4. Deterministic AI-Necessity Decision Bypasses

`AINecessityEvaluator` enforces the local-first rule by intercepting queries that can be resolved deterministically without calling a generative AI model:

1. **Dashboard Analytics (`workforce_analysis`):** Pure aggregate metrics (headcounts, department distributions, turnover rates) are resolved 100% locally using SQL and Pandas aggregations.
2. **Low-Match Resume Rejection (`resume_scoring`):** When TF-IDF keyword overlap falls below 15%, the candidate is deterministically classified as non-matching, avoiding costly deep LLM reasoning calls.
3. **Performance Evaluations (`performance_review`):** Static threshold evaluations (e.g. exemplary attendance with zero complaints) generate structured boilerplate evaluations locally.
4. **Skills Gap Analysis (`learning_path`):** When candidate skills fully cover job requirements (zero skill gap), the curriculum pathway is generated from standard catalogue templates.

When an AI call is bypassed, `AIEngine` logs the execution with `execution_mode="local_resolution"`, recording zero latency, zero token cost, and the exact token savings.

---

## 5. Security & Boundary Guardrails (`RawPayloadGuard`)

To protect LLMs from corrupted or malicious inputs, `RawPayloadGuard` validates the refined context:
- Blocks accidental transmission of raw Pandas DataFrames, Series, NumPy arrays, SQLAlchemy model instances, or raw file binary streams.
- Rejects oversized inputs exceeding the character budget ceiling.
- Generates an immutable, type-safe `ApprovedAIContext` certifying the payload is sanitized and ready for prompt interpolation.

---

## 6. Verification Evidence & Test Results

Subphase 3.5 is verified by `tests/test_phase3_5_preprocessing.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase3_5_preprocessing.py -v
```

**Results:**
- Tests Executed: **20 passed** (100% success)
- Execution Duration: ~0.55 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_text_cleaner_nfkc_and_control_chars` | Verifies Unicode NFKC cleaning and control char removal | ✅ PASS |
| `test_tabular_cleaner_skill_deduplication` | Validates Pandas cleaning and skill deduplication | ✅ PASS |
| `test_token_estimator_savings_math` | Confirms token calculation $\lceil \text{length} / 4 \rceil$ | ✅ PASS |
| `test_tfidf_cosine_similarity_scoring` | Validates local Scikit-learn TF-IDF similarity math | ✅ PASS |
| `test_raw_payload_guard_blocks_dataframes` | Confirms DataFrames and ORM objects are blocked | ✅ PASS |
| `test_necessity_bypass_dashboard_analytics`| Verifies dashboard queries resolve locally | ✅ PASS |
| `test_necessity_bypass_low_match_resumes` | Verifies $<15\%$ match score triggers local rejection | ✅ PASS |
| `test_approved_context_tenant_preservation`| Confirms `company_id` is retained in approved context | ✅ PASS |
| `test_zero_external_network_calls` | Validates preprocessor executes 100% offline | ✅ PASS |

All 20 preprocessing unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 3.5 Certification:** Complete, verified, and foundational to API cost control and token reduction.
