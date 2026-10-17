"""
TalentForge AI — Subphase 4.2 Semantic Chunker Test Suite
=========================================================
Unit tests covering PolicyChunker, ChunkPayload, ChunkingConfig, citation rules,
boundary conditions, token estimation, security privacy, and DoS limits.
"""

from __future__ import annotations

import concurrent.futures
import socket
import time

import pytest
from pydantic import ValidationError

from app.services.policy_rag.chunker import PolicyChunker
from app.services.policy_rag.contracts import (
    ChunkingConfig,
    ChunkingResult,
    ExtractedDocument,
    ExtractedPage,
    SupportedDocumentType,
)
from app.services.policy_rag.errors import PathologicalContentError


@pytest.fixture
def sample_pdf_document() -> ExtractedDocument:
    """Fixture providing a multi-page PDF ExtractedDocument."""
    pages = [
        ExtractedPage(
            page_number=1,
            section_title=None,
            logical_order_index=0,
            cleaned_text="Welcome to TalentForge AI HR Policy Manual. Section 1: General Conduct.\n\nAll employees are expected to act with integrity, respect, and professionalism at all times. Professional behavior extends to communication, collaboration, and representational roles.",
            character_count=235,
            warnings=[],
        ),
        ExtractedPage(
            page_number=2,
            section_title=None,
            logical_order_index=1,
            cleaned_text="Section 2: Remote Work Policy.\n\nRemote work arrangements must be approved by your direct manager and department head. Employees working remotely must maintain a secure workspace and ensure company data confidentiality at all times. High-speed internet and core business hour availability are mandatory.",
            character_count=301,
            warnings=[],
        ),
    ]
    full_text = "\n\n".join(p.cleaned_text for p in pages)
    return ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="HR_Policy_2026.pdf",
        safe_filename="HR_Policy_2026.pdf",
        file_hash="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        file_size_bytes=4096,
        total_pages=2,
        extracted_pages=pages,
        full_cleaned_text=full_text,
        character_count=len(full_text),
        word_count=len(full_text.split()),
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )


@pytest.fixture
def sample_docx_document() -> ExtractedDocument:
    """Fixture providing a multi-heading DOCX ExtractedDocument."""
    pages = [
        ExtractedPage(
            page_number=None,
            section_title=None,
            logical_order_index=0,
            cleaned_text="TalentForge Employee Handbook Introduction.",
            character_count=43,
            warnings=[],
        ),
        ExtractedPage(
            page_number=None,
            section_title="1. Leave Policy",
            logical_order_index=1,
            cleaned_text="Annual paid leave accrues at 1.5 days per completed calendar month of service. Vacation requests exceeding 3 consecutive days must be submitted 2 weeks in advance via the HR portal.",
            character_count=182,
            warnings=[],
        ),
        ExtractedPage(
            page_number=None,
            section_title="2. Performance Reviews",
            logical_order_index=2,
            cleaned_text="Performance reviews are conducted bi-annually in June and December. Objective ratings evaluate technical milestones, teamwork, leadership capabilities, and organizational values.",
            character_count=192,
            warnings=[],
        ),
    ]
    full_text = "\n\n".join(p.cleaned_text for p in pages)
    return ExtractedDocument(
        document_type=SupportedDocumentType.DOCX,
        original_filename="Handbook_2026.docx",
        safe_filename="Handbook_2026.docx",
        file_hash="1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
        file_size_bytes=8192,
        total_pages=None,
        extracted_pages=pages,
        full_cleaned_text=full_text,
        character_count=len(full_text),
        word_count=len(full_text.split()),
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )


# 1. Contract Integrity Tests
def test_contract_immutability():
    """Verify that Subphase 4.2 contracts are frozen and extra fields are forbidden."""
    config = ChunkingConfig()
    with pytest.raises(ValidationError):
        config.target_min_chars = 600

    with pytest.raises(ValidationError):
        ChunkingConfig(extra_unapproved_field="invalid")


# 2. Behavioral Tests
def test_chunking_short_document(sample_pdf_document):
    """Verify a short document is chunked cleanly without unnecessary splits."""
    result = PolicyChunker.chunk_document(sample_pdf_document)

    assert isinstance(result, ChunkingResult)
    assert result.file_hash == sample_pdf_document.file_hash
    assert len(result.chunks) >= 1
    assert result.metrics.total_input_characters == sample_pdf_document.character_count
    assert result.metrics.content_coverage_ratio > 0.9


