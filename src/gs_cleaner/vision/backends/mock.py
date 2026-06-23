from __future__ import annotations

from pathlib import Path

import numpy as np

from gs_cleaner.config import CleanerConfig
from gs_cleaner.geometry.face_features import load_features
from gs_cleaner.geometry.instance_growth import construction_color_seed
from gs_cleaner.semantic.mock_projection import make_mock_mask
from gs_cleaner.vision.segmenter import SegmenterContext, SegmenterOutput


class MockViewSegmenter:
    name = "mock"

    def __init__(
        self,
        features_path: str | Path,
        cfg: CleanerConfig,
        mask_mode: str = "seed_bbox",
        dilation: int = 9,
        bbox_padding: int = 12,
    ) -> None:
        features = load_features(features_path)
        self.seed_mask = construction_color_seed(features, cfg)
        self.mask_mode = mask_mode
        self.dilation = int(dilation)
        self.bbox_padding = int(bbox_padding)

    def segment_view(self, context: SegmenterContext) -> SegmenterOutput:
        face_id = np.load(context.face_id_path).astype(np.int32)
        mask = make_mock_mask(
            face_id,
            self.seed_mask,
            mode=self.mask_mode,  # type: ignore[arg-type]
            dilation=self.dilation,
            bbox_padding=self.bbox_padding,
        )
        return SegmenterOutput(
            mask=mask,
            score=None,
            metadata={
                "mask_mode": self.mask_mode,
                "dilation": self.dilation,
                "bbox_padding": self.bbox_padding,
            },
        )
