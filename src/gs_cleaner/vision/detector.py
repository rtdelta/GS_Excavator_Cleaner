from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Detection:
    bbox_xyxy: tuple[float, float, float, float]
    score: float
    label: str


class DetectorUnavailable(RuntimeError):
    pass


class OpenVocabularyDetector:
    """Thin adapter around optional open-vocabulary detectors.

    Supported production backends are expected to include GroundingDINO,
    Florence, or YOLO-World. v01 keeps the interface stable and fails clearly
    when the selected model is not installed.
    """

    def __init__(self, backend: str = "grounding_dino", device: str = "cpu") -> None:
        self.backend = backend
        self.device = device
        self.model = None
        if backend == "grounding_dino":
            try:
                import groundingdino  # type: ignore  # noqa: F401

                # Model construction is repository/checkpoint specific; keep it external.
                self.model = "groundingdino-installed"
            except Exception as exc:
                raise DetectorUnavailable(
                    "GroundingDINO is not installed in this environment."
                ) from exc
        else:
            raise DetectorUnavailable(f"Unsupported detector backend: {backend}")

    def detect(self, image_path: str | Path, prompts: list[str]) -> list[Detection]:
        if self.model is None:
            raise DetectorUnavailable("Detector model is not initialized")
        _ = image_path, prompts
        raise NotImplementedError(
            "Connect project-specific detector checkpoints in this adapter."
        )


class MockDetector:
    """Deterministic detector for integration tests; returns one full-image bbox."""

    def detect(self, image_path: str | Path, prompts: list[str]) -> list[Detection]:
        from PIL import Image

        with Image.open(image_path) as img:
            w, h = img.size
        label = prompts[0] if prompts else "object"
        margin = min(w, h) * 0.05
        return [Detection((margin, margin, w - margin, h - margin), 0.5, label)]


def bbox_to_mask_shape(bbox: tuple[float, float, float, float], shape: tuple[int, int]) -> np.ndarray:
    h, w = shape
    x0, y0, x1, y1 = bbox
    x0i, y0i = max(0, int(x0)), max(0, int(y0))
    x1i, y1i = min(w, int(x1)), min(h, int(y1))
    mask = np.zeros((h, w), dtype=bool)
    mask[y0i:y1i, x0i:x1i] = True
    return mask

