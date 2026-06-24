from __future__ import annotations

from collections import Counter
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


def _view_mask_ratio(view: dict[str, Any]) -> float | None:
    value = view.get("mask_ratio")
    if value is not None:
        return float(value)
    shape = view.get("image_shape")
    if isinstance(shape, (list, tuple)) and len(shape) == 2:
        total = int(shape[0]) * int(shape[1])
        if total > 0:
            return float(view.get("mask_pixels", 0)) / float(total)
    return None


def _attempt_box_counts(metadata: dict[str, Any]) -> list[int]:
    counts = []
    for attempt in metadata.get("detection_attempts") or []:
        try:
            counts.append(int(attempt.get("boxes", 0)))
        except Exception:
            counts.append(0)
    return counts


def classify_view_diagnosis(view: dict[str, Any]) -> str:
    status = str(view.get("segment_status", ""))
    boxes = view.get("segment_boxes") or []
    metadata = view.get("segment_metadata") or {}
    mask_pixels = int(view.get("mask_pixels", 0))
    ratio = _view_mask_ratio(view)
    attempt_box_counts = _attempt_box_counts(metadata)

    if status == "failed":
        return "segmenter_exception"
    if mask_pixels == 0 and len(boxes) == 0:
        if attempt_box_counts and max(attempt_box_counts) == 0:
            return "no_detector_boxes_after_retries"
        return "no_detector_boxes"
    if mask_pixels == 0 and len(boxes) > 0:
        return "empty_mask_after_segmentation"
    if ratio is not None and ratio < 0.002:
        return "tiny_mask"
    if ratio is not None and ratio > 0.85:
        return "large_mask"
    return "ok"


def summarize_semantic_diagnostics(
    *,
    backend: str,
    prompts: list[str],
    views: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a compact diagnosis report from a semantic mask manifest."""
    reason_counts: Counter[str] = Counter()
    selected_attempt_counts: Counter[str] = Counter()
    per_view = []
    total_boxes = 0
    views_with_boxes = 0
    views_with_retries = 0
    max_attempts = 0
    model_info: dict[str, Any] = {}

    for view in views:
        metadata = view.get("segment_metadata") or {}
        boxes = view.get("segment_boxes") or []
        labels = view.get("segment_labels") or []
        attempts = metadata.get("detection_attempts") or []
        selected_attempt = metadata.get("selected_attempt")
        diagnosis = classify_view_diagnosis(view)
        reason_counts[diagnosis] += 1
        total_boxes += len(boxes)
        if boxes:
            views_with_boxes += 1
        if selected_attempt is not None:
            selected_attempt_counts[str(selected_attempt)] += 1
            if int(selected_attempt) > 0:
                views_with_retries += 1
        max_attempts = max(max_attempts, len(attempts))
        if not model_info and metadata:
            model_info = {
                "detector_model": metadata.get("detector_model"),
                "sam_model": metadata.get("sam_model"),
                "use_box_mask": metadata.get("use_box_mask"),
                "device": metadata.get("device"),
                "box_threshold": metadata.get("box_threshold"),
                "text_threshold": metadata.get("text_threshold"),
                "retry_box_thresholds": metadata.get("retry_box_thresholds"),
                "retry_text_thresholds": metadata.get("retry_text_thresholds"),
            }
        scores = []
        for attempt in attempts:
            scores.extend(float(score) for score in attempt.get("scores") or [])
        per_view.append(
            {
                "name": view.get("name"),
                "status": view.get("segment_status"),
                "diagnosis": diagnosis,
                "mask_pixels": int(view.get("mask_pixels", 0)),
                "mask_ratio": _view_mask_ratio(view),
                "boxes": len(boxes),
                "labels": labels,
                "score": view.get("segment_score"),
                "selected_attempt": selected_attempt,
                "attempt_box_counts": _attempt_box_counts(metadata),
                "best_detection_score": max(scores) if scores else None,
                "error": view.get("segment_error", ""),
                "overlay": view.get("overlay"),
            }
        )

    total_views = len(views)
    zero_mask_views = sum(1 for view in views if int(view.get("mask_pixels", 0)) == 0)
    failed_views = sum(1 for view in views if view.get("segment_status") == "failed")
    diagnosis = "ok"
    if failed_views:
        diagnosis = "failed_views"
    elif zero_mask_views == total_views and total_views:
        diagnosis = "all_zero_masks"
    elif zero_mask_views:
        diagnosis = "partial_zero_masks"
    elif reason_counts.get("large_mask", 0):
        diagnosis = "large_masks_present"
    elif reason_counts.get("tiny_mask", 0):
        diagnosis = "tiny_masks_present"

    return {
        "schema": "gs_cleaner.semantic_diagnostics.v1",
        "backend": backend,
        "prompts": prompts,
        "model": model_info,
        "summary": {
            "diagnosis": diagnosis,
            "total_views": total_views,
            "failed_views": failed_views,
            "zero_mask_views": zero_mask_views,
            "views_with_boxes": views_with_boxes,
            "views_with_retries": views_with_retries,
            "total_boxes": total_boxes,
            "max_attempts_per_view": max_attempts,
            "diagnosis_counts": dict(sorted(reason_counts.items())),
            "selected_attempt_counts": dict(sorted(selected_attempt_counts.items())),
        },
        "views": per_view,
    }
