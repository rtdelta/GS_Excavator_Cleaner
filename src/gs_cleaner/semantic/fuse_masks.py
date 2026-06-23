from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from gs_cleaner.fusion.face_vote import accumulate_face_votes
from gs_cleaner.geometry.face_features import load_features
from gs_cleaner.render.view_manifest import load_view_manifest
from gs_cleaner.runtime import write_json


@dataclass
class FusedMaskResult:
    face_prob_path: str
    face_id_paths: list[str]
    mask_paths: list[str]
    face_count: int
    views: int
    summary_path: str
    summary: dict


def _format_mask_path(mask_dir: Path, pattern: str, view_name: str) -> Path:
    return mask_dir / pattern.format(name=view_name)


def fuse_masks_from_manifest(
    features_path: str | Path,
    manifest_path: str | Path,
    output_path: str | Path,
    mask_dir: str | Path | None = None,
    mask_pattern: str = "{name}_mask.npy",
) -> FusedMaskResult:
    """Fuse externally generated 2D masks with rendered face-id buffers.

    The render manifest is expected to contain per-view ``face_id`` paths. Masks
    are either read from each view's ``mask`` entry, or from ``mask_dir`` using
    ``mask_pattern``. This keeps the interface model-agnostic: SAM, SAM2, or any
    other segmenter only needs to write boolean/uint8 HxW numpy masks.
    """
    features = load_features(features_path)
    manifest = load_view_manifest(manifest_path)
    face_id_paths: list[str] = []
    mask_paths: list[str] = []
    base_mask_dir = Path(mask_dir) if mask_dir else None

    for view in manifest.get("views", []):
        if "face_id" not in view:
            raise ValueError(f"View lacks face_id path: {view.get('name')}")
        view_name = str(view["name"])
        face_id_path = Path(view["face_id"])
        mask_path = (
            _format_mask_path(base_mask_dir, mask_pattern, view_name)
            if base_mask_dir is not None
            else Path(view.get("mask", ""))
        )
        if not str(mask_path):
            raise ValueError(f"Mask path is missing for view: {view_name}")
        if not face_id_path.exists():
            raise FileNotFoundError(f"face_id not found: {face_id_path}")
        if not mask_path.exists():
            raise FileNotFoundError(f"mask not found: {mask_path}")
        face_id_paths.append(str(face_id_path))
        mask_paths.append(str(mask_path))

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    votes = accumulate_face_votes(
        face_id_paths,
        mask_paths,
        face_count=features.face_count,
        output_path=output,
    )
    visible = votes.visible_count > 0
    hit = votes.hit_count > 0
    visible_probs = votes.face_prob[visible]
    summary = {
        "face_count": int(features.face_count),
        "views": int(len(face_id_paths)),
        "visible_faces": int(visible.sum()),
        "hit_faces": int(hit.sum()),
        "visible_face_ratio": float(visible.sum() / max(features.face_count, 1)),
        "hit_face_ratio": float(hit.sum() / max(features.face_count, 1)),
        "hit_visible_ratio": float(hit.sum() / max(int(visible.sum()), 1)),
        "mean_face_prob_visible": float(visible_probs.mean()) if len(visible_probs) else 0.0,
        "max_face_prob": float(votes.face_prob.max()) if len(votes.face_prob) else 0.0,
        "prob_percentiles_visible": (
            {
                "p10": float(np.percentile(visible_probs, 10)),
                "p50": float(np.percentile(visible_probs, 50)),
                "p90": float(np.percentile(visible_probs, 90)),
            }
            if len(visible_probs)
            else {"p10": 0.0, "p50": 0.0, "p90": 0.0}
        ),
    }
    summary_path = output.with_name(output.stem + "_summary.json")
    write_json(summary_path, summary)
    return FusedMaskResult(
        face_prob_path=str(output),
        face_id_paths=face_id_paths,
        mask_paths=mask_paths,
        face_count=features.face_count,
        views=len(face_id_paths),
        summary_path=str(summary_path),
        summary=summary,
    )
