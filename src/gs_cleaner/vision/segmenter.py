from __future__ import annotations

from pathlib import Path

import numpy as np

from gs_cleaner.vision.detector import Detection, bbox_to_mask_shape


class SegmenterUnavailable(RuntimeError):
    pass


class PromptedSegmenter:
    """Adapter for SAM/SAM2-style segmentation."""

    def __init__(self, backend: str = "sam2", device: str = "cpu") -> None:
        self.backend = backend
        self.device = device
        self.model = None
        if backend == "sam2":
            try:
                import sam2  # type: ignore  # noqa: F401

                self.model = "sam2-installed"
            except Exception as exc:
                raise SegmenterUnavailable("SAM2 is not installed in this environment.") from exc
        else:
            raise SegmenterUnavailable(f"Unsupported segmenter backend: {backend}")

    def segment(self, image_path: str | Path, detections: list[Detection]) -> list[np.ndarray]:
        if self.model is None:
            raise SegmenterUnavailable("Segmenter model is not initialized")
        _ = image_path, detections
        raise NotImplementedError(
            "Connect project-specific SAM/SAM2 checkpoint and predictor in this adapter."
        )


class BBoxSegmenter:
    """Fallback/testing segmenter that turns bboxes into rectangular masks."""

    def segment(self, image_path: str | Path, detections: list[Detection]) -> list[np.ndarray]:
        from PIL import Image

        with Image.open(image_path) as img:
            w, h = img.size
        return [bbox_to_mask_shape(det.bbox_xyxy, (h, w)) for det in detections]

