# Ariadne

> Find your way through an unfamiliar codebase — locally, privately, and without AI.

Ariadne is an open-source command-line tool that helps developers orient themselves
in a new repository or project directory. It scans the filesystem, recognizes
frameworks and conventions from concrete evidence, explains what important files
and folders are likely responsible for, and generates Mermaid diagrams of the
structure and architecture.

It is **fast** (pure Python standard library, no dependencies), **private**
(everything runs offline; no source code is executed or uploaded), and **honest**
(when it cannot determine a file's purpose, it says so instead of guessing).

## Preview

![Ariadne terminal preview: analyze, annotated tree, and flow diagram](docs/ariadne-demo.png)

Real output from `ariadne analyze`, `ariadne tree --annotate`, and
`ariadne diagram --type flow` on [`examples/sample-api`](examples/sample-api).

Ariadne's Mermaid diagrams render directly in GitHub/GitLab Markdown — here is
the generated flow diagram for the same example:

```mermaid
%% Application flow (inferred from literal route definitions) — generated locally by Ariadne
flowchart LR
  n759e5d8a99["Client request"]
  n993c113a05["app/main.py<br/>Declared console script"]
  n759e5d8a99 --> n993c113a05
  subgraph n8d39d8695a["Detected routes"]
    n3d7ef7077c["/hello/{name}<br/><small>app/routes.py</small>"]
  end
  n993c113a05 --> n3d7ef7077c
```

---

## Why Ariadne?

Cloning an unfamiliar repo usually means staring at a wall of folders and
asking: *Where does execution start? What is `services/` for? Is this a monorepo?
Which config files matter?* Ariadne answers those questions by combining:

- a clean, customizable directory tree,
- evidence-based detection of languages, frameworks, and tooling,
- curated explanations for common files and directories,
- entry-point, architectural pattern, and static import analysis,
- Mermaid diagrams you can paste into Markdown or view in GitHub/GitLab.

## Features

| Feature | What it does |
| --- | --- |
| **Directory analysis** | Recursive tree with sensible default ignores (`.git`, `node_modules`, `venv`, `__pycache__`, build output, …) plus `.gitignore` support and custom patterns. |
| **Stack detection** | Recognizes Python, JS/TS, Go, Rust, Java/Kotlin, Ruby, PHP, .NET, and 25+ frameworks/tools (Django, Flask, FastAPI, React, Next.js, Vue, Svelte, Angular, Rails, Laravel, Docker, Terraform, Kubernetes, GitHub Actions, monorepos, …) from manifest files and source evidence. |
| **Project understanding** | Identifies entry points (including manifest-declared scripts), architectural patterns (MVC, layered, clean/hexagonal, client/server, feature-based, plugin, monorepo), and explains notable files/folders with a confidence level. |
| **Honest uncertainty** | Unrecognized files and folders are listed as *Not classified*, never assigned an invented purpose. |
| **Mermaid diagrams** | Directory structure, project architecture, module/directory relationships (from static imports), and application flow (from literal route definitions). Exported as Markdown with fenced Mermaid blocks. |
| **Developer-friendly CLI** | Six focused commands, `--json` output for scripting, progress indicator for large repos, clear errors, color control, and `--help` everywhere. |
| **Privacy and safety** | No network access, no LLM/AI dependencies, no code execution, symlinks not followed, bounded text reads, and secret-like filenames reported by name only. |

## Installation

Requires **Python 3.11+**. No third-party runtime packages are needed.

The PyPI distribution is named `ariadne-cli` (the `ariadne` name on PyPI belongs
to a different project). The installed command and Python import package are
both `ariadne`.

### From PyPI

```bash
python -m pip install ariadne-cli
ariadne --version
```

### From a checkout (development install)

```bash
git clone https://github.com/furqanRupom/Ariadne.git
cd Ariadne
python -m pip install -e .
ariadne --version
```

### Without installing

```bash
python -m ariadne .
```

## Quick start

```bash
ariadne .                          # Same as `ariadne analyze .`
ariadne analyze ./my-project       # Full overview with explanations
ariadne tree . --annotate          # Tree with purpose labels
ariadne explain ./src              # Explain a directory and its contents
ariadne diagram . --type all       # Print Mermaid diagrams
ariadne export . --format mermaid  # Write ariadne-report.md
```

## Commands

### `ariadne analyze [path]` (default)

Prints a high-level overview: statistics, detected stack, entry points,
architectural patterns, directory guide, notable files, unclassified items,
and caveats.

```bash
ariadne analyze ./my-project --json
```

### `ariadne tree [path]`

Prints a clean Unicode directory tree.

```bash
ariadne tree . --annotate          # Add labels for recognized items
ariadne tree . --dirs-only --depth 2
```

### `ariadne explain [path] [target]`

Explains a directory and its direct contents (or a single file), with file
counts and byte sizes for subdirectories. Ignored paths are never shown.

```bash
ariadne explain ./src
ariadne explain . src/api
```

### `ariadne diagram [path]`

Generates Mermaid diagrams:

- `--type structure` — directory tree with recognized annotations (`--depth N`)
- `--type architecture` — entry points, project areas, config, and detected dependencies
- `--type relationships` — internal import/dependency graph between directories
- `--type flow` — client → entry point → literal route definitions
- `--type all` — every diagram with sufficient evidence (default)

```bash
ariadne diagram . --type architecture
ariadne diagram . --type all --output docs/architecture.mmd
```

When a diagram cannot be supported by evidence (for example, no detectable
imports), Ariadne says so instead of drawing invented connections.

### `ariadne export [path]`

Writes a full report. `--format mermaid` (default) produces Markdown containing
all available Mermaid diagrams; `--format json` produces structured data.

```bash
ariadne export ./ --format mermaid --output ARCHITECTURE.md
ariadne export ./ --format json --output report.json
```

Existing output files are protected unless `--force` is passed.

### `ariadne detectors`

Lists all registered built-in detectors — useful when contributing new ones.

## Common options

| Option | Applies to | Description |
| --- | --- | --- |
| `--ignore PATTERN` | scan commands | Ignore an extra directory/file glob (repeatable). |
| `--no-gitignore` | scan commands | Do not consult `.gitignore` files. |
| `--max-depth N` | scan commands | Limit recursion depth (default: 12). |
| `--max-files N` | scan commands | Limit number of files scanned (default: 20000). |
| `--include-hidden` | scan commands | Include hidden directories (`.git` and default ignores stay excluded). |
| `--color` / `--no-color` | scan commands | Force or disable ANSI colors. `NO_COLOR` is respected. |
| `-q`, `--quiet` | scan commands | Suppress non-essential output. |
| `--no-progress` | scan commands | Disable the progress indicator. |
| `--json` | analyze, tree, explain, diagram | Machine-readable JSON output. |

## Privacy and safety

Ariadne is designed to be safe to run on code you do not trust:

- **100% local.** No network requests, telemetry, or AI/LLM services.
- **No execution.** Project files are never imported, evaluated, or executed.
  Python imports are parsed with `ast.parse`, which only builds a syntax tree.
- **Bounded reads.** Only small text files (up to 256 KB, or 64 KB for import
  scanning) are inspected, and binary content is rejected before decoding.
- **No secret disclosure.** Files whose names suggest credentials (`.env`,
  `*.pem`, `id_rsa`, …) are reported by name only; values are never printed or
  exported, and output text is passed through a redaction filter.
- **No symlink following.** Directory symlinks are skipped by default.
- **Respects `.gitignore`.** Root and nested `.gitignore` files are honored where
  possible, including negation, anchored paths, and `**` globs.

## Architecture

```
ariadne/
├── cli.py                 # argparse commands, terminal output, exit codes
├── models.py              # shared dataclasses (ScanResult, Detection, Report, …)
├── scanner.py             # read-only recursive directory walk
├── gitignore.py           # dependency-free .gitignore matcher
├── safety.py              # safe text reads, secret detection, redaction
├── output.py              # colors, progress reporting
├── explain.py             # builds the ProjectReport, explains a path
├── detection/
│   ├── base.py            # ProjectContext and Detector base class
│   ├── registry.py        # @REGISTRY.detector(...) plugin registration
│   ├── languages.py       # extension and manifest language detectors
│   └── frameworks.py      # framework/tooling detectors
├── analysis/
│   ├── structure.py       # tree rendering, stats, entry points
│   ├── patterns.py        # architectural pattern recognition
│   └── relationships.py   # static import graph
├── knowledge/
│   └── catalog.py         # curated explanations for known files/folders
├── diagrams/
│   └── mermaid.py         # Mermaid generators
└── export.py              # Markdown/Mermaid and JSON writers
```

### Extending Ariadne

Adding a framework detector takes one function and one decorator:

```python
from ariadne.detection.registry import REGISTRY
from ariadne.models import DetectionCategory


@REGISTRY.detector(
    name="MyFramework",
    category=DetectionCategory.FRAMEWORK,
    description="MyFramework web application.",
)
def detect_myframework(ctx):
    return ["myframework.toml"] if ctx.has_file("myframework.toml") else []
```

Return a list of evidence paths ( Ariadne verifies they exist) or a `Detection`
object for full control. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add
analyzers, catalog entries, and diagram types.

## Limitations

- Ariadne uses structure, filenames, manifests, and lightweight static parsing.
  It does not perform full type checking, semantic analysis, or runtime tracing.
- Some projects use unconventional layouts; Ariadne deliberately reports those
  parts as *Not classified* instead of guessing.
- Relationship diagrams cover Python, JS/TS, Go, and Rust internal imports,
  subject to `--max-files` (default 1200 files for dependency analysis).
- `.gitignore` support covers the common rule set; exotic patterns such as
  recursively negated directory re-inclusion may differ from Git.

## Development

```bash
python -m pip install -e '.[dev]'
python -m unittest discover -s tests -t .   # works without pytest too
pytest                                      # if installed
ruff check .
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full development guide.

## Contributing

Issues, ideas, new framework detectors, catalog entries, and diagram features
are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our
[Code of Conduct](CODE_OF_CONDUCT.md) first.

## License

MIT — see [LICENSE](LICENSE).
