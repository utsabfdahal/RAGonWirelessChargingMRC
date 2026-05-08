"""Utility helpers for the MRC-RAG system."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path


def generate_paper_id(filepath: str | Path) -> str:
    """Generate a stable paper ID from filename."""
    name = Path(filepath).stem
    # Use prefix number if present, otherwise hash
    match = re.match(r"^(\d+|G\d+)", name)
    if match:
        return match.group(1)
    return hashlib.md5(name.encode()).hexdigest()[:8]


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars per token for English)."""
    return len(text) // 4


def find_all_pdfs(directory: str | Path) -> list[Path]:
    """Recursively find all PDF files in a directory."""
    directory = Path(directory)
    if not directory.exists():
        return []
    return sorted(directory.rglob("*.pdf"))


def ensure_dirs(*dirs: str | Path) -> None:
    """Create directories if they don't exist."""
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)


def safe_filename(name: str) -> str:
    """Convert a string to a safe filename."""
    name = re.sub(r'[^\w\s\-.]', '', name)
    name = re.sub(r'\s+', '_', name)
    return name[:200]
