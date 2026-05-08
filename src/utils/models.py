"""Common data models for the MRC-RAG system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExtractedPage:
    """Raw text extracted from a single PDF page."""
    paper_id: str
    source_file: str
    page_number: int
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PaperMetadata:
    """Metadata for a single paper."""
    paper_id: str
    title: str
    authors: str
    year: str
    source_file: str
    total_pages: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TextChunk:
    """A semantically coherent chunk of text with full metadata."""
    chunk_id: str
    paper_id: str
    paper_title: str
    authors: str
    year: str
    page: int
    section: str
    source_file: str
    text: str
    token_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "paper_id": self.paper_id,
            "paper_title": self.paper_title,
            "authors": self.authors,
            "year": self.year,
            "page": self.page,
            "section": self.section,
            "source_file": self.source_file,
            "text": self.text,
            "token_count": self.token_count,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TextChunk":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class RetrievedChunk:
    """A chunk returned from retrieval with relevance score."""
    chunk: TextChunk
    score: float
    rank: int
    retrieval_method: str = "semantic"

    def format_citation(self) -> str:
        """Format a citation string for this chunk."""
        return f"[Paper: {self.chunk.paper_title}, Page {self.chunk.page}]"


@dataclass
class QueryResult:
    """Complete result for a user query."""
    query: str
    answer: str
    retrieved_chunks: list[RetrievedChunk]
    citations: list[str]
    metadata: dict[str, Any] = field(default_factory=dict)
