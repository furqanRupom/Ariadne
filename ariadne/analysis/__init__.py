"""Structure, pattern, and relationship analysis."""

from __future__ import annotations

from ariadne.analysis.patterns import detect_patterns
from ariadne.analysis.relationships import analyze_dependencies
from ariadne.analysis.structure import (
    directory_stats,
    find_entry_points,
    human_size,
    render_tree,
    resolve_target,
    summarize,
    top_level_directories,
)

__all__ = [
    "analyze_dependencies",
    "detect_patterns",
    "directory_stats",
    "find_entry_points",
    "human_size",
    "render_tree",
    "resolve_target",
    "summarize",
    "top_level_directories",
]
