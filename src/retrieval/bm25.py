"""BM25 keyword-based retrieval for hybrid search."""

from __future__ import annotations

import math
import re
from collections import Counter

from src.utils.logger import get_logger
from src.utils.models import TextChunk

logger = get_logger("bm25")


class BM25:
    """BM25 (Okapi) keyword retrieval for scientific text.
    
    Implements BM25 scoring without external dependencies
    for maximum portability.
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_freqs: dict[str, int] = {}
        self.doc_lengths: list[int] = []
        self.avg_doc_length: float = 0.0
        self.n_docs: int = 0
        self.doc_term_freqs: list[dict[str, int]] = []
        self._tokenized_docs: list[list[str]] = []

    def fit(self, chunks: list[TextChunk]) -> None:
        """Build BM25 index from chunks.
        
        Args:
            chunks: List of TextChunk objects.
        """
        self.n_docs = len(chunks)
        self.doc_freqs = {}
        self.doc_lengths = []
        self.doc_term_freqs = []

        for chunk in chunks:
            tokens = self._tokenize(chunk.text)
            self._tokenized_docs.append(tokens)
            self.doc_lengths.append(len(tokens))

            term_freqs = Counter(tokens)
            self.doc_term_freqs.append(dict(term_freqs))

            for term in set(tokens):
                self.doc_freqs[term] = self.doc_freqs.get(term, 0) + 1

        self.avg_doc_length = sum(self.doc_lengths) / max(self.n_docs, 1)
        logger.info(f"BM25 index built: {self.n_docs} docs, {len(self.doc_freqs)} terms")

    def search(self, query: str, top_k: int = 20) -> list[tuple[int, float]]:
        """Search for relevant chunks using BM25.
        
        Args:
            query: Query string.
            top_k: Number of results.
        
        Returns:
            List of (chunk_index, score) tuples sorted by score descending.
        """
        query_tokens = self._tokenize(query)
        scores: list[float] = [0.0] * self.n_docs

        for token in query_tokens:
            if token not in self.doc_freqs:
                continue

            df = self.doc_freqs[token]
            idf = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)

            for doc_idx in range(self.n_docs):
                tf = self.doc_term_freqs[doc_idx].get(token, 0)
                if tf == 0:
                    continue
                doc_len = self.doc_lengths[doc_idx]
                tf_norm = (tf * (self.k1 + 1)) / (
                    tf + self.k1 * (1 - self.b + self.b * doc_len / self.avg_doc_length)
                )
                scores[doc_idx] += idf * tf_norm

        # Get top-k
        indexed_scores = [(i, s) for i, s in enumerate(scores) if s > 0]
        indexed_scores.sort(key=lambda x: x[1], reverse=True)
        return indexed_scores[:top_k]

    def _tokenize(self, text: str) -> list[str]:
        """Simple whitespace + punctuation tokenization with lowercasing."""
        text = text.lower()
        # Keep alphanumeric, dots (for decimals), hyphens (for compounds)
        tokens = re.findall(r'\b[a-z0-9][a-z0-9\.\-]*[a-z0-9]\b|\b[a-z0-9]\b', text)
        return tokens
