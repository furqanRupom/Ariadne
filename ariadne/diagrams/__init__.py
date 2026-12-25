"""Mermaid diagram generation from static project analysis."""

from __future__ import annotations

from ariadne.diagrams.mermaid import (
    architecture_diagram,
    escape_label,
    flow_diagram,
    generate_all_diagrams,
    relationships_diagram,
    structure_diagram,
)

__all__ = [
    "architecture_diagram",
    "escape_label",
    "flow_diagram",
    "generate_all_diagrams",
    "relationships_diagram",
    "structure_diagram",
]
