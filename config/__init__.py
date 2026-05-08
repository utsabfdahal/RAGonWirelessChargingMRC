"""Configuration management for MRC-RAG system."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def _load_dotenv(base_dir: Path) -> None:
    """Load .env file from project root into os.environ."""
    env_file = base_dir / ".env"
    if not env_file.exists():
        return
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if value and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            os.environ.setdefault(key, value)


@dataclass
class PathsConfig:
    papers_dir: str = "Papers"
    data_dir: str = "data"
    extracted_dir: str = "data/extracted"
    processed_dir: str = "data/processed"
    embeddings_dir: str = "data/embeddings"
    faiss_dir: str = "data/faiss"

    def resolve(self, base: Path) -> "PathsConfig":
        """Resolve all paths relative to base directory."""
        for fld in self.__dataclass_fields__:
            setattr(self, fld, str(base / getattr(self, fld)))
        return self


@dataclass
class ParsingConfig:
    ocr_fallback: bool = False
    extract_images: bool = False
    preserve_equations: bool = True
    min_text_length: int = 50


@dataclass
class CleaningConfig:
    fix_hyphenation: bool = True
    remove_headers_footers: bool = True
    normalize_whitespace: bool = True
    preserve_scientific_notation: bool = True
    preserve_greek_symbols: bool = True
    min_line_length: int = 3


@dataclass
class ChunkingConfig:
    strategy: str = "semantic"
    target_tokens: int = 600
    min_tokens: int = 200
    max_tokens: int = 800
    overlap_tokens: int = 100
    respect_paragraphs: bool = True
    respect_sections: bool = True
    preserve_equations: bool = True


@dataclass
class EmbeddingsConfig:
    model_name: str = "BAAI/bge-large-en-v1.5"
    batch_size: int = 32
    normalize: bool = True
    cache_embeddings: bool = True
    show_progress: bool = True
    device: str = "cpu"
    prefix: str = "Represent this sentence for searching relevant passages: "


@dataclass
class VectorStoreConfig:
    index_type: str = "flat"
    nprobe: int = 10
    ef_search: int = 64
    metric: str = "inner_product"


@dataclass
class RetrievalConfig:
    top_k: int = 20
    final_k: int = 5
    use_bm25: bool = True
    bm25_weight: float = 0.3
    semantic_weight: float = 0.7
    hybrid_fusion: str = "rrf"
    rrf_k: int = 60


@dataclass
class RerankingConfig:
    enabled: bool = True
    model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    batch_size: int = 16
    top_k: int = 5


@dataclass
class OpenAIConfig:
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"


@dataclass
class OllamaConfig:
    base_url: str = "http://localhost:11434"
    model: str = "llama3.1"


@dataclass
class VLLMConfig:
    base_url: str = "http://localhost:8000/v1"
    model: str = "meta-llama/Meta-Llama-3-8B-Instruct"


@dataclass
class LLMConfig:
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.1
    max_tokens: int = 2048
    openai: OpenAIConfig = field(default_factory=OpenAIConfig)
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    vllm: VLLMConfig = field(default_factory=VLLMConfig)


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: str = "logs/mrc_rag.log"
    format: str = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


@dataclass
class EvaluationConfig:
    debug_retrieval: bool = True
    show_scores: bool = True
    log_queries: bool = True


@dataclass
class Settings:
    paths: PathsConfig = field(default_factory=PathsConfig)
    parsing: ParsingConfig = field(default_factory=ParsingConfig)
    cleaning: CleaningConfig = field(default_factory=CleaningConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    embeddings: EmbeddingsConfig = field(default_factory=EmbeddingsConfig)
    vector_store: VectorStoreConfig = field(default_factory=VectorStoreConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    reranking: RerankingConfig = field(default_factory=RerankingConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    evaluation: EvaluationConfig = field(default_factory=EvaluationConfig)


def _merge_dict(target: dict, source: dict) -> dict:
    """Deep merge source into target."""
    for key, value in source.items():
        if key in target and isinstance(target[key], dict) and isinstance(value, dict):
            _merge_dict(target[key], value)
        else:
            target[key] = value
    return target


def _dict_to_dataclass(cls: type, data: dict[str, Any]) -> Any:
    """Recursively convert a dict to a nested dataclass."""
    if not hasattr(cls, "__dataclass_fields__"):
        return data
    
    field_values = {}
    for fname, finfo in cls.__dataclass_fields__.items():
        if fname in data:
            val = data[fname]
            if isinstance(val, dict) and hasattr(finfo.type, "__dataclass_fields__"):
                field_values[fname] = _dict_to_dataclass(finfo.type, val)
            else:
                field_values[fname] = val
    return cls(**field_values)


def load_settings(
    config_path: str | Path | None = None,
    base_dir: str | Path | None = None,
) -> Settings:
    """Load settings from YAML config file with defaults.
    
    Args:
        config_path: Path to YAML config. Defaults to config/settings.yaml.
        base_dir: Project base directory. Defaults to current working directory.
    
    Returns:
        Fully resolved Settings object.
    """
    if base_dir is None:
        base_dir = Path.cwd()
    else:
        base_dir = Path(base_dir)
    
    # Load .env before reading config
    _load_dotenv(base_dir)
    
    if config_path is None:
        config_path = base_dir / "config" / "settings.yaml"
    else:
        config_path = Path(config_path)
    
    settings_dict: dict[str, Any] = {}
    if config_path.exists():
        with open(config_path, "r") as f:
            loaded = yaml.safe_load(f)
            if loaded:
                settings_dict = loaded
    
    # Handle nested dataclass construction
    settings = Settings()
    
    if "paths" in settings_dict:
        settings.paths = _dict_to_dataclass(PathsConfig, settings_dict["paths"])
    if "parsing" in settings_dict:
        settings.parsing = _dict_to_dataclass(ParsingConfig, settings_dict["parsing"])
    if "cleaning" in settings_dict:
        settings.cleaning = _dict_to_dataclass(CleaningConfig, settings_dict["cleaning"])
    if "chunking" in settings_dict:
        settings.chunking = _dict_to_dataclass(ChunkingConfig, settings_dict["chunking"])
    if "embeddings" in settings_dict:
        settings.embeddings = _dict_to_dataclass(EmbeddingsConfig, settings_dict["embeddings"])
    if "vector_store" in settings_dict:
        settings.vector_store = _dict_to_dataclass(VectorStoreConfig, settings_dict["vector_store"])
    if "retrieval" in settings_dict:
        settings.retrieval = _dict_to_dataclass(RetrievalConfig, settings_dict["retrieval"])
    if "reranking" in settings_dict:
        settings.reranking = _dict_to_dataclass(RerankingConfig, settings_dict["reranking"])
    if "llm" in settings_dict:
        llm_dict = settings_dict["llm"]
        llm = LLMConfig()
        for k, v in llm_dict.items():
            if k == "openai" and isinstance(v, dict):
                llm.openai = _dict_to_dataclass(OpenAIConfig, v)
            elif k == "ollama" and isinstance(v, dict):
                llm.ollama = _dict_to_dataclass(OllamaConfig, v)
            elif k == "vllm" and isinstance(v, dict):
                llm.vllm = _dict_to_dataclass(VLLMConfig, v)
            elif hasattr(llm, k):
                setattr(llm, k, v)
        settings.llm = llm
    if "logging" in settings_dict:
        settings.logging = _dict_to_dataclass(LoggingConfig, settings_dict["logging"])
    if "evaluation" in settings_dict:
        settings.evaluation = _dict_to_dataclass(EvaluationConfig, settings_dict["evaluation"])
    
    # Override from environment variables
    # Lightning AI key takes priority, falls back to OPENAI_API_KEY
    env_key = os.environ.get("LIGHTNING_API_KEY", "") or os.environ.get("OPENAI_API_KEY", "")
    if env_key:
        settings.llm.openai.api_key = env_key
    
    # Resolve paths
    settings.paths.resolve(base_dir)
    
    return settings
