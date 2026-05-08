"""Intelligent scientific text chunking.

Implements section-aware, paragraph-respecting chunking
optimized for scientific papers on MRC/WPT.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from src.utils.helpers import estimate_tokens
from src.utils.logger import get_logger
from src.utils.models import ExtractedPage, PaperMetadata, TextChunk

logger = get_logger("chunking")

# Common section headings in scientific papers
SECTION_PATTERNS = [
    re.compile(r'^(?:(?:\d+\.?\s+)|(?:[IVXLC]+\.?\s+))(.+)$', re.MULTILINE),
    re.compile(r'^(Abstract|Introduction|Background|Related Work|'
               r'Methodology|Methods|Method|Experimental|Experiment|'
               r'Results|Discussion|Conclusion|Conclusions|'
               r'References|Bibliography|Acknowledgment|Acknowledgments|'
               r'System Model|Problem Formulation|Proposed|Analysis|'
               r'Simulation|Design|Implementation|Evaluation|'
               r'Literature Review|Theory|Theoretical|'
               r'Coil Design|Circuit Model|Coupling|Impedance|'
               r'Frequency|Resonan|Efficiency|Power Transfer|'
               r'Appendix)', re.MULTILINE | re.IGNORECASE),
]


class ScientificChunker:
    """Intelligent chunker for scientific text.
    
    Strategy:
    1. Detect section boundaries
    2. Split on paragraph boundaries within sections
    3. Merge small paragraphs to meet minimum size
    4. Split oversized chunks with overlap
    5. Preserve equation context
    """

    def __init__(
        self,
        target_tokens: int = 600,
        min_tokens: int = 200,
        max_tokens: int = 800,
        overlap_tokens: int = 100,
        respect_paragraphs: bool = True,
        respect_sections: bool = True,
    ):
        self.target_tokens = target_tokens
        self.min_tokens = min_tokens
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens
        self.respect_paragraphs = respect_paragraphs
        self.respect_sections = respect_sections

    def chunk_paper(
        self,
        metadata: PaperMetadata,
        pages: list[ExtractedPage],
    ) -> list[TextChunk]:
        """Chunk an entire paper into semantic chunks.
        
        Args:
            metadata: Paper metadata.
            pages: Cleaned extracted pages.
        
        Returns:
            List of TextChunk objects with full metadata.
        """
        if not pages:
            return []

        # Combine all pages into full text with page markers
        page_texts: list[tuple[str, int]] = [
            (page.text, page.page_number) for page in pages
        ]

        # Detect sections across the full document
        sections = self._detect_sections(page_texts)

        # Create chunks from sections
        chunks: list[TextChunk] = []
        chunk_index = 0

        for section_title, section_text, page_num in sections:
            section_chunks = self._chunk_section(section_text)

            for chunk_text in section_chunks:
                token_count = estimate_tokens(chunk_text)
                chunk_id = f"{metadata.paper_id}_chunk_{chunk_index:04d}"
                chunks.append(TextChunk(
                    chunk_id=chunk_id,
                    paper_id=metadata.paper_id,
                    paper_title=metadata.title,
                    authors=metadata.authors,
                    year=metadata.year,
                    page=page_num,
                    section=section_title,
                    source_file=metadata.source_file,
                    text=chunk_text.strip(),
                    token_count=token_count,
                ))
                chunk_index += 1

        logger.info(f"  Created {len(chunks)} chunks for '{metadata.title}'")
        return chunks

    def _detect_sections(
        self, page_texts: list[tuple[str, int]]
    ) -> list[tuple[str, str, int]]:
        """Detect section boundaries across pages.
        
        Returns:
            List of (section_title, section_text, start_page) tuples.
        """
        # Build full text with page tracking
        full_text = ""
        page_boundaries: list[tuple[int, int]] = []  # (char_offset, page_num)

        for text, page_num in page_texts:
            start = len(full_text)
            full_text += text + "\n\n"
            page_boundaries.append((start, page_num))

        # Find section headings
        section_starts: list[tuple[int, str]] = []
        for pattern in SECTION_PATTERNS:
            for match in pattern.finditer(full_text):
                heading = match.group().strip()
                # Filter out false positives
                if len(heading) > 100:
                    continue
                if heading.lower() in ('a', 'i', 'ii', 'the'):
                    continue
                section_starts.append((match.start(), heading))

        # Sort by position, deduplicate close matches
        section_starts.sort(key=lambda x: x[0])
        deduped: list[tuple[int, str]] = []
        for pos, heading in section_starts:
            if not deduped or pos - deduped[-1][0] > 50:
                deduped.append((pos, heading))
        section_starts = deduped

        if not section_starts:
            # No sections detected — treat whole paper as one section
            page_num = page_texts[0][1] if page_texts else 1
            return [("Full Paper", full_text, page_num)]

        # Build sections
        sections: list[tuple[str, str, int]] = []
        for i, (pos, heading) in enumerate(section_starts):
            end_pos = section_starts[i + 1][0] if i + 1 < len(section_starts) else len(full_text)
            section_text = full_text[pos:end_pos]

            # Determine page number
            page_num = page_texts[0][1]
            for boundary_pos, pnum in page_boundaries:
                if boundary_pos <= pos:
                    page_num = pnum
                else:
                    break

            sections.append((heading, section_text, page_num))

        # If there's text before the first section, add it
        if section_starts and section_starts[0][0] > 100:
            preamble = full_text[:section_starts[0][0]]
            page_num = page_texts[0][1] if page_texts else 1
            sections.insert(0, ("Preamble", preamble, page_num))

        return sections

    def _chunk_section(self, text: str) -> list[str]:
        """Chunk a section into appropriately sized pieces.
        
        Respects paragraph boundaries and maintains overlap.
        """
        if not text.strip():
            return []

        token_count = estimate_tokens(text)

        # If section is small enough, return as-is
        if token_count <= self.max_tokens:
            if token_count >= self.min_tokens:
                return [text]
            elif token_count > 20:  # Don't discard very small but meaningful content
                return [text]
            return []

        # Split into paragraphs
        paragraphs = self._split_paragraphs(text)

        # Merge and split paragraphs into target-sized chunks
        chunks: list[str] = []
        current_parts: list[str] = []
        current_tokens = 0

        for para in paragraphs:
            para_tokens = estimate_tokens(para)

            if para_tokens > self.max_tokens:
                # Flush current
                if current_parts:
                    chunks.append("\n\n".join(current_parts))
                    current_parts = []
                    current_tokens = 0
                # Split oversized paragraph by sentences
                sub_chunks = self._split_large_paragraph(para)
                chunks.extend(sub_chunks)
                continue

            if current_tokens + para_tokens > self.max_tokens and current_parts:
                # Flush current chunk
                chunks.append("\n\n".join(current_parts))
                # Keep overlap
                overlap_parts = self._get_overlap(current_parts)
                current_parts = overlap_parts
                current_tokens = sum(estimate_tokens(p) for p in current_parts)

            current_parts.append(para)
            current_tokens += para_tokens

        # Flush remaining
        if current_parts:
            chunk_text = "\n\n".join(current_parts)
            if estimate_tokens(chunk_text) >= self.min_tokens or not chunks:
                chunks.append(chunk_text)
            elif chunks:
                # Append to last chunk if too small
                chunks[-1] = chunks[-1] + "\n\n" + chunk_text

        return chunks

    def _split_paragraphs(self, text: str) -> list[str]:
        """Split text into paragraphs."""
        # Split on double newlines
        parts = re.split(r'\n\s*\n', text)
        return [p.strip() for p in parts if p.strip()]

    def _split_large_paragraph(self, text: str) -> list[str]:
        """Split an oversized paragraph by sentences."""
        # Split on sentence boundaries
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        chunks: list[str] = []
        current: list[str] = []
        current_tokens = 0

        for sent in sentences:
            sent_tokens = estimate_tokens(sent)
            if current_tokens + sent_tokens > self.max_tokens and current:
                chunks.append(" ".join(current))
                # Keep last sentence as overlap
                overlap = current[-1:] if current else []
                current = overlap
                current_tokens = sum(estimate_tokens(s) for s in current)
            current.append(sent)
            current_tokens += sent_tokens

        if current:
            chunks.append(" ".join(current))

        return chunks

    def _get_overlap(self, parts: list[str]) -> list[str]:
        """Get overlap content from the end of parts list."""
        overlap: list[str] = []
        tokens = 0
        for part in reversed(parts):
            t = estimate_tokens(part)
            if tokens + t > self.overlap_tokens:
                break
            overlap.insert(0, part)
            tokens += t
        return overlap


def chunk_all_papers(
    papers_data: list[tuple[PaperMetadata, list[ExtractedPage]]],
    config: Any = None,
) -> list[TextChunk]:
    """Chunk all papers in the corpus.
    
    Args:
        papers_data: List of (metadata, pages) tuples.
        config: Optional ChunkingConfig.
    
    Returns:
        All chunks across all papers.
    """
    kwargs = {}
    if config:
        kwargs = {
            "target_tokens": config.target_tokens,
            "min_tokens": config.min_tokens,
            "max_tokens": config.max_tokens,
            "overlap_tokens": config.overlap_tokens,
            "respect_paragraphs": config.respect_paragraphs,
            "respect_sections": config.respect_sections,
        }

    chunker = ScientificChunker(**kwargs)
    all_chunks: list[TextChunk] = []

    for metadata, pages in papers_data:
        chunks = chunker.chunk_paper(metadata, pages)
        all_chunks.extend(chunks)

    logger.info(f"Total chunks across all papers: {len(all_chunks)}")
    return all_chunks
