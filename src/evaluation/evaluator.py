"""Evaluation and debugging utilities for the RAG pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.utils.logger import get_logger
from src.utils.models import QueryResult, RetrievedChunk

logger = get_logger("evaluation")


class RetrievalDebugger:
    """Tools for inspecting and debugging retrieval quality."""

    def inspect_retrieval(self, query: str, chunks: list[RetrievedChunk]) -> str:
        """Format retrieval results for inspection.
        
        Args:
            query: Original query.
            chunks: Retrieved chunks.
        
        Returns:
            Formatted debug string.
        """
        lines = [
            f"=== Retrieval Debug ===",
            f"Query: {query}",
            f"Total chunks retrieved: {len(chunks)}",
            "",
        ]

        for i, rc in enumerate(chunks, 1):
            lines.extend([
                f"--- Chunk {i} (Rank {rc.rank}) ---",
                f"  Paper: {rc.chunk.paper_title}",
                f"  Page: {rc.chunk.page}",
                f"  Section: {rc.chunk.section}",
                f"  Score: {rc.score:.4f}",
                f"  Method: {rc.retrieval_method}",
                f"  Text preview: {rc.chunk.text[:200]}...",
                "",
            ])

        return "\n".join(lines)

    def score_distribution(self, chunks: list[RetrievedChunk]) -> dict[str, Any]:
        """Analyze score distribution of retrieved chunks.
        
        Args:
            chunks: Retrieved chunks.
        
        Returns:
            Dict with distribution statistics.
        """
        if not chunks:
            return {"count": 0}

        scores = [rc.score for rc in chunks]
        return {
            "count": len(scores),
            "min": min(scores),
            "max": max(scores),
            "mean": sum(scores) / len(scores),
            "top_score": scores[0] if scores else 0,
            "score_gap_top2": scores[0] - scores[1] if len(scores) > 1 else 0,
        }

    def paper_coverage(self, chunks: list[RetrievedChunk]) -> dict[str, int]:
        """Show which papers contribute to results.
        
        Args:
            chunks: Retrieved chunks.
        
        Returns:
            Dict mapping paper_title to chunk count.
        """
        coverage: dict[str, int] = {}
        for rc in chunks:
            title = rc.chunk.paper_title
            coverage[title] = coverage.get(title, 0) + 1
        return dict(sorted(coverage.items(), key=lambda x: x[1], reverse=True))


class QueryLogger:
    """Logs queries and results for evaluation."""

    def __init__(self, log_path: str | Path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log_query(self, result: QueryResult) -> None:
        """Log a query result to file.
        
        Args:
            result: QueryResult to log.
        """
        entry = {
            "query": result.query,
            "answer_length": len(result.answer),
            "num_citations": len(result.citations),
            "citations": result.citations,
            "chunk_scores": [
                {
                    "paper": rc.chunk.paper_title,
                    "page": rc.chunk.page,
                    "score": rc.score,
                    "method": rc.retrieval_method,
                }
                for rc in result.retrieved_chunks
            ],
            "metadata": result.metadata,
        }

        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def load_log(self) -> list[dict[str, Any]]:
        """Load all logged queries.
        
        Returns:
            List of logged query dicts.
        """
        if not self.log_path.exists():
            return []
        
        entries = []
        with open(self.log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))
        return entries


def evaluate_grounding(result: QueryResult) -> dict[str, Any]:
    """Basic evaluation of answer grounding quality.
    
    Checks:
    - Whether citations are present in the answer
    - Citation count vs retrieved chunk count
    - Answer length relative to context
    
    Args:
        result: QueryResult to evaluate.
    
    Returns:
        Evaluation metrics dict.
    """
    answer = result.answer
    
    # Check for citation patterns
    import re
    citation_pattern = re.compile(r'\[Paper:.*?(?:Page|page)\s*\d+\]')
    found_citations = citation_pattern.findall(answer)
    
    # Check for hedging language (uncertainty awareness)
    hedging_words = ["may", "might", "possibly", "unclear", "limited", "insufficient"]
    has_hedging = any(w in answer.lower() for w in hedging_words)
    
    # Check for "not enough information" response
    insufficient = "do not contain enough" in answer.lower() or "insufficient" in answer.lower()

    return {
        "citations_in_answer": len(found_citations),
        "citations_expected": len(result.citations),
        "has_hedging": has_hedging,
        "insufficient_response": insufficient,
        "answer_length": len(answer),
        "context_chunks_used": len(result.retrieved_chunks),
    }
