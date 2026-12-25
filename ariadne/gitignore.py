"""A small, dependency-free .gitignore matcher.

Implements the subset of gitignore rules that matters for directory scanning:
comments, negation (``!``), directory-only rules (trailing ``/``), anchored
rules (containing ``/``), and ``**`` globstar matching. Nested ``.gitignore``
files are supported relative to their own directory.

Rules are evaluated in order, with the last matching rule winning (matching
Git's behavior). Negation cannot re-include children of an ignored directory
because the scanner never descends into ignored directories.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

MAX_GITIGNORE_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class _Rule:
    pattern: str
    regex: re.Pattern[str]
    negated: bool
    dir_only: bool
    base: str  # relative directory containing the .gitignore, posix, no trailing slash


def _segment_to_regex(segment: str) -> str:
    translated = fnmatch.translate(segment)
    # fnmatch.translate terminates with \Z (or \z on newer Pythons); drop the
    # end anchor so path segments can be composed into one regex.
    for ending in (r"\Z", r"\z"):
        if translated.endswith(ending):
            return translated[: -len(ending)]
    return translated


def _compile_rule(pattern: str, base: str) -> tuple[re.Pattern[str], bool]:
    """Compile one gitignore pattern into a regex matched against a relative posix path."""
    dir_only = pattern.endswith("/")
    if dir_only:
        pattern = pattern[:-1]
    anchored = "/" in pattern
    if pattern.startswith("/"):
        pattern = pattern[1:]

    parts = pattern.split("/")
    regex = ""
    for index, part in enumerate(parts):
        if part == "**":
            regex += ".*" if index == len(parts) - 1 else "(?:.*/)?"
        else:
            regex += _segment_to_regex(part)
            if index < len(parts) - 1:
                regex += "/"

    if not anchored:
        regex = rf"(?:.*/)?{regex}"

    prefix = rf"{re.escape(base)}/" if base else ""
    return re.compile(rf"^{prefix}{regex}$", re.DOTALL), dir_only


def _unescape(line: str) -> str:
    """Handle Git's backslash escapes for leading ``#``/``!`` and trailing spaces."""
    out: list[str] = []
    i = 0
    while i < len(line):
        char = line[i]
        if char == "\\" and i + 1 < len(line) and line[i + 1] in "#! \\":
            out.append(line[i + 1])
            i += 2
        else:
            out.append(char)
            i += 1
    return "".join(out)


def parse_gitignore(text: str, base: str = "") -> list[_Rule]:
    """Parse gitignore text into an ordered list of rules."""
    rules: list[_Rule] = []
    base = base.strip("/")
    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        # Trailing unescaped whitespace is ignored unless escaped with a backslash.
        line = re.sub(r"(?<!\\)\s+$", "", line)
        if not line:
            continue
        negated = line.startswith("!")
        if negated:
            line = line[1:]
        pattern = _unescape(line).replace("\\", "/")
        if not pattern or pattern == "/":
            continue
        regex, dir_only = _compile_rule(pattern, base)
        rules.append(_Rule(pattern, regex, negated, dir_only, base))
    return rules


class GitIgnoreMatcher:
    """Evaluate an ordered collection of gitignore rules."""

    def __init__(self, rules: list[_Rule] | None = None) -> None:
        self.rules: list[_Rule] = list(rules or [])

    @classmethod
    def from_root(cls, root: Path) -> GitIgnoreMatcher:
        """Load the root ``.gitignore`` if present."""
        matcher = cls()
        matcher.add_file(root / ".gitignore")
        return matcher

    def add_file(self, path: Path, base: str = "") -> bool:
        """Add rules from a ``.gitignore`` file; return True if rules were loaded."""
        try:
            if not path.is_file() or path.stat().st_size > MAX_GITIGNORE_BYTES:
                return False
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        self.rules.extend(parse_gitignore(text, base))
        return True

    def matches(self, rel_path: str, is_dir: bool = False) -> bool:
        """Return True if ``rel_path`` (posix, relative to scan root) is ignored.

        Rules are evaluated against the path and each of its directory prefixes,
        so ignoring a directory also ignores everything inside it.
        """
        path = rel_path.strip("/")
        parts = path.split("/") if path else []
        candidates = [
            ("/".join(parts[:index]), index < len(parts))
            for index in range(1, len(parts) + 1)
        ]
        ignored = False
        for prefix, is_parent in candidates:
            for rule in self.rules:
                if rule.dir_only and not (is_parent or is_dir):
                    continue
                if rule.regex.match(prefix):
                    ignored = not rule.negated
        return ignored

    @property
    def active(self) -> bool:
        return bool(self.rules)
