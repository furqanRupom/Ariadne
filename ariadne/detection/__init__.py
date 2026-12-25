"""Evidence-based language, framework, and tooling detection."""

from __future__ import annotations

from ariadne.detection.base import Detector, ProjectContext
from ariadne.detection.registry import (
    REGISTRY,
    DetectorRegistry,
    FunctionDetector,
    register_builtin_detectors,
)
from ariadne.models import Detection, ScanResult

__all__ = [
    "Detector",
    "DetectorRegistry",
    "FunctionDetector",
    "ProjectContext",
    "REGISTRY",
    "detect_all",
    "register_builtin_detectors",
]


def detect_all(result: ScanResult, registry: DetectorRegistry | None = None) -> list[Detection]:
    """Run all registered detectors against a scan result."""
    register_builtin_detectors()
    ctx = ProjectContext(result)
    return (registry or REGISTRY).detect_all(ctx)
