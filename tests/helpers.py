"""Shared helpers for building temporary sample projects in tests."""

from __future__ import annotations

from pathlib import Path


def make_project(root: Path, files: dict[str, str]) -> Path:
    """Create ``files`` (relative path -> text content) under ``root``."""
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root
