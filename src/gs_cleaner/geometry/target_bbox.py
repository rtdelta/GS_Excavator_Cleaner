from __future__ import annotations

import numpy as np

from gs_cleaner.config import CleanerConfig
from gs_cleaner.geometry.face_features import FaceFeatures
from gs_cleaner.geometry.instance_growth import (
    _largest_weighted_voxel_component,
    construction_color_seed,
)
from gs_cleaner.geometry.voxel_components import voxel_membership_mask, voxelize


def estimate_target_bbox_from_seed(
    features: FaceFeatures,
    cfg: CleanerConfig,
) -> tuple[np.ndarray, np.ndarray, str]:
    """Estimate a target-oriented bbox from high-confidence construction color seeds.

    The full noisy scene bbox is often much larger than the excavator. This helper
    finds the largest compact seed component, then computes the bbox from the
    original face centers inside that component. Falling back to the full feature
    bbox keeps the pipeline usable when color seeds are unavailable.
    """
    seed = construction_color_seed(features, cfg)
    seed_ids = np.nonzero(seed)[0]
    if len(seed_ids) >= cfg.rule_extraction.min_seed_faces:
        component = _largest_weighted_voxel_component(
            features.centers[seed_ids],
            cfg.geometry.voxel_size,
            min_weight=cfg.rule_extraction.min_seed_component_faces,
        )
        if component is not None:
            core_voxels, origin = component
            seed_voxels = voxelize(
                features.centers[seed_ids],
                cfg.geometry.voxel_size,
                origin=origin,
            )
            in_core = voxel_membership_mask(seed_voxels.voxels, core_voxels)
            pts = features.centers[seed_ids][in_core]
            if len(pts) == 0:
                pts = features.centers[seed_ids]
            return pts.min(axis=0), pts.max(axis=0), "construction_color_seed"

    bbox_min, bbox_max = features.bbox()
    return bbox_min, bbox_max, "full_feature_bbox"
