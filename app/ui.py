#!/usr/bin/env python3
"""Minimal Streamlit UI for MRC-RAG system.

Usage:
    streamlit run app/ui.py
"""

from __future__ import annotations

import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import streamlit as st

from config import load_settings
from src.embeddings.engine import EmbeddingEngine, load_chunks_and_embeddings
from src.evaluation.evaluator import RetrievalDebugger, evaluate_grounding
from src.generation.answer_engine import AnswerEngine
from src.generation.llm_provider import create_llm_provider
from src.reranking.cross_encoder import CrossEncoderReranker
from src.retrieval.hybrid_retriever import HybridRetriever
from src.utils.logger import setup_logging


@st.cache_resource
def load_engine():
    """Load and cache the answer engine."""
    settings = load_settings(base_dir=project_root)
    setup_logging(level=settings.logging.level)

    chunks, embeddings = load_chunks_and_embeddings(settings.paths.embeddings_dir)

    embedding_engine = EmbeddingEngine(
        model_name=settings.embeddings.model_name,
        batch_size=settings.embeddings.batch_size,
        normalize=settings.embeddings.normalize,
        device=settings.embeddings.device,
        prefix=settings.embeddings.prefix,
        show_progress=False,
    )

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

    reranker = None
    if settings.reranking.enabled:
        reranker = CrossEncoderReranker(
            model_name=settings.reranking.model_name,
            batch_size=settings.reranking.batch_size,
            top_k=settings.reranking.top_k,
        )

    llm = create_llm_provider(settings.llm)

    engine = AnswerEngine(
        retriever=retriever,
        reranker=reranker,
        llm=llm,
        retrieval_top_k=settings.retrieval.top_k,
        final_top_k=settings.retrieval.final_k,
    )

    return engine, settings


def main():
    st.set_page_config(
        page_title="MRC-RAG Research Assistant",
        page_icon="🔬",
        layout="wide",
    )

    st.title("MRC-RAG: Research Assistant")
    st.caption("Magnetic Resonance Coupling / Wireless Power Transfer")

    engine, settings = load_engine()

    # Sidebar
    with st.sidebar:
        st.header("Settings")
        show_debug = st.checkbox("Show retrieval debug", value=False)
        show_eval = st.checkbox("Show grounding evaluation", value=False)

        st.markdown("---")
        st.header("Example Queries")
        examples = [
            "What frequencies are commonly used in MRC systems?",
            "Which papers discuss impedance matching?",
            "How does coupling coefficient affect efficiency?",
            "What coil geometries are compared?",
            "Summarize approaches to misalignment compensation.",
        ]
        for ex in examples:
            if st.button(ex, key=ex):
                st.session_state["query_input"] = ex

    # Query input
    query = st.text_input(
        "Enter your research question:",
        value=st.session_state.get("query_input", ""),
        key="query_box",
    )

    if query:
        with st.spinner("Searching papers and generating answer..."):
            result = engine.answer(query)

        st.markdown("### Answer")
        st.markdown(result.answer)

        st.markdown("### Citations")
        for citation in result.citations:
            st.markdown(f"- {citation}")

        if show_debug:
            st.markdown("### Retrieved Chunks")
            debugger = RetrievalDebugger()
            for i, rc in enumerate(result.retrieved_chunks, 1):
                with st.expander(
                    f"Chunk {i}: {rc.chunk.paper_title} (p.{rc.chunk.page}, score: {rc.score:.4f})"
                ):
                    st.text(rc.chunk.text)
                    st.json({
                        "section": rc.chunk.section,
                        "method": rc.retrieval_method,
                        "tokens": rc.chunk.token_count,
                    })

        if show_eval:
            st.markdown("### Grounding Evaluation")
            eval_result = evaluate_grounding(result)
            st.json(eval_result)


if __name__ == "__main__":
    main()
