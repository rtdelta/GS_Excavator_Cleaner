from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from gs_cleaner.vision.segmenter import SegmenterContext, SegmenterOutput


class ExternalMaskSegmenter:
    name = "external"

    def __init__(
        self,
        mask_dir: str | Path,
        mask_pattern: str = "{name}_mask.npy",
    ) -> None:
        self.mask_dir = Path(mask_dir)
        self.mask_pattern = mask_pattern

    def _mask_path(self, view_name: str) -> Path:
        return self.mask_dir / self.mask_pattern.format(name=view_name)

    def segment_view(self, context: SegmenterContext) -> SegmenterOutput:
        path = self._mask_path(str(context.view["name"]))
        if not path.exists():
            raise FileNotFoundError(f"External mask not found: {path}")
        if path.suffix.lower() == ".npy":
            mask = np.load(path).astype(bool)
        else:
            mask = np.asarray(Image.open(path).convert("L")) > 127
        return SegmenterOutput(mask=mask, metadata={"source_mask": str(path)})
