"""Hybrid retrieval pipeline combining semantic search with BM25."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from src.embeddings.engine import EmbeddingEngine, load_chunks_and_embeddings
from src.retrieval.bm25 import BM25
from src.retrieval.vector_store import FAISSVectorStore
from src.utils.logger import get_logger
from src.utils.models import RetrievedChunk, TextChunk

logger = get_logger("retrieval")


class HybridRetriever:
    """Hybrid retrieval combining FAISS semantic search with BM25.
    
    Supports:
    - Pure semantic retrieval
    - Pure BM25 retrieval
    - Hybrid fusion (RRF or weighted)
    """

    def __init__(
        self,
        chunks: list[TextChunk],
        embeddings: np.ndarray,
        embedding_engine: EmbeddingEngine,
        top_k: int = 20,
        use_bm25: bool = True,
        semantic_weight: float = 0.7,
        bm25_weight: float = 0.3,
        fusion_method: str = "rrf",
        rrf_k: int = 60,
        index_type: str = "flat",
        metric: str = "inner_product",
    ):
        self.chunks = chunks
        self.embedding_engine = embedding_engine
        self.top_k = top_k
        self.use_bm25 = use_bm25
        self.semantic_weight = semantic_weight
        self.bm25_weight = bm25_weight
        self.fusion_method = fusion_method
        self.rrf_k = rrf_k

        # Build FAISS index
        dim = embeddings.shape[1]
        self.vector_store = FAISSVectorStore(
            dimension=dim, index_type=index_type, metric=metric,
        )
        self.vector_store.build_index(embeddings)

        # Build BM25 index
        self.bm25: BM25 | None = None
        if use_bm25:
            self.bm25 = BM25()
            self.bm25.fit(chunks)

    def retrieve(self, query: str, top_k: int | None = None) -> list[RetrievedChunk]:
        """Retrieve relevant chunks for a query.
        
        Args:
            query: User query string.
            top_k: Override default top_k.
        
        Returns:
            List of RetrievedChunk objects sorted by relevance.
        """
        top_k = top_k or self.top_k

        # Semantic retrieval
        query_embedding = self.embedding_engine.embed_query(query)
        sem_scores, sem_indices = self.vector_store.search(query_embedding, top_k=top_k)

        semantic_results: list[tuple[int, float]] = [
            (int(idx), float(score))
            for idx, score in zip(sem_indices, sem_scores)
            if idx >= 0
        ]

        if not self.use_bm25 or self.bm25 is None:
            return self._to_retrieved_chunks(semantic_results, "semantic")

        # BM25 retrieval
        bm25_results = self.bm25.search(query, top_k=top_k)

        # Fuse results
        if self.fusion_method == "rrf":
            fused = self._reciprocal_rank_fusion(semantic_results, bm25_results)
        else:
            fused = self._weighted_fusion(semantic_results, bm25_results)

        return self._to_retrieved_chunks(fused[:top_k], "hybrid")

    def _reciprocal_rank_fusion(
        self,
        semantic_results: list[tuple[int, float]],
        bm25_results: list[tuple[int, float]],
    ) -> list[tuple[int, float]]:
        """Combine results using Reciprocal Rank Fusion (RRF)."""
        scores: dict[int, float] = {}

        for rank, (idx, _score) in enumerate(semantic_results):
            rrf_score = self.semantic_weight / (self.rrf_k + rank + 1)
            scores[idx] = scores.get(idx, 0) + rrf_score

        for rank, (idx, _score) in enumerate(bm25_results):
            rrf_score = self.bm25_weight / (self.rrf_k + rank + 1)
            scores[idx] = scores.get(idx, 0) + rrf_score

        sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_results

    def _weighted_fusion(
        self,
        semantic_results: list[tuple[int, float]],
        bm25_results: list[tuple[int, float]],
    ) -> list[tuple[int, float]]:
        """Combine results using weighted score fusion."""
        scores: dict[int, float] = {}

        # Normalize semantic scores
        if semantic_results:
            max_sem = max(s for _, s in semantic_results) or 1.0
            for idx, score in semantic_results:
                scores[idx] = scores.get(idx, 0) + self.semantic_weight * (score / max_sem)

        # Normalize BM25 scores
        if bm25_results:
            max_bm25 = max(s for _, s in bm25_results) or 1.0
            for idx, score in bm25_results:
                scores[idx] = scores.get(idx, 0) + self.bm25_weight * (score / max_bm25)

        sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_results

    def _to_retrieved_chunks(
        self,
        results: list[tuple[int, float]],
        method: str,
    ) -> list[RetrievedChunk]:
        """Convert index-score pairs to RetrievedChunk objects."""
        retrieved: list[RetrievedChunk] = []
        for rank, (idx, score) in enumerate(results):
            if 0 <= idx < len(self.chunks):
                retrieved.append(RetrievedChunk(
                    chunk=self.chunks[idx],
                    score=score,
                    rank=rank + 1,
                    retrieval_method=method,
                ))
        return retrieved

    def save_index(self, path: str | Path) -> None:
        """Save FAISS index to disk."""
        self.vector_store.save(path)

    def load_index(self, path: str | Path) -> None:
        """Load FAISS index from disk."""
        self.vector_store.load(path)
