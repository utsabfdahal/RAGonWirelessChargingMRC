"""Cross-encoder reranking for improving retrieval precision."""

from __future__ import annotations

from src.utils.logger import get_logger
from src.utils.models import RetrievedChunk

logger = get_logger("reranking")


class CrossEncoderReranker:
    """Reranks retrieved chunks using a cross-encoder model.
    
    Cross-encoders jointly encode query-document pairs for
    more accurate relevance scoring than bi-encoder retrieval.
    """

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        batch_size: int = 16,
        top_k: int = 5,
    ):
        self.model_name = model_name
        self.batch_size = batch_size
        self.top_k = top_k
        self._model = None

    @property
    def model(self):
        """Lazy-load the cross-encoder model."""
        if self._model is None:
            logger.info(f"Loading reranker: {self.model_name}")
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name)
            logger.info("Reranker loaded")
        return self._model

    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """Rerank retrieved chunks by cross-encoder relevance.
        
        Args:
            query: Original query.
            chunks: Retrieved chunks to rerank.
            top_k: Number of top results to return.
        
        Returns:
            Reranked list of RetrievedChunk objects.
        """
        if not chunks:
            return []

        top_k = top_k or self.top_k

        # Prepare query-document pairs
        pairs = [(query, chunk.chunk.text) for chunk in chunks]

        # Score all pairs
        scores = self.model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )

        # Update scores and sort
        for chunk, score in zip(chunks, scores):
            chunk.score = float(score)
            chunk.retrieval_method = f"{chunk.retrieval_method}+reranked"

        reranked = sorted(chunks, key=lambda c: c.score, reverse=True)

        # Update ranks
        for i, chunk in enumerate(reranked):
            chunk.rank = i + 1

        logger.debug(f"Reranked {len(chunks)} chunks, returning top {top_k}")
        return reranked[:top_k]
