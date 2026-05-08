"""FAISS vector store for efficient similarity search."""

from __future__ import annotations

from pathlib import Path

import faiss
import numpy as np

from src.utils.helpers import ensure_dirs
from src.utils.logger import get_logger

logger = get_logger("vector_store")


class FAISSVectorStore:
    """FAISS-based vector store for chunk embeddings."""

    def __init__(
        self,
        dimension: int,
        index_type: str = "flat",
        metric: str = "inner_product",
        nprobe: int = 10,
    ):
        self.dimension = dimension
        self.index_type = index_type
        self.metric = metric
        self.nprobe = nprobe
        self.index: faiss.Index | None = None

    def build_index(self, embeddings: np.ndarray) -> None:
        """Build FAISS index from embeddings.
        
        Args:
            embeddings: numpy array of shape (n, dim).
        """
        n, dim = embeddings.shape
        assert dim == self.dimension, f"Dimension mismatch: {dim} vs {self.dimension}"

        embeddings = np.ascontiguousarray(embeddings, dtype=np.float32)

        if self.metric == "inner_product":
            if self.index_type == "flat":
                self.index = faiss.IndexFlatIP(dim)
            elif self.index_type == "ivf":
                nlist = min(int(np.sqrt(n)), n // 4, 256)
                nlist = max(nlist, 1)
                quantizer = faiss.IndexFlatIP(dim)
                self.index = faiss.IndexIVFFlat(quantizer, dim, nlist, faiss.METRIC_INNER_PRODUCT)
                self.index.train(embeddings)
                self.index.nprobe = self.nprobe
            elif self.index_type == "hnsw":
                self.index = faiss.IndexHNSWFlat(dim, 32, faiss.METRIC_INNER_PRODUCT)
        else:
            if self.index_type == "flat":
                self.index = faiss.IndexFlatL2(dim)
            elif self.index_type == "ivf":
                nlist = min(int(np.sqrt(n)), n // 4, 256)
                nlist = max(nlist, 1)
                quantizer = faiss.IndexFlatL2(dim)
                self.index = faiss.IndexIVFFlat(quantizer, dim, nlist)
                self.index.train(embeddings)
                self.index.nprobe = self.nprobe
            elif self.index_type == "hnsw":
                self.index = faiss.IndexHNSWFlat(dim, 32)

        self.index.add(embeddings)
        logger.info(f"Built {self.index_type} index with {self.index.ntotal} vectors (dim={dim})")

    def search(self, query_embedding: np.ndarray, top_k: int = 20) -> tuple[np.ndarray, np.ndarray]:
        """Search for similar vectors.
        
        Args:
            query_embedding: Query vector of shape (dim,).
            top_k: Number of results to return.
        
        Returns:
            Tuple of (scores, indices) arrays.
        """
        if self.index is None:
            raise RuntimeError("Index not built. Call build_index first.")

        query = np.ascontiguousarray(query_embedding.reshape(1, -1), dtype=np.float32)
        top_k = min(top_k, self.index.ntotal)
        scores, indices = self.index.search(query, top_k)
        return scores[0], indices[0]

    def save(self, path: str | Path) -> None:
        """Save index to disk."""
        if self.index is None:
            raise RuntimeError("No index to save.")
        path = Path(path)
        ensure_dirs(path.parent)
        faiss.write_index(self.index, str(path))
        logger.info(f"Saved FAISS index to {path}")

    def load(self, path: str | Path) -> None:
        """Load index from disk."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Index not found: {path}")
        self.index = faiss.read_index(str(path))
        self.dimension = self.index.d
        logger.info(f"Loaded FAISS index from {path} ({self.index.ntotal} vectors)")
