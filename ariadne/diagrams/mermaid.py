"""Mermaid diagram generators.

All diagrams are generated from static structure and evidence. When there is
not enough information for a meaningful diagram (for example, no detectable
module relationships), generators return ``None`` instead of inventing edges.
"""

from __future__ import annotations

import hashlib
import re

from ariadne.detection.base import ProjectContext
from ariadne.knowledge import explain_directory, explain_file
from ariadne.models import Confidence, DirectoryNode, ProjectReport, ScanResult

MAX_STRUCTURE_NODES = 90
MAX_ROUTES = 14

_ROUTE_PATTERNS = (
    re.compile(
        r"""@(?:app|router|api|bp|blueprint)\.(?:get|post|put|patch|delete|route)\(\s*['"]([^'"]+)['"]"""
    ),
    re.compile(r"""(?:app|router|server)\.(?:get|post|put|patch|delete)\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""path\(\s*['"]([^'"]+)['"]"""),
)


def escape_label(text: str) -> str:
    """Make a string safe to place inside a quoted Mermaid node label."""
    text = text.replace("\\", "/").replace('"', "'").replace("\n", " ")
    text = text.replace("#", "#35;").replace("<", "&lt;").replace(">", "&gt;")
    return text[:90]


def node_id(*parts: str) -> str:
    raw = "|".join(parts)
    return "n" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def _format_diagram(title: str, body: str) -> str:
    return f"%% {title} — generated locally by Ariadne\n{body.strip()}\n"


def _label(*parts: str) -> str:
    """Join escaped label lines with Mermaid's <br/> line break."""
    return "<br/>".join(escape_label(part) for part in parts if part)


def _italic(text: str) -> str:
    return f"<i>{escape_label(text)}</i>"


def structure_diagram(
    result: ScanResult, *, max_depth: int = 3, max_nodes: int = MAX_STRUCTURE_NODES
) -> str:
    """Generate a Mermaid flowchart of the directory tree with recognized files."""
    lines = ["graph TD"]
    root_id = node_id("root", result.tree.path)
    lines.append(f'  {root_id}["{escape_label(result.tree.name + "/")}"]')
    count = 1

    def walk(node: DirectoryNode, parent_id: str, depth: int) -> None:
        nonlocal count
        if depth > max_depth or count >= max_nodes:
            return
        children = sorted(
            node.children, key=lambda c: (not isinstance(c, DirectoryNode), c.name.lower())
        )
        for child in children:
            if count >= max_nodes:
                return
            cid = node_id("node", child.path)
            if isinstance(child, DirectoryNode):
                explanation = explain_directory(child.path, child.name)
                label = _label(child.name + "/")
                if explanation.confidence != Confidence.UNKNOWN:
                    label += "<br/>" + _italic(explanation.title)
                lines.append(f'  {cid}["{label}"]')
                count += 1
                lines.append(f"  {parent_id} --> {cid}")
                walk(child, cid, depth + 1)
            elif child.name.lower() != "__init__.py":
                explanation = explain_file(child.path, child.name)
                if explanation.confidence == Confidence.KNOWN:
                    label = _label(child.name) + "<br/>" + _italic(explanation.title)
                    lines.append(f'  {cid}["{label}"]')
                    count += 1
                    lines.append(f"  {parent_id} --> {cid}")

    walk(result.tree, root_id, 1)
    return _format_diagram("Directory structure", "\n".join(lines))


def _top_level_of(path: str) -> str:
    return path.split("/", 1)[0] if "/" in path else "(root)"


def architecture_diagram(report: ProjectReport) -> str:
    """Generate a high-level Mermaid overview of entry points, areas, and support files."""
    lines = ["flowchart LR"]
    top_dirs = top_level_directories_from_guide(report)
    top_names = [d.rstrip("/") for d in top_dirs]

    entries = report.entry_points[:8]
    if entries:
        entry_id = node_id("group", "entry")
        lines.append(f'  subgraph {entry_id}["Entry points"]')
        for entry in entries:
            nid = node_id("entry", entry.path)
            lines.append(f'    {nid}["{_label(entry.path, entry.title)}"]')
        lines.append("  end")

    known_guide = {e.path.rstrip("/"): e for e in report.directory_guide}
    core_dirs = [
        name
        for name in top_names
        if name in known_guide
        and known_guide[name].category in {"source", "architecture", "testing"}
    ]
    if not core_dirs:
        core_dirs = top_names[:8]
    if core_dirs:
        core_id = node_id("group", "core")
        lines.append(f'  subgraph {core_id}["Project areas"]')
        for name in core_dirs:
            nid = node_id("dir", name)
            label = _label(name + "/")
            if name in known_guide:
                label += "<br/>" + _italic(known_guide[name].title)
            lines.append(f'    {nid}["{label}"]')
        lines.append("  end")

    support_files = [
        f
        for f in report.notable_files
        if "/" not in f.path and f.category not in {"entry_point", "safety"}
    ][:8]
    if support_files:
        support_id = node_id("group", "support")
        lines.append(f'  subgraph {support_id}["Configuration & docs"]')
        for item in support_files:
            nid = node_id("file", item.path)
            lines.append(f'    {nid}["{_label(item.path, item.title)}"]')
        lines.append("  end")

    # Only draw edges that come from detected static dependencies.
    if report.dependencies:
        seen: set[tuple[str, str]] = set()
        for edge in report.dependencies:
            source = _top_level_of(edge.source)
            target = _top_level_of(edge.target)
            if source == target or source == "(root)" or target == "(root)":
                continue
            if source not in core_dirs or target not in core_dirs:
                continue
            pair = (source, target)
            if pair in seen:
                continue
            seen.add(pair)
            lines.append(f"  {node_id('dir', source)} --> {node_id('dir', target)}")

    return _format_diagram("Project architecture", "\n".join(lines))


