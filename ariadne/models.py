"""Core data models shared by scanning, detection, analysis, and export."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class Confidence(str, Enum):
    """How strongly a claim is backed by evidence in the project."""

    KNOWN = "known"          # Explicit marker (e.g. package.json, manage.py).
    INFERRED = "inferred"    # Matches a widely used naming convention.
    UNKNOWN = "unknown"      # No reliable evidence; do not pretend to know.


class DetectionCategory(str, Enum):
    LANGUAGE = "language"
    FRAMEWORK = "framework"
    PROJECT_TYPE = "project_type"
    TOOLING = "tooling"


@dataclass(frozen=True, slots=True)
class Detection:
    """A language, framework, project type, or tool recognized from evidence."""

    name: str
    category: DetectionCategory
    description: str
    confidence: Confidence = Confidence.KNOWN
    evidence: tuple[str, ...] = ()
    detector: str = ""


@dataclass(slots=True)
class FileNode:
    """A file discovered during a scan. ``path`` is relative to the scan root."""

    name: str
    path: str
    size: int = 0
    extension: str = ""
    is_symlink: bool = False

    @property
    def kind(self) -> str:
        return "file"


@dataclass(slots=True)
class DirectoryNode:
    """A directory discovered during a scan. ``path`` is relative to the root ('' for root)."""

    name: str
    path: str
    children: list[DirectoryNode | FileNode] = field(default_factory=list)
    depth: int = 0
    is_symlink: bool = False

    @property
    def kind(self) -> str:
        return "directory"

    @property
    def directories(self) -> list[DirectoryNode]:
        return [c for c in self.children if isinstance(c, DirectoryNode)]

    @property
    def files(self) -> list[FileNode]:
        return [c for c in self.children if isinstance(c, FileNode)]


Node = DirectoryNode | FileNode


@dataclass(slots=True)
class ScanResult:
    """Everything discovered by a single scan, plus metadata about skipped items."""

    root: Path
    tree: DirectoryNode
    files: list[FileNode] = field(default_factory=list)
    directories: list[DirectoryNode] = field(default_factory=list)
    total_bytes: int = 0
    ignored_dirs: list[str] = field(default_factory=list)
    ignored_files: list[str] = field(default_factory=list)
    gitignore_active: bool = False
    max_depth_reached: bool = False
    max_files_reached: bool = False
    symlinks_skipped: int = 0
    unreadable_paths: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def directory_count(self) -> int:
        return len(self.directories)

    def walk(self) -> list[Node]:
        """Return every node in depth-first order, including the root."""
        nodes: list[Node] = []

        def visit(node: Node) -> None:
            nodes.append(node)
            if isinstance(node, DirectoryNode):
                for child in node.children:
                    visit(child)

        visit(self.tree)
        return nodes


@dataclass(frozen=True, slots=True)
class Explanation:
    """A claim about the purpose of a file or directory, with its evidence."""

    path: str
    title: str
    purpose: str
    confidence: Confidence = Confidence.UNKNOWN
    reason: str = ""
    category: str = ""


@dataclass(slots=True)
class DependencyEdge:
    """A static dependency between two modules or directories."""

    source: str
    target: str
    kind: str  # "import", "include", "require", etc.


@dataclass(slots=True)
class ProjectReport:
    """The complete, serializable result of analyzing a project."""

    root: str
    stats: dict[str, int | float | str]
    detections: list[Detection]
    entry_points: list[Explanation]
    patterns: list[Explanation]
    directory_guide: list[Explanation]
    notable_files: list[Explanation]
    unknowns: list[str]
    dependencies: list[DependencyEdge]
    diagrams: dict[str, str] = field(default_factory=dict)
    caveats: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        """Convert to plain JSON-serializable data."""
        return {
            "root": self.root,
            "stats": self.stats,
            "detections": [
                {
                    "name": d.name,
                    "category": d.category.value,
                    "description": d.description,
                    "confidence": d.confidence.value,
                    "evidence": list(d.evidence),
                    "detector": d.detector,
                }
                for d in self.detections
            ],
            "entry_points": [_explanation_to_dict(e) for e in self.entry_points],
            "patterns": [_explanation_to_dict(e) for e in self.patterns],
            "directory_guide": [_explanation_to_dict(e) for e in self.directory_guide],
            "notable_files": [_explanation_to_dict(e) for e in self.notable_files],
            "unknowns": list(self.unknowns),
            "dependencies": [
                {"source": e.source, "target": e.target, "kind": e.kind}
                for e in self.dependencies
            ],
            "diagrams": dict(self.diagrams),
            "caveats": list(self.caveats),
        }


def _explanation_to_dict(e: Explanation) -> dict[str, str]:
    return {
        "path": e.path,
        "title": e.title,
        "purpose": e.purpose,
        "confidence": e.confidence.value,
        "reason": e.reason,
        "category": e.category,
    }
