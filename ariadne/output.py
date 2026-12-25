"""Terminal formatting, color handling, and progress reporting."""

from __future__ import annotations

import os
import sys
from typing import TextIO

from ariadne.models import Confidence

_CODES = {
    "bold": "1",
    "dim": "2",
    "cyan": "36",
    "green": "32",
    "yellow": "33",
    "red": "31",
    "blue": "34",
}


def supports_color(force: bool | None = None) -> bool:
    """Decide whether ANSI colors should be emitted."""
    if force is True:
        return True
    if force is False or os.environ.get("NO_COLOR"):
        return False
    return bool(sys.stdout.isatty())


class Printer:
    """Small wrapper for consistent, optionally colored terminal output."""

    def __init__(
        self,
        *,
        color: bool = False,
        quiet: bool = False,
        stream: TextIO | None = None,
        error_stream: TextIO | None = None,
    ) -> None:
        self.color = color
        self.quiet = quiet
        self.stream = stream or sys.stdout
        self.error_stream = error_stream or sys.stderr

    def style(self, text: str, *styles: str) -> str:
        if not self.color or not styles:
            return text
        prefix = "".join(f"\033[{__CODES[s]}m" for s in styles if s in _CODES)
        return f"{prefix}{text}\033[0m" if prefix else text

    def heading(self, text: str) -> None:
        if self.quiet:
            return
        self.stream.write(f"\n{self.style(text, 'bold', 'cyan')}\n")

    def line(self, text: str = "") -> None:
        if self.quiet:
            return
        self.stream.write(text + "\n")

    def bullet(self, text: str, *, dim: bool = False) -> None:
        if self.quiet:
            return
        body = self.style(text, "dim") if dim else text
        self.stream.write(f"  {self.style('•', 'cyan')} {body}\n")

    def warn(self, text: str) -> None:
        if self.quiet:
            return
        self.error_stream.write(f"{self.style('Warning:', 'bold', 'yellow')} {text}\n")

    def error(self, text: str) -> None:
        self.error_stream.write(f"{self.style('Error:', 'bold', 'red')} {text}\n")

    def success(self, text: str) -> None:
        if not self.quiet:
            self.stream.write(f"{self.style('✓', 'green')} {text}\n")


class ProgressReporter:
    """Show scan progress on stderr without cluttering piped output."""

    def __init__(self, *, enabled: bool | None = None, stream: TextIO | None = None) -> None:
        self.stream = stream or sys.stderr
        self.tty = self.stream.isatty()
        self.enabled = self.tty if enabled is None else enabled
        self.count = 0
        self.last = ""
        self.finished = False

    def update(self, path: str, count: int) -> None:
        self.count = count
        if not self.enabled or not self.tty:
            return
        spinner = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")[count % 10]
        self.last = f"\r{spinner} Scanning… {count} files ({path[:60]})"
        self.stream.write(self.last)
        self.stream.flush()

    def finish(self, duration: float) -> None:
        if self.finished:
            return
        self.finished = True
        if self.enabled and self.tty:
            self.stream.write("\r" + " " * max(0, len(self.last)) + "\r")
            self.stream.flush()
        elif self.enabled and self.count > 500:
            self.stream.write(f"Scanned {self.count} files in {duration:.2f}s\n")
            self.stream.flush()


def confidence_badge(confidence: Confidence, color: bool = False) -> str:
    """Short confidence marker suitable for terminal output."""
    labels = {
        Confidence.KNOWN: "[known]",
        Confidence.INFERRED: "[inferred]",
        Confidence.UNKNOWN: "[unknown]",
    }
    text = labels[confidence]
    if not color:
        return text
    code = {Confidence.KNOWN: "32", Confidence.INFERRED: "33", Confidence.UNKNOWN: "2"}[confidence]
    return f"\033[{code}m{text}\033[0m"
