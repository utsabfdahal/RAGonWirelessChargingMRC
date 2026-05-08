"""Logging configuration for MRC-RAG system."""

from __future__ import annotations

import logging
import sys
from pathlib import Path


_configured = False


def setup_logging(level: str = "INFO", log_file: str | None = None, fmt: str | None = None) -> None:
    """Configure logging for the entire application.
    
    Args:
        level: Logging level string (DEBUG, INFO, WARNING, ERROR).
        log_file: Optional path to log file.
        fmt: Log message format string.
    """
    global _configured
    if _configured:
        return
    
    if fmt is None:
        fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    
    root_logger = logging.getLogger("mrc_rag")
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(getattr(logging, level.upper(), logging.INFO))
    console.setFormatter(logging.Formatter(fmt))
    root_logger.addHandler(console)
    
    # File handler
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(fmt))
        root_logger.addHandler(file_handler)
    
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Get a named logger under the mrc_rag namespace."""
    return logging.getLogger(f"mrc_rag.{name}")
