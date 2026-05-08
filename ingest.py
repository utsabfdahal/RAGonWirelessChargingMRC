#!/usr/bin/env python3
"""Ingest papers: extract, clean, chunk, embed, and build FAISS index.

Usage:
    python ingest.py [--config CONFIG] [--force] [--verbose]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Must be set before any tokenizers import to prevent segfaults
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

# Ensure project root is on sys.path
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

from config import load_settings
from src.ingestion.pipeline import IngestionPipeline
from src.utils.logger import setup_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest research papers into the RAG system.")
    parser.add_argument("--config", type=str, default=None, help="Path to config YAML file")
    parser.add_argument("--force", action="store_true", help="Force reprocessing")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    settings = load_settings(config_path=args.config, base_dir=project_root)

    level = "DEBUG" if args.verbose else settings.logging.level
    setup_logging(level=level, log_file=settings.logging.file, fmt=settings.logging.format)

    pipeline = IngestionPipeline(settings)
    pipeline.run(force=args.force)


if __name__ == "__main__":
    main()
