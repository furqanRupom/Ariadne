"""Privacy and safety helpers.

Ariadne only reads small manifest/source files needed for static recognition.
It never executes project code, never makes network requests, and strips
anything that looks like a secret value before displaying text.
"""

from __future__ import annotations

import re
from pathlib import Path

MAX_TEXT_BYTES = 256 * 1024

# Filenames that commonly hold credentials. We report their *presence*, never contents.
SENSITIVE_NAMES = frozenset(
    {
        ".env",
        ".env.local",
        ".env.production",
        ".env.development",
        ".env.staging",
        ".npmrc",
        ".pypirc",
        "id_rsa",
        "id_ed25519",
        "credentials.json",
        "service-account.json",
        "secrets.yaml",
        "secrets.yml",
        ".htpasswd",
    }
)

SENSITIVE_SUFFIXES = (".pem", ".key", ".pfx", ".p12")

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passwd|authorization|private[_-]?key|"
    r"access[_-]?key|client[_-]?secret)\b\s*[:=]\s*['\"]?([^\s'\",;]+)"
)


def is_sensitive_path(path: str | Path) -> bool:
    """Return True if a path's name suggests it may contain credentials."""
    name = Path(path).name.lower()
    return name in SENSITIVE_NAMES or name.endswith(SENSITIVE_SUFFIXES)


def redact_sensitive(text: str) -> str:
    """Replace values assigned to secret-like keys with ``[REDACTED]``."""
    return _SECRET_ASSIGNMENT.sub(lambda m: f"{m.group(1)}=[REDACTED]", text)


def is_probably_text(sample: bytes) -> bool:
    """Heuristic: reject binary content without decoding it."""
    if b"\x00" in sample:
        return False
    control_bytes = sum(1 for b in sample if b < 9 or (13 < b < 32))
    return control_bytes <= max(1, len(sample) // 20)


def safe_read_text(path: Path, max_bytes: int = MAX_TEXT_BYTES) -> str | None:
    """Read a small text file safely, returning None for binary/unreadable/oversized files."""
    try:
        if not path.is_file() or path.is_symlink():
            return None
        if path.stat().st_size > max_bytes:
            return None
        with path.open("rb") as handle:
            sample = handle.read(8192)
        if not is_probably_text(sample):
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return None


def extension_of(name: str) -> str:
    """Return a normalized lowercase extension (dot included), or ''.

    Handles compound extensions such as ``.tar.gz`` and dotfiles like ``.gitignore``.
    """
    lower = name.lower()
    if lower.startswith(".") and lower.count(".") == 1:
        return ""
    for compound in (".tar.gz", ".tar.bz2", ".tar.xz", ".d.ts", ".blade.php"):
        if lower.endswith(compound):
            return compound
    return Path(lower).suffix
