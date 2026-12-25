"""Tests for structure, pattern, and relationship analysis."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ariadne.analysis import analyze_dependencies, find_entry_points
from ariadne.analysis.patterns import detect_patterns
from ariadne.detection import detect_all
from ariadne.detection.base import ProjectContext
from ariadne.explain import explain_project
from ariadne.knowledge import explain_file
from ariadne.models import Confidence
from ariadne.scanner import scan_directory
from tests.helpers import make_project


class AnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_entry_points_from_manifest_and_framework(self) -> None:
        make_project(
            self.root,
            {
                "pyproject.toml": '[project.scripts]\nmycli = "myproj.cli:main"\n',
                "requirements.txt": "flask==3.0\n",
                "myproj/cli.py": "def main(): pass\n",
                "myproj/app.py": "from flask import Flask\napp = Flask(__name__)\n",
            },
        )
        result = scan_directory(self.root)
        ctx = ProjectContext(result)
        entries = {e.path for e in find_entry_points(ctx, detect_all(result))}
        self.assertIn("myproj/cli.py", entries)
        self.assertIn("myproj/app.py", entries)

    def test_mvc_pattern(self) -> None:
        make_project(
            self.root,
            {
                "src/models/user.py": "class User: pass\n",
                "src/views/user.py": "def render(): pass\n",
                "src/controllers/user.py": "def handle(): pass\n",
            },
        )
        patterns = detect_patterns(ProjectContext(scan_directory(self.root)))
        self.assertTrue(any("MVC" in p.title for p in patterns))

    def test_layered_pattern_and_monorepo(self) -> None:
        make_project(
            self.root,
            {
                "pnpm-workspace.yaml": "packages:\n  - apps/*\n",
                "apps/web/api/routes.py": "def get(): pass\n",
                "apps/web/models/user.py": "class User: pass\n",
                "apps/web/services/user.py": "def create(): pass\n",
                "apps/web/schemas/user.py": "class UserIn: pass\n",
            },
        )
        patterns = detect_patterns(ProjectContext(scan_directory(self.root)))
        titles = [p.title for p in patterns]
        self.assertTrue(any("Monorepo" in t for t in titles))
        self.assertTrue(any("Layered" in t for t in titles))

    def test_python_and_js_relationships(self) -> None:
        make_project(
            self.root,
            {
                "src/api/handlers.py": "from ..services.users import get_user\n",
                "src/services/users.py": "from src.models.user import User\n",
                "src/models/user.py": "class User: pass\n",
                "web/components/Card.jsx": "import { fmt } from '../utils/format.js';\n",
                "web/utils/format.js": "export const fmt = x => x;\n",
            },
        )
        result = scan_directory(self.root)
        edges = analyze_dependencies(result)
        pairs = {(e.source, e.target) for e in edges}
        self.assertIn(("src/api", "src/services"), pairs)
        self.assertIn(("src/services", "src/models"), pairs)
        self.assertIn(("web/components", "web/utils"), pairs)

    def test_unknown_is_honest(self) -> None:
        explanation = explain_file("mystery/thing.xyz")
        self.assertEqual(explanation.confidence, Confidence.UNKNOWN)
        self.assertIn("could not be determined", explanation.purpose.lower())
        self.assertIn("inspect", explanation.purpose.lower())

    def test_explain_project_reports_unknowns_and_sensitive_files(self) -> None:
        make_project(
            self.root,
            {
                "README.md": "# Demo\n",
                ".env": "API_KEY=supersecret\n",
                "strange_folder/mystery.dat": "nope",
            },
        )
        report = explain_project(scan_directory(self.root))
        self.assertTrue(
            any(e.path == ".env" and e.category == "safety" for e in report.notable_files)
        )
        self.assertTrue(any("strange_folder" in u for u in report.unknowns))
        serialized = str(report.to_dict())
        self.assertNotIn("supersecret", serialized)


if __name__ == "__main__":
    unittest.main()
