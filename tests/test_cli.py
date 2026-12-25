"""End-to-end CLI tests."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ariadne.cli import main
from tests.helpers import make_project


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "demo"
        make_project(
            self.root,
            {
                ".gitignore": "scratch.txt\n",
                "README.md": "# Demo\n",
                "pyproject.toml": (
                    '[project]\nname="demo"\n[project.scripts]\ndemo = "demo.cli:main"\n'
                ),
                "demo/__init__.py": "",
                "demo/cli.py": "def main(): pass\n",
                "demo/app.py": "from demo import cli\n",
                "scratch.txt": "ignored",
            },
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = int(exc.code or 0)
        return code, out.getvalue(), err.getvalue()

    def test_default_analyze_and_shorthand(self) -> None:
        code, out, _ = self.run_cli(str(self.root), "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("Ariadne", out)
        self.assertIn("Entry points", out)
        self.assertIn("README.md", out)
        self.assertNotIn("scratch.txt", out)
        code2, out2, _ = self.run_cli("analyze", str(self.root), "--no-color")
        self.assertEqual(code2, 0)
        self.assertEqual(out, out2)

    def test_tree_command(self) -> None:
        code, out, _ = self.run_cli("tree", str(self.root), "--annotate", "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("├──", out)
        self.assertIn("Project README", out)
        self.assertNotIn("scratch.txt", out)

    def test_color_output(self) -> None:
        code, out, _ = self.run_cli("tree", str(self.root), "--color")
        self.assertEqual(code, 0)
        self.assertIn("\033[", out)
        self.assertIn("\033[0m", out)

    def test_explain_command(self) -> None:
        code, out, _ = self.run_cli("explain", str(self.root / "demo"), "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("cli.py", out)
        self.assertIn("Package marker", out)
        self.assertNotIn("__pycache__", out)

    def test_diagram_command(self) -> None:
        code, out, _ = self.run_cli("diagram", str(self.root), "--type", "structure")
        self.assertEqual(code, 0)
        self.assertIn("graph TD", out)
        code, out, _ = self.run_cli("diagram", str(self.root), "--type", "all", "--json")
        self.assertEqual(code, 0)
        self.assertIn("structure", json.loads(out))

    def test_export_command(self) -> None:
        target = Path(self.tmp.name) / "out.md"
        code, out, _ = self.run_cli(
            "export", str(self.root), "--format", "mermaid", "--output", str(target), "--no-color"
        )
        self.assertEqual(code, 0)
        self.assertIn("Wrote", out)
        self.assertIn("```mermaid", target.read_text(encoding="utf-8"))

        # Overwrite protection.
        code, _, err = self.run_cli("export", str(self.root), "--output", str(target), "--no-color")
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        code, _, _ = self.run_cli(
            "export", str(self.root), "--output", str(target), "--force", "--no-color"
        )
        self.assertEqual(code, 0)

    def test_detectors_and_help(self) -> None:
        code, out, _ = self.run_cli("detectors")
        self.assertEqual(code, 0)
        self.assertIn("Django", out)
        code, out, _ = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("examples:", out)

    def test_json_and_error_codes(self) -> None:
        code, out, _ = self.run_cli("analyze", str(self.root), "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["stats"]["files"], 6)
        code, out, err = self.run_cli(str(self.root / "missing"))
        self.assertEqual(code, 1)
        self.assertIn("Error:", err)
        code, _, _ = self.run_cli("diagram", str(self.root), "--type", "invalid")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
