"""Tests for core components of the MRC-RAG system."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure project root on path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from config import load_settings, Settings, PathsConfig
from src.utils.helpers import generate_paper_id, estimate_tokens, safe_filename
from src.utils.models import TextChunk, RetrievedChunk


# ---- Config tests ----

class TestConfig:
    def test_default_settings(self):
        settings = Settings()
        assert settings.embeddings.model_name == "BAAI/bge-large-en-v1.5"
        assert settings.chunking.target_tokens == 600
        assert settings.retrieval.top_k == 20

    def test_load_settings_from_yaml(self, tmp_path):
        config = tmp_path / "config" / "settings.yaml"
        config.parent.mkdir(parents=True)
        config.write_text("chunking:\n  target_tokens: 500\n")
        settings = load_settings(config_path=config, base_dir=tmp_path)
        assert settings.chunking.target_tokens == 500

    def test_paths_resolve(self, tmp_path):
        pc = PathsConfig()
        pc.resolve(tmp_path)
        assert str(tmp_path) in pc.papers_dir


# ---- Helpers tests ----

class TestHelpers:
    def test_generate_paper_id_numbered(self):
        assert generate_paper_id("Papers/01_some_paper.pdf") == "01"
        assert generate_paper_id("Papers/G02_paper.pdf") == "G02"

    def test_generate_paper_id_unnumbered(self):
        pid = generate_paper_id("Papers/some_random_paper.pdf")
        assert len(pid) == 8

    def test_estimate_tokens(self):
        text = "a" * 400
        assert estimate_tokens(text) == 100

    def test_safe_filename(self):
        assert safe_filename("Hello World!@#") == "Hello_World"


# ---- Models tests ----

class TestModels:
    def test_text_chunk_roundtrip(self):
        chunk = TextChunk(
            chunk_id="test_001",
            paper_id="01",
            paper_title="Test Paper",
            authors="Author A",
            year="2024",
            page=3,
            section="Introduction",
            source_file="test.pdf",
            text="This is a test.",
            token_count=4,
        )
        d = chunk.to_dict()
        restored = TextChunk.from_dict(d)
        assert restored.chunk_id == chunk.chunk_id
        assert restored.text == chunk.text
        assert restored.page == chunk.page

    def test_retrieved_chunk_citation(self):
        chunk = TextChunk(
            chunk_id="test_001",
            paper_id="01",
            paper_title="Efficient WPT",
            authors="Author",
            year="2024",
            page=5,
            section="Intro",
            source_file="test.pdf",
            text="Test",
        )
        rc = RetrievedChunk(chunk=chunk, score=0.95, rank=1)
        citation = rc.format_citation()
        assert "Efficient WPT" in citation
        assert "Page 5" in citation


# ---- Cleaning tests ----

class TestCleaning:
    def test_hyphenation_fix(self):
        from src.parsing.cleaner import TextCleaner
        cleaner = TextCleaner()
        text = "reso-\nnance"
        result = cleaner._fix_hyphenation(text)
        assert "resonance" in result

    def test_whitespace_normalization(self):
        from src.parsing.cleaner import TextCleaner
        cleaner = TextCleaner()
        text = "hello   world\n\n\n\ntest"
        result = cleaner._normalize_whitespace(text)
        assert "hello world" in result
        assert "\n\n\n\n" not in result


# ---- Chunking tests ----

class TestChunking:
    def test_chunk_small_text(self):
        from src.chunking.scientific_chunker import ScientificChunker
        from src.utils.models import ExtractedPage, PaperMetadata

        chunker = ScientificChunker(target_tokens=100, min_tokens=10, max_tokens=200)
        metadata = PaperMetadata(
            paper_id="test",
            title="Test Paper",
            authors="Author",
            year="2024",
            source_file="test.pdf",
            total_pages=1,
        )
        pages = [ExtractedPage(
            paper_id="test",
            source_file="test.pdf",
            page_number=1,
            text="Introduction\n\nThis is a test paper about wireless power transfer. " * 5,
        )]
        chunks = chunker.chunk_paper(metadata, pages)
        assert len(chunks) > 0
        for chunk in chunks:
            assert chunk.paper_id == "test"
            assert chunk.paper_title == "Test Paper"


# ---- BM25 tests ----

class TestBM25:
    def test_bm25_basic_search(self):
        from src.retrieval.bm25 import BM25
        from src.utils.models import TextChunk

        chunks = [
            TextChunk(chunk_id=f"c{i}", paper_id="1", paper_title="P",
                      authors="A", year="2024", page=1, section="s",
                      source_file="f.pdf", text=text)
            for i, text in enumerate([
                "Wireless power transfer using magnetic resonance coupling at 6.78 MHz",
                "Solar energy harvesting with photovoltaic panels for sustainable power",
                "Impedance matching network design for resonant wireless systems",
            ])
        ]

        bm25 = BM25()
        bm25.fit(chunks)
        results = bm25.search("magnetic resonance coupling", top_k=3)

        assert len(results) > 0
        # First result should be the MRC-related chunk
        assert results[0][0] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
