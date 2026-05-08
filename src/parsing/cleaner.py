"""Text cleaning module for scientific PDF content.

Handles hyphenation, headers/footers, whitespace normalization,
while preserving equations, units, and scientific notation.
"""

from __future__ import annotations

import re
from collections import Counter

from src.utils.logger import get_logger
from src.utils.models import ExtractedPage

logger = get_logger("cleaning")


class TextCleaner:
    """Advanced text cleaner for scientific PDF content."""

    def __init__(
        self,
        fix_hyphenation: bool = True,
        remove_headers_footers: bool = True,
        normalize_whitespace: bool = True,
        min_line_length: int = 3,
    ):
        self.fix_hyphenation = fix_hyphenation
        self.remove_headers_footers = remove_headers_footers
        self.normalize_whitespace = normalize_whitespace
        self.min_line_length = min_line_length

        # Patterns for scientific content preservation
        self._equation_pattern = re.compile(
            r'(?:'
            r'[=<>≤≥≈∝∞±∓×÷∑∏∫∂∇√]|'
            r'\b\d+[\.\d]*\s*[×x]\s*10\^?\s*[-−]?\d+|'
            r'(?:sin|cos|tan|log|ln|exp|sqrt)\s*\(|'
            r'\b[A-Z]\s*=\s*|'
            r'[αβγδεζηθικλμνξπρστυφχψω]'
            r')',
            re.IGNORECASE,
        )

    def clean_pages(self, pages: list[ExtractedPage]) -> list[ExtractedPage]:
        """Clean a list of extracted pages.
        
        Args:
            pages: List of ExtractedPage objects.
        
        Returns:
            Cleaned pages with updated text.
        """
        if not pages:
            return pages

        # Detect recurring headers/footers across pages
        header_footer_patterns = set()
        if self.remove_headers_footers and len(pages) > 2:
            header_footer_patterns = self._detect_headers_footers(pages)

        cleaned: list[ExtractedPage] = []
        for page in pages:
            text = page.text
            text = self._clean_text(text, header_footer_patterns)
            if text.strip():
                cleaned.append(ExtractedPage(
                    paper_id=page.paper_id,
                    source_file=page.source_file,
                    page_number=page.page_number,
                    text=text,
                    metadata=page.metadata,
                ))

        return cleaned

    def _clean_text(self, text: str, header_footer_patterns: set[str]) -> str:
        """Apply all cleaning operations to text."""
        # Remove headers/footers
        if header_footer_patterns:
            text = self._remove_patterns(text, header_footer_patterns)

        # Fix hyphenated line breaks
        if self.fix_hyphenation:
            text = self._fix_hyphenation(text)

        # Normalize whitespace (preserving paragraph structure)
        if self.normalize_whitespace:
            text = self._normalize_whitespace(text)

        # Remove very short lines (likely artifacts)
        lines = text.split('\n')
        lines = [l for l in lines if len(l.strip()) >= self.min_line_length or l.strip() == '']
        text = '\n'.join(lines)

        return text.strip()

    def _detect_headers_footers(self, pages: list[ExtractedPage]) -> set[str]:
        """Detect repeating headers and footers across pages."""
        first_lines: list[str] = []
        last_lines: list[str] = []

        for page in pages:
            lines = [l.strip() for l in page.text.split('\n') if l.strip()]
            if lines:
                first_lines.append(lines[0])
                if len(lines) > 1:
                    last_lines.append(lines[-1])

        patterns: set[str] = set()

        # Find lines that appear in >50% of pages
        threshold = len(pages) * 0.5
        for line, count in Counter(first_lines).items():
            if count >= threshold and not self._is_scientific_content(line):
                patterns.add(line)

        for line, count in Counter(last_lines).items():
            if count >= threshold and not self._is_scientific_content(line):
                patterns.add(line)

        # Also detect standalone page numbers
        page_num_pattern = re.compile(r'^\s*\d{1,4}\s*$')
        for page in pages:
            lines = page.text.split('\n')
            for line in lines[:2] + lines[-2:]:
                if page_num_pattern.match(line.strip()):
                    patterns.add(line.strip())

        if patterns:
            logger.debug(f"  Detected {len(patterns)} header/footer patterns")

        return patterns

    def _remove_patterns(self, text: str, patterns: set[str]) -> str:
        """Remove detected header/footer patterns from text."""
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped not in patterns and not re.match(r'^\s*\d{1,4}\s*$', stripped):
                cleaned_lines.append(line)
        return '\n'.join(cleaned_lines)

    def _fix_hyphenation(self, text: str) -> str:
        """Fix words broken across lines with hyphens.
        
        Preserves legitimate hyphens in compound words and
        scientific terms.
        """
        # Fix end-of-line hyphenation: "reso-\nnance" -> "resonance"
        # But preserve: "high-frequency" (no newline break)
        text = re.sub(
            r'(\w)-\s*\n\s*(\w)',
            lambda m: m.group(1) + m.group(2) if m.group(2)[0].islower() else m.group(0),
            text,
        )
        return text

    def _normalize_whitespace(self, text: str) -> str:
        """Normalize whitespace while preserving paragraph structure."""
        # Replace multiple spaces with single space (within lines)
        lines = text.split('\n')
        normalized = []
        for line in lines:
            line = re.sub(r'[ \t]+', ' ', line)
            normalized.append(line)

        text = '\n'.join(normalized)

        # Collapse 3+ newlines into 2 (paragraph boundary)
        text = re.sub(r'\n{3,}', '\n\n', text)

        return text

    def _is_scientific_content(self, text: str) -> bool:
        """Check if text contains scientific content worth preserving."""
        if self._equation_pattern.search(text):
            return True
        if len(text) > 50:
            return True
        return False
