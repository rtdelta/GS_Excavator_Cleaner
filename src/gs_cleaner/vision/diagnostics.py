from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


def save_segmentation_overlay(
    image_path: str | Path | None,
    mask: np.ndarray,
    output_path: str | Path,
    boxes: list[list[float]] | None = None,
    labels: list[str] | None = None,
    status: str = "ok",
    error: str = "",
) -> str | None:
    """Write an RGB preview with mask, boxes, and status overlaid."""
    if image_path is None:
        return None
    src = Path(image_path)
    if not src.exists():
        return None

    image = Image.open(src).convert("RGBA")
    mask_bool = np.asarray(mask).astype(bool)
    if mask_bool.shape != (image.height, image.width):
        return None

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    mask_rgba = np.zeros((image.height, image.width, 4), dtype=np.uint8)
    mask_rgba[mask_bool] = [255, 40, 40, 110]
    overlay.alpha_composite(Image.fromarray(mask_rgba, mode="RGBA"))

    draw = ImageDraw.Draw(overlay)
    boxes = boxes or []
    labels = labels or []
    for i, box in enumerate(boxes):
        if len(box) != 4:
            continue
        x0, y0, x1, y1 = [float(v) for v in box]
        draw.rectangle((x0, y0, x1, y1), outline=(0, 255, 120, 230), width=2)
        if i < len(labels) and labels[i]:
            draw.text((x0 + 3, y0 + 3), labels[i], fill=(0, 255, 120, 255))

    text = f"{status}  mask={int(mask_bool.sum())}"
    if error:
        text += f"  {error[:90]}"
    draw.rectangle((0, 0, min(image.width, max(220, len(text) * 7)), 22), fill=(0, 0, 0, 160))
    draw.text((6, 5), text, fill=(255, 255, 255, 255))

    out = Image.alpha_composite(image, overlay).convert("RGB")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    out.save(output)
    return str(output)


def summarize_mask_views(views: list[dict[str, Any]]) -> dict[str, Any]:
    pixels = [int(view.get("mask_pixels", 0)) for view in views]
    failed = sum(1 for view in views if view.get("segment_status") == "failed")
    zero = sum(1 for value in pixels if value == 0)
    if not pixels:
        return {
            "total_views": 0,
            "failed_views": 0,
            "zero_mask_views": 0,
            "mask_pixels_min": 0,
            "mask_pixels_max": 0,
            "mask_pixels_mean": 0.0,
        }
    return {
        "total_views": len(pixels),
        "failed_views": failed,
        "zero_mask_views": zero,
        "mask_pixels_min": min(pixels),
        "mask_pixels_max": max(pixels),
        "mask_pixels_mean": float(sum(pixels) / len(pixels)),
    }