def top_level_directories_from_guide(report: ProjectReport) -> list[str]:
    """Top-level directory names present in the report, in sorted order."""
    names: set[str] = set()
    for item in report.directory_guide:
        if "/" not in item.path:
            names.add(item.path.rstrip("/"))
    return [f"{name}/" for name in sorted(names, key=str.lower)]


def relationships_diagram(report: ProjectReport) -> str | None:
    """Generate a Mermaid graph of statically detected internal dependencies."""
    if not report.dependencies:
        return None
    lines = ["flowchart LR"]
    for edge in report.dependencies[:60]:
        source = node_id("dep", edge.source)
        target = node_id("dep", edge.target)
        lines.append(
            f'  {source}["{escape_label(edge.source)}"] --> {target}["{escape_label(edge.target)}"]'
        )
    if len(report.dependencies) > 60:
        lines.append(f"  %% {len(report.dependencies) - 60} additional dependency edge(s) omitted")
    return _format_diagram("Module relationships", "\n".join(lines))


def _detect_routes(result: ScanResult, ctx: ProjectContext) -> list[tuple[str, str]]:
    """Find literal route paths in common web frameworks (no code execution)."""
    routes: list[tuple[str, str]] = []
    for file_node in ctx.files:
        if file_node.extension not in {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs"}:
            continue
        if not any(
            token in file_node.path.lower()
            for token in ("route", "view", "api", "app", "server", "controller", "urls")
        ):
            continue
        text = ctx.read_text(file_node.path)
        if not text:
            continue
        for pattern in _ROUTE_PATTERNS:
            for match in pattern.finditer(text):
                route = match.group(1)
                if route.startswith(("http://", "https://", "/static/", "/assets/")):
                    continue
                routes.append((route, file_node.path))
                if len(routes) >= MAX_ROUTES:
                    return list(dict.fromkeys(routes))
    return list(dict.fromkeys(routes))


def flow_diagram(report: ProjectReport, result: ScanResult) -> str | None:
    """Generate an application flow diagram only when entry points and routes are found."""
    if not report.entry_points:
        return None
    ctx = ProjectContext(result)
    routes = _detect_routes(result, ctx)
    if not routes:
        return None

    lines = ["flowchart LR"]
    client = node_id("flow", "client")
    lines.append(f'  {client}["Client request"]')
    primary = report.entry_points[0]
    entry_node = node_id("flow", "entry", primary.path)
    lines.append(f'  {entry_node}["{_label(primary.path, primary.title)}"]')
    lines.append(f"  {client} --> {entry_node}")
    route_group = node_id("flow", "routes")
    lines.append(f'  subgraph {route_group}["Detected routes"]')
    for route, source in routes[:MAX_ROUTES]:
        rid = node_id("route", route, source)
        lines.append(f'    {rid}["{_label(route)}<br/><small>{escape_label(source)}</small>"]')
    lines.append("  end")
    for route, source in routes[:MAX_ROUTES]:
        rid = node_id("route", route, source)
        lines.append(f"  {entry_node} --> {rid}")
    return _format_diagram(
        "Application flow (inferred from literal route definitions)", "\n".join(lines)
    )


def generate_all_diagrams(report: ProjectReport, result: ScanResult) -> dict[str, str]:
    """Return all diagrams that have sufficient evidence to be meaningful."""
    diagrams: dict[str, str] = {
        "structure": structure_diagram(result),
        "architecture": architecture_diagram(report),
    }
    relationships = relationships_diagram(report)
    if relationships:
        diagrams["relationships"] = relationships
    flow = flow_diagram(report, result)
    if flow:
        diagrams["flow"] = flow
    return diagrams
