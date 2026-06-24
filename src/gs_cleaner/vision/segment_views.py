from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from gs_cleaner.render.view_manifest import load_view_manifest, write_view_manifest
from gs_cleaner.semantic.mock_projection import save_mask_png
from gs_cleaner.vision.diagnostics import (
    save_segmentation_overlay,
    summarize_mask_views,
    summarize_semantic_diagnostics,
)
from gs_cleaner.vision.segmenter import SegmenterContext, ViewSegmenter


@dataclass
class SegmentViewsResult:
    mask_manifest_path: str
    semantic_diagnostics_path: str
    mask_paths: list[str]
    mask_png_paths: list[str]
    overlay_paths: list[str]
    views: int
    failed_views: int
    zero_mask_views: int
    backend: str


def _view_path(view: dict[str, Any], key: str) -> Path | None:
    value = view.get(key)
    if not value:
        return None
    return Path(value)


def _load_expected_shape(face_id_path: Path) -> tuple[int, int]:
    if not face_id_path.exists():
        raise FileNotFoundError(f"face_id not found: {face_id_path}")
    face_id = np.load(face_id_path, mmap_mode="r")
    if face_id.ndim != 2:
        raise ValueError(f"face_id must be HxW: {face_id_path}")
    return int(face_id.shape[0]), int(face_id.shape[1])


def _validate_mask(mask: np.ndarray, expected_shape: tuple[int, int], view_name: str) -> np.ndarray:
    mask = np.asarray(mask).astype(bool)
    if mask.shape != expected_shape:
        raise ValueError(
            f"Mask shape mismatch for {view_name}: {mask.shape} != {expected_shape}"
        )
    return mask


def segment_views(
    render_manifest_path: str | Path,
    out_dir: str | Path,
    segmenter: ViewSegmenter,
    prompts: list[str],
    features_path: str | Path | None = None,
    cfg=None,
    cache: bool = True,
    continue_on_error: bool = True,
    save_overlays: bool = True,
) -> SegmentViewsResult:
    manifest = load_view_manifest(render_manifest_path)
    out_root = Path(out_dir)
    mask_dir = out_root / "semantic_masks"
    fusion_dir = out_root / "fusion"
    overlay_dir = out_root / "diagnostics" / "semantic_overlays"
    mask_dir.mkdir(parents=True, exist_ok=True)
    fusion_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)

    masked_views = []
    mask_paths: list[str] = []
    mask_png_paths: list[str] = []
    overlay_paths: list[str] = []
    failed_views = 0
    backend_name = getattr(segmenter, "name", type(segmenter).__name__)

    for view in manifest.get("views", []):
        name = str(view["name"])
        face_id_path = _view_path(view, "face_id")
        if face_id_path is None:
            raise ValueError(f"View lacks face_id path: {name}")
        expected_shape = _load_expected_shape(face_id_path)
        image_path = _view_path(view, "rgb")
        mask_path = mask_dir / f"{name}_mask.npy"
        mask_png_path = mask_dir / f"{name}_mask.png"
        overlay_path = overlay_dir / f"{name}_overlay.png"

        status = "ok"
        error = ""
        score = None
        boxes: list[list[float]] = []
        labels: list[str] = []
        metadata: dict[str, Any] = {}

        if cache and mask_path.exists():
            mask = _validate_mask(np.load(mask_path), expected_shape, name)
            status = "cached"
        else:
            context = SegmenterContext(
                view=view,
                image_path=image_path,
                face_id_path=face_id_path,
                expected_shape=expected_shape,
                prompts=prompts,
                features_path=Path(features_path) if features_path else None,
                cfg=cfg,
            )
            try:
                output = segmenter.segment_view(context)
                mask = _validate_mask(output.mask, expected_shape, name)
                score = output.score
                boxes = output.boxes
                labels = output.labels
                metadata = output.metadata
            except Exception as exc:
                if not continue_on_error:
                    raise
                failed_views += 1
                status = "failed"
                error = str(exc)
                mask = np.zeros(expected_shape, dtype=bool)
            np.save(mask_path, mask.astype(bool))
            save_mask_png(mask_png_path, mask)

        overlay_saved = None
        if save_overlays:
            overlay_saved = save_segmentation_overlay(
                image_path=image_path,
                mask=mask,
                output_path=overlay_path,
                boxes=boxes,
                labels=labels,
                status=status,
                error=error,
            )

        updated = dict(view)
        updated.update(
            {
                "mask": str(mask_path),
                "mask_png": str(mask_png_path),
                "overlay": overlay_saved,
                "image_shape": [int(expected_shape[0]), int(expected_shape[1])],
                "mask_pixels": int(mask.sum()),
                "mask_ratio": float(mask.sum()) / float(max(expected_shape[0] * expected_shape[1], 1)),
                "segment_status": status,
                "segment_error": error,
                "segment_score": score,
                "segment_boxes": boxes,
                "segment_labels": labels,
                "segment_metadata": metadata,
            }
        )
        masked_views.append(updated)
        mask_paths.append(str(mask_path))
        mask_png_paths.append(str(mask_png_path))
        if overlay_saved:
            overlay_paths.append(overlay_saved)

    mask_summary = summarize_mask_views(masked_views)
    masked_manifest = dict(manifest)
    masked_manifest["schema"] = "gs_cleaner.semantic_mask_manifest.v1"
    masked_manifest["mask_generator"] = backend_name
    masked_manifest["prompts"] = prompts
    masked_manifest["failed_views"] = failed_views
    masked_manifest["zero_mask_views"] = mask_summary["zero_mask_views"]
    masked_manifest["mask_summary"] = mask_summary
    masked_manifest["views"] = masked_views
    mask_manifest_path = fusion_dir / "semantic_mask_manifest.json"
    write_view_manifest(mask_manifest_path, masked_manifest)
    semantic_diagnostics = summarize_semantic_diagnostics(
        backend=backend_name,
        prompts=prompts,
        views=masked_views,
    )
    semantic_diagnostics_path = fusion_dir / "semantic_diagnostics.json"
    write_view_manifest(semantic_diagnostics_path, semantic_diagnostics)

    return SegmentViewsResult(
        mask_manifest_path=str(mask_manifest_path),
        semantic_diagnostics_path=str(semantic_diagnostics_path),
        mask_paths=mask_paths,
        mask_png_paths=mask_png_paths,
        overlay_paths=overlay_paths,
        views=len(mask_paths),
        failed_views=failed_views,
        zero_mask_views=int(mask_summary["zero_mask_views"]),
        backend=backend_name,
    )
