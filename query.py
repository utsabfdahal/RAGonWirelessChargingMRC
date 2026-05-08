#!/usr/bin/env python3
"""Query the MRC-RAG system interactively.

Usage:
    python query.py [--config CONFIG] [--verbose] [--no-rerank]
    python query.py --query "What frequencies are used in MRC systems?"
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

from config import load_settings
from src.embeddings.engine import EmbeddingEngine, load_chunks_and_embeddings
from src.evaluation.evaluator import RetrievalDebugger, QueryLogger, evaluate_grounding
from src.generation.answer_engine import AnswerEngine
from src.generation.llm_provider import create_llm_provider
from src.reranking.cross_encoder import CrossEncoderReranker
from src.retrieval.hybrid_retriever import HybridRetriever
from src.utils.logger import setup_logging, get_logger


def build_engine(settings, verbose: bool = False, use_reranker: bool = True) -> AnswerEngine:
    """Build the complete answer engine from settings."""
    logger = get_logger("query")

    # Load chunks and embeddings
    chunks, embeddings = load_chunks_and_embeddings(settings.paths.embeddings_dir)
    logger.info(f"Loaded {len(chunks)} chunks")

    # Create embedding engine (for query embedding)
    embedding_engine = EmbeddingEngine(
        model_name=settings.embeddings.model_name,
        batch_size=settings.embeddings.batch_size,
        normalize=settings.embeddings.normalize,
        device=settings.embeddings.device,
        prefix=settings.embeddings.prefix,
        show_progress=False,
    )

    # Build retriever
    retriever = HybridRetriever(
        chunks=chunks,
        embeddings=embeddings,
        embedding_engine=embedding_engine,
        top_k=settings.retrieval.top_k,
        use_bm25=settings.retrieval.use_bm25,
        semantic_weight=settings.retrieval.semantic_weight,
        bm25_weight=settings.retrieval.bm25_weight,
        fusion_method=settings.retrieval.hybrid_fusion,
        rrf_k=settings.retrieval.rrf_k,
        index_type=settings.vector_store.index_type,
        metric=settings.vector_store.metric,
    )

    # Build reranker
    reranker = None
    if use_reranker and settings.reranking.enabled:
        reranker = CrossEncoderReranker(
            model_name=settings.reranking.model_name,
            batch_size=settings.reranking.batch_size,
            top_k=settings.reranking.top_k,
        )

    # Build LLM
    llm = create_llm_provider(settings.llm)

    return AnswerEngine(
        retriever=retriever,
        reranker=reranker,
        llm=llm,
        retrieval_top_k=settings.retrieval.top_k,
        final_top_k=settings.retrieval.final_k,
    )


def run_interactive(engine: AnswerEngine, settings, verbose: bool = False) -> None:
    """Run interactive query loop."""
    debugger = RetrievalDebugger()
    query_logger = QueryLogger("logs/queries.jsonl")

    print("\n" + "=" * 60)
    print("  MRC-RAG: Scientific Research Assistant")
    print("  Magnetic Resonance Coupling / Wireless Power Transfer")
    print("=" * 60)
    print("\nType your question and press Enter.")
    print("Commands: /debug, /chunks, /quit\n")

    while True:
        try:
            query = input("Question: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not query:
            continue

        if query.lower() in ("/quit", "/exit", "quit", "exit"):
            print("Goodbye.")
            break

        if query.lower() == "/debug":
            verbose = not verbose
            print(f"Debug mode: {'ON' if verbose else 'OFF'}")
            continue

        if query.startswith("/chunks "):
            # Show raw retrieved chunks
            q = query[8:].strip()
            if q:
                chunks = engine.retrieve_only(q)
                print(debugger.inspect_retrieval(q, chunks))
            continue

        try:
            result = engine.answer(query)

            print("\n" + "-" * 60)
            print(result.answer)
            print("-" * 60)

            if verbose:
                print("\n--- Retrieved Chunks ---")
                print(debugger.inspect_retrieval(query, result.retrieved_chunks))
                print("\n--- Grounding Evaluation ---")
                eval_result = evaluate_grounding(result)
                for k, v in eval_result.items():
                    print(f"  {k}: {v}")

            # Log query
            if settings.evaluation.log_queries:
                query_logger.log_query(result)

            print()

        except Exception as e:
            print(f"\nError: {e}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Query the MRC-RAG system.")
    parser.add_argument("--config", type=str, default=None, help="Config YAML path")
    parser.add_argument("--query", "-q", type=str, default=None, help="Single query")
    parser.add_argument("--verbose", "-v", action="store_true", help="Debug output")
    parser.add_argument("--no-rerank", action="store_true", help="Disable reranking")
    parser.add_argument("--retrieve-only", action="store_true", help="Only retrieve, no LLM")
    args = parser.parse_args()

    settings = load_settings(config_path=args.config, base_dir=project_root)
    level = "DEBUG" if args.verbose else settings.logging.level
    setup_logging(level=level, log_file=settings.logging.file, fmt=settings.logging.format)

    engine = build_engine(settings, verbose=args.verbose, use_reranker=not args.no_rerank)

    if args.query:
        if args.retrieve_only:
            debugger = RetrievalDebugger()
            chunks = engine.retrieve_only(args.query)
            print(debugger.inspect_retrieval(args.query, chunks))
        else:
            result = engine.answer(args.query)
            print(result.answer)
            if args.verbose:
                debugger = RetrievalDebugger()
                print("\n" + debugger.inspect_retrieval(args.query, result.retrieved_chunks))
    else:
        run_interactive(engine, settings, verbose=args.verbose)


if __name__ == "__main__":
    main()
