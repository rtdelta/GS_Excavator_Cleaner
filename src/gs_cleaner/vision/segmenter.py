from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from gs_cleaner.config import CleanerConfig


class SegmenterUnavailable(RuntimeError):
    pass


@dataclass
class SegmenterContext:
    view: dict[str, Any]
    image_path: Path | None
    face_id_path: Path
    expected_shape: tuple[int, int]
    prompts: list[str]
    features_path: Path | None = None
    cfg: CleanerConfig | None = None


@dataclass
class SegmenterOutput:
    mask: np.ndarray
    score: float | None = None
    boxes: list[list[float]] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class ViewSegmenter(Protocol):
    name: str

    def segment_view(self, context: SegmenterContext) -> SegmenterOutput:
        ...


def create_segmenter(
    backend: str,
    *,
    features_path: str | Path | None = None,
    cfg: CleanerConfig | None = None,
    mask_dir: str | Path | None = None,
    mask_pattern: str = "{name}_mask.npy",
    mask_mode: str = "seed_bbox",
    dilation: int = 9,
    bbox_padding: int = 12,
    device: str = "auto",
    detector_model: str = "IDEA-Research/grounding-dino-tiny",
    sam_model: str = "facebook/sam-vit-base",
    box_threshold: float = 0.30,
    text_threshold: float = 0.25,
    retry_box_thresholds: str | list[float] | None = None,
    retry_text_thresholds: str | list[float] | None = None,
    max_boxes: int = 6,
) -> ViewSegmenter:
    normalized = backend.lower().replace("-", "_")
    if normalized == "mock":
        from gs_cleaner.vision.backends.mock import MockViewSegmenter

        if features_path is None or cfg is None:
            raise ValueError("mock backend requires --features and --config")
        return MockViewSegmenter(
            features_path=features_path,
            cfg=cfg,
            mask_mode=mask_mode,
            dilation=dilation,
            bbox_padding=bbox_padding,
        )
    if normalized == "external":
        from gs_cleaner.vision.backends.external import ExternalMaskSegmenter

        if mask_dir is None:
            raise ValueError("external backend requires --mask-dir")
        return ExternalMaskSegmenter(mask_dir=mask_dir, mask_pattern=mask_pattern)
    if normalized in {"hf_grounded_sam", "grounded_sam", "grounding_sam"}:
        from gs_cleaner.vision.backends.hf_grounded_sam import HfGroundedSamSegmenter

        return HfGroundedSamSegmenter(
            detector_model=detector_model,
            sam_model=sam_model,
            device=device,
            box_threshold=box_threshold,
            text_threshold=text_threshold,
            retry_box_thresholds=retry_box_thresholds,
            retry_text_thresholds=retry_text_thresholds,
            max_boxes=max_boxes,
        )
    raise ValueError(f"Unknown segmenter backend: {backend}")
