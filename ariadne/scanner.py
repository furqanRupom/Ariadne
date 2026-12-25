"""Recursive, safe directory scanning with sensible defaults and .gitignore support."""

from __future__ import annotations

import fnmatch
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ariadne.gitignore import GitIgnoreMatcher
from ariadne.models import DirectoryNode, FileNode, ScanResult
from ariadne.safety import extension_of

DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "bower_components",
        "venv",
        ".venv",
        "env",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".coverage",
        "htmlcov",
        "coverage",
        "build",
        "dist",
        "out",
        "_build",
        "target",
        ".next",
        ".nuxt",
        ".svelte-kit",
        ".angular",
        ".cache",
        ".parcel-cache",
        ".turbo",
        ".gradle",
        ".eggs",
        "*.egg-info",
        ".terraform",
        ".stack-work",
        "Pods",
        "deps",
        "_deps",
        "vendor",
        ".idea",
        ".vscode",
    }
)

DEFAULT_IGNORE_FILES: frozenset[str] = frozenset(
    {
        ".DS_Store",
        "Thumbs.db",
        "*.pyc",
        "*.pyo",
        "*.pyd",
        "*.so",
        "*.dylib",
        "*.dll",
        "*.class",
        "*.o",
        "*.a",
        "*.min.js",
        "*.min.css",
        "*.map",
        "*.log",
        "*.tmp",
        "*.swp",
        "*.swo",
        "coverage.xml",
        "npm-debug.log*",
        "yarn-error.log*",
    }
)

ALWAYS_INCLUDE_HIDDEN_DIRS: frozenset[str] = frozenset({".github", ".devcontainer"})

ProgressCallback = Callable[[str, int], None]


class ScanError(Exception):
    """Raised when a scan cannot be performed."""


@dataclass(slots=True)
class ScanOptions:
    """Configuration for :func:`scan_directory`."""

    ignore_dirs: frozenset[str] = DEFAULT_IGNORE_DIRS
    ignore_files: frozenset[str] = DEFAULT_IGNORE_FILES
    use_gitignore: bool = True
    max_depth: int = 12
    max_files: int = 20_000
    include_hidden: bool = False
    follow_symlinks: bool = False
    on_progress: ProgressCallback | None = None

    def with_extra_ignores(self, extra: list[str]) -> ScanOptions:
        """Return a copy with additional directory/file ignore patterns."""
        if not extra:
            return self
        return ScanOptions(
            ignore_dirs=self.ignore_dirs | frozenset(extra),
            ignore_files=self.ignore_files | frozenset(extra),
            use_gitignore=self.use_gitignore,
            max_depth=self.max_depth,
            max_files=self.max_files,
            include_hidden=self.include_hidden,
            follow_symlinks=self.follow_symlinks,
            on_progress=self.on_progress,
        )


def _matches_any(name: str, rel_path: str, patterns: frozenset[str]) -> bool:
    for pattern in patterns:
        candidate = rel_path if "/" in pattern else name
        if fnmatch.fnmatchcase(candidate, pattern):
            return True
    return False


def scan_directory(path: str | Path, options: ScanOptions | None = None) -> ScanResult:
    """Scan ``path`` recursively and return a :class:`ScanResult`.

    The scan is purely read-only: it stat()s entries and records names/sizes.
    It never follows symlinks by default, never executes files, and never reads
    file contents beyond ``.gitignore`` files.
    """
    opts = options or ScanOptions()
    root = Path(path).expanduser()
    try:
        root = root.resolve(strict=True)
    except OSError as exc:
        raise ScanError(f"Cannot access {path}: {exc}") from exc

    if not root.is_dir():
        raise ScanError(f"Not a directory: {root}")

    started = time.perf_counter()
    matcher = GitIgnoreMatcher()
    if opts.use_gitignore:
        matcher.add_file(root / ".gitignore")

    files: list[FileNode] = []
    directories: list[DirectoryNode] = []
    ignored_dirs: list[str] = []
    ignored_files: list[str] = []
    unreadable: list[str] = []
    symlinks_skipped = 0
    max_depth_reached = False
    max_files_reached = False
    progress_tick = 0

    tree = DirectoryNode(name=root.name or str(root), path="", depth=0)

    def walk(fs_dir: Path, node: DirectoryNode) -> None:
        nonlocal symlinks_skipped, max_depth_reached, max_files_reached, progress_tick
        if fs_dir != root and opts.use_gitignore:
            matcher.add_file(fs_dir / ".gitignore", base=node.path)

        try:
            entries = sorted(os.scandir(fs_dir), key=lambda e: (not e.is_dir(), e.name.lower()))
        except OSError:
            unreadable.append(node.path or str(root))
            return

        for entry in entries:
            name = entry.name
            rel = f"{node.path}/{name}" if node.path else name
            try:
                is_symlink = entry.is_symlink()
                if is_symlink and not opts.follow_symlinks:
                    symlinks_skipped += 1
                    continue
                is_dir = entry.is_dir(follow_symlinks=opts.follow_symlinks)
            except OSError:
                unreadable.append(rel)
                continue

            if (
                not opts.include_hidden
                and is_dir
                and name.startswith(".")
                and name not in ALWAYS_INCLUDE_HIDDEN_DIRS
            ):
                continue

            if is_dir:
                if _matches_any(name, rel, opts.ignore_dirs) or matcher.matches(rel, is_dir=True):
                    ignored_dirs.append(rel)
                    continue
                if node.depth + 1 > opts.max_depth:
                    max_depth_reached = True
                    continue
                child = DirectoryNode(
                    name=name, path=rel, depth=node.depth + 1, is_symlink=is_symlink
                )
                node.children.append(child)
                directories.append(child)
                walk(fs_dir / name, child)
            else:
                if _matches_any(name, rel, opts.ignore_files) or matcher.matches(rel, is_dir=False):
                    ignored_files.append(rel)
                    continue
                if max_files_reached:
                    continue
                try:
                    stat = entry.stat(follow_symlinks=opts.follow_symlinks)
                    size = stat.st_size
                except OSError:
                    unreadable.append(rel)
                    size = 0
                file_node = FileNode(
                    name=name,
                    path=rel,
                    size=size,
                    extension=extension_of(name),
                    is_symlink=is_symlink,
                )
                node.children.append(file_node)
                files.append(file_node)
                progress_tick += 1
                if opts.on_progress and (progress_tick % 40 == 0 or progress_tick == 1):
                    opts.on_progress(rel, progress_tick)
                if len(files) >= opts.max_files:
                    max_files_reached = True

    walk(root, tree)

    return ScanResult(
        root=root,
        tree=tree,
        files=files,
        directories=directories,
        total_bytes=sum(f.size for f in files),
        ignored_dirs=ignored_dirs,
        ignored_files=ignored_files,
        gitignore_active=matcher.active,
        max_depth_reached=max_depth_reached,
        max_files_reached=max_files_reached,
        symlinks_skipped=symlinks_skipped,
        unreadable_paths=unreadable,
        duration_seconds=time.perf_counter() - started,
    )
