"""
TalentForge AI — Semantic Chunking Engine & Tokenization Pipeline (Subphase 4.2)
================================================================================
Deterministic, offline semantic text chunking engine for HR policy documents.
- Converts ExtractedDocument payloads into bounded, citation-ready ChunkPayload objects.
- Enforces RAG character constraints: 500–800 target length, 80–120 overlap window, 1000 ceiling.
- Preserves document identity, PDF page numbers, DOCX section headings, and logical sequence.
- Computes local token metrics using math.ceil(char_count / 4.0).
- 100% local Python processing: zero network calls, zero AI provider dependencies, zero database writes.
"""

from __future__ import annotations

import hashlib
import re
from typing import List, Optional, Tuple

from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.preprocessing.metrics import TokenMetricsEstimator
from app.services.policy_rag.contracts import (
    ChunkingConfig,
    ChunkingMetrics,
    ChunkingResult,
    ChunkPayload,
    ChunkSourceMetadata,
    ExtractedDocument,
    ExtractedPage,
    SupportedDocumentType,
)
from app.services.policy_rag.errors import PathologicalContentError


class PolicyChunker:
    """
    Deterministic semantic chunking engine for HR policy documents.
    """

    MAX_INPUT_CHARACTERS = 5_000_000
    MAX_EXTRACTION_UNITS = 2_000
    MAX_GENERATED_CHUNKS = 10_000
    PATHOLOGICAL_UNBROKEN_LIMIT = 2_000

    # Sentence boundary splitting regex
    _SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

    @classmethod
    def chunk_document(
        cls,
        document: ExtractedDocument,
        config: Optional[ChunkingConfig] = None,
    ) -> ChunkingResult:
        """
        Segment an ExtractedDocument payload into deterministic, citation-ready Policy Chunks.
        """
        if config is None:
            config = ChunkingConfig()

        cls._validate_document_limits(document)

        warnings: List[str] = list(document.warnings)

        if not document.extracted_pages or document.character_count == 0:
            empty_metrics = ChunkingMetrics(
                total_input_characters=0,
                total_output_chunks=0,
                total_chunk_characters=0,
                total_overlap_characters=0,
                estimated_total_tokens=0,
                average_chunk_size=0.0,
                min_chunk_size=0,
                max_chunk_size=0,
                content_coverage_ratio=0.0,
            )
            return ChunkingResult(
                file_hash=document.file_hash,
                safe_filename=document.safe_filename,
                chunks=[],
                metrics=empty_metrics,
                chunker_version=config.chunker_version,
                warnings=warnings,
            )

        # 1. Dispatch format-specific structural unit segmentation
        if document.document_type == SupportedDocumentType.PDF:
            raw_units = cls._process_pdf_pages(
                document.extracted_pages, config, warnings
            )
        else:
            raw_units = cls._process_docx_sections(
                document.extracted_pages, config, warnings
            )

        # 2. Apply overlap windowing and construct final ChunkPayload objects
        final_chunks = cls._apply_overlap_windows(document.file_hash, raw_units, config)

        if len(final_chunks) > cls.MAX_GENERATED_CHUNKS:
            raise PathologicalContentError(
                message=f"Generated chunk count ({len(final_chunks)}) exceeds limit ({cls.MAX_GENERATED_CHUNKS}).",
                user_message="Document generated too many chunks. Please streamline file content.",
            )

        # 3. Calculate aggregate metrics
        metrics = cls._compute_metrics(document.character_count, final_chunks)

        return ChunkingResult(
            file_hash=document.file_hash,
            safe_filename=document.safe_filename,
            chunks=final_chunks,
            metrics=metrics,
            chunker_version=config.chunker_version,
            warnings=warnings,
        )

    @classmethod
    def _validate_document_limits(cls, document: ExtractedDocument) -> None:
        """
        Verify safety limits against pathological text payloads.
        """
        if document.character_count > cls.MAX_INPUT_CHARACTERS:
            raise PathologicalContentError(
                message=f"Document character count ({document.character_count}) exceeds limit ({cls.MAX_INPUT_CHARACTERS}).",
                user_message="Document exceeds maximum allowable text size limit.",
            )

        if len(document.extracted_pages) > cls.MAX_EXTRACTION_UNITS:
            raise PathologicalContentError(
                message=f"Extraction unit count ({len(document.extracted_pages)}) exceeds limit ({cls.MAX_EXTRACTION_UNITS}).",
                user_message="Document contains too many sections or pages.",
            )

    @classmethod
    def _process_pdf_pages(
        cls,
        pages: List[ExtractedPage],
        config: ChunkingConfig,
        warnings: List[str],
    ) -> List[Tuple[str, ChunkSourceMetadata]]:
        """
        Segment PDF pages into structural units while strictly preserving 1-based page citations.
        """
        raw_units: List[Tuple[str, ChunkSourceMetadata]] = []

        for page in pages:
            if not page.cleaned_text:
                continue

            metadata = ChunkSourceMetadata(
                document_type=SupportedDocumentType.PDF,
                safe_filename="",
                file_hash="",
                page_number=page.page_number,
                start_page_number=page.page_number,
                end_page_number=page.page_number,
                section_title=page.section_title,
                logical_order_index=page.logical_order_index,
            )

            segments = cls._split_structural_unit(page.cleaned_text, config, warnings)
            for seg in segments:
                raw_units.append((seg, metadata))

        return raw_units

    @classmethod
    def _process_docx_sections(
        cls,
        pages: List[ExtractedPage],
        config: ChunkingConfig,
        warnings: List[str],
    ) -> List[Tuple[str, ChunkSourceMetadata]]:
        """
        Segment DOCX text by aggregating sequential paragraphs under the active section title.
        """
        raw_units: List[Tuple[str, ChunkSourceMetadata]] = []
        current_section: Optional[str] = None
        accumulated_text_parts: List[str] = []
        first_logical_index: int = 0

        for page in pages:
            if not page.cleaned_text:
                continue

            # Section boundary detected
            if page.section_title != current_section:
                if accumulated_text_parts:
                    combined_text = "\n\n".join(accumulated_text_parts).strip()
                    metadata = ChunkSourceMetadata(
                        document_type=SupportedDocumentType.DOCX,
                        safe_filename="",
                        file_hash="",
                        page_number=None,
                        start_page_number=None,
                        end_page_number=None,
                        section_title=current_section,
                        logical_order_index=first_logical_index,
                    )
                    segments = cls._split_structural_unit(
                        combined_text, config, warnings
                    )
                    for seg in segments:
                        raw_units.append((seg, metadata))
                    accumulated_text_parts = []

                current_section = page.section_title
                first_logical_index = page.logical_order_index

            if not accumulated_text_parts:
                first_logical_index = page.logical_order_index

            accumulated_text_parts.append(page.cleaned_text)

            # Flush accumulated text if it reaches target size
            current_len = sum(len(p) for p in accumulated_text_parts)
            if current_len >= config.target_max_chars:
                combined_text = "\n\n".join(accumulated_text_parts).strip()
                metadata = ChunkSourceMetadata(
                    document_type=SupportedDocumentType.DOCX,
                    safe_filename="",
                    file_hash="",
                    page_number=None,
                    start_page_number=None,
                    end_page_number=None,
                    section_title=current_section,
                    logical_order_index=first_logical_index,
                )
                segments = cls._split_structural_unit(combined_text, config, warnings)
                for seg in segments:
                    raw_units.append((seg, metadata))
                accumulated_text_parts = []

        # Flush final section
        if accumulated_text_parts:
            combined_text = "\n\n".join(accumulated_text_parts).strip()
            metadata = ChunkSourceMetadata(
                document_type=SupportedDocumentType.DOCX,
                safe_filename="",
                file_hash="",
                page_number=None,
                start_page_number=None,
                end_page_number=None,
                section_title=current_section,
                logical_order_index=first_logical_index,
            )
            segments = cls._split_structural_unit(combined_text, config, warnings)
            for seg in segments:
                raw_units.append((seg, metadata))

        return raw_units

    @classmethod
    def _split_structural_unit(
        cls,
        text: str,
        config: ChunkingConfig,
        warnings: List[str],
    ) -> List[str]:
        """
        Hierarchical bounded text splitting: Paragraphs -> Sentences -> Words -> Hard Chars.
        """
        cleaned = TextCleaner.clean_text(text)
        if not cleaned:
            return []

        if len(cleaned) <= config.target_max_chars:
            return [cleaned]

        # 1. Paragraph boundary split (\n\n)
        paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
        result_chunks: List[str] = []

        for para in paragraphs:
            if len(para) <= config.target_max_chars:
                result_chunks.append(para)
            else:
                # 2. Sentence boundary split
                sentences = cls._SENTENCE_SPLIT_RE.split(para)
                current_buf = ""

                for sent in sentences:
                    sent = sent.strip()
                    if not sent:
                        continue

                    if len(sent) > config.target_max_chars:
                        # Flush existing buffer
                        if current_buf:
                            result_chunks.append(current_buf)
                            current_buf = ""

                        # 3. Word boundary split for long sentences
                        word_subchunks = cls._split_long_sentence(
                            sent, config, warnings
                        )
                        result_chunks.extend(word_subchunks)
                    else:
                        if not current_buf:
                            current_buf = sent
                        elif (
                            len(current_buf) + len(sent) + 1 <= config.target_max_chars
                        ):
                            current_buf += " " + sent
                        else:
                            result_chunks.append(current_buf)
                            current_buf = sent

                if current_buf:
                    result_chunks.append(current_buf)

        return [c for c in result_chunks if c]

    @classmethod
    def _split_long_sentence(
        cls,
        sentence: str,
        config: ChunkingConfig,
        warnings: List[str],
    ) -> List[str]:
        """
        Split oversized sentences by space/word boundaries or hard character limits.
        """
        words = sentence.split(" ")
        subchunks: List[str] = []
        buf = ""

        for word in words:
            # Check for pathological unbroken strings
            if len(word) > cls.PATHOLOGICAL_UNBROKEN_LIMIT:
                raise PathologicalContentError(
                    message=f"Unbroken string length ({len(word)}) exceeds safety limit ({cls.PATHOLOGICAL_UNBROKEN_LIMIT}).",
                    user_message="Document contains pathological unbroken text formatting.",
                )

            if len(word) > config.hard_max_chars:
                if buf:
                    subchunks.append(buf)
                    buf = ""
                # Forced character slicing fallback
                warnings.append(
                    "Sentence contained word exceeding target size; forced character split applied."
                )
                for k in range(0, len(word), config.target_max_chars):
                    subchunks.append(word[k : k + config.target_max_chars])
                continue

            if not buf:
                buf = word
            elif len(buf) + len(word) + 1 <= config.target_max_chars:
                buf += " " + word
            else:
                subchunks.append(buf)
                buf = word

        if buf:
            subchunks.append(buf)

        return subchunks

    @classmethod
    def _apply_overlap_windows(
        cls,
        file_hash: str,
        raw_units: List[Tuple[str, ChunkSourceMetadata]],
        config: ChunkingConfig,
    ) -> List[ChunkPayload]:
        """
        Prepend trailing overlap window from preceding chunk to current chunk with word snapping.
        """
        final_chunks: List[ChunkPayload] = []

        for idx, (content, meta) in enumerate(raw_units):
            overlap_len = 0
            chunk_text = content

            if idx > 0 and config.overlap_chars > 0:
                prev_text = raw_units[idx - 1][0]
                max_possible = min(len(prev_text), config.max_overlap_chars)
                target_len = min(config.overlap_chars, max_possible)

                if target_len > 0:
                    raw_overlap = prev_text[-target_len:]
                    # Snap to nearest word boundary if space present
                    space_idx = raw_overlap.find(" ")
                    if space_idx != -1 and space_idx < len(raw_overlap) - 10:
                        snapped_overlap = raw_overlap[space_idx + 1 :]
                    else:
                        snapped_overlap = raw_overlap

                    if (
                        len(snapped_overlap) >= config.min_overlap_chars
                        or len(prev_text) < config.min_overlap_chars
                    ):
                        overlap_len = len(snapped_overlap)
                        chunk_text = snapped_overlap + "\n" + content

            char_count = len(chunk_text)
            word_count = len(chunk_text.split())
            token_est = TokenMetricsEstimator.estimate_tokens(chunk_text)
            chunk_id = cls._generate_chunk_id(file_hash, idx, chunk_text)

            source_meta = ChunkSourceMetadata(
                document_type=meta.document_type,
                safe_filename=meta.safe_filename,
                file_hash=file_hash,
                page_number=meta.page_number,
                start_page_number=meta.start_page_number,
                end_page_number=meta.end_page_number,
                section_title=meta.section_title,
                logical_order_index=meta.logical_order_index,
            )

            final_chunks.append(
                ChunkPayload(
                    chunk_id=chunk_id,
                    chunk_index=idx,
                    content=chunk_text,
                    character_count=char_count,
                    word_count=word_count,
                    estimated_token_count=token_est,
                    overlap_character_count=overlap_len,
                    source_metadata=source_meta,
                    warnings=[],
                )
            )

        return final_chunks

    @classmethod
    def _generate_chunk_id(cls, file_hash: str, index: int, content: str) -> str:
        """
        Generate deterministic hex digest for a policy chunk.
        """
        digest_input = f"{file_hash}:{index}:{content}".encode("utf-8")
        return hashlib.sha256(digest_input).hexdigest()

    @classmethod
    def _compute_metrics(
        cls,
        total_input_chars: int,
        chunks: List[ChunkPayload],
    ) -> ChunkingMetrics:
        """
        Compute aggregate processing and token coverage metrics.
        """
        if not chunks:
            return ChunkingMetrics(
                total_input_characters=total_input_chars,
                total_output_chunks=0,
                total_chunk_characters=0,
                total_overlap_characters=0,
                estimated_total_tokens=0,
                average_chunk_size=0.0,
                min_chunk_size=0,
                max_chunk_size=0,
                content_coverage_ratio=0.0,
            )

        total_chunk_chars = sum(c.character_count for c in chunks)
        total_overlap_chars = sum(c.overlap_character_count for c in chunks)
        estimated_total_tokens = sum(c.estimated_token_count for c in chunks)
        chunk_sizes = [c.character_count for c in chunks]

        unique_chunk_chars = max(0, total_chunk_chars - total_overlap_chars)
        coverage_ratio = (
            round(min(1.0, unique_chunk_chars / max(1, total_input_chars)), 4)
            if total_input_chars > 0
            else 1.0
        )

        return ChunkingMetrics(
            total_input_characters=total_input_chars,
            total_output_chunks=len(chunks),
            total_chunk_characters=total_chunk_chars,
            total_overlap_characters=total_overlap_chars,
            estimated_total_tokens=estimated_total_tokens,
            average_chunk_size=round(total_chunk_chars / len(chunks), 2),
            min_chunk_size=min(chunk_sizes),
            max_chunk_size=max(chunk_sizes),
            content_coverage_ratio=coverage_ratio,
        )
