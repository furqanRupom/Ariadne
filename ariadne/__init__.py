"""Ariadne — local, private orientation for unfamiliar codebases.

Ariadne inspects a project's file and directory structure, recognizes familiar
conventions, and produces explanations and Mermaid diagrams. It never executes
code from the analyzed project, never uploads anything, and never uses an LLM.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
