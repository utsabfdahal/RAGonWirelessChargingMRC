"""Embedding generation using sentence-transformers.

Supports batch processing, caching, and progress tracking
with BAAI/bge-large-en-v1.5.
"""

from __future__ import annotations

import json
import os
import pickle
from pathlib import Path
from typing import Any

import numpy as np

# Prevent segfaults from tokenizers fork parallelism
os.environ["TOKENIZERS_PARALLELISM"] = "false"

from src.utils.helpers import ensure_dirs
from src.utils.logger import get_logger
from src.utils.models import TextChunk

logger = get_logger("embeddings")


class EmbeddingEngine:
    """Generates and caches embeddings for text chunks."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-large-en-v1.5",
        batch_size: int = 32,
        normalize: bool = True,
        device: str = "cpu",
        cache_dir: str | None = None,
        prefix: str = "Represent this sentence for searching relevant passages: ",
        show_progress: bool = True,
    ):
        self.model_name = model_name
        self.batch_size = batch_size
        self.normalize = normalize
        self.device = device
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.prefix = prefix
        self.show_progress = show_progress
        self._model = None

    @property
    def model(self):
        """Lazy-load the embedding model."""
        if self._model is None:
            logger.info(f"Loading embedding model: {self.model_name}")
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device=self.device)
            logger.info(f"Model loaded on {self.device}")
        return self._model

    def embed_chunks(self, chunks: list[TextChunk]) -> np.ndarray:
        """Generate embeddings for all chunks.
        
        Args:
            chunks: List of TextChunk objects.
        
        Returns:
            numpy array of shape (n_chunks, embedding_dim).
        """
        # Check cache first
        if self.cache_dir:
            cached = self._load_cache(chunks)
            if cached is not None:
                return cached

        texts = [self.prefix + chunk.text for chunk in chunks]
        logger.info(f"Generating embeddings for {len(texts)} chunks...")

        embeddings = self.model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=self.normalize,
            show_progress_bar=self.show_progress,
            convert_to_numpy=True,
        )

        embeddings = np.array(embeddings, dtype=np.float32)
        logger.info(f"Embeddings shape: {embeddings.shape}")

        # Cache
        if self.cache_dir:
            self._save_cache(chunks, embeddings)

        return embeddings

    def embed_query(self, query: str) -> np.ndarray:
        """Generate embedding for a single query.
        
        Args:
            query: Query string.
        
        Returns:
            numpy array of shape (embedding_dim,).
        """
        text = self.prefix + query
        embedding = self.model.encode(
            [text],
            normalize_embeddings=self.normalize,
            convert_to_numpy=True,
        )
        return np.array(embedding[0], dtype=np.float32)

    def _cache_key(self, chunks: list[TextChunk]) -> str:
        """Generate a cache key based on chunk content."""
        import hashlib
        content = "|".join(c.chunk_id for c in chunks)
        return hashlib.md5(content.encode()).hexdigest()

    def _load_cache(self, chunks: list[TextChunk]) -> np.ndarray | None:
        """Load cached embeddings if available and valid."""
        if not self.cache_dir:
            return None
        cache_file = self.cache_dir / f"embeddings_{self._cache_key(chunks)}.npy"
        if cache_file.exists():
            logger.info("Loading cached embeddings...")
            embeddings = np.load(str(cache_file))
            if embeddings.shape[0] == len(chunks):
                return embeddings
            logger.warning("Cache size mismatch, regenerating")
        return None

    def _save_cache(self, chunks: list[TextChunk], embeddings: np.ndarray) -> None:
        """Save embeddings to cache."""
        if not self.cache_dir:
            return
        ensure_dirs(self.cache_dir)
        cache_file = self.cache_dir / f"embeddings_{self._cache_key(chunks)}.npy"
        np.save(str(cache_file), embeddings)
        logger.info(f"Cached embeddings to {cache_file}")


def save_chunks_and_embeddings(
    chunks: list[TextChunk],
    embeddings: np.ndarray,
    output_dir: str | Path,
) -> None:
    """Save chunks metadata and embeddings to disk.
    
    Args:
        chunks: List of TextChunk objects.
        embeddings: numpy array of embeddings.
        output_dir: Directory to save files.
    """
    output_dir = Path(output_dir)
    ensure_dirs(output_dir)

    # Save chunk metadata as JSON
    chunks_data = [chunk.to_dict() for chunk in chunks]
    with open(output_dir / "chunks.json", "w", encoding="utf-8") as f:
        json.dump(chunks_data, f, indent=2, ensure_ascii=False)

    # Save embeddings
    np.save(str(output_dir / "embeddings.npy"), embeddings)

    logger.info(f"Saved {len(chunks)} chunks and embeddings to {output_dir}")


def load_chunks_and_embeddings(
    input_dir: str | Path,
) -> tuple[list[TextChunk], np.ndarray]:
    """Load chunks and embeddings from disk.
    
    Args:
        input_dir: Directory with saved chunks.json and embeddings.npy.
    
    Returns:
        Tuple of (chunks, embeddings).
    """
    input_dir = Path(input_dir)

    with open(input_dir / "chunks.json", "r", encoding="utf-8") as f:
        chunks_data = json.load(f)
    chunks = [TextChunk.from_dict(d) for d in chunks_data]

    embeddings = np.load(str(input_dir / "embeddings.npy"))

    logger.info(f"Loaded {len(chunks)} chunks and embeddings from {input_dir}")
    return chunks, embeddings
