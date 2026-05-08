#!/usr/bin/env python3
"""Utility script for corpus statistics and diagnostics.

Usage:
    python scripts/corpus_stats.py [--config CONFIG]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from config import load_settings
from src.utils.helpers import find_all_pdfs


def main() -> None:
    settings = load_settings(base_dir=project_root)

    print("=" * 60)
    print("  MRC-RAG Corpus Statistics")
    print("=" * 60)

    # Count PDFs
    pdfs = find_all_pdfs(settings.paths.papers_dir)
    print(f"\nPDFs found: {len(pdfs)}")
    for pdf in pdfs:
        print(f"  - {pdf.name}")

    # Check extracted data
    extracted_dir = Path(settings.paths.extracted_dir)
    if extracted_dir.exists():
        extracted_files = list(extracted_dir.glob("*.json"))
        print(f"\nExtracted papers: {len(extracted_files)}")
        total_pages = 0
        for ef in extracted_files:
            with open(ef) as f:
                data = json.load(f)
                pages = len(data.get("pages", []))
                total_pages += pages
                print(f"  - {data['metadata']['title'][:60]}: {pages} pages")
        print(f"  Total pages: {total_pages}")

    # Check chunks
    processed_dir = Path(settings.paths.processed_dir)
    chunks_file = processed_dir / "all_chunks.json"
    if chunks_file.exists():
        with open(chunks_file) as f:
            chunks = json.load(f)
        print(f"\nTotal chunks: {len(chunks)}")

        # Stats
        token_counts = [c.get("token_count", 0) for c in chunks]
        if token_counts:
            print(f"  Avg tokens/chunk: {sum(token_counts)/len(token_counts):.0f}")
            print(f"  Min tokens: {min(token_counts)}")
            print(f"  Max tokens: {max(token_counts)}")

        # Papers represented
        papers = set(c["paper_title"] for c in chunks)
        print(f"  Papers represented: {len(papers)}")

    # Check embeddings
    emb_dir = Path(settings.paths.embeddings_dir)
    emb_file = emb_dir / "embeddings.npy"
    if emb_file.exists():
        import numpy as np
        emb = np.load(str(emb_file))
        print(f"\nEmbeddings: {emb.shape[0]} vectors, {emb.shape[1]} dimensions")

    # Check FAISS index
    faiss_dir = Path(settings.paths.faiss_dir)
    index_file = faiss_dir / "index.faiss"
    if index_file.exists():
        size_mb = index_file.stat().st_size / (1024 * 1024)
        print(f"\nFAISS index: {size_mb:.2f} MB")

    print()


if __name__ == "__main__":
    main()
