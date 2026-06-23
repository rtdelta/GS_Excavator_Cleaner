from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from gs_cleaner.config import CleanerConfig
from gs_cleaner.geometry.face_features import load_features
from gs_cleaner.geometry.target_bbox import estimate_target_bbox_from_seed
from gs_cleaner.render.camera_sampler import CameraView, sample_orbit_views


def camera_view_to_dict(view: CameraView) -> dict[str, Any]:
    return {
        "name": view.name,
        "position": view.position.astype(float).tolist(),
        "target": view.target.astype(float).tolist(),
        "up": view.up.astype(float).tolist(),
        "fov_degrees": float(view.fov_degrees),
    }


def camera_view_from_dict(data: dict[str, Any]) -> CameraView:
    return CameraView(
        name=str(data["name"]),
        position=np.asarray(data["position"], dtype=np.float32),
        target=np.asarray(data["target"], dtype=np.float32),
        up=np.asarray(data.get("up", [0.0, 0.0, 1.0]), dtype=np.float32),
        fov_degrees=float(data.get("fov_degrees", 45.0)),
    )


def build_view_manifest(
    features_path: str | Path,
    cfg: CleanerConfig,
    views: int,
    resolution: int,
) -> dict[str, Any]:
    features = load_features(features_path)
    bbox_min, bbox_max, bbox_source = estimate_target_bbox_from_seed(features, cfg)
    sampled = sample_orbit_views(bbox_min, bbox_max, views)
    return {
        "schema": "gs_cleaner.view_manifest.v1",
        "features_path": str(features_path),
        "face_count": features.face_count,
        "resolution": int(resolution),
        "views": [camera_view_to_dict(view) for view in sampled],
        "bbox_source": bbox_source,
        "bbox_min": bbox_min.astype(float).tolist(),
        "bbox_max": bbox_max.astype(float).tolist(),
    }


def write_view_manifest(path: str | Path, manifest: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def load_view_manifest(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def manifest_views(manifest: dict[str, Any]) -> list[CameraView]:
    return [camera_view_from_dict(item) for item in manifest.get("views", [])]