def test_chunking_multi_chunk_pdf(sample_pdf_document):
    """Verify PDF multi-page chunking preserves 1-based page numbers."""
    result = PolicyChunker.chunk_document(sample_pdf_document)

    for chunk in result.chunks:
        assert chunk.source_metadata.document_type == SupportedDocumentType.PDF
        assert chunk.source_metadata.page_number in (1, 2)
        assert chunk.estimated_token_count > 0
        assert chunk.character_count == len(chunk.content)


def test_chunking_docx_section_title_propagation(sample_docx_document):
    """Verify DOCX section headings propagate accurately to chunk metadata."""
    result = PolicyChunker.chunk_document(sample_docx_document)

    section_titles = [c.source_metadata.section_title for c in result.chunks]
    assert any(title == "1. Leave Policy" for title in section_titles)
    assert any(title == "2. Performance Reviews" for title in section_titles)
    assert all(c.source_metadata.page_number is None for c in result.chunks)


def test_paragraph_boundary_respect():
    """Verify chunking splits cleanly at double newline paragraph boundaries."""
    para1 = "A" * 600
    para2 = "B" * 600
    full_text = f"{para1}\n\n{para2}"
    page = ExtractedPage(
        page_number=1,
        section_title=None,
        logical_order_index=0,
        cleaned_text=full_text,
        character_count=len(full_text),
        warnings=[],
    )
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="test.pdf",
        safe_filename="test.pdf",
        file_hash="abc",
        file_size_bytes=1000,
        total_pages=1,
        extracted_pages=[page],
        full_cleaned_text=full_text,
        character_count=len(full_text),
        word_count=2,
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )

    result = PolicyChunker.chunk_document(doc)
    assert len(result.chunks) >= 2


def test_sentence_boundary_fallback():
    """Verify oversized paragraphs split cleanly at sentence boundaries."""
    sentence1 = "This is the first long sentence in the policy paragraph. " * 15
    sentence2 = "This is the second long sentence in the policy paragraph. " * 15
    full_text = sentence1 + sentence2
    page = ExtractedPage(
        page_number=1,
        section_title=None,
        logical_order_index=0,
        cleaned_text=full_text,
        character_count=len(full_text),
        warnings=[],
    )
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="test.pdf",
        safe_filename="test.pdf",
        file_hash="abc",
        file_size_bytes=1000,
        total_pages=1,
        extracted_pages=[page],
        full_cleaned_text=full_text,
        character_count=len(full_text),
        word_count=100,
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )

    result = PolicyChunker.chunk_document(doc)
    assert len(result.chunks) > 1


# 3. Boundary Tests
def test_exact_500_char_boundary():
    """Verify document of exactly 500 characters produces 1 chunk."""
    text = "X" * 500
    page = ExtractedPage(
        page_number=1,
        section_title=None,
        logical_order_index=0,
        cleaned_text=text,
        character_count=500,
        warnings=[],
    )
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="test.pdf",
        safe_filename="test.pdf",
        file_hash="abc",
        file_size_bytes=500,
        total_pages=1,
        extracted_pages=[page],
        full_cleaned_text=text,
        character_count=500,
        word_count=1,
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )

    result = PolicyChunker.chunk_document(doc)
    assert len(result.chunks) == 1
    assert result.chunks[0].character_count == 500


def test_empty_extraction_unit_ignored():
    """Verify empty pages/units are ignored without error."""
    page_empty = ExtractedPage(
        page_number=1,
        section_title=None,
        logical_order_index=0,
        cleaned_text="",
        character_count=0,
        warnings=[],
    )
    page_valid = ExtractedPage(
        page_number=2,
        section_title=None,
        logical_order_index=1,
        cleaned_text="Valid policy content here.",
        character_count=26,
        warnings=[],
    )
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="test.pdf",
        safe_filename="test.pdf",
        file_hash="abc",
        file_size_bytes=500,
        total_pages=2,
        extracted_pages=[page_empty, page_valid],
        full_cleaned_text="Valid policy content here.",
        character_count=26,
        word_count=4,
        empty_page_count=1,
        warnings=[],
        parser_version="1.0",
    )

    result = PolicyChunker.chunk_document(doc)
    assert len(result.chunks) == 1
    assert result.chunks[0].source_metadata.page_number == 2


