"""Context and base types for project detectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter, defaultdict
from pathlib import Path

from ariadne.models import Detection, DetectionCategory, FileNode, ScanResult
from ariadne.safety import safe_read_text


class ProjectContext:
    """Fast, read-only queries over a :class:`ScanResult`.

    Detectors receive a context rather than raw paths so lookups stay fast on
    large repositories and file reads are bounded and confined to the scan root.
    """

    def __init__(self, result: ScanResult) -> None:
        self.result = result
        self.root: Path = result.root
        self.files: list[FileNode] = result.files
        self.file_paths: frozenset[str] = frozenset(f.path for f in result.files)
        self.dir_paths: frozenset[str] = frozenset(d.path for d in result.directories)
        self._by_name: dict[str, list[FileNode]] = defaultdict(list)
        self._by_ext: dict[str, list[FileNode]] = defaultdict(list)
        self._by_dir_name: dict[str, list[str]] = defaultdict(list)
        self._lowercase_paths: dict[str, str] = {}
        for f in result.files:
            self._by_name[f.name].append(f)
            self._by_ext[f.extension].append(f)
            self._lowercase_paths[f.path.lower()] = f.path
        for d in result.directories:
            self._by_dir_name[d.name].append(d.path)
            self._lowercase_paths[d.path.lower()] = d.path

    def resolve(self, rel_path: str) -> str | None:
        """Return the canonical relative path for ``rel_path`` if it exists (case-insensitive)."""
        return self._lowercase_paths.get(rel_path.strip("/").lower())

    def has_file(self, rel_path: str) -> bool:
        return rel_path.strip("/").lower() in self._lowercase_paths and (
            self.resolve(rel_path) in self.file_paths
        )

    def has_dir(self, rel_path: str) -> bool:
        return self.resolve(rel_path) in self.dir_paths

    def files_named(self, name: str) -> list[FileNode]:
        return self._by_name.get(name, [])

    def files_with_ext(self, extension: str) -> list[FileNode]:
        return self._by_ext.get(extension.lower(), [])

    def dirs_named(self, name: str) -> list[str]:
        return self._by_dir_name.get(name, [])

    def files_under(self, directory: str) -> list[FileNode]:
        prefix = directory.strip("/") + "/"
        return [f for f in self.files if f.path.startswith(prefix)]

    def read_text(self, rel_path: str) -> str | None:
        """Safely read a small text file inside the scan root, or return None."""
        canonical = self.resolve(rel_path)
        if canonical is None or canonical not in self.file_paths:
            return None
        target = (self.root / canonical).resolve()
        if not target.is_relative_to(self.root):
            return None
        return safe_read_text(target)

    def extension_counts(self) -> Counter[str]:
        return Counter(f.extension for f in self.files if f.extension)


class Detector(ABC):
    """Base class for object-oriented detectors."""

    name: str
    category: DetectionCategory

    @abstractmethod
    def detect(self, ctx: ProjectContext) -> Detection | None:
        """Return a Detection if this detector finds evidence in ``ctx``."""

    def detect_many(self, ctx: ProjectContext) -> list[Detection]:
        """Return all detections produced by this detector (override to emit several)."""
        found = self.detect(ctx)
        return [found] if found is not None else []
