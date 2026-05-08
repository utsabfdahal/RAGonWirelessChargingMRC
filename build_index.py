#!/usr/bin/env python3
"""Build/rebuild the FAISS index from existing chunks and embeddings.

Usage:
    python build_index.py [--config CONFIG] [--verbose]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

from config import load_settings
from src.embeddings.engine import load_chunks_and_embeddings
from src.retrieval.vector_store import FAISSVectorStore
from src.utils.logger import setup_logging, get_logger


def main() -> None:
    parser = argparse.ArgumentParser(description="Build FAISS index from embeddings.")
    parser.add_argument("--config", type=str, default=None, help="Config YAML path")
    parser.add_argument("--verbose", "-v", action="store_true", help="Debug output")
    args = parser.parse_args()

    settings = load_settings(config_path=args.config, base_dir=project_root)
    level = "DEBUG" if args.verbose else settings.logging.level
    setup_logging(level=level, log_file=settings.logging.file, fmt=settings.logging.format)

    logger = get_logger("build_index")

    # Load existing embeddings
    chunks, embeddings = load_chunks_and_embeddings(settings.paths.embeddings_dir)
    logger.info(f"Loaded {len(chunks)} chunks with {embeddings.shape[1]}-dim embeddings")

    # Build index
    vector_store = FAISSVectorStore(
        dimension=embeddings.shape[1],
        index_type=settings.vector_store.index_type,
        metric=settings.vector_store.metric,
        nprobe=settings.vector_store.nprobe,
    )
    vector_store.build_index(embeddings)

    # Save index
    index_path = Path(settings.paths.faiss_dir) / "index.faiss"
    vector_store.save(index_path)
    logger.info(f"Index saved to {index_path}")


if __name__ == "__main__":
    main()
