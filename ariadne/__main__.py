"""Allow running Ariadne with ``python -m ariadne``."""

from __future__ import annotations

from ariadne.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
