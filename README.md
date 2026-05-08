# MRC-RAG: Scientific Research Assistant

A local-first Retrieval-Augmented Generation system specialized for **Magnetic Resonance Coupling (MRC)** and **Wireless Power Transfer (WPT)** research papers.

This is a research-grade scientific retrieval and grounded-answering system — not a generic chatbot.

---

## Architecture

```
project/
├── Papers/              # PDF corpus (24 papers)
├── data/
│   ├── extracted/       # Raw JSON per paper
│   ├── processed/       # Cleaned chunks
│   ├── embeddings/      # Vectors + chunk metadata
│   └── faiss/           # FAISS index
├── src/
│   ├── parsing/         # PDF extraction & cleaning
│   ├── chunking/        # Scientific text chunking
│   ├── embeddings/      # BGE-large embedding engine
│   ├── retrieval/       # FAISS + BM25 hybrid retriever
│   ├── reranking/       # Cross-encoder reranker
│   ├── generation/      # LLM abstraction layer
│   ├── prompting/       # Grounded prompt templates
│   ├── evaluation/      # Debugging & metrics
│   ├── utils/           # Models, helpers, logging
│   └── api/             # FastAPI server
├── config/              # YAML settings
├── tests/               # Unit tests
├── app/                 # Streamlit UI
├── scripts/             # Utility scripts
├── ingest.py            # Ingestion CLI
├── query.py             # Query CLI
└── build_index.py       # Index rebuild CLI
```

## Pipeline

```
PDF Corpus → Extract → Clean → Chunk → Embed → FAISS Index
                                                    ↓
User Query → Embed Query → Semantic Search ─┐
                         → BM25 Search ─────┤
                                            ↓
                                     Hybrid Fusion (RRF)
                                            ↓
                                     Cross-Encoder Rerank
                                            ↓
                                     Top-K Chunks + Grounded Prompt
                                            ↓
                                     LLM → Cited Answer
```

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Place PDFs

Ensure papers are in `Papers/` (already present — 24 PDFs).

### 3. Configure

Edit `config/settings.yaml`:

- Set `llm.provider` to `"openai"`, `"ollama"`, or `"vllm"`
- Set `llm.model` and API keys as needed
- For OpenAI: set `OPENAI_API_KEY` environment variable

### 4. Ingest papers

```bash
python ingest.py
```

This runs the full pipeline: extract → clean → chunk → embed → index.

Takes ~5-10 minutes on first run (downloads embedding model ~1.3 GB).

### 5. Query

**Interactive CLI:**
```bash
python query.py
```

**Single query:**
```bash
python query.py -q "What frequencies are commonly used in MRC systems?"
```

**Debug mode:**
```bash
python query.py -v
```

**Retrieve chunks only (no LLM):**
```bash
python query.py --retrieve-only -q "impedance matching"
```

### 6. Web UI (optional)

```bash
streamlit run app/ui.py
```

### 7. API (optional)

```bash
uvicorn src.api.server:app --host 0.0.0.0 --port 8000
```

## Configuration

All settings in `config/settings.yaml`:

| Section | Key Settings |
|---------|-------------|
| `embeddings` | Model: `BAAI/bge-large-en-v1.5`, batch size, device |
| `chunking` | Target 400-800 tokens, 100 token overlap, semantic strategy |
| `retrieval` | Hybrid (semantic 0.7 + BM25 0.3), RRF fusion, top-20 |
| `reranking` | `cross-encoder/ms-marco-MiniLM-L-6-v2`, top-5 final |
| `llm` | Provider: openai/ollama/vllm, temperature: 0.1 |

## Key Design Decisions

**Grounding**: The system ONLY answers from retrieved context. If insufficient information exists, it says so explicitly.

**Citations**: Every claim must cite `[Paper: <Title>, Page <N>]`.

**Hybrid Retrieval**: Combines dense (FAISS) and sparse (BM25) retrieval with Reciprocal Rank Fusion for both semantic and keyword coverage.

**Cross-Encoder Reranking**: After initial retrieval, a cross-encoder reranks candidates for higher precision on technical content.

**Scientific Chunking**: Section-aware chunking that preserves equations, paragraph boundaries, and scientific notation.

## Example Queries

```
What frequencies are commonly used in MRC systems?
Which papers discuss impedance matching?
How does coupling coefficient affect efficiency?
What coil geometries are compared?
Which papers mention 6.78 MHz resonance?
Summarize approaches to misalignment compensation.
Compare efficiency metrics across papers.
What are the main challenges in wireless power transfer?
```

## CLI Commands Reference

| Command | Description |
|---------|-------------|
| `python ingest.py` | Full ingestion pipeline |
| `python ingest.py --force` | Force reprocessing |
| `python ingest.py --verbose` | Debug output |
| `python build_index.py` | Rebuild FAISS index only |
| `python query.py` | Interactive query mode |
| `python query.py -q "..."` | Single query |
| `python query.py -v` | With debug info |
| `python query.py --retrieve-only -q "..."` | Show chunks, no LLM |
| `python scripts/corpus_stats.py` | Corpus diagnostics |

## Testing

```bash
pytest tests/ -v
```

## LLM Provider Setup

### OpenAI
```bash
export OPENAI_API_KEY="sk-..."
# config: provider: "openai", model: "gpt-4o-mini"
```

### Ollama (local)
```bash
ollama pull llama3.1
# config: provider: "ollama", model: "llama3.1"
```

### vLLM
```bash
# Start vLLM server first
# config: provider: "vllm", model: "meta-llama/..."
```

## Extensibility

The architecture supports future extensions:

- **Equation-aware retrieval**: Chunker preserves equation context
- **Multimodal retrieval**: Parser can be extended for figure extraction
- **Knowledge graphs**: Chunk metadata enables entity linking
- **Literature review**: Answer engine supports multi-paper synthesis
- **Contradiction analysis**: Prompt template flags conflicting findings

## Tech Stack

| Component | Library |
|-----------|---------|
| PDF Parsing | PyMuPDF (fitz) |
| Embeddings | sentence-transformers / BAAI/bge-large-en-v1.5 |
| Vector DB | FAISS |
| Keyword Search | BM25 (custom implementation) |
| Reranking | cross-encoder/ms-marco-MiniLM-L-6-v2 |
| LLM | OpenAI / Ollama / vLLM |
| Config | PyYAML |
| UI | Streamlit |
| API | FastAPI |
