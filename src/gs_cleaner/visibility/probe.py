from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from gs_cleaner.render.view_manifest import load_view_manifest
from gs_cleaner.runtime import write_json


@dataclass
class VisibilityProbeResult:
    report_path: str
    recommended_render_scope: str
    confidence: str
    occlusion_ratio: float
    full_visible_candidate_pixels: int
    candidate_visible_pixels: int
    views: int


def load_face_mask(mask_path: str | Path) -> np.ndarray:
    data = np.load(mask_path)
    if "mask" in data.files:
        return data["mask"].astype(bool)
    if "face_indices" in data.files:
        face_indices = data["face_indices"].astype(np.int64)
        size = int(face_indices.max()) + 1 if len(face_indices) else 0
        mask = np.zeros(size, dtype=bool)
        mask[face_indices] = True
        return mask
    raise ValueError(f"Mask file lacks 'mask' or 'face_indices': {mask_path}")


def _candidate_pixels(face_id_path: str | Path, candidate_mask: np.ndarray) -> int:
    face_id = np.load(face_id_path).astype(np.int64).reshape(-1)
    valid = (face_id >= 0) & (face_id < len(candidate_mask))
    if not valid.any():
        return 0
    return int(candidate_mask[face_id[valid]].sum())


def _view_pairs(
    full_manifest: dict[str, Any],
    candidate_manifest: dict[str, Any],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    full_by_name = {str(view["name"]): view for view in full_manifest.get("views", [])}
    candidate_by_name = {
        str(view["name"]): view for view in candidate_manifest.get("views", [])
    }
    names = sorted(set(full_by_name) & set(candidate_by_name))
    return [(full_by_name[name], candidate_by_name[name]) for name in names]


def analyze_visibility_probe(
    full_render_manifest: str | Path,
    candidate_render_manifest: str | Path,
    candidate_mask_path: str | Path,
    output_path: str | Path,
    occlusion_threshold: float = 0.60,
    uncertain_margin: float = 0.12,
    min_candidate_pixels: int = 256,
    min_full_candidate_fraction: float = 0.12,
) -> VisibilityProbeResult:
    """Compare full-scene and candidate-only renders to detect an occluding shell.

    If candidate faces are visible in candidate-only rendering but mostly hidden
    in full-scene rendering, the scene likely contains an external environment
    shell and the semantic render should use candidate-only scope.
    """
    candidate_mask = load_face_mask(candidate_mask_path)
    full_manifest = load_view_manifest(full_render_manifest)
    candidate_manifest = load_view_manifest(candidate_render_manifest)
    pairs = _view_pairs(full_manifest, candidate_manifest)
    if not pairs:
        raise ValueError("No matching view names between full and candidate manifests")

    full_total = 0
    candidate_total = 0
    full_visible_total = 0
    candidate_visible_total = 0
    details = []
    for full_view, candidate_view in pairs:
        full_pixels = _candidate_pixels(full_view["face_id"], candidate_mask)
        candidate_pixels = _candidate_pixels(candidate_view["face_id"], candidate_mask)
        full_visible = int(full_view.get("visible_pixels", 0))
        candidate_visible = int(candidate_view.get("visible_pixels", 0))
        full_total += full_pixels
        candidate_total += candidate_pixels
        full_visible_total += full_visible
        candidate_visible_total += candidate_visible
        ratio = 1.0 - (full_pixels / max(candidate_pixels, 1))
        full_fraction = full_pixels / max(full_visible, 1)
        candidate_fraction = candidate_pixels / max(candidate_visible, 1)
        details.append(
            {
                "name": str(full_view["name"]),
                "full_visible_candidate_pixels": int(full_pixels),
                "candidate_visible_pixels": int(candidate_pixels),
                "occlusion_ratio": float(max(0.0, min(1.0, ratio))),
                "full_candidate_fraction": float(full_fraction),
                "candidate_render_candidate_fraction": float(candidate_fraction),
                "full_visible_pixels": full_visible,
                "candidate_render_visible_pixels": candidate_visible,
            }
        )

    raw_ratio = 1.0 - (full_total / max(candidate_total, 1))
    occlusion_ratio = float(max(0.0, min(1.0, raw_ratio)))
    full_candidate_fraction = float(full_total / max(full_visible_total, 1))
    candidate_render_candidate_fraction = float(
        candidate_total / max(candidate_visible_total, 1)
    )
    enough_candidate_signal = candidate_total >= int(min_candidate_pixels)
    has_candidate_signal = candidate_total > 0
    decision_reason = "ambiguous"
    if not has_candidate_signal:
        recommendation = "full"
        confidence = "low"
        decision_reason = "no_candidate_signal"
    elif (
        occlusion_ratio >= occlusion_threshold
        or full_candidate_fraction <= min_full_candidate_fraction
    ):
        recommendation = "candidate_only"
        high_occlusion = occlusion_ratio >= occlusion_threshold + uncertain_margin
        tiny_target = full_candidate_fraction <= min_full_candidate_fraction * 0.5
        if not enough_candidate_signal:
            confidence = "low"
        else:
            confidence = "high" if high_occlusion or tiny_target else "medium"
        decision_reason = (
            "occluded_candidate"
            if occlusion_ratio >= occlusion_threshold
            else "small_full_scene_candidate_fraction"
        )
    elif occlusion_ratio <= max(0.0, occlusion_threshold - uncertain_margin):
        recommendation = "full"
        confidence = "medium" if not enough_candidate_signal else "high"
        decision_reason = "candidate_visible_in_full_scene"
    else:
        recommendation = "candidate_only"
        confidence = "low" if not enough_candidate_signal else "medium"
        decision_reason = "uncertain_prefers_candidate_scope"

    report = {
        "schema": "gs_cleaner.visibility_probe.v1",
        "full_render_manifest": str(full_render_manifest),
        "candidate_render_manifest": str(candidate_render_manifest),
        "candidate_mask": str(candidate_mask_path),
        "views": len(pairs),
        "full_visible_candidate_pixels": int(full_total),
        "candidate_visible_pixels": int(candidate_total),
        "full_visible_pixels": int(full_visible_total),
        "candidate_render_visible_pixels": int(candidate_visible_total),
        "full_candidate_fraction": full_candidate_fraction,
        "candidate_render_candidate_fraction": candidate_render_candidate_fraction,
        "occlusion_ratio": occlusion_ratio,
        "occlusion_threshold": float(occlusion_threshold),
        "min_full_candidate_fraction": float(min_full_candidate_fraction),
        "min_candidate_pixels": int(min_candidate_pixels),
        "enough_candidate_signal": bool(enough_candidate_signal),
        "decision_reason": decision_reason,
        "recommended_render_scope": recommendation,
        "confidence": confidence,
        "details": details,
    }
    write_json(output_path, report)
    return VisibilityProbeResult(
        report_path=str(output_path),
        recommended_render_scope=recommendation,
        confidence=confidence,
        occlusion_ratio=occlusion_ratio,
        full_visible_candidate_pixels=int(full_total),
        candidate_visible_pixels=int(candidate_total),
        views=len(pairs),
    )
