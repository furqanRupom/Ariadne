# Contributing to Ariadne

Thanks for helping make Ariadne a genuinely useful tool for exploring unfamiliar
codebases. Contributions of all sizes are welcome: bug reports, documentation,
new framework detectors, catalog explanations, analyzers, and diagrams.

Please read the [Code of Conduct](CODE_OF_CONDUCT.md) before participating.

## Getting started

```bash
git clone https://github.com/furqanRupom/Ariadne.git
cd Ariadne
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

Run the test suite:

```bash
python -m unittest discover -s tests -t .
# or, with the dev extras installed:
pytest
ruff check .
```

Try Ariadne on itself and on other repositories:

```bash
python -m ariadne .
python -m ariadne diagram . --type all
```

## Project principles

1. **Evidence over guesswork.** Every detection, explanation, and diagram edge
   should point to concrete files or conventions. If the evidence is missing,
   report uncertainty rather than inventing meaning.
2. **Privacy and safety first.** No network calls, no LLM dependencies, no
   execution of analyzed code, no secret values in output.
3. **Fast and dependency-free.** The runtime uses only the Python standard
   library. Keep scans linear in the number of files and bound all file reads.
4. **Modular and extensible.** Detectors, analyzers, and diagram generators are
   registered independently so contributors can add features without rewriting
   the CLI.

## Where to make changes

| Goal | Where |
| --- | --- |
| Recognize a new framework, runtime, or tool | `ariadne/detection/frameworks.py` or `languages.py` |
| Explain a well-known file or folder | `FILE_CATALOG` / `DIR_CATALOG` in `ariadne/knowledge/catalog.py` |
| Recognize an architectural pattern | `ariadne/analysis/patterns.py` |
| Detect new entry points or relationships | `ariadne/analysis/structure.py`, `relationships.py` |
| Add a Mermaid diagram type | `ariadne/diagrams/mermaid.py` and `ariadne/cli.py` |
| Change default ignore behavior | `ariadne/scanner.py`, `ariadne/gitignore.py` |
| Add CLI flags or output formatting | `ariadne/cli.py`, `ariadne/output.py`, `ariadne/export.py` |

## Adding a detector

Detectors are small functions registered with `@REGISTRY.detector(...)`.
The function receives a `ProjectContext` with fast, read-only queries:

- `ctx.has_file("manage.py")`, `ctx.has_dir("src")`
- `ctx.files_named("package.json")`, `ctx.files_with_ext(".py")`
- `ctx.read_text("package.json")` (bounded, safe; returns `None` for binary/missing files)
- `ctx.files_under("app/")`, `ctx.file_paths`, `ctx.dir_paths`

Return a list of **evidence paths** (relative, posix); Ariadne filters out paths
that do not exist and attaches them to the resulting `Detection`:

```python
from ariadne.detection.registry import REGISTRY
from ariadne.models import DetectionCategory


@REGISTRY.detector(
    name="Alembic",
    category=DetectionCategory.TOOLING,
    description="Database migration tool for SQLAlchemy.",
)
def detect_alembic(ctx):
    return ["alembic.ini"] if ctx.has_file("alembic.ini") else []
```

For custom confidence or description, return a `Detection` object instead.
Add tests in `tests/test_detection.py` using `make_project` to create a tiny
temporary project. Run `python -m ariadne detectors` to confirm registration.

## Adding catalog explanations

Add an entry to `FILE_CATALOG` (exact basename) or `DIR_CATALOG` (basename or
relative path) with a short title, a genuinely informative purpose, a category,
and `Confidence.KNOWN` or `Confidence.INFERRED`. Do not add speculative entries
for ambiguous names — leaving them unknown is a feature.

## Adding a diagram

1. Write a generator in `ariadne/diagrams/mermaid.py` that returns Mermaid
   source, or `None` when there is insufficient evidence.
2. Use `escape_label` / `_label` for all file and directory names.
3. Register it in `generate_all_diagrams` and expose it via `--type` in
   `ariadne/cli.py`.
4. Add tests in `tests/test_diagrams.py`, including a case where the diagram
   should **not** be generated.

## Submitting a pull request

- Keep changes focused; one detector or fix per PR is ideal.
- Add or update tests for new behavior.
- Update `README.md` when adding a user-visible command, option, or feature.
- Run `python -m unittest discover -s tests -t .` and `ruff check .`.
- Describe *why* the change helps someone navigating an unfamiliar repository,
  and include an example project layout that triggers your detector if relevant.

## Reporting bugs

Use the bug report issue template and include:

- Ariadne version and Python version (`ariadne --version`, `python --version`),
- the command you ran and the output/error,
- a minimal directory layout that reproduces the issue (no private source code).

Never include secrets or proprietary source in issues or pull requests.

## License

By contributing, you agree that your contributions will be licensed under the
MIT License, the same as the project.
