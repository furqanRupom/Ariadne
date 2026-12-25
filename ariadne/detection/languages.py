"""Language recognition from file extensions and manifest files."""

from __future__ import annotations

import fnmatch
from collections import defaultdict

from ariadne.detection.base import ProjectContext
from ariadne.detection.registry import REGISTRY
from ariadne.models import Confidence, Detection, DetectionCategory

EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".pyx": "Cython",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".d.ts": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".fs": "F#",
    ".c": "C",
    ".h": "C/C++ Header",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".swift": "Swift",
    ".m": "Objective-C",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".erl": "Erlang",
    ".hrl": "Erlang",
    ".scala": "Scala",
    ".clj": "Clojure",
    ".hs": "Haskell",
    ".elm": "Elm",
    ".dart": "Dart",
    ".lua": "Lua",
    ".zig": "Zig",
    ".nim": "Nim",
    ".r": "R",
    ".jl": "Julia",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".fish": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "CSS (SCSS)",
    ".sass": "CSS (Sass)",
    ".less": "CSS (Less)",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".tf": "HCL / Terraform",
    ".tfvars": "HCL / Terraform",
    ".proto": "Protocol Buffers",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".md": "Markdown",
    ".mdx": "Markdown",
}

# Languages where a root manifest is stronger evidence than a few stray files.
MANIFEST_TO_LANGUAGE: tuple[tuple[str, str], ...] = (
    ("Cargo.toml", "Rust"),
    ("go.mod", "Go"),
    ("package.json", "JavaScript / TypeScript"),
    ("pyproject.toml", "Python"),
    ("setup.py", "Python"),
    ("requirements.txt", "Python"),
    ("Pipfile", "Python"),
    ("pom.xml", "Java"),
    ("build.gradle", "Java / Kotlin"),
    ("build.gradle.kts", "Kotlin"),
    ("Gemfile", "Ruby"),
    ("composer.json", "PHP"),
    ("mix.exs", "Elixir"),
    ("pubspec.yaml", "Dart"),
    ("*.csproj", "C#"),
    ("*.sln", "C#"),
    ("stack.yaml", "Haskell"),
)


@REGISTRY.detector(
    name="Source languages",
    category=DetectionCategory.LANGUAGE,
    description="Programming languages inferred from source file extensions.",
    confidence=Confidence.INFERRED,
)
def detect_languages(ctx: ProjectContext) -> list[Detection]:
    """Group source files by language and emit the most prevalent ones."""
    by_language: dict[str, list[str]] = defaultdict(list)
    for file_node in ctx.files:
        language = EXTENSION_TO_LANGUAGE.get(file_node.extension)
        if language:
            by_language[language].append(file_node.path)

    detections: list[Detection] = []
    for language, paths in sorted(
        by_language.items(), key=lambda item: (-len(item[1]), item[0])
    ):
        # Ignore single stray files (e.g. one shell script in a Python repo).
        if len(paths) < 2 and language not in {"Rust", "Go", "Kotlin", "Swift", "Dart"}:
            continue
        detections.append(
            Detection(
                name=language,
                category=DetectionCategory.LANGUAGE,
                description=f"{len(paths)} {language} file(s) found",
                confidence=Confidence.INFERRED,
                evidence=tuple(sorted(paths)[:8]),
                detector="Source languages",
            )
        )
    return detections[:12]


@REGISTRY.detector(
    name="Language manifests",
    category=DetectionCategory.LANGUAGE,
    description="Programming languages declared by root-level package manifests.",
    confidence=Confidence.KNOWN,
)
def detect_language_manifests(ctx: ProjectContext) -> list[Detection]:
    detections: list[Detection] = []
    seen: set[str] = set()
    for pattern, language in MANIFEST_TO_LANGUAGE:
        if language in seen:
            continue
        matches = [
            f.path
            for f in ctx.files
            if "/" not in f.path and fnmatch.fnmatchcase(f.name, pattern)
        ]
        if not matches:
            continue
        seen.add(language)
        detections.append(
            Detection(
                name=language,
                category=DetectionCategory.LANGUAGE,
                description=f"Declared by {matches[0]}",
                confidence=Confidence.KNOWN,
                evidence=tuple(matches),
                detector="Language manifests",
            )
        )
    return detections
