"""
TalentForge AI — Citation Engine (Subphase 4.4)
===============================================
Deterministic, provider-independent citation generation, formatting, and provenance
validation for retrieved HR policy chunks.
- Maps physical pgvector chunk records to immutable Citation objects.
- Preserves document name, page number, section title, and chunk sequence index.
- Enforces strict anti-fabrication controls to prevent hallucinated citations.
"""

from __future__ import annotations

import logging
import uuid
from typing import Dict, List, Optional, Sequence, Set, Tuple

from app.db.models.policy_chunk import PolicyChunk
from app.services.policy_rag.contracts import Citation, CitationSource

logger = logging.getLogger(__name__)


class CitationEngine:
    """
    Stateless domain engine responsible for constructing verified, immutable Citation
    objects from physically retrieved policy chunks, guaranteeing zero citation hallucination.
    """

    @classmethod
    def format_citation_reference(
        cls,
        doc_name: str,
        page_number: Optional[int],
        section_title: Optional[str],
        chunk_index: int,
        citation_index: int,
    ) -> str:
        """
        Build a standardized, human-readable citation reference string.

        Format Rules:
        - PDF with page & section: "[1] Leave Policy (Page 4, Section: Annual Leave)"
        - PDF with page only:     "[1] Code of Conduct (Page 12)"
        - DOCX with section:      "[1] Employee Handbook (Section: Working Hours, Chunk 2)"
        - Fallback:               "[1] Benefits Guide (Chunk 0)"
        """
        clean_doc_name = doc_name.strip() if doc_name else "Policy Document"
        clean_section = section_title.strip() if section_title else None

        if page_number is not None and clean_section:
            return (
                f"[{citation_index}] {clean_doc_name} "
                f"(Page {page_number}, Section: {clean_section})"
            )
        if page_number is not None:
            return f"[{citation_index}] {clean_doc_name} (Page {page_number})"
        if clean_section:
            return (
                f"[{citation_index}] {clean_doc_name} "
                f"(Section: {clean_section}, Chunk {chunk_index})"
            )
        return f"[{citation_index}] {clean_doc_name} (Chunk {chunk_index})"

    @classmethod
    def build_citations(
        cls,
        chunks: Sequence[Tuple[PolicyChunk, float]],
        doc_metadata: Optional[Dict[uuid.UUID, Tuple[str, str]]] = None,
        max_snippet_length: int = 150,
    ) -> List[Citation]:
        """
        Construct an ordered list of Citation objects with 1-based sequential indices.
        Enforces strict anti-fabrication: citations are created solely for chunks
        passed in the input sequence.

        Args:
            chunks: Sequence of (PolicyChunk, similarity_score) tuples ordered by rank.
            doc_metadata: Optional dictionary mapping document_id -> (name, category)
                          to avoid lazy relationship loading in async SQLAlchemy.
            max_snippet_length: Maximum character length for content_preview.

        Returns:
            List of validated Citation objects.
        """
        citations: List[Citation] = []
        doc_meta_map = doc_metadata or {}

        for idx, (chunk, score) in enumerate(chunks):
            citation_idx = idx + 1

            # Resolve document display name and category
            if chunk.document_id in doc_meta_map:
                doc_name, doc_category = doc_meta_map[chunk.document_id]
            elif (
                hasattr(chunk, "document")
                and chunk.document is not None
                and hasattr(chunk.document, "name")
            ):
                doc_name = chunk.document.name
                doc_category = chunk.document.category
            elif chunk.metadata_json and isinstance(chunk.metadata_json, dict):
                doc_name = str(
                    chunk.metadata_json.get("document_name")
                    or chunk.metadata_json.get("safe_filename")
                    or "Policy Document"
                )
                doc_category = str(chunk.metadata_json.get("category") or "General")
            else:
                doc_name = "Policy Document"
                doc_category = "General"

            # Create snippet preview
            content_text = chunk.content or ""
            if len(content_text) > max_snippet_length:
                preview = content_text[:max_snippet_length].rstrip() + "..."
            else:
                preview = content_text

            ref_str = cls.format_citation_reference(
                doc_name=doc_name,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                chunk_index=chunk.chunk_index,
                citation_index=citation_idx,
            )

            source = CitationSource(
                document_id=chunk.document_id,
                document_name=doc_name,
                document_category=doc_category,
                chunk_id=chunk.id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
            )

            # Clamp score to [0.0, 1.0] for precision safety
            bounded_score = max(0.0, min(1.0, float(score)))

            citation = Citation(
                citation_index=citation_idx,
                source=source,
                similarity_score=bounded_score,
                citation_reference=ref_str,
                content_preview=preview,
            )
            citations.append(citation)

        return citations

    @classmethod
    def validate_citation_provenance(
        cls,
        citations: Sequence[Citation],
        valid_chunk_ids: Set[uuid.UUID],
    ) -> bool:
        """
        Security verification check: confirms that every citation references a chunk_id
        that was actually retrieved by vector search, preventing citation forgery.

        Args:
            citations: Citations to inspect.
            valid_chunk_ids: Set of physically retrieved chunk UUIDs.

        Returns:
            True if all citations originate from valid retrieved chunks; False otherwise.
        """
        if not citations:
            return True

        for citation in citations:
            if citation.source.chunk_id not in valid_chunk_ids:
                logger.warning(
                    "Citation provenance violation: chunk_id %s was not in retrieved set.",
                    citation.source.chunk_id,
                )
                return False
        return True
