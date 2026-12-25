"""Tests for built-in detectors and the detector registry."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ariadne.detection import detect_all
from ariadne.detection.base import ProjectContext
from ariadne.detection.registry import REGISTRY, DetectorRegistry
from ariadne.models import Confidence, DetectionCategory
from ariadne.scanner import scan_directory
from tests.helpers import make_project


class DetectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def names(self, files: dict[str, str]) -> dict[str, list[str]]:
        """Map ``name`` or ``detector`` -> evidence paths."""
        make_project(self.root, files)
        result = scan_directory(self.root)
        detections = detect_all(result)
        found = {d.name: d.evidence for d in detections}
        found.update({d.detector: d.evidence for d in detections})
        return found

    def test_python_packaging_and_django(self) -> None:
        found = self.names(
            {
                "pyproject.toml": '[project]\nname = "demo"\ndependencies = ["django"]\n',
                "manage.py": "import django\n",
                "app/settings.py": "INSTALLED_APPS = []\n",
                "app/models.py": "class Item: pass\n",
            }
        )
        self.assertIn("Django", found)
        self.assertIn("Python packaging", found)
        self.assertIn("Language manifests", found)
        self.assertIn("manage.py", found["Django"])

    def test_flask_and_fastapi_not_confused(self) -> None:
        found = self.names(
            {
                "requirements.txt": "fastapi==0.110\nuvicorn==0.29\n",
                "main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
            }
        )
        self.assertIn("FastAPI", found)
        self.assertNotIn("Flask", found)
        self.assertNotIn("Django", found)

    def test_react_nextjs_and_node(self) -> None:
        found = self.names(
            {
                "package.json": '{"name":"web","dependencies":{"react":"^18","next":"^14"}}',
                "next.config.mjs": "export default {};\n",
                "app/page.tsx": "export default function Page() { return null; }\n",
            }
        )
        self.assertIn("Node.js", found)
        self.assertIn("React", found)
        self.assertIn("Next.js", found)

    def test_rust_go_docker_and_monorepo(self) -> None:
        found = self.names(
            {
                "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
                "go.mod": "module example.com/demo\n",
                "Dockerfile": "FROM scratch\n",
                "pnpm-workspace.yaml": "packages:\n  - packages/*\n",
                "packages/a/package.json": '{"name":"a"}',
            }
        )
        self.assertIn("Rust / Cargo", found)
        self.assertIn("Go module", found)
        self.assertIn("Docker", found)
        self.assertIn("Monorepo / workspace", found)

    def test_empty_directory_has_no_detections(self) -> None:
        self.assertEqual(detect_all(scan_directory(self.root)), [])

    def test_custom_registry_detector(self) -> None:
        make_project(self.root, {"CHANGELOG.md": "# Changes\n"})
        result = scan_directory(self.root)
        custom = DetectorRegistry()

        @custom.detector(
            name="Custom changelog detector",
            category=DetectionCategory.TOOLING,
            description="Detects changelogs.",
        )
        def detect_changelog(ctx: ProjectContext) -> list[str]:
            return ["CHANGELOG.md"] if ctx.has_file("CHANGELOG.md") else []

        detections = detect_all(result, custom)
        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0].name, "Custom changelog detector")
        self.assertEqual(detections[0].confidence, Confidence.KNOWN)
        self.assertIn("CHANGELOG.md", detections[0].evidence)
        self.assertGreaterEqual(len(REGISTRY.all_detectors()), 20)


if __name__ == "__main__":
    unittest.main()
