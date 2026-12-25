"""Static, read-only import/require relationship detection.

Uses Python's ``ast`` module and conservative regexes for other languages.
Project source is never executed and only small text files are inspected.
"""

from __future__ import annotations

import ast
import re

from ariadne.detection.base import ProjectContext
from ariadne.models import DependencyEdge, ScanResult
from ariadne.safety import safe_read_text

MAX_DEPENDENCY_FILES = 1200
MAX_FILE_BYTES = 64 * 1024

_JS_IMPORT = re.compile(
    r"""(?:import|export)\s+(?:[^'";]*?\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)"""
)
_GO_IMPORT = re.compile(r'"([a-zA-Z0-9._~/-]+)"')
_RUST_USE = re.compile(r"\buse\s+crate::([a-zA-Z0-9_:]+)")


def _parent(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else ""


def _group(path: str) -> str:
    """Directory label used in directory-level dependency graphs."""
    parent = _parent(path)
    return parent if parent else "(root)"


def _resolve_relative(base_dir: str, specifier: str, ctx: ProjectContext) -> str | None:
    """Resolve a relative import specifier to an existing file in the scan."""
    parts = [
        p
        for p in (base_dir + "/" + specifier if base_dir else specifier).split("/")
        if p and p != "."
    ]
    clean = []
    for part in parts:
        if part == "..":
            if clean:
                clean.pop()
        else:
            clean.append(part)
    base = "/".join(clean)
    candidates = [
        base + ext for ext in (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs")
    ]
    candidates += [
        base + "/__init__.py",
        base + "/index.js",
        base + "/index.ts",
        base + "/index.tsx",
        base + "/mod.rs",
    ]
    candidate = ctx.resolve(base)
    if candidate and candidate in ctx.file_paths:
        return candidate
    for candidate in candidates:
        resolved = ctx.resolve(candidate)
        if resolved and resolved in ctx.file_paths:
            return resolved
    # If the target is a package directory, map to any file inside it.
    if base in ctx.dir_paths:
        for f in ctx.files:
            if f.path.startswith(base + "/"):
                return f.path
    return None


def _python_imports(text: str) -> list[str]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    specs: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            specs.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            prefix = "." * node.level
            specs.append(prefix + node.module)
    return specs


def _resolve_python(source: str, spec: str, ctx: ProjectContext) -> str | None:
    base_dir = _parent(source)
    if spec.startswith("."):
        level = len(spec) - len(spec.lstrip("."))
        module = spec[level:]
        parts = base_dir.split("/") if base_dir else []
        if level > 1:
            parts = parts[: -(level - 1)] if level - 1 <= len(parts) else []
        return _resolve_relative("/".join(parts), module.replace(".", "/"), ctx) if module else None

    dotted = spec.replace(".", "/")
    # First try resolving the full dotted module path (absolute or src-rooted).
    for prefix in ("", "src/", "app/", "lib/"):
        candidate = ctx.resolve(prefix + dotted + ".py")
        if candidate and candidate in ctx.file_paths:
            return candidate
        init = ctx.resolve(prefix + dotted + "/__init__.py")
        if init and init in ctx.file_paths:
            return init
    # Fall back to matching the top-level package directory by name.
    root_name = spec.split(".", 1)[0]
    for prefix in ("", "src/", "app/", "lib/"):
        candidate = prefix + root_name
        if candidate in ctx.dir_paths:
            init = ctx.resolve(candidate + "/__init__.py")
            if init:
                return init
            for f in ctx.files:
                if f.path.startswith(candidate + "/"):
                    return f.path
    return None


def _resolve_js(source: str, spec: str, ctx: ProjectContext) -> str | None:
    if spec.startswith("."):
        return _resolve_relative(_parent(source), spec, ctx)
    if spec.startswith("@/") or spec.startswith("~/"):
        return _resolve_relative("src", spec[2:], ctx)
    return None


def _resolve_go(source: str, spec: str, ctx: ProjectContext, module: str) -> str | None:
    path = spec[len(module) :].lstrip("/") if module and spec.startswith(module) else spec
    if not path or path.startswith(("github.com/", "golang.org/", "gopkg.in/")):
        return None
    if path in ctx.dir_paths:
        for f in ctx.files:
            if f.path.startswith(path + "/") and f.extension == ".go":
                return f.path
    return None


def analyze_dependencies(
    result: ScanResult,
    ctx: ProjectContext | None = None,
    *,
    granularity: str = "directory",
    max_files: int = MAX_DEPENDENCY_FILES,
) -> list[DependencyEdge]:
    """Discover internal import relationships between files or directories.

    ``granularity`` is either ``"directory"`` (default) or ``"module"``.
    External/third-party imports are intentionally excluded.
    """
    ctx = ctx or ProjectContext(result)
    go_mod = ctx.read_text("go.mod") or ""
    go_module_match = re.search(r"(?m)^module\s+([^\s]+)", go_mod)
    go_module = go_module_match.group(1) if go_module_match else ""

    edges: set[tuple[str, str, str]] = set()
    inspected = 0
    for source in ctx.files:
        if inspected >= max_files:
            break
        ext = source.extension
        if ext not in {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs"}:
            continue
        target_path = (result.root / source.path).resolve()
        if not target_path.is_relative_to(result.root):
            continue
        text = safe_read_text(target_path, MAX_FILE_BYTES)
        if text is None:
            continue
        inspected += 1

        specs: list[tuple[str, str]] = []
        if ext == ".py":
            specs = [("import", s) for s in _python_imports(text)]
        elif ext == ".go":
            specs = [("import", m.group(1)) for m in _GO_IMPORT.finditer(text)]
        elif ext == ".rs":
            specs = [("use", "crate::" + m.group(1)) for m in _RUST_USE.finditer(text)]
        else:
            specs = [
                ("import", m.group(1) or m.group(2))
                for m in _JS_IMPORT.finditer(text)
                if m.group(1) or m.group(2)
            ]

        for kind, spec in specs:
            resolved: str | None = None
            if ext == ".py":
                resolved = _resolve_python(source.path, spec, ctx)
            elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
                resolved = _resolve_js(source.path, spec, ctx)
            elif ext == ".go":
                resolved = _resolve_go(source.path, spec, ctx, go_module)
            elif ext == ".rs":
                resolved = _resolve_relative("src", spec[len("crate::") :], ctx)

            if not resolved or resolved == source.path:
                continue
            if granularity == "module":
                a, b = source.path, resolved
            else:
                a, b = _group(source.path), _group(resolved)
                if a == b:
                    continue
            edges.add((a, b, kind))

    return [DependencyEdge(source=a, target=b, kind=k) for a, b, k in sorted(edges)]
