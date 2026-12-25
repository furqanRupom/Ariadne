"""Assemble evidence-based explanations and the complete project report."""

from __future__ import annotations

from dataclasses import replace

from ariadne.analysis import (
    analyze_dependencies,
    directory_stats,
    find_entry_points,
    summarize,
)
from ariadne.analysis.patterns import detect_patterns
from ariadne.detection import detect_all
from ariadne.detection.base import ProjectContext
from ariadne.knowledge import explain_directory, explain_file
from ariadne.models import (
    Confidence,
    Detection,
    DirectoryNode,
    Explanation,
    FileNode,
    ProjectReport,
    ScanResult,
)

MAX_NOTABLE_FILES = 45
MAX_GUIDE_ITEMS = 30
MAX_UNKNOWN_ITEMS = 30


def explain_project(
    result: ScanResult,
    detections: list[Detection] | None = None,
    *,
    include_dependencies: bool = True,
) -> ProjectReport:
    """Build a complete :class:`ProjectReport` from a scan."""
    ctx = ProjectContext(result)
    detections = detections if detections is not None else detect_all(result)
    entry_points = find_entry_points(ctx, detections)
    patterns = detect_patterns(ctx)

    guide: list[Explanation] = []
    unknowns: list[str] = []
    for directory in sorted(result.directories, key=lambda d: (d.depth, d.path.lower())):
        if directory.depth > 2:
            continue
        explanation = explain_directory(directory.path, directory.name)
        if explanation.confidence == Confidence.UNKNOWN:
            # Evidence-based fallback: a directory with __init__.py is an importable Python package.
            if (result.root / directory.path / "__init__.py").is_file():
                explanation = Explanation(
                    path=directory.path,
                    title="Python package",
                    purpose="Importable Python package (contains __init__.py).",
                    confidence=Confidence.INFERRED,
                    reason="Contains __init__.py",
                    category="source",
                )
            elif directory.depth == 1:
                unknowns.append(f"{directory.path}/ (directory)")
                continue
            else:
                continue
        if directory.depth == 1 or explanation.category in {
            "architecture",
            "infrastructure",
            "testing",
        }:
            guide.append(explanation)

    guide = sorted(guide, key=lambda e: (e.path.count("/"), e.path.lower()))[:MAX_GUIDE_ITEMS]

    notable: list[Explanation] = []
    for file_node in result.files:
        if file_node.name.lower() == "__init__.py" and file_node.path.count("/") > 1:
            continue  # Nested package markers add noise without explaining the project.
        explanation = explain_file(file_node.path, file_node.name)
        if explanation.confidence == Confidence.KNOWN:
            notable.append(explanation)
        elif file_node.path.count("/") == 0 and explanation.confidence == Confidence.UNKNOWN:
            unknowns.append(file_node.path)

    notable.sort(
        key=lambda e: (
            0 if e.category in {"entry_point", "safety", "config"} else 1,
            e.path.count("/"),
            e.path.lower(),
        )
    )
    notable = notable[:MAX_NOTABLE_FILES]
    unknowns = sorted(set(unknowns))[:MAX_UNKNOWN_ITEMS]

    dependencies = analyze_dependencies(result, ctx) if include_dependencies else []

    caveats: list[str] = []
    if result.max_depth_reached:
        caveats.append("Some nested directories were omitted due to --max-depth.")
    if result.max_files_reached:
        caveats.append("File scanning stopped at --max-files; results are partial.")
    if result.unreadable_paths:
        caveats.append(f"{len(result.unreadable_paths)} path(s) could not be read.")
    if result.symlinks_skipped:
        caveats.append(f"{result.symlinks_skipped} symlink(s) were not followed.")
    if not result.gitignore_active:
        caveats.append("No .gitignore rules were found; built-in ignores were used.")

    return ProjectReport(
        root=str(result.root),
        stats=summarize(result),
        detections=detections,
        entry_points=entry_points,
        patterns=patterns,
        directory_guide=guide,
        notable_files=notable,
        unknowns=unknowns,
        dependencies=dependencies,
        caveats=caveats,
    )


def _find_node(result: ScanResult, rel: str) -> DirectoryNode | FileNode | None:
    """Find a node in the scanned tree by its relative posix path."""
    current: DirectoryNode | FileNode = result.tree
    if not rel:
        return current
    for part in rel.split("/"):
        if not isinstance(current, DirectoryNode):
            return None
        match = next((child for child in current.children if child.name == part), None)
        if match is None:
            return None
        current = match
    return current


def explain_path(
    result: ScanResult, target: str
) -> tuple[Explanation | None, list[Explanation], int, int]:
    """Explain a specific file or directory inside ``result``.

    Children come from the scanned tree, so ignored paths are never exposed.
    Returns ``(target_explanation, children_explanations, file_count, total_bytes)``.
    """
    root = result.root.resolve()
    candidate = (root / target).resolve() if target else root
    if candidate != root and not candidate.is_relative_to(root):
        raise ValueError(f"Path is outside the analyzed project: {target}")
    if not candidate.exists():
        raise FileNotFoundError(f"Path does not exist: {candidate}")

    rel = "" if candidate == root else candidate.relative_to(root).as_posix()
    node = _find_node(result, rel)
    if node is None:
        raise ValueError(f"Path was excluded by scan ignore rules: {target or '.'}")

    if isinstance(node, FileNode):
        return explain_file(node.path, node.name), [], node.size, node.size

    target_explanation = (
        Explanation(
            path="",
            title=root.name,
            purpose="Project root directory.",
            confidence=Confidence.KNOWN,
            category="root",
        )
        if not rel
        else explain_directory(node.path, node.name)
    )
    children: list[Explanation] = []
    for child in sorted(
        node.children, key=lambda c: (not isinstance(c, DirectoryNode), c.name.lower())
    ):
        if isinstance(child, DirectoryNode):
            explanation = explain_directory(child.path, child.name)
            count, size = directory_stats(result, child.path)
            explanation = replace(
                explanation,
                purpose=explanation.purpose + f" [{count} file(s), {size:,} bytes scanned]",
            )
        else:
            explanation = explain_file(child.path, child.name)
        children.append(explanation)

    count, size = directory_stats(result, rel) if rel else (result.file_count, result.total_bytes)
    return target_explanation, children, count, size


def explain_detections(detections: list) -> str:
    """Format detected stacks grouped by category (used by CLI and reports)."""
    groups: dict[str, list[str]] = {}
    for detection in detections:
        if detection.category.value == "language" and detection.confidence == Confidence.INFERRED:
            continue  # Avoid duplicating KNOWN manifest languages with extension guesses.
        label = detection.category.value.replace("_", " ").title()
        groups.setdefault(label, []).append(detection.name)
    return ", ".join(
        f"{label}: {', '.join(dict.fromkeys(names))}" for label, names in sorted(groups.items())
    )


__all__ = ["explain_detections", "explain_path", "explain_project"]
