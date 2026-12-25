"""Tests for directory scanning and tree rendering."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ariadne.analysis import render_tree, summarize
from ariadne.scanner import ScanError, ScanOptions, scan_directory
from tests.helpers import make_project


class ScannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "sample"
        make_project(
            self.root,
            {
                ".gitignore": "ignored.txt\nsecrets/\n",
                "README.md": "# Sample\n",
                "main.py": "print('hi')\n",
                "ignored.txt": "skip me\n",
                "secrets/token.txt": "super-secret\n",
                ".git/config": "[core]\n",
                "node_modules/pkg/index.js": "module.exports = 1\n",
                "__pycache__/main.cpython-311.pyc": "binary",
                "src/app/helper.py": "x = 1\n",
                "src/app/.env": "API_KEY=do-not-show\n",
                "tests/test_main.py": "assert True\n",
            },
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_default_ignores_and_gitignore(self) -> None:
        result = scan_directory(self.root)
        paths = (
            set(result.file_paths)
            if hasattr(result, "file_paths")
            else {f.path for f in result.files}
        )
        self.assertIn("README.md", paths)
        self.assertIn("src/app/helper.py", paths)
        self.assertIn("src/app/.env", paths)
        self.assertNotIn("ignored.txt", paths)
        self.assertNotIn("secrets/token.txt", paths)
        self.assertNotIn("node_modules/pkg/index.js", paths)
        self.assertTrue(result.gitignore_active)

    def test_custom_ignores(self) -> None:
        options = ScanOptions(use_gitignore=False).with_extra_ignores(["*.py", "README.md"])
        result = scan_directory(self.root, options)
        paths = {f.path for f in result.files}
        self.assertEqual(paths, {"src/app/.env", ".gitignore", "ignored.txt", "secrets/token.txt"})

    def test_disable_gitignore(self) -> None:
        result = scan_directory(self.root, ScanOptions(use_gitignore=False))
        paths = {f.path for f in result.files}
        self.assertIn("ignored.txt", paths)
        self.assertIn("secrets/token.txt", paths)

    def test_max_depth_and_max_files(self) -> None:
        result = scan_directory(self.root, ScanOptions(max_depth=1, max_files=3))
        self.assertTrue(result.max_depth_reached)
        self.assertTrue(result.max_files_reached)
        self.assertEqual(result.file_count, 3)

    def test_symlinks_not_followed(self) -> None:
        outside = self.root.parent / "outside.txt"
        outside.write_text("external", encoding="utf-8")
        (self.root / "link.txt").symlink_to(outside)
        (self.root / "link_dir").symlink_to(self.root / "src")
        result = scan_directory(self.root)
        self.assertEqual(result.symlinks_skipped, 2)
        self.assertNotIn("link_dir", {d.path for d in result.directories})

    def test_tree_and_stats(self) -> None:
        result = scan_directory(self.root)
        tree = render_tree(result, annotate=True)
        self.assertIn("README.md", tree)
        self.assertIn("src/", tree)
        self.assertIn("Project README", tree)
        self.assertNotIn("node_modules", tree)
        stats = summarize(result)
        self.assertEqual(stats["files"], result.file_count)
        self.assertGreaterEqual(stats["duration_seconds"], 0)

    def test_invalid_path_raises(self) -> None:
        with self.assertRaises(ScanError):
            scan_directory(self.root / "does-not-exist")
        with self.assertRaises(ScanError):
            scan_directory(self.root / "README.md")


if __name__ == "__main__":
    unittest.main()
