"""Answer generation engine combining retrieval and LLM."""

from __future__ import annotations

from typing import Any

from src.generation.llm_provider import LLMProvider
from src.prompting.templates import build_prompt
from src.reranking.cross_encoder import CrossEncoderReranker
from src.retrieval.hybrid_retriever import HybridRetriever
from src.utils.logger import get_logger
from src.utils.models import QueryResult, RetrievedChunk

logger = get_logger("answer_engine")


class AnswerEngine:
    """Grounded scientific answer generation engine.
    
    Pipeline:
    1. Retrieve relevant chunks
    2. Rerank for precision
    3. Build grounded prompt
    4. Generate answer with citations
    """

    def __init__(
        self,
        retriever: HybridRetriever,
        reranker: CrossEncoderReranker | None,
        llm: LLMProvider,
        retrieval_top_k: int = 20,
        final_top_k: int = 5,
    ):
        self.retriever = retriever
        self.reranker = reranker
        self.llm = llm
        self.retrieval_top_k = retrieval_top_k
        self.final_top_k = final_top_k

    def answer(self, query: str, **kwargs: Any) -> QueryResult:
        """Generate a grounded answer for a query.
        
        Args:
            query: User question.
        
        Returns:
            QueryResult with answer, chunks, and citations.
        """
        logger.info(f"Processing query: {query[:100]}...")

        # Step 1: Retrieve
        retrieved = self.retriever.retrieve(query, top_k=self.retrieval_top_k)
        logger.info(f"Retrieved {len(retrieved)} chunks")

        # Step 2: Rerank
        if self.reranker and retrieved:
            reranked = self.reranker.rerank(query, retrieved, top_k=self.final_top_k)
            logger.info(f"Reranked to {len(reranked)} chunks")
        else:
            reranked = retrieved[:self.final_top_k]

        # Step 3: Build prompt
        messages = build_prompt(query, reranked)

        # Step 4: Generate answer
        answer_text = self.llm.generate(messages, **kwargs)

        # Extract citations
        citations = [rc.format_citation() for rc in reranked]

        return QueryResult(
            query=query,
            answer=answer_text,
            retrieved_chunks=reranked,
            citations=citations,
            metadata={
                "total_retrieved": len(retrieved),
                "total_reranked": len(reranked),
            },
        )

    def retrieve_only(self, query: str, top_k: int | None = None) -> list[RetrievedChunk]:
        """Retrieve chunks without generating an answer (for debugging).
        
        Args:
            query: User question.
            top_k: Number of chunks to return.
        
        Returns:
            List of retrieved chunks.
        """
        retrieved = self.retriever.retrieve(query, top_k=self.retrieval_top_k)
        if self.reranker and retrieved:
            return self.reranker.rerank(query, retrieved, top_k=top_k or self.final_top_k)
        return retrieved[:top_k or self.final_top_k]
