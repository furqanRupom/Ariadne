"""Command-line interface for Ariadne."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ariadne import __version__
from ariadne.analysis import render_tree
from ariadne.detection import detect_all
from ariadne.detection.registry import REGISTRY, register_builtin_detectors
from ariadne.diagrams import generate_all_diagrams
from ariadne.explain import explain_detections, explain_path, explain_project
from ariadne.export import ExportError, export_json, export_mermaid
from ariadne.models import ProjectReport, ScanResult
from ariadne.output import Printer, ProgressReporter, confidence_badge, supports_color
from ariadne.scanner import ScanError, ScanOptions, scan_directory

COMMANDS = frozenset({"analyze", "tree", "explain", "diagram", "export", "detectors"})

EPILOG = """examples:
  ariadne .                          Quick overview of the current directory
  ariadne analyze ./my-project       Full analysis with explanations
  ariadne tree . --annotate          Directory tree with purpose labels
  ariadne explain ./src              Explain a directory and its contents
  ariadne diagram . --type all       Print all available Mermaid diagrams
  ariadne export . --format mermaid  Write ariadne-report.md

Ariadne works entirely offline: no source code is executed or uploaded.
"""


def _add_scan_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "path", nargs="?", default=".", help="Project directory to inspect (default: .)"
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="PATTERN",
        help="Additional directory or file pattern to ignore (repeatable)",
    )
    parser.add_argument(
        "--no-gitignore", action="store_true", help="Do not consult .gitignore files"
    )
    parser.add_argument(
        "--max-depth", type=int, default=12, help="Maximum directory depth (default: 12)"
    )
    parser.add_argument(
        "--max-files", type=int, default=20_000, help="Maximum files to scan (default: 20000)"
    )
    parser.add_argument("--include-hidden", action="store_true", help="Include hidden directories")
    parser.add_argument(
        "--color", dest="color", action="store_true", default=None, help="Force colored output"
    )
    parser.add_argument(
        "--no-color", dest="color", action="store_false", help="Disable colored output"
    )
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress non-essential output")
    parser.add_argument("--no-progress", action="store_true", help="Disable progress indicator")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ariadne",
        description=(
            "Understand unfamiliar project directories and codebases — locally and privately."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"ariadne {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    analyze = sub.add_parser("analyze", help="Full project analysis (default command)")
    _add_scan_options(analyze)

    tree = sub.add_parser("tree", help="Print a clean directory tree")
    _add_scan_options(tree)
    tree.add_argument(
        "--annotate", action="store_true", help="Annotate recognized files and folders"
    )
    tree.add_argument("--dirs-only", action="store_true", help="Show directories only")
    tree.add_argument("--depth", type=int, default=None, help="Limit tree depth")
    tree.add_argument("--dirs", action="store_true", help="Alias for --dirs-only")

    explain = sub.add_parser("explain", help="Explain a directory or file and its neighbors")
    _add_scan_options(explain)
    explain.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Path inside the project to explain (defaults to the given path)",
    )

    diagram = sub.add_parser("diagram", help="Generate Mermaid diagrams")
    _add_scan_options(diagram)
    diagram.add_argument(
        "--type",
        choices=("structure", "architecture", "relationships", "flow", "all"),
        default="all",
        help="Diagram type to generate (default: all)",
    )
    diagram.add_argument(
        "--output", "-o", default=None, help="Write diagram(s) to file instead of stdout"
    )
    diagram.add_argument(
        "--depth", type=int, default=3, help="Max depth for structure diagrams (default: 3)"
    )

    export = sub.add_parser("export", help="Export a full Markdown/Mermaid or JSON report")
    _add_scan_options(export)
    export.add_argument(
        "--format",
        choices=("mermaid", "json"),
        default="mermaid",
        help="Report format (default: mermaid)",
    )
    export.add_argument("--output", "-o", default=None, help="Output file path")
    export.add_argument("--force", action="store_true", help="Overwrite an existing output file")

    sub.add_parser("detectors", help="List registered framework/language detectors")
    return parser


def _make_options(args: argparse.Namespace, progress: ProgressReporter) -> ScanOptions:
    options = ScanOptions(
        use_gitignore=not args.no_gitignore,
        max_depth=max(0, args.max_depth),
        max_files=max(1, args.max_files),
        include_hidden=args.include_hidden,
        on_progress=progress.update if not args.no_progress else None,
    )
    return options.with_extra_ignores(args.ignore)


def _scan(args: argparse.Namespace, progress: ProgressReporter) -> ScanResult:
    result = scan_directory(args.path, _make_options(args, progress))
    progress.finish(result.duration_seconds)
    return result


def _printer(args: argparse.Namespace) -> Printer:
    return Printer(
        color=supports_color(getattr(args, "color", None)),
        quiet=getattr(args, "quiet", False),
    )


def _report(result: ScanResult, *, include_dependencies: bool = True) -> ProjectReport:
    detections = detect_all(result)
    return explain_project(result, detections, include_dependencies=include_dependencies)


def _print_report(printer: Printer, report: ProjectReport, target: str = ".") -> None:
    stats = report.stats
    printer.heading(f"Ariadne · {report.root}")
    printer.line("─" * min(72, len(report.root) + 12))

    printer.heading("Overview")
    printer.bullet(
        f"{stats['files']} files in {stats['directories']} directories · "
        f"{stats['total_size']} · scanned in {stats['duration_seconds']}s"
    )
    printer.bullet(f"Top extensions: {stats['top_extensions']}")
    if report.detections:
        stack = explain_detections(report.detections)
        printer.bullet(f"Detected: {stack}")
    if report.stats["gitignore_active"]:
        printer.bullet(
            f".gitignore applied · {stats['ignored_dirs']} dirs "
            f"and {stats['ignored_files']} files excluded",
            dim=True,
        )

    printer.heading("Entry points")
    if report.entry_points:
        for item in report.entry_points[:8]:
            printer.bullet(
                f"{item.path} — {item.title} {confidence_badge(item.confidence, printer.color)}"
            )
            if item.reason and not printer.quiet:
                printer.line(f"      {item.reason}")
    else:
        printer.bullet("No clear entry point found from common conventions.", dim=True)

    printer.heading("Architectural patterns")
    if report.patterns:
        for item in report.patterns:
            printer.bullet(f"{item.title} {confidence_badge(item.confidence, printer.color)}")
            printer.line(f"      {item.purpose}")
            printer.line(f"      {item.reason}")
    else:
        printer.bullet(
            "No clear architectural pattern could be confirmed from directory names alone.",
            dim=True,
        )

    printer.heading("Directory guide")
    if report.directory_guide:
        for item in report.directory_guide[:20]:
            badge = confidence_badge(item.confidence, printer.color)
            printer.bullet(f"{item.path}/ — {item.title} {badge}: {item.purpose}")
    else:
        printer.bullet("No recognized top-level directories.", dim=True)

    printer.heading("Notable files")
    if report.notable_files:
        for item in report.notable_files[:18]:
            printer.bullet(f"{item.path} — {item.title}")
    else:
        printer.bullet("No files matched a known convention.", dim=True)

    if report.unknowns:
        printer.heading(f"Not classified ({len(report.unknowns)})")
        printer.line(
            "  Ariadne could not determine the purpose of these items; inspect them directly."
        )
        for unknown in report.unknowns[:12]:
            printer.bullet(unknown, dim=True)
        if len(report.unknowns) > 12:
            printer.bullet(f"... and {len(report.unknowns) - 12} more", dim=True)

    if report.caveats:
        printer.heading("Caveats")
        for caveat in report.caveats:
            printer.bullet(caveat, dim=True)

    printer.line()
    printer.line(
        printer.style(
            f"Next: `ariadne tree {target} --annotate` · "
            f"`ariadne diagram {target}` · `ariadne export {target}`",
            "dim",
        )
    )


def _tree_json(result: ScanResult) -> dict[str, Any]:
    def serialize(node: Any) -> dict[str, Any]:
        data: dict[str, Any] = {"name": node.name, "kind": node.kind, "path": node.path}
        if node.kind == "file":
            data["size"] = node.size
            data["extension"] = node.extension
        else:
            data["children"] = [serialize(child) for child in node.children]
        return data

    return {
        "root": str(result.root),
        "tree": serialize(result.tree),
        "stats": {"files": result.file_count, "directories": result.directory_count},
    }


def command_analyze(args: argparse.Namespace, printer: Printer, progress: ProgressReporter) -> int:
    result = _scan(args, progress)
    report = _report(result)
    if args.json:
        report.diagrams = generate_all_diagrams(report, result)
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return 0
    _print_report(printer, report, args.path)
    return 0


def command_tree(args: argparse.Namespace, printer: Printer, progress: ProgressReporter) -> int:
    result = _scan(args, progress)
    if args.json:
        print(json.dumps(_tree_json(result), indent=2, ensure_ascii=False))
        return 0
    print(
        render_tree(
            result,
            max_depth=args.depth,
            annotate=args.annotate,
            dirs_only=args.dirs_only or args.dirs,
            color=printer.color,
        )
    )
    return 0


def command_explain(args: argparse.Namespace, printer: Printer, progress: ProgressReporter) -> int:
    raw = Path(args.path).expanduser()
    target = args.target
    if target is None and raw.is_file():
        scan_path = raw.parent
        target = raw.name
    else:
        scan_path = raw
    args.path = str(scan_path)
    result = _scan(args, progress)
    try:
        explanation, children, file_count, total_bytes = explain_path(result, target or "")
    except (ValueError, FileNotFoundError) as exc:
        printer.error(str(exc))
        return 1

    if args.json:
        payload = {
            "root": str(result.root),
            "target": {
                "path": explanation.path if explanation else "",
                "title": explanation.title if explanation else "",
                "purpose": explanation.purpose if explanation else "",
                "confidence": explanation.confidence.value if explanation else "",
            },
            "files": file_count,
            "bytes": total_bytes,
            "children": [
                {
                    "path": c.path,
                    "title": c.title,
                    "purpose": c.purpose,
                    "confidence": c.confidence.value,
                    "category": c.category,
                }
                for c in children
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    heading_target = (explanation.path or explanation.title) if explanation else result.root.name
    printer.heading(f"Ariadne explain · {heading_target}")
    if explanation:
        badge = confidence_badge(explanation.confidence, printer.color)
        printer.bullet(f"{explanation.title} {badge} — {explanation.purpose}")
    printer.line(f"  {file_count} file(s), {total_bytes:,} bytes scanned")
    printer.heading("Contents")
    if not children:
        printer.bullet("(empty or no accessible entries)", dim=True)
    for child in children:
        suffix = "/" if (result.root / child.path).is_dir() else ""
        printer.bullet(
            f"{child.path}{suffix} — {child.title} "
            f"{confidence_badge(child.confidence, printer.color)}: {child.purpose}"
        )
    return 0


def command_diagram(args: argparse.Namespace, printer: Printer, progress: ProgressReporter) -> int:
    result = _scan(args, progress)
    if args.type == "structure":
        from ariadne.diagrams import structure_diagram

        diagrams = {"structure": structure_diagram(result, max_depth=args.depth)}
    else:
        report = _report(result)
        all_diagrams = generate_all_diagrams(report, result)
        if args.type == "all":
            diagrams = all_diagrams
        else:
            diagrams = {args.type: all_diagrams[args.type]} if args.type in all_diagrams else {}

    for kind in ("relationships", "flow"):
        if args.type in {kind, "all"} and kind not in diagrams:
            printer.warn(
                f"No {kind.replace('_', ' ')} diagram generated: "
                "not enough unambiguous evidence in this project."
            )

    if args.json:
        print(json.dumps(diagrams, indent=2, ensure_ascii=False))
        return 0

    if args.output:
        output = Path(args.output).expanduser()
        if len(diagrams) == 1:
            targets = {output: next(iter(diagrams.values()))}
        else:
            stem = output.with_suffix("")
            suffix = output.suffix or ".mmd"
            targets = {Path(f"{stem}.{name}{suffix}"): source for name, source in diagrams.items()}
        for path, source in targets.items():
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source.rstrip() + "\n", encoding="utf-8")
            except OSError as exc:
                printer.error(f"Could not write {path}: {exc}")
                return 1
            printer.success(f"Wrote {path}")
        return 0

    if not diagrams:
        printer.line("No diagrams available for the requested type.")
        return 0
    for index, (kind, source) in enumerate(diagrams.items()):
        if index:
            print()
        print(f"%% {kind.replace('_', ' ').title()} diagram")
        print(source.rstrip())
    return 0


def command_export(args: argparse.Namespace, printer: Printer, progress: ProgressReporter) -> int:
    result = _scan(args, progress)
    report = _report(result)
    report.diagrams = generate_all_diagrams(report, result)
    default_name = "ariadne-report.json" if args.format == "json" else "ariadne-report.md"
    output = args.output or default_name
    try:
        written = (
            export_json(report, output, force=args.force)
            if args.format == "json"
            else export_mermaid(report, report.diagrams, output, force=args.force)
        )
    except ExportError as exc:
        printer.error(str(exc))
        return 1
    printer.success(f"Wrote {written} ({len(report.diagrams)} diagram(s))")
    return 0


def command_detectors(
    args: argparse.Namespace, printer: Printer, progress: ProgressReporter
) -> int:
    register_builtin_detectors()
    print(f"Registered detectors ({len(REGISTRY.all_detectors())}):\n")
    for detector in REGISTRY.all_detectors():
        description = getattr(detector, "description", "")
        print(f"  {detector.name:<28} {detector.category.value:<13} {description}")
    print("\nAdd new detectors with @REGISTRY.detector(...) in ariadne/detection/.")
    return 0


def normalize_argv(argv: list[str]) -> list[str]:
    """Allow `ariadne .` as shorthand for `ariadne analyze .`."""
    if not argv:
        return ["analyze", "."]
    if argv[0] in COMMANDS:
        return argv
    if argv[0] in {"-h", "--help", "--version"}:
        return argv
    if argv[0].startswith("-"):
        return ["analyze"] + argv
    return ["analyze"] + argv


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(normalize_argv(raw_argv))
    if not hasattr(args, "command") or args.command is None:
        parser.print_help()
        return 0

    printer = _printer(args)
    disable_progress = (
        getattr(args, "no_progress", False)
        or getattr(args, "quiet", False)
        or getattr(args, "json", False)
    )
    progress = ProgressReporter(enabled=False if disable_progress else None)
    handlers = {
        "analyze": command_analyze,
        "tree": command_tree,
        "explain": command_explain,
        "diagram": command_diagram,
        "export": command_export,
        "detectors": command_detectors,
    }
    try:
        return handlers[args.command](args, printer, progress)
    except (ScanError, OSError, ValueError) as exc:
        printer.error(str(exc))
        return 1
    except KeyboardInterrupt:
        printer.error("Interrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