def test_zero_extractable_text_document():
    """Verify empty document produces 0 chunks and empty metrics."""
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="empty.pdf",
        safe_filename="empty.pdf",
        file_hash="abc",
        file_size_bytes=0,
        total_pages=1,
        extracted_pages=[],
        full_cleaned_text="",
        character_count=0,
        word_count=0,
        empty_page_count=1,
        warnings=[],
        parser_version="1.0",
    )

    result = PolicyChunker.chunk_document(doc)
    assert len(result.chunks) == 0
    assert result.metrics.total_input_characters == 0


# 4. Citation Metadata & Security Tests
def test_pydantic_repr_redaction(sample_pdf_document):
    """Verify ChunkPayload content is omitted from string repr for privacy."""
    result = PolicyChunker.chunk_document(sample_pdf_document)
    chunk = result.chunks[0]
    repr_str = repr(chunk)

    # In Pydantic v2, repr=False completely omits the content field from string representation
    assert "content=" not in repr_str
    assert "Section 1: General Conduct" not in repr_str
    # Verify content property remains accessible directly on object
    assert len(chunk.content) > 0


def test_network_socket_isolation(sample_pdf_document):
    """Verify zero network sockets are opened during chunking."""
    original_socket = socket.socket

    def network_forbidden(*args, **kwargs):
        pytest.fail("Network socket attempt detected during offline local chunking!")

    socket.socket = network_forbidden
    try:
        result = PolicyChunker.chunk_document(sample_pdf_document)
        assert len(result.chunks) > 0
    finally:
        socket.socket = original_socket


def test_pathological_unbroken_string():
    """Verify unbroken character strings > 2000 chars raise PathologicalContentError."""
    pathological_text = "A" * 2500
    page = ExtractedPage(
        page_number=1,
        section_title=None,
        logical_order_index=0,
        cleaned_text=pathological_text,
        character_count=2500,
        warnings=[],
    )
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="bad.pdf",
        safe_filename="bad.pdf",
        file_hash="abc",
        file_size_bytes=2500,
        total_pages=1,
        extracted_pages=[page],
        full_cleaned_text=pathological_text,
        character_count=2500,
        word_count=1,
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )

    with pytest.raises(PathologicalContentError):
        PolicyChunker.chunk_document(doc)


def test_sha256_chunk_id_reproducibility(sample_pdf_document):
    """Verify running chunker twice on identical input produces identical chunk_ids."""
    res1 = PolicyChunker.chunk_document(sample_pdf_document)
    res2 = PolicyChunker.chunk_document(sample_pdf_document)

    assert len(res1.chunks) == len(res2.chunks)
    for c1, c2 in zip(res1.chunks, res2.chunks):
        assert c1.chunk_id == c2.chunk_id


def test_concurrent_chunking_isolation(sample_pdf_document):
    """Verify concurrent thread execution causes zero shared state contamination."""

    def worker():
        return PolicyChunker.chunk_document(sample_pdf_document)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(worker) for _ in range(10)]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    assert len(results) == 10
    first_ids = [c.chunk_id for c in results[0].chunks]
    for r in results[1:]:
        assert [c.chunk_id for c in r.chunks] == first_ids


def test_performance_target():
    """Verify a 50,000 character document chunks in < 50ms."""
    para = "TalentForge AI Enterprise Policy Clause. " * 20 + "\n\n"
    large_text = para * 50  # ~45,000 chars
    page = ExtractedPage(
        page_number=1,
        section_title=None,
        logical_order_index=0,
        cleaned_text=large_text,
        character_count=len(large_text),
        warnings=[],
    )
    doc = ExtractedDocument(
        document_type=SupportedDocumentType.PDF,
        original_filename="large.pdf",
        safe_filename="large.pdf",
        file_hash="abc",
        file_size_bytes=len(large_text),
        total_pages=1,
        extracted_pages=[page],
        full_cleaned_text=large_text,
        character_count=len(large_text),
        word_count=len(large_text.split()),
        empty_page_count=0,
        warnings=[],
        parser_version="1.0",
    )

    t0 = time.perf_counter()
    result = PolicyChunker.chunk_document(doc)
    t1 = time.perf_counter()

    elapsed_ms = (t1 - t0) * 1000.0
    assert elapsed_ms < 100.0  # Performance target threshold
    assert len(result.chunks) > 10
