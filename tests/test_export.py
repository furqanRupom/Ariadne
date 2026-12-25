"""Tests for report export."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ariadne.diagrams import generate_all_diagrams
from ariadne.explain import explain_project
from ariadne.export import ExportError, export_json, export_mermaid, format_mermaid_markdown
from ariadne.scanner import scan_directory
from tests.helpers import make_project


class ExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        make_project(
            self.root,
            {
                "README.md": "# Demo\n",
                "docs/guide.md": "# Guide\n",
                ".env": "API_KEY=abcdef123456\n",
            },
        )
        result = scan_directory(self.root)
        self.report = explain_project(result)
        self.diagrams = generate_all_diagrams(self.report, result)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_mermaid_markdown_report(self) -> None:
        text = format_mermaid_markdown(self.report, self.diagrams)
        self.assertIn("# Ariadne Report:", text)
        self.assertIn("```mermaid", text)
        self.assertIn("## Directory guide", text)
        self.assertNotIn("abcdef123456", text)

    def test_export_mermaid_and_overwrite_protection(self) -> None:
        target = Path(self.tmp.name) / "reports" / "report.md"
        written = export_mermaid(self.report, self.diagrams, target)
        self.assertTrue(written.is_file())
        with self.assertRaises(ExportError):
            export_mermaid(self.report, self.diagrams, target)
        export_mermaid(self.report, self.diagrams, target, force=True)

    def test_export_json(self) -> None:
        target = Path(self.tmp.name) / "report.json"
        export_json(self.report, target)
        data = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(data["root"], str(self.root))
        self.assertIn("diagrams", data)
        self.assertNotIn("abcdef123456", target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
