"""Tests for Mermaid diagram generation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ariadne.detection import detect_all
from ariadne.diagrams import (
    architecture_diagram,
    escape_label,
    flow_diagram,
    generate_all_diagrams,
    relationships_diagram,
    structure_diagram,
)
from ariadne.explain import explain_project
from ariadne.scanner import scan_directory
from tests.helpers import make_project


class DiagramTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "app"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_escape_label(self) -> None:
        self.assertEqual(escape_label('a "b" # <x>'), "a 'b' #35; &lt;x&gt;")

    def test_structure_and_architecture(self) -> None:
        make_project(
            self.root,
            {
                "README.md": "# Demo\n",
                "pyproject.toml": '[project]\nname="demo"\n',
                "src/main.py": "import lib.core\n",
                "lib/core.py": "VALUE = 1\n",
                "tests/test_core.py": "assert True\n",
            },
        )
        result = scan_directory(self.root)
        report = explain_project(result, detect_all(result))
        structure = structure_diagram(result)
        self.assertIn("graph TD", structure)
        self.assertIn("README.md", structure)
        architecture = architecture_diagram(report)
        self.assertIn("flowchart LR", architecture)
        self.assertIn("tests/", architecture)
        diagrams = generate_all_diagrams(report, result)
        self.assertIn("relationships", diagrams)

    def test_flow_requires_routes_and_entry_point(self) -> None:
        make_project(
            self.root,
            {
                "requirements.txt": "fastapi==0.110\n",
                "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
                "app/routes.py": '@app.get("/health")\ndef health(): return "ok"\n',
            },
        )
        result = scan_directory(self.root)
        report = explain_project(result, detect_all(result))
        flow = flow_diagram(report, result)
        self.assertIsNotNone(flow)
        assert flow is not None
        self.assertIn("/health", flow)

    def test_no_fabricated_diagrams(self) -> None:
        make_project(self.root, {"mystery.bin": "data"})
        result = scan_directory(self.root)
        report = explain_project(result, detect_all(result))
        self.assertIsNone(relationships_diagram(report))
        self.assertIsNone(flow_diagram(report, result))


if __name__ == "__main__":
    unittest.main()
