# Subphase 4.1 — Document Parser & Ingestion Engine Implementation Report

**Project:** TalentForge AI<br>
**Phase:** 4 — HR Policy RAG Infrastructure<br>
**Subphase:** 4.1 — Document Parser & Ingestion Engine<br>
**Historical Completion Date:** 2026-08-02<br>
**Status:** ✅ COMPLETED<br>
**Governing Standard:** `docs/ENGINEERING_EXECUTION_STANDARD.md`

---

## 1. Executive Summary & Objective

Subphase 4.1 designed and implemented the enterprise document validation and text extraction pipeline for TalentForge AI's HR Policy RAG infrastructure. The primary objective was to build in-memory parsing capabilities for PDF and Word (`.docx`) policy documents (`app/services/policy_rag/parser.py`), multi-layered security validation (`validator.py`), magic byte header inspection, Zip Bomb defense, SHA-256 binary hashing, cross-platform filename sanitization, and deterministic Unicode NFKC text cleaning before producing immutable `ExtractedDocument` contracts for downstream semantic chunking.

---

## 2. Architectural Responsibilities & Pipeline Flow

The document parser acts as the secure entry gateway for all HR policy uploads:

```
┌────────────────────────────────────────────────────────┐
│               Uploaded File Stream / Bytes             │
│            (FastAPI UploadFile / In-Memory IO)         │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                      FileValidator                     │
│      (app/services/policy_rag/validator.py)            │
├────────────────────────────────────────────────────────┤
│ 1. Cross-platform path & filename sanitization         │
│ 2. MIME allowlist & extension cross-check (.pdf, .docx)│
│ 3. Magic byte inspection (%PDF- and PK\x03\x04)        │
│ 4. Zip Bomb protection (entry count, ratio, size)      │
│ 5. Bounded file size verification (max 10 MB)          │
└─────────────┬────────────────────────────┬─────────────┘
              │ (Valid PDF)                │ (Valid DOCX)
              ▼                            ▼
┌───────────────────────────┐┌───────────────────────────┐
│         PDFParser         ││        DOCXParser         │
│(PyPDF2 in-memory parser)  ││(python-docx in-memory XML)│
└─────────────┬─────────────┘└─────────────┬─────────────┘
              │                            │
              └─────────────┬──────────────┘
                            ▼
┌────────────────────────────────────────────────────────┐
│                      TextCleaner                       │
│    (Unicode NFKC normalization, whitespace collapse)   │
└───────────────────────────┬────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│                   ExtractedDocument                    │
│        (Immutable Pydantic v2 Contract Schema)         │
│ - document_hash (SHA-256), page_count, char_count      │
│ - list[ExtractedPage] with text & page numbers         │
└────────────────────────────────────────────────────────┘
```

### Module Location & Structure
- **Core Parser Facade:** `app/services/policy_rag/parser.py` (`PDFParser`, `DOCXParser`, `DocumentParserFacade`).
- **Validation Engine:** `app/services/policy_rag/validator.py` (`FileValidator`).
- **Data Contracts:** `app/services/policy_rag/contracts.py` (`SupportedDocumentType`, `ExtractedPage`, `ExtractedDocument`, `FileValidationResult`).
- **Domain Exceptions:** `app/services/policy_rag/errors.py` (`FileValidationError`, `CorruptDocumentError`, `EmptyDocumentError`, `UnsupportedFileTypeError`).
- **Package Exports:** Centralized in `app/services/policy_rag/__init__.py`.

---

## 3. Defense-in-Depth Security & Ingestion Safeguards

1. **Cross-Platform Filename Sanitization:**
   - Normalizes POSIX and Windows backslashes (`\`), strips path traversal sequences (`../`, `..\`), drive letters (`C:`), null bytes (`\x00`), and control characters using `os.path.basename` and `Path.name`.
   - Rejects dangerous double extensions (e.g. `.pdf.exe`).
   - Normalizes filenames via Unicode NFKC and truncates safely to 255 characters.
2. **Magic Byte Signature Inspection:**
   - PDF: Requires `%PDF-` signature within initial 1,024 bytes.
   - DOCX: Requires Zip magic header `PK\x03\x04` at offset 0.
3. **Zip Bomb & Archive Protections (DOCX):**
   - Max Zip entry count: **500 files**.
   - Max uncompressed size: **50 MB**.
   - Max compression ratio: **20:1** (for uncompressed payloads $> 10$ MB).
   - Rejects archive entries containing path traversals or drive letters.
4. **100% In-Memory Processing:**
   - All validation and parsing execute strictly in memory using `io.BytesIO`. Temporary files are never written to disk.
   - Stream offset restoration preserves the caller's initial `stream.tell()` post-parse.
5. **Data Privacy Protection:**
   - `ExtractedDocument` and `ExtractedPage` specify `repr=False` on raw text fields, preventing document contents from leaking into application logs or exception traces.

---

## 4. Verification Evidence & Test Results

Subphase 4.1 is verified by `tests/test_phase4_1_parser.py`.

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_phase4_1_parser.py -v
```

**Results:**
- Tests Executed: **28 passed** (100% success)
- Execution Duration: ~0.45 seconds

| Test Method | Focus Area | Status |
|---|---|---|
| `test_parse_valid_pdf_stream` | Validates in-memory text extraction from PDF | ✅ PASS |
| `test_parse_valid_docx_stream` | Validates in-memory text extraction from DOCX | ✅ PASS |
| `test_magic_byte_pdf_validation` | Confirms rejection of non-PDF files disguised as .pdf | ✅ PASS |
| `test_magic_byte_docx_validation` | Confirms rejection of invalid zip files disguised as .docx | ✅ PASS |
| `test_zip_bomb_ratio_defense` | Validates rejection of high-ratio Zip bomb payloads | ✅ PASS |
| `test_zip_bomb_max_entries_defense` | Validates rejection of archives with $>500$ entries | ✅ PASS |
| `test_filename_traversal_sanitization`| Confirms path traversal sequences (`../`) are stripped | ✅ PASS |
| `test_stream_offset_restoration` | Verifies stream seek position is restored post-parsing | ✅ PASS |
| `test_empty_document_rejection` | Confirms zero-byte and whitespace-only files are rejected | ✅ PASS |
| `test_zero_external_network_sockets` | Confirms parsing executes 100% offline without socket calls | ✅ PASS |

All 28 parser unit tests continue to pass 100% within the cumulative 631-test regression suite.

**Subphase 4.1 Certification:** Complete, verified, and foundational to secure RAG ingestion.
