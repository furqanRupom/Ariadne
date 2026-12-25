"""A lightweight registry that makes adding new detectors straightforward."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from ariadne.detection.base import Detector, ProjectContext
from ariadne.models import Confidence, Detection, DetectionCategory

DetectorResult = Detection | Iterable[Detection | str] | None
DetectorFunc = Callable[[ProjectContext], DetectorResult]


@dataclass(frozen=True, slots=True)
class FunctionDetector(Detector):
    """Adapt a simple function into a :class:`Detector`."""

    name: str
    category: DetectionCategory
    description: str
    func: DetectorFunc
    confidence: Confidence = Confidence.KNOWN

    def detect(self, ctx: ProjectContext) -> Detection | None:
        return None  # Function detectors implement detect_many instead.

    def detect_many(self, ctx: ProjectContext) -> list[Detection]:
        result = self.func(ctx)
        if result is None:
            return []
        if isinstance(result, Detection):
            return [_with_detector(result, self.name)]

        items = list(result)
        detections = [_with_detector(d, self.name) for d in items if isinstance(d, Detection)]
        if detections:
            return detections
        evidence = tuple(
            dict.fromkeys(
                path
                for candidate in items
                if (path := ctx.resolve(candidate)) is not None
            )
        )
        if not evidence:
            return []
        return [
            Detection(
                name=self.name,
                category=self.category,
                description=self.description,
                confidence=self.confidence,
                evidence=evidence,
                detector=self.name,
            )
        ]


def _with_detector(detection: Detection, detector_name: str) -> Detection:
    return Detection(
        name=detection.name,
        category=detection.category,
        description=detection.description,
        confidence=detection.confidence,
        evidence=detection.evidence,
        detector=detector_name,
    )


class DetectorRegistry:
    """Collects and runs detectors in registration order."""

    def __init__(self) -> None:
        self._detectors: list[Detector] = []

    def register(self, detector: Detector) -> Detector:
        self._detectors.append(detector)
        return detector

    def detector(
        self,
        *,
        name: str,
        category: DetectionCategory,
        description: str,
        confidence: Confidence = Confidence.KNOWN,
    ) -> Callable[[DetectorFunc], FunctionDetector]:
        """Decorator to register a function-based detector."""

        def decorate(func: DetectorFunc) -> FunctionDetector:
            wrapped = FunctionDetector(name, category, description, func, confidence)
            self.register(wrapped)
            return wrapped

        return decorate

    def all_detectors(self) -> tuple[Detector, ...]:
        return tuple(self._detectors)

    def detect_all(self, ctx: ProjectContext) -> list[Detection]:
        detections: list[Detection] = []
        for detector in self._detectors:
            try:
                found = detector.detect_many(ctx)
            except (OSError, ValueError, UnicodeError):
                # A broken detector must never break a scan.
                continue
            detections.extend(found)
        return detections


REGISTRY = DetectorRegistry()


def register_builtin_detectors() -> None:
    """Import the built-in detector modules once, populating :data:`REGISTRY`."""
    from ariadne.detection import frameworks, languages  # noqa: F401
