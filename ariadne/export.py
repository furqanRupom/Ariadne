"""Export project reports as Mermaid-flavored Markdown or JSON."""

from __future__ import annotations

import json
from pathlib import Path

from ariadne.models import ProjectReport
from ariadne.safety import redact_sensitive


class ExportError(Exception):
    """Raised when a report cannot be exported."""


DIAGRAM_TITLES = {
    "structure": "Directory structure",
    "architecture": "Project architecture",
    "relationships": "Module relationships",
    "flow": "Application flow",
}


def format_mermaid_markdown(report: ProjectReport, diagrams: dict[str, str]) -> str:
    """Render a complete human-readable Markdown report with Mermaid diagrams."""
    lines: list[str] = [f"# Ariadne Report: `{Path(report.root).name}`", ""]
    lines.append(
        "> Generated locally by Ariadne using static file analysis only. "
        "No project source code was executed or uploaded, and no secret values are included."
    )
    lines.append("")

    stats = report.stats
    lines.append("## Overview")
    lines.append("")
    lines.append(f"- Root: `{report.root}`")
    lines.append(
        f"- Files: {stats['files']} | Directories: {stats['directories']} "
        f"| Total size: {stats['total_size']}"
    )
    lines.append(
        f"- Top extensions: {stats['top_extensions']} | Scan time: {stats['duration_seconds']}s"
    )
    lines.append("")

    if report.detections:
        lines.append("## Detected stack")
        lines.append("")
        lines.append("| Category | Name | Confidence | Evidence |")
        lines.append("| --- | --- | --- | --- |")
        for detection in report.detections:
            evidence = ", ".join(f"`{e}`" for e in detection.evidence[:4]) or "—"
            lines.append(
                f"| {detection.category.value.replace('_', ' ').title()} "
                f"| {detection.name} | {detection.confidence.value} | {evidence} |"
            )
        lines.append("")

    def section(title: str, items: list, *, show_reason: bool = False) -> None:
        if not items:
            return
        lines.append(f"## {title}")
        lines.append("")
        for item in items:
            label = (
                f"`{item.path}`" if item.path and item.path != report.root else "_(project-wide)_"
            )
            suffix = f" — `{item.reason}`" if show_reason and item.reason else ""
            lines.append(
                f"- **{item.title}** ({item.confidence.value}) {label}: {item.purpose}{suffix}"
            )
        lines.append("")

    section("Entry points", report.entry_points, show_reason=True)
    section("Architectural patterns", report.patterns, show_reason=True)
    section("Directory guide", report.directory_guide)
    section("Notable files", report.notable_files)

    if report.unknowns:
        lines.append("## Not classified")
        lines.append("")
        lines.append(
            "Ariadne could not determine the purpose of these items from common conventions:"
        )
        lines.append("")
        for unknown in report.unknowns:
            lines.append(f"- `{unknown}`")
        lines.append("")

    for key, source in diagrams.items():
        lines.append(f"## Diagram: {DIAGRAM_TITLES.get(key, key)}")
        lines.append("")
        lines.append("```mermaid")
        lines.append(source.strip())
        lines.append("```")
        lines.append("")

    if report.caveats:
        lines.append("## Caveats")
        lines.append("")
        for caveat in report.caveats:
            lines.append(f"- {caveat}")
        lines.append("")

    return redact_sensitive("\n".join(lines).rstrip() + "\n")


def _write_output(content: str, output: str | Path, force: bool) -> Path:
    path = Path(output).expanduser()
    if path.exists() and not force:
        raise ExportError(f"{path} already exists (use --force to overwrite)")
    try:
        if path.parent and not path.parent.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ExportError(f"Could not write {path}: {exc}") from exc
    return path


def export_mermaid(
    report: ProjectReport, diagrams: dict[str, str], output: str | Path, *, force: bool = False
) -> Path:
    """Export a Mermaid Markdown report to ``output``."""
    return _write_output(format_mermaid_markdown(report, diagrams), output, force)


def export_json(report: ProjectReport, output: str | Path, *, force: bool = False) -> Path:
    """Export the structured report as JSON."""
    content = json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n"
    return _write_output(redact_sensitive(content), output, force)
