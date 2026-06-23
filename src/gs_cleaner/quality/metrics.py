from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

from gs_cleaner.config import CleanerConfig
from gs_cleaner.geometry.face_features import FaceFeatures
from gs_cleaner.geometry.voxel_components import (
    connected_components_unique_voxels,
    unique_voxels,
    voxelize,
)


@dataclass
class QualityMetrics:
    strategy: str
    selected_faces: int
    selected_ratio: float
    input_bbox_volume: float
    bbox_min: list[float]
    bbox_max: list[float]
    bbox_dims: list[float]
    bbox_volume: float
    bbox_input_volume_ratio: float
    occupied_voxels: int
    bbox_voxels: int
    bbox_occupancy_ratio: float
    faces_per_occupied_voxel: float
    component_count: int
    main_component_ratio: float
    far_component_ratio: float
    score: float
    accepted: bool
    warnings: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_mask(
    features: FaceFeatures,
    mask: np.ndarray,
    cfg: CleanerConfig,
    strategy: str,
) -> QualityMetrics:
    selected = int(mask.sum())
    warnings: list[str] = []
    total = max(features.face_count, 1)
    all_mn = features.centers.min(axis=0)
    all_mx = features.centers.max(axis=0)
    all_dims = all_mx - all_mn
    input_volume = float(np.prod(np.maximum(all_dims, 1e-6)))
    if selected == 0:
        return QualityMetrics(
            strategy=strategy,
            selected_faces=0,
            selected_ratio=0.0,
            input_bbox_volume=input_volume,
            bbox_min=[0.0, 0.0, 0.0],
            bbox_max=[0.0, 0.0, 0.0],
            bbox_dims=[0.0, 0.0, 0.0],
            bbox_volume=0.0,
            bbox_input_volume_ratio=0.0,
            occupied_voxels=0,
            bbox_voxels=0,
            bbox_occupancy_ratio=0.0,
            faces_per_occupied_voxel=0.0,
            component_count=0,
            main_component_ratio=0.0,
            far_component_ratio=1.0,
            score=-1e9,
            accepted=False,
            warnings=["empty mask"],
        )

    pts = features.centers[mask]
    mn = pts.min(axis=0)
    mx = pts.max(axis=0)
    dims = mx - mn
    volume = float(np.prod(np.maximum(dims, 1e-6)))
    bbox_input_ratio = volume / max(input_volume, 1e-6)
    vox = voxelize(pts, cfg.geometry.voxel_size)
    unique, _inverse, counts = unique_voxels(vox.voxels)
    comps = connected_components_unique_voxels(unique, weights=counts, min_weight=32)
    main_ratio = int(counts[comps[0]].sum()) / len(pts) if comps else 0.0
    far_ratio = max(0.0, 1.0 - main_ratio)

    occupied_voxels = int(len(unique))
    bbox_voxel_dims = np.maximum(np.ceil(dims / max(cfg.geometry.voxel_size, 1e-6)).astype(np.int64), 1)
    bbox_voxels = int(np.prod(bbox_voxel_dims))
    bbox_occupancy_ratio = occupied_voxels / max(bbox_voxels, 1)
    faces_per_occupied_voxel = selected / max(occupied_voxels, 1)

    accepted = True
    if selected < cfg.quality.min_faces:
        accepted = False
        warnings.append("selected face count is below threshold")
    if selected / total < cfg.quality.min_selected_ratio:
        accepted = False
        warnings.append("selected ratio is below threshold")
    if selected / total > cfg.quality.max_selected_ratio:
        accepted = False
        warnings.append("selected ratio is above threshold")
    if bbox_input_ratio > cfg.quality.max_bbox_input_volume_ratio:
        accepted = False
        warnings.append("bbox occupies too much of input scene")
    if far_ratio > cfg.quality.max_far_component_ratio:
        accepted = False
        warnings.append("far/noisy components exceed target ratio")
    if faces_per_occupied_voxel < cfg.quality.min_faces_per_occupied_voxel:
        accepted = False
        warnings.append("face density per occupied voxel is too low")
    if bbox_occupancy_ratio < cfg.quality.min_bbox_occupancy_ratio:
        accepted = False
        warnings.append("bbox voxel occupancy is too sparse")

    # Prefer enough faces, a connected main body, compact bbox, and non-sparse occupancy.
    face_term = min(selected / max(cfg.quality.min_faces, 1), 3.0)
    ratio_term = 1.0 - min(max(selected / total - cfg.quality.max_selected_ratio, 0.0), 1.0)
    compact_term = 1.0 / (1.0 + volume)
    density_term = min(faces_per_occupied_voxel / 50.0, 1.0)
    occupancy_term = min(bbox_occupancy_ratio / 0.05, 1.0)
    score = float(
        face_term * 0.24
        + main_ratio * 0.34
        + compact_term * 0.12
        + density_term * 0.16
        + occupancy_term * 0.08
        + ratio_term * 0.06
    )
    if not accepted:
        score -= 0.5

    return QualityMetrics(
        strategy=strategy,
        selected_faces=selected,
        selected_ratio=float(selected / total),
        input_bbox_volume=input_volume,
        bbox_min=[float(v) for v in mn],
        bbox_max=[float(v) for v in mx],
        bbox_dims=[float(v) for v in dims],
        bbox_volume=volume,
        bbox_input_volume_ratio=float(bbox_input_ratio),
        occupied_voxels=occupied_voxels,
        bbox_voxels=bbox_voxels,
        bbox_occupancy_ratio=float(bbox_occupancy_ratio),
        faces_per_occupied_voxel=float(faces_per_occupied_voxel),
        component_count=len(comps),
        main_component_ratio=float(main_ratio),
        far_component_ratio=float(far_ratio),
        score=score,
        accepted=accepted,
        warnings=warnings,
    )
