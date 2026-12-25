"""Architectural pattern recognition based on concrete directory evidence.

Patterns are only reported when multiple independent markers agree. When the
evidence is insufficient, callers should say so explicitly instead of guessing.
"""

from __future__ import annotations

from collections import defaultdict

from ariadne.detection.base import ProjectContext
from ariadne.models import Confidence, Explanation


def _dirs(ctx: ProjectContext, parent: str = "") -> set[str]:
    """Basenames of directories directly under ``parent``."""
    prefix = parent.strip("/") + "/" if parent else ""
    result: set[str] = set()
    for path in ctx.dir_paths:
        if not prefix:
            if "/" not in path:
                result.add(path.lower())
        elif path.startswith(prefix) and "/" not in path[len(prefix) :]:
            result.add(path[len(prefix) :].lower())
    return result


def _with_evidence(ctx: ProjectContext, names: set[str], parent: str = "") -> list[str]:
    prefix = parent.strip("/") + "/" if parent else ""
    return [prefix + name for name in sorted(names) if ctx.has_dir(prefix + name)]


def detect_patterns(ctx: ProjectContext) -> list[Explanation]:
    """Return architectural patterns supported by the project's layout."""
    patterns: list[Explanation] = []
    top = _dirs(ctx)

    def add(
        title: str, purpose: str, evidence: list[str], confidence: Confidence = Confidence.INFERRED
    ) -> None:
        if not evidence:
            return
        patterns.append(
            Explanation(
                path="",
                title=title,
                purpose=purpose,
                confidence=confidence,
                reason="Evidence: " + ", ".join(evidence[:8]),
                category="architecture",
            )
        )

    # Monorepo / multi-package workspace (strongest, manifest-backed).
    workspace = [
        p for p in ("pnpm-workspace.yaml", "lerna.json", "nx.json", "turbo.json") if ctx.has_file(p)
    ]
    if workspace:
        packages = _with_evidence(ctx, {"packages", "apps", "libs", "services"}, "")
        add(
            "Monorepo / multi-package workspace",
            "Several packages or applications share one repository and build pipeline.",
            workspace + packages,
            Confidence.KNOWN,
        )
    elif {"packages", "apps"} <= top:
        add(
            "Multi-package repository",
            "Separate packages ('packages') and deployable applications ('apps') "
            "live side by side.",
            _with_evidence(ctx, {"packages", "apps"}),
        )

    # Client/server split.
    client_server = _with_evidence(ctx, {"frontend", "backend"} | {"client", "server"})
    if len(client_server) == 2:
        add(
            "Client/server split",
            "Top-level directories separate the client application from the server-side code.",
            client_server,
        )

    # Layered / clean architecture.
    clean = _with_evidence(ctx, {"domain", "application", "infrastructure"})
    if len(clean) >= 2:
        add(
            "Clean / layered architecture",
            "Directories separate domain logic, application use cases, "
            "and infrastructure concerns.",
            clean,
        )
    elif _with_evidence(ctx, {"ports", "adapters"}):
        add(
            "Hexagonal (ports & adapters) architecture",
            "Core logic is separated from external adapters through port interfaces.",
            _with_evidence(ctx, {"ports", "adapters"}),
        )

    # MVC, searched both at root and one level down (e.g. src/models).
    for parent in ("", "src", "app"):
        mvc = _dirs(ctx, parent) & {"models", "views", "controllers"}
        if len(mvc) == 3:
            prefix = parent + "/" if parent else ""
            add(
                "Model-View-Controller (MVC)",
                "Code is divided into data models, request controllers, and presentation views.",
                [prefix + name for name in sorted(mvc)],
            )
            break

    # Layered application modules (e.g. app/api, app/models, app/services or apps/web/...).
    layer_names = {"api", "models", "schemas", "services", "routes", "controllers", "utils", "core"}
    grouped: dict[str, set[str]] = defaultdict(set)
    for path in ctx.dir_paths:
        parent, _, name = path.rpartition("/")
        if name in layer_names and parent.count("/") <= 2:
            grouped[parent].add(name)
    best_parent, best_found = max(
        grouped.items(), key=lambda item: len(item[1]), default=("", set())
    )
    if len(best_found) >= 3:
        prefix = best_parent + "/" if best_parent else ""
        add(
            "Layered application structure",
            "Code is separated into technical layers such as API/routes, models, "
            "schemas, and services.",
            [prefix + name for name in sorted(best_found)[:8]],
        )

    # Service / repository layering.
    layered = _dirs(ctx, "src") | top
    if {"services", "repositories"} <= layered or {"services", "dao"} <= layered:
        prefix = "src/" if {"services", "repositories"} <= _dirs(ctx, "src") else ""
        add(
            "Service / repository layering",
            "Business logic sits in services while data access is isolated in repositories.",
            _with_evidence(ctx, {"services", "repositories", "dao"}, prefix),
        )

    # Plugin architecture.
    for plugin_dir in ("plugins", "extensions", "addons"):
        if ctx.has_dir(plugin_dir):
            children = [
                p for p in ctx.dir_paths if p.startswith(plugin_dir + "/") and p.count("/") == 1
            ]
            add(
                "Plugin / extension architecture",
                "Optional capabilities are organized as separate plugin modules.",
                [plugin_dir] + children[:5],
            )
            break

    # Feature-based modules under src/ or app/.
    for parent in ("src", "app", "lib"):
        sibling_dirs = sorted(_dirs(ctx, parent))
        structural: dict[str, set[str]] = {}
        for name in sibling_dirs:
            internal = _dirs(ctx, f"{parent}/{name}")
            if len(ctx.files_under(f"{parent}/{name}")) >= 2:
                structural[name] = internal
        if len(structural) >= 3:
            common = (
                set.intersection(*(v for v in structural.values() if v))
                if all(structural.values())
                else set()
            )
            if common or all(len(v) >= 2 for v in structural.values()):
                add(
                    "Feature-based organization",
                    "Code appears grouped by feature/domain module rather than "
                    "purely by technical layer.",
                    [f"{parent}/{name}" for name in sorted(structural)[:6]],
                )
                break

    # Tests mirroring source layout.
    src_children = _dirs(ctx, "src")
    test_children = _dirs(ctx, "tests") | _dirs(ctx, "test")
    shared = sorted(src_children & test_children)
    if len(shared) >= 2:
        add(
            "Mirrored test layout",
            "Test directories mirror the source tree, making it easier to locate "
            "tests for a module.",
            [f"src/{name}" for name in shared[:4]] + [f"tests/{name}" for name in shared[:4]],
        )

    # CLI-oriented package.
    has_cli = bool(_with_evidence(ctx, {"cli", "commands"}) or ctx.has_file("__main__.py"))
    web_markers = {"frontend", "backend", "templates", "static", "public", "routes", "views"}
    if has_cli and not (top & web_markers):
        add(
            "Command-line application",
            "Structure is oriented around CLI commands rather than a web frontend.",
            _with_evidence(ctx, {"cli", "commands"})
            + [p for p in ("__main__.py", "pyproject.toml") if ctx.has_file(p)],
        )

    return patterns
