"""FastAPI server for the MRC-RAG chatbot."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from config import load_settings
from src.embeddings.engine import EmbeddingEngine, load_chunks_and_embeddings
from src.generation.answer_engine import AnswerEngine
from src.generation.llm_provider import create_llm_provider
from src.reranking.cross_encoder import CrossEncoderReranker
from src.retrieval.hybrid_retriever import HybridRetriever
from src.utils.logger import setup_logging

app = FastAPI(title="MRC-RAG API", version="1.0.0")

# Serve static files
static_dir = project_root / "app" / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Global engine (initialized on startup)
_engine: AnswerEngine | None = None


class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    use_reranking: bool = True


class ChatRequest(BaseModel):
    query: str


class ChatResponse(BaseModel):
    query: str
    answer: str
    citations: list[str]
    num_sources: int


class QueryResponse(BaseModel):
    query: str
    answer: str
    citations: list[str]
    num_chunks_retrieved: int


@app.on_event("startup")
def startup():
    global _engine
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
    )

    reranker = None
    if settings.reranking.enabled:
        reranker = CrossEncoderReranker(
            model_name=settings.reranking.model_name,
            batch_size=settings.reranking.batch_size,
            top_k=settings.reranking.top_k,
        )

    llm = create_llm_provider(settings.llm)

    _engine = AnswerEngine(
        retriever=retriever,
        reranker=reranker,
        llm=llm,
        retrieval_top_k=settings.retrieval.top_k,
        final_top_k=settings.retrieval.final_k,
    )


@app.post("/query", response_model=QueryResponse)
def query_endpoint(request: QueryRequest):
    if _engine is None:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    result = _engine.answer(request.query)

    return QueryResponse(
        query=result.query,
        answer=result.answer,
        citations=result.citations,
        num_chunks_retrieved=len(result.retrieved_chunks),
    )


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(request: ChatRequest):
    """Chat endpoint for the frontend chatbot."""
    if _engine is None:
        raise HTTPException(status_code=503, detail="Engine not ready. Please wait for models to load.")

    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    result = _engine.answer(query)

    return ChatResponse(
        query=result.query,
        answer=result.answer,
        citations=result.citations,
        num_sources=len(result.retrieved_chunks),
    )


@app.get("/")
def serve_frontend():
    """Serve the chatbot UI."""
    return FileResponse(str(static_dir / "index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "engine_loaded": _engine is not None}
