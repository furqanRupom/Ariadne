"""Directory tree rendering, project statistics, and entry-point discovery."""

from __future__ import annotations

import json
import re
import tomllib
from collections import Counter
from pathlib import Path

from ariadne.detection.base import ProjectContext
from ariadne.knowledge import explain_directory, explain_file
from ariadne.models import Confidence, Detection, DirectoryNode, Explanation, Node, ScanResult


def human_size(num_bytes: int) -> str:
    """Format a byte count for terminal display."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def summarize(result: ScanResult) -> dict[str, int | float | str]:
    """Return headline statistics for a scan."""
    extensions = Counter(f.extension for f in result.files if f.extension)
    top_ext = ", ".join(f"{ext} ({count})" for ext, count in extensions.most_common(6))
    return {
        "files": result.file_count,
        "directories": result.directory_count,
        "total_bytes": result.total_bytes,
        "total_size": human_size(result.total_bytes),
        "ignored_dirs": len(result.ignored_dirs),
        "ignored_files": len(result.ignored_files),
        "symlinks_skipped": result.symlinks_skipped,
        "unreadable_paths": len(result.unreadable_paths),
        "gitignore_active": int(result.gitignore_active),
        "max_depth_reached": int(result.max_depth_reached),
        "max_files_reached": int(result.max_files_reached),
        "duration_seconds": round(result.duration_seconds, 3),
        "top_extensions": top_ext or "none",
    }


def render_tree(
    result: ScanResult,
    *,
    max_depth: int | None = None,
    annotate: bool = False,
    dirs_only: bool = False,
    color: bool = False,
    max_lines: int = 4000,
) -> str:
    """Render a readable Unicode tree of the scanned directory.

    ``annotate`` adds short, evidence-based purpose labels next to recognized
    files and directories; unknown names get no annotation.
    """
    lines: list[str] = []
    if color:
        lines.append(f"\033[1;36m{result.tree.name}/\033[0m")
    else:
        lines.append(f"{result.tree.name}/")
    emitted = 1

    def style(text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if color else text

    def walk(node: DirectoryNode, prefix: str, depth: int) -> None:
        nonlocal emitted
        if emitted >= max_lines:
            return
        if max_depth is not None and depth >= max_depth:
            return
        children: list[Node] = [
            c for c in node.children if not dirs_only or isinstance(c, DirectoryNode)
        ]
        children.sort(key=lambda c: (not isinstance(c, DirectoryNode), c.name.lower()))
        for index, child in enumerate(children):
            if emitted >= max_lines:
                lines.append(f"{prefix}... (tree truncated after {max_lines} lines)")
                return
            last = index == len(children) - 1
            connector = "└── " if last else "├── "
            label = child.name + ("/" if isinstance(child, DirectoryNode) else "")
            note = ""
            if annotate:
                explanation = (
                    explain_directory(child.path, child.name)
                    if isinstance(child, DirectoryNode)
                    else explain_file(child.path, child.name)
                )
                if explanation.confidence != Confidence.UNKNOWN:
                    note = f"  — {explanation.title}"
            color_code = "1;34" if isinstance(child, DirectoryNode) else "0"
            text = f"{prefix}{connector}{style(label, color_code)}{style(note, '2')}"
            lines.append(text)
            emitted += 1
            if isinstance(child, DirectoryNode):
                extension = "    " if last else "│   "
                walk(child, prefix + extension, depth + 1)

    walk(result.tree, "", 1)
    if emitted >= max_lines:
        lines.append(f"... (tree truncated after {max_lines} lines)")
    return "\n".join(lines)


def top_level_directories(result: ScanResult) -> list[str]:
    return sorted((d.name for d in result.tree.directories), key=str.lower)


def find_entry_points(
    ctx: ProjectContext, detections: list[Detection] | None = None
) -> list[Explanation]:
    """Identify likely application entry points from manifests and known paths."""
    found: dict[str, Explanation] = {}

    def add(path: str, title: str, purpose: str, reason: str) -> None:
        canonical = ctx.resolve(path)
        if canonical is None or canonical in found:
            return
        found[canonical] = Explanation(
            path=canonical,
            title=title,
            purpose=purpose,
            confidence=Confidence.KNOWN
            if reason.startswith(("Declared", "Framework"))
            else Confidence.INFERRED,
            reason=reason,
            category="entry_point",
        )

    # Manifest-declared entry points are the strongest evidence.
    package_json = ctx.read_text("package.json")
    if package_json:
        try:
            data = json.loads(package_json)
            if isinstance(data, dict):
                for key in ("main", "module"):
                    value = data.get(key)
                    if isinstance(value, str):
                        add(
                            value.lstrip("./"),
                            "Declared JS entry point",
                            "Module entry declared in package.json.",
                            f"Declared by package.json ({key})",
                        )
                scripts = data.get("scripts")
                if isinstance(scripts, dict):
                    start = scripts.get("start") or scripts.get("dev")
                    if isinstance(start, str):
                        for token in start.split():
                            candidate = token.lstrip("./")
                            if candidate.endswith((".js", ".mjs", ".cjs", ".ts", ".tsx")):
                                add(
                                    candidate,
                                    "Declared start script target",
                                    "File referenced by npm start/dev.",
                                    "Declared by package.json (scripts)",
                                )
                                break
        except (ValueError, TypeError):
            pass

    pyproject = ctx.read_text("pyproject.toml")
    if pyproject:
        try:
            data = tomllib.loads(pyproject)
            scripts: dict[str, object] = {}
            if isinstance(data.get("project"), dict) and isinstance(
                data["project"].get("scripts"), dict
            ):
                scripts.update(data["project"]["scripts"])
            poetry = (
                data.get("tool", {}).get("poetry", {}) if isinstance(data.get("tool"), dict) else {}
            )
            if isinstance(poetry, dict) and isinstance(poetry.get("scripts"), dict):
                scripts.update(poetry["scripts"])
            for command in scripts.values():
                if not isinstance(command, str):
                    continue
                match = re.search(r"([A-Za-z_][\w.]*):([A-Za-z_]\w*)", command)
                if match:
                    module = match.group(1).replace(".", "/") + ".py"
                    is_server = any(
                        word in command for word in ("uvicorn", "gunicorn", "hypercorn")
                    )
                    add(
                        module,
                        "Declared web server module" if is_server else "Declared console script",
                        "Module referenced by a declared project script.",
                        "Declared by pyproject.toml ([project.scripts])",
                    )
                    break
        except (tomllib.TOMLDecodeError, AttributeError):
            pass

    # Framework-specific entry points.
    detected_names = {d.name for d in (detections or [])}
    if detected_names & {"FastAPI", "Flask"}:
        factory = re.compile(r"\b(?:FastAPI|Flask)\s*\(")
        candidates = sorted(
            (f.path for f in ctx.files if f.extension == ".py"),
            key=lambda p: (p.count("/"), len(p), p),
        )[:200]
        for path in candidates:
            text = ctx.read_text(path)
            if text and factory.search(text):
                add(
                    path,
                    "Web application entry point",
                    "Instantiates the recognized web framework application.",
                    "Framework entry point",
                )
                break

    if ctx.has_file("manage.py"):
        add(
            "manage.py",
            "Django CLI entry point",
            "Runs Django management commands.",
            "Framework entry point (Django)",
        )
    for path in ("wsgi.py", "asgi.py"):
        if ctx.has_file(path):
            add(
                path,
                "Python web server entry point",
                "WSGI/ASGI application hook for web servers.",
                "Framework entry point",
            )
    if (
        ctx.has_file("next.config.js")
        or ctx.has_file("next.config.mjs")
        or ctx.has_file("next.config.ts")
    ):
        add(
            "app/page.tsx",
            "Next.js root route",
            "Default root page in the App Router.",
            "Framework convention (Next.js)",
        )
        add(
            "pages/index.tsx",
            "Next.js root route",
            "Default root page in the Pages Router.",
            "Framework convention (Next.js)",
        )
        add(
            "pages/index.js",
            "Next.js root route",
            "Default root page in the Pages Router.",
            "Framework convention (Next.js)",
        )
    for path in ("app/main.go", "cmd/main.go", "main.go"):
        add(path, "Go entry point", "Package main where execution begins.", "Go convention")
    for path in ("src/main.rs", "main.rs"):
        add(
            path,
            "Rust entry point",
            "Crate main function where execution begins.",
            "Rust convention",
        )
    add(
        "Program.cs",
        ".NET entry point",
        "Top-level statements or Main method starting the application.",
        ".NET convention",
    )

    # Generic conventions.
    generic = (
        (
            "__main__.py",
            "Package execution entry point",
            "Runs when the package is invoked with python -m.",
        ),
        ("main.py", "Likely main script", "Common starting point for Python applications."),
        ("app.py", "Likely application module", "Common starting point for Python web apps."),
        ("src/main.py", "Likely main module", "Common starting point inside a src layout."),
        ("src/app.py", "Likely application module", "Common starting point inside a src layout."),
        ("index.js", "Likely JS entry point", "Conventional default JavaScript entry file."),
        ("index.ts", "Likely TS entry point", "Conventional default TypeScript entry file."),
        ("server.js", "Likely server entry point", "Conventional Node.js server startup file."),
        ("src/index.js", "Likely JS entry point", "Common bundled source entry file."),
        ("src/index.ts", "Likely TS entry point", "Common bundled source entry file."),
        ("src/index.tsx", "Likely React entry point", "Common React application entry file."),
        ("index.html", "HTML entry document", "Root document typically served to browsers."),
    )
    for path, title, purpose in generic:
        add(path, title, purpose, "Common naming convention")

    # Go cmd/<name>/main.go binaries.
    for path in sorted(ctx.file_paths):
        if path.startswith("cmd/") and path.endswith("/main.go") and path.count("/") == 2:
            add(
                path,
                "Go command binary",
                "Standalone executable entry point under cmd/.",
                "Go convention",
            )

    return sorted(found.values(), key=lambda e: e.path)


def directory_stats(result: ScanResult, directory: str) -> tuple[int, int]:
    """Return (file_count, total_bytes) for files under ``directory``."""
    prefix = directory.strip("/") + "/"
    matching = [f for f in result.files if f.path.startswith(prefix)]
    return len(matching), sum(f.size for f in matching)


def resolve_target(result: ScanResult, target: str) -> Path | None:
    """Resolve a user-supplied path relative to the scan root, refusing escapes."""
    root = result.root.resolve()
    candidate = (root / target).resolve() if target else root
    if candidate != root and not candidate.is_relative_to(root):
        return None
    if not candidate.exists():
        return None
    return candidate
