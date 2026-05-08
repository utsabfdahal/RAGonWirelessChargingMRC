"""PDF parsing module using PyMuPDF (fitz).

Handles scientific PDFs with multi-column layouts, equations,
unicode, and complex formatting.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from src.utils.helpers import generate_paper_id, ensure_dirs
from src.utils.logger import get_logger
from src.utils.models import ExtractedPage, PaperMetadata

logger = get_logger("parsing")


class PDFParser:
    """Robust scientific PDF text extractor."""

    def __init__(self, min_text_length: int = 50, preserve_equations: bool = True):
        self.min_text_length = min_text_length
        self.preserve_equations = preserve_equations

    def extract_paper(self, pdf_path: str | Path) -> tuple[PaperMetadata, list[ExtractedPage]]:
        """Extract all text from a PDF with metadata.
        
        Args:
            pdf_path: Path to PDF file.
        
        Returns:
            Tuple of (paper metadata, list of extracted pages).
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        paper_id = generate_paper_id(pdf_path)
        logger.info(f"Parsing: {pdf_path.name} (ID: {paper_id})")

        doc = fitz.open(str(pdf_path))
        pages: list[ExtractedPage] = []

        # Extract metadata from PDF
        pdf_meta = doc.metadata or {}
        title = self._extract_title(doc, pdf_meta, pdf_path)
        authors = pdf_meta.get("author", "Unknown")
        year = self._extract_year(pdf_meta, pdf_path)

        total_pages = len(doc)

        for page_num in range(total_pages):
            page = doc[page_num]
            text = self._extract_page_text(page)

            if len(text.strip()) < self.min_text_length:
                logger.debug(f"  Skipping page {page_num + 1}: insufficient text")
                continue

            pages.append(ExtractedPage(
                paper_id=paper_id,
                source_file=str(pdf_path),
                page_number=page_num + 1,
                text=text,
                metadata={"width": page.rect.width, "height": page.rect.height},
            ))

        doc.close()

        metadata = PaperMetadata(
            paper_id=paper_id,
            title=title,
            authors=authors,
            year=year,
            source_file=str(pdf_path),
            total_pages=total_pages,
        )

        logger.info(f"  Extracted {len(pages)} pages from '{title}'")
        return metadata, pages

    def _extract_page_text(self, page: fitz.Page) -> str:
        """Extract text from a single page handling multi-column layouts.
        
        Uses PyMuPDF's text extraction with layout preservation,
        falling back to raw text if needed.
        """
        # Try "blocks" extraction for better structure handling
        blocks = page.get_text("blocks", sort=True)
        
        if not blocks:
            # Fallback to simple text
            return page.get_text("text")

        # Sort blocks by vertical position first, then horizontal
        # This handles multi-column layouts better
        sorted_blocks = sorted(blocks, key=lambda b: (round(b[1] / 20) * 20, b[0]))

        text_parts: list[str] = []
        for block in sorted_blocks:
            # block format: (x0, y0, x1, y1, text, block_no, block_type)
            if block[6] == 0:  # text block
                block_text = block[4].strip()
                if block_text:
                    text_parts.append(block_text)

        return "\n\n".join(text_parts)

    def _extract_title(self, doc: fitz.Document, pdf_meta: dict, pdf_path: Path) -> str:
        """Extract paper title from metadata or first page."""
        # Try PDF metadata first
        title = pdf_meta.get("title", "").strip()
        if title and len(title) > 5 and title.lower() != "untitled":
            return title

        # Try extracting from filename
        stem = pdf_path.stem
        # Remove leading number prefix like "01_" or "G02_"
        import re
        cleaned = re.sub(r'^(?:\d+|G\d+)[_\s]+', '', stem)
        cleaned = cleaned.replace('_', ' ')
        if cleaned:
            return cleaned

        # Fallback: first significant text on first page
        if len(doc) > 0:
            first_page = doc[0]
            blocks = first_page.get_text("blocks", sort=True)
            for block in sorted(blocks, key=lambda b: b[1]):
                if block[6] == 0:
                    text = block[4].strip()
                    if len(text) > 10 and not text.startswith("http"):
                        return text[:200]

        return stem

    def _extract_year(self, pdf_meta: dict, pdf_path: Path) -> str:
        """Extract publication year from metadata or filename."""
        import re
        
        # Try PDF metadata
        creation_date = pdf_meta.get("creationDate", "")
        if creation_date:
            year_match = re.search(r'20[0-2]\d|19\d{2}', creation_date)
            if year_match:
                return year_match.group()

        # Try filename
        year_match = re.search(r'(20[0-2]\d|19\d{2})', pdf_path.stem)
        if year_match:
            return year_match.group(1)

        return "Unknown"


def extract_all_papers(
    papers_dir: str | Path,
    output_dir: str | Path,
    min_text_length: int = 50,
) -> list[tuple[PaperMetadata, list[ExtractedPage]]]:
    """Extract text from all PDFs in a directory.
    
    Args:
        papers_dir: Directory containing PDFs (searched recursively).
        output_dir: Directory to save extracted text.
        min_text_length: Minimum chars per page.
    
    Returns:
        List of (metadata, pages) tuples.
    """
    from src.utils.helpers import find_all_pdfs
    
    papers_dir = Path(papers_dir)
    output_dir = Path(output_dir)
    ensure_dirs(output_dir)

    pdfs = find_all_pdfs(papers_dir)
    if not pdfs:
        logger.warning(f"No PDFs found in {papers_dir}")
        return []

    logger.info(f"Found {len(pdfs)} PDFs in {papers_dir}")
    parser = PDFParser(min_text_length=min_text_length)
    results: list[tuple[PaperMetadata, list[ExtractedPage]]] = []

    for pdf_path in pdfs:
        try:
            metadata, pages = parser.extract_paper(pdf_path)
            results.append((metadata, pages))

            # Save raw extracted text
            paper_output = output_dir / f"{metadata.paper_id}.json"
            save_data = {
                "metadata": {
                    "paper_id": metadata.paper_id,
                    "title": metadata.title,
                    "authors": metadata.authors,
                    "year": metadata.year,
                    "source_file": metadata.source_file,
                    "total_pages": metadata.total_pages,
                },
                "pages": [
                    {
                        "page_number": p.page_number,
                        "text": p.text,
                    }
                    for p in pages
                ],
            }
            with open(paper_output, "w", encoding="utf-8") as f:
                json.dump(save_data, f, indent=2, ensure_ascii=False)

        except Exception as e:
            logger.error(f"Failed to parse {pdf_path}: {e}")
            continue

    logger.info(f"Successfully extracted {len(results)}/{len(pdfs)} papers")
    return results
