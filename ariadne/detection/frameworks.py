"""Framework, runtime, and tooling detectors.

Every detector returns concrete evidence (relative file paths) found in the
project. To add a new detector, use ``@REGISTRY.detector(...)`` with a function
returning a list of evidence paths; no other file needs to be edited.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from ariadne.detection.base import ProjectContext
from ariadne.detection.registry import REGISTRY
from ariadne.models import DetectionCategory

FRAMEWORK = DetectionCategory.FRAMEWORK
PROJECT_TYPE = DetectionCategory.PROJECT_TYPE
TOOLING = DetectionCategory.TOOLING


def _existing(ctx: ProjectContext, candidates: Iterable[str]) -> list[str]:
    """Return canonical relative paths for the first candidates that exist."""
    return [path for candidate in candidates if (path := ctx.resolve(candidate)) is not None]


def _root_matches(ctx: ProjectContext, *patterns: str) -> list[str]:
    import fnmatch

    return [
        f.path
        for f in ctx.files
        if "/" not in f.path and any(fnmatch.fnmatchcase(f.name, p) for p in patterns)
    ]


def _text_mentions(ctx: ProjectContext, filename: str, *terms: str) -> list[str]:
    """Return manifests whose text mentions any of ``terms`` (case-insensitive)."""
    text = ctx.read_text(filename)
    if not text:
        return []
    lowered = text.lower()
    if any(term.lower() in lowered for term in terms):
        return [filename]
    return []


def _package_deps(ctx: ProjectContext, *terms: str) -> list[str]:
    """Look for dependency names in package.json without requiring strict JSON."""
    return _text_mentions(ctx, "package.json", *(f'"{term}"' for term in terms))


def _pyproject_mentions(ctx: ProjectContext, *terms: str) -> list[str]:
    text = ctx.read_text("pyproject.toml")
    if not text:
        return []
    lowered = text.lower()
    if any(term.lower() in lowered for term in terms):
        return ["pyproject.toml"]
    return []


# --- Build systems, runtimes, and containers --------------------------------


@REGISTRY.detector(
    name="Docker",
    category=TOOLING,
    description="Container build and/or compose configuration.",
)
def detect_docker(ctx: ProjectContext) -> list[str]:
    return _existing(
        ctx,
        (
            "Dockerfile",
            "docker-compose.yml",
            "docker-compose.yaml",
            "compose.yml",
            "compose.yaml",
            ".dockerignore",
        ),
    )


@REGISTRY.detector(
    name="GitHub Actions",
    category=TOOLING,
    description="CI/CD workflows under .github/workflows.",
)
def detect_github_actions(ctx: ProjectContext) -> list[str]:
    return [f.path for f in ctx.files_under(".github/workflows")]


@REGISTRY.detector(
    name="Python packaging",
    category=PROJECT_TYPE,
    description="Python package/application build configuration.",
)
def detect_python_packaging(ctx: ProjectContext) -> list[str]:
    return _existing(
        ctx,
        (
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "requirements.txt",
            "Pipfile",
            "uv.lock",
            "poetry.lock",
        ),
    )


@REGISTRY.detector(
    name="Node.js",
    category=PROJECT_TYPE,
    description="JavaScript/Node.js project with package manifest or lockfile.",
)
def detect_node(ctx: ProjectContext) -> list[str]:
    return _existing(
        ctx,
        (
            "package.json",
            "package-lock.json",
            "yarn.lock",
            "pnpm-lock.yaml",
            "bun.lockb",
            "bun.lock",
        ),
    )


@REGISTRY.detector(
    name="Go module",
    category=PROJECT_TYPE,
    description="Go module with declared dependencies.",
)
def detect_go_module(ctx: ProjectContext) -> list[str]:
    return _existing(ctx, ("go.mod", "go.sum"))


@REGISTRY.detector(
    name="Rust / Cargo",
    category=PROJECT_TYPE,
    description="Rust crate managed by Cargo.",
)
def detect_cargo(ctx: ProjectContext) -> list[str]:
    return _existing(ctx, ("Cargo.toml", "Cargo.lock"))


@REGISTRY.detector(
    name="Maven / Gradle",
    category=PROJECT_TYPE,
    description="JVM project built with Maven or Gradle.",
)
def detect_jvm_build(ctx: ProjectContext) -> list[str]:
    return _root_matches(
        ctx, "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle*", "gradlew", "mvnw"
    )


@REGISTRY.detector(
    name=".NET",
    category=PROJECT_TYPE,
    description=".NET solution or project files.",
)
def detect_dotnet(ctx: ProjectContext) -> list[str]:
    return [
        p for p in _root_matches(ctx, "*.sln", "*.csproj", "*.fsproj", "global.json")
    ] + _existing(ctx, ("Program.cs",))


@REGISTRY.detector(
    name="Ruby on Rails",
    category=FRAMEWORK,
    description="Ruby on Rails web application.",
)
def detect_rails(ctx: ProjectContext) -> list[str]:
    strong = _existing(ctx, ("config/routes.rb", "bin/rails", "config/application.rb"))
    return list(dict.fromkeys(_existing(ctx, ("Gemfile",)) + strong)) if strong else []


@REGISTRY.detector(
    name="PHP / Composer",
    category=PROJECT_TYPE,
    description="PHP project managed with Composer.",
)
def detect_composer(ctx: ProjectContext) -> list[str]:
    return _existing(ctx, ("composer.json", "composer.lock", "artisan", "index.php"))


@REGISTRY.detector(
    name="Laravel",
    category=FRAMEWORK,
    description="Laravel PHP framework application.",
)
def detect_laravel(ctx: ProjectContext) -> list[str]:
    return _existing(ctx, ("artisan", "config/app.php", "bootstrap/app.php")) + _text_mentions(
        ctx, "composer.json", "laravel/framework"
    )


@REGISTRY.detector(
    name="Terraform",
    category=TOOLING,
    description="Infrastructure-as-code with Terraform/HCL.",
)
def detect_terraform(ctx: ProjectContext) -> list[str]:
    tf_files = [f.path for f in ctx.files if f.extension in {".tf", ".tfvars"}]
    return sorted(tf_files)[:12]


@REGISTRY.detector(
    name="Kubernetes / Helm",
    category=TOOLING,
    description="Kubernetes manifests or Helm chart.",
)
def detect_k8s(ctx: ProjectContext) -> list[str]:
    evidence = _existing(
        ctx, ("Chart.yaml", "values.yaml", "kustomization.yaml", "kustomization.yml")
    )
    evidence += [p for p in _root_matches(ctx, "deployment*.yaml", "service*.yaml")][:4]
    return list(dict.fromkeys(evidence))[:10]


# --- Python web frameworks ---------------------------------------------------


@REGISTRY.detector(
    name="Django",
    category=FRAMEWORK,
    description="Django web framework (settings/manage.py present).",
)
def detect_django(ctx: ProjectContext) -> list[str]:
    evidence = _existing(ctx, ("manage.py",)) + _pyproject_mentions(ctx, "django")
    evidence += _text_mentions(ctx, "requirements.txt", "django")
    settings = [f.path for f in ctx.files if f.name == "settings.py" and f.path.count("/") <= 2]
    for path in settings[:2] + [p for p in ("wsgi.py", "asgi.py") if ctx.has_file(p)]:
        text = ctx.read_text(path)
        if text and ("django" in text.lower() or "INSTALLED_APPS" in text):
            evidence.append(path)
    return list(dict.fromkeys(evidence))[:8]


@REGISTRY.detector(
    name="FastAPI",
    category=FRAMEWORK,
    description="FastAPI Python web framework.",
)
def detect_fastapi(ctx: ProjectContext) -> list[str]:
    evidence = _pyproject_mentions(ctx, "fastapi")
    for manifest in ("requirements.txt", "requirements-dev.txt"):
        evidence += _text_mentions(ctx, manifest, "fastapi", "uvicorn")
    for path in ("main.py", "app/main.py", "src/main.py", "app.py"):
        text = ctx.read_text(path)
        if text and re.search(r"\bFastAPI\s*\(", text):
            evidence.append(path)
    return list(dict.fromkeys(evidence))[:8]


@REGISTRY.detector(
    name="Flask",
    category=FRAMEWORK,
    description="Flask Python web framework.",
)
def detect_flask(ctx: ProjectContext) -> list[str]:
    evidence = _pyproject_mentions(ctx, "flask")
    evidence += _text_mentions(ctx, "requirements.txt", "flask")
    for path in ("app.py", "main.py", "wsgi.py", "app/__init__.py"):
        text = ctx.read_text(path)
        if text and re.search(r"\bFlask\s*\(", text):
            evidence.append(path)
    return list(dict.fromkeys(evidence))[:8]


# --- JavaScript / TypeScript ecosystem --------------------------------------


@REGISTRY.detector(
    name="React",
    category=FRAMEWORK,
    description="React UI library.",
)
def detect_react(ctx: ProjectContext) -> list[str]:
    evidence = _package_deps(ctx, "react", "react-dom")
    jsx = [f.path for f in ctx.files if f.extension in {".jsx", ".tsx"}]
    if evidence and jsx:
        evidence += jsx[:3]
    elif len(jsx) >= 3 and ctx.has_file("package.json"):
        evidence = ["package.json"] + jsx[:3]
    else:
        return []
    return list(dict.fromkeys(evidence))[:8]


@REGISTRY.detector(
    name="Next.js",
    category=FRAMEWORK,
    description="Next.js React framework.",
)
def detect_nextjs(ctx: ProjectContext) -> list[str]:
    evidence = _root_matches(ctx, "next.config.*")
    evidence += _package_deps(ctx, "next")
    if evidence and (ctx.has_dir("app") or ctx.has_dir("pages")):
        evidence += ["app" if ctx.has_dir("app") else "pages"]
    return list(dict.fromkeys(evidence))[:8]


@REGISTRY.detector(
    name="Vue.js",
    category=FRAMEWORK,
    description="Vue.js UI framework.",
)
def detect_vue(ctx: ProjectContext) -> list[str]:
    evidence = _package_deps(ctx, "vue")
    evidence += _root_matches(ctx, "vue.config.*", "vite.config.*")
    evidence += [f.path for f in ctx.files if f.extension == ".vue"][:3]
    return list(dict.fromkeys(evidence))[:8]


@REGISTRY.detector(
    name="Nuxt",
    category=FRAMEWORK,
    description="Nuxt Vue framework.",
)
def detect_nuxt(ctx: ProjectContext) -> list[str]:
    return list(dict.fromkeys(_root_matches(ctx, "nuxt.config.*") + _package_deps(ctx, "nuxt")))


@REGISTRY.detector(
    name="Svelte / SvelteKit",
    category=FRAMEWORK,
    description="Svelte or SvelteKit application.",
)
def detect_svelte(ctx: ProjectContext) -> list[str]:
    evidence = _root_matches(ctx, "svelte.config.*") + _package_deps(ctx, "svelte")
    evidence += [f.path for f in ctx.files if f.extension == ".svelte"][:3]
    return list(dict.fromkeys(evidence))[:8]


@REGISTRY.detector(
    name="Vite",
    category=TOOLING,
    description="Vite frontend build tool.",
)
def detect_vite(ctx: ProjectContext) -> list[str]:
    return list(dict.fromkeys(_root_matches(ctx, "vite.config.*") + _package_deps(ctx, "vite")))[:6]


@REGISTRY.detector(
    name="Angular",
    category=FRAMEWORK,
    description="Angular web framework.",
)
def detect_angular(ctx: ProjectContext) -> list[str]:
    return list(
        dict.fromkeys(_existing(ctx, ("angular.json",)) + _package_deps(ctx, "@angular/core"))
    )[:6]


@REGISTRY.detector(
    name="Express",
    category=FRAMEWORK,
    description="Express.js Node server.",
)
def detect_express(ctx: ProjectContext) -> list[str]:
    evidence = _package_deps(ctx, "express")
    for path in ("app.js", "server.js", "index.js", "src/app.ts", "src/server.ts"):
        text = ctx.read_text(path)
        if text and "express" in text.lower():
            evidence.append(path)
    return list(dict.fromkeys(evidence))[:6]


# --- Documentation, testing, and repository organization --------------------


@REGISTRY.detector(
    name="Documentation generator",
    category=TOOLING,
    description="Docs site configuration (MkDocs, Sphinx, Docusaurus, Jekyll, Hugo).",
)
def detect_docs(ctx: ProjectContext) -> list[str]:
    return _existing(
        ctx,
        (
            "mkdocs.yml",
            "mkdocs.yaml",
            "conf.py",
            "docusaurus.config.js",
            "docusaurus.config.ts",
            "_config.yml",
            "hugo.toml",
            "config.toml",
            "book.toml",
        ),
    )


@REGISTRY.detector(
    name="Python test tooling",
    category=TOOLING,
    description="pytest configuration or test suite directory.",
)
def detect_pytest(ctx: ProjectContext) -> list[str]:
    evidence = _root_matches(ctx, "pytest.ini", "tox.ini", "conftest.py")
    evidence += _pyproject_mentions(ctx, "[tool.pytest")
    if ctx.has_dir("tests") or ctx.has_dir("test"):
        evidence += ["tests" if ctx.has_dir("tests") else "test"]
    return list(dict.fromkeys(evidence))[:6]


@REGISTRY.detector(
    name="Monorepo / workspace",
    category=PROJECT_TYPE,
    description="Multiple packages managed in one repository.",
)
def detect_monorepo(ctx: ProjectContext) -> list[str]:
    evidence = _existing(ctx, ("pnpm-workspace.yaml", "lerna.json", "nx.json", "turbo.json"))
    package_json = ctx.read_text("package.json")
    if package_json and '"workspaces"' in package_json:
        evidence += ["package.json"]
    cargo = ctx.read_text("Cargo.toml")
    if cargo and "[workspace]" in cargo:
        evidence += ["Cargo.toml"]
    if ctx.has_dir("packages") and (ctx.has_dir("apps") or len(ctx.dirs_named("packages"))):
        evidence += ["packages"]
    return list(dict.fromkeys(evidence))[:8]
