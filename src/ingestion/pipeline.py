"""Full ingestion pipeline: parse, clean, chunk, embed, index."""

from __future__ import annotations

import json
from pathlib import Path

from config import load_settings, Settings
from src.chunking.scientific_chunker import chunk_all_papers
from src.embeddings.engine import EmbeddingEngine, save_chunks_and_embeddings
from src.parsing.cleaner import TextCleaner
from src.parsing.pdf_parser import extract_all_papers
from src.retrieval.vector_store import FAISSVectorStore
from src.utils.helpers import ensure_dirs
from src.utils.logger import get_logger, setup_logging

logger = get_logger("ingestion")


class IngestionPipeline:
    """Full ingestion pipeline from PDFs to FAISS index."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def run(self, force: bool = False) -> None:
        """Run the full ingestion pipeline.
        
        Args:
            force: If True, reprocess even if output exists.
        """
        logger.info("=" * 60)
        logger.info("Starting MRC-RAG Ingestion Pipeline")
        logger.info("=" * 60)

        # Step 1: Extract text from PDFs
        logger.info("\n[1/5] Extracting text from PDFs...")
        papers_data = extract_all_papers(
            papers_dir=self.settings.paths.papers_dir,
            output_dir=self.settings.paths.extracted_dir,
            min_text_length=self.settings.parsing.min_text_length,
        )

        if not papers_data:
            logger.error("No papers extracted. Check the papers directory.")
            return

        # Step 2: Clean text
        logger.info("\n[2/5] Cleaning extracted text...")
        cleaner = TextCleaner(
            fix_hyphenation=self.settings.cleaning.fix_hyphenation,
            remove_headers_footers=self.settings.cleaning.remove_headers_footers,
            normalize_whitespace=self.settings.cleaning.normalize_whitespace,
            min_line_length=self.settings.cleaning.min_line_length,
        )

        cleaned_data = []
        for metadata, pages in papers_data:
            cleaned_pages = cleaner.clean_pages(pages)
            cleaned_data.append((metadata, cleaned_pages))
            logger.info(f"  {metadata.title}: {len(pages)} -> {len(cleaned_pages)} pages")

        # Step 3: Chunk text
        logger.info("\n[3/5] Chunking text...")
        all_chunks = chunk_all_papers(cleaned_data, self.settings.chunking)

        if not all_chunks:
            logger.error("No chunks created. Check extraction quality.")
            return

        # Save processed chunks
        ensure_dirs(self.settings.paths.processed_dir)
        chunks_data = [c.to_dict() for c in all_chunks]
        with open(Path(self.settings.paths.processed_dir) / "all_chunks.json", "w", encoding="utf-8") as f:
            json.dump(chunks_data, f, indent=2, ensure_ascii=False)
        logger.info(f"  Saved {len(all_chunks)} chunks")

        # Step 4: Generate embeddings
        logger.info("\n[4/5] Generating embeddings...")
        embedding_engine = EmbeddingEngine(
            model_name=self.settings.embeddings.model_name,
            batch_size=self.settings.embeddings.batch_size,
            normalize=self.settings.embeddings.normalize,
            device=self.settings.embeddings.device,
            cache_dir=self.settings.paths.embeddings_dir,
            prefix=self.settings.embeddings.prefix,
            show_progress=self.settings.embeddings.show_progress,
        )

        embeddings = embedding_engine.embed_chunks(all_chunks)

        # Save chunks and embeddings
        save_chunks_and_embeddings(
            all_chunks, embeddings, self.settings.paths.embeddings_dir,
        )

        # Step 5: Build FAISS index
        logger.info("\n[5/5] Building FAISS index...")
        vector_store = FAISSVectorStore(
            dimension=embeddings.shape[1],
            index_type=self.settings.vector_store.index_type,
            metric=self.settings.vector_store.metric,
        )
        vector_store.build_index(embeddings)

        index_path = Path(self.settings.paths.faiss_dir) / "index.faiss"
        vector_store.save(index_path)

        logger.info("\n" + "=" * 60)
        logger.info("Ingestion pipeline complete!")
        logger.info(f"  Papers processed: {len(papers_data)}")
        logger.info(f"  Total chunks: {len(all_chunks)}")
        logger.info(f"  Embedding dimensions: {embeddings.shape[1]}")
        logger.info(f"  Index saved to: {index_path}")
        logger.info("=" * 60)
