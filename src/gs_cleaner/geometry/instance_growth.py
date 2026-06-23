from __future__ import annotations

import numpy as np

from gs_cleaner.config import CleanerConfig
from gs_cleaner.geometry.face_features import FaceFeatures
from gs_cleaner.geometry.voxel_components import (
    connected_components_unique_voxels,
    dilate_voxels_array,
    unique_voxels,
    voxel_membership_mask,
    voxelize,
)


def color_stats(features: FaceFeatures) -> tuple[np.ndarray, np.ndarray]:
    if features.colors is None:
        mx = np.zeros(features.face_count, dtype=np.float32)
        sat = np.zeros(features.face_count, dtype=np.float32)
        return mx, sat
    rgb = features.colors[:, :3]
    mx = rgb.max(axis=1)
    mn = rgb.min(axis=1)
    sat = (mx - mn) / np.maximum(mx, 1e-6)
    return mx.astype(np.float32), sat.astype(np.float32)


def blue_scene_mask(features: FaceFeatures) -> np.ndarray:
    if features.colors is None:
        return np.zeros(features.face_count, dtype=bool)
    rgb = features.colors[:, :3]
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    mx, sat = color_stats(features)
    return (b > r * 1.18) & (b > g * 1.03) & (mx > 0.08) & (sat > 0.12)


def construction_color_seed(features: FaceFeatures, cfg: CleanerConfig) -> np.ndarray:
    """High precision seed for orange/brown construction-machine surfaces.

    The rule-only first stage should not use every dark point as a seed: 3DGS
    reconstructions often contain large dark environment haze. This seed is
    deliberately conservative and is only used to locate the target's compact
    core region. Completeness is recovered later inside that region.
    """
    if features.colors is None:
        return np.zeros(features.face_count, dtype=bool)
    rgb = features.colors[:, :3]
    r, g, _b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    _mx, sat = color_stats(features)
    rules = cfg.rule_extraction
    warm_surface = (r > g * rules.warm_red_green_ratio) & (sat > rules.warm_min_saturation)
    return (
        warm_surface
        & (features.areas < cfg.geometry.candidate_area_max)
        & ~blue_scene_mask(features)
    )


def high_confidence_seed(features: FaceFeatures, cfg: CleanerConfig) -> np.ndarray:
    mx, sat = color_stats(features)
    if features.colors is None:
        color_gate = np.ones(features.face_count, dtype=bool)
    else:
        rgb = features.colors[:, :3]
        r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
        brown = (r > 0.045) & (r > g * 1.12) & (g > b * 0.70) & (sat > 0.22)
        dark_detail = mx < 0.38
        color_gate = brown | dark_detail | (sat > 0.16)
    seed = (features.areas < cfg.geometry.seed_area_max) & color_gate
    if cfg.geometry.blue_scene_rejection:
        seed &= ~blue_scene_mask(features)
    return seed


def _largest_weighted_voxel_component(
    points: np.ndarray,
    voxel_size: float,
    min_weight: int = 1000,
) -> tuple[np.ndarray, np.ndarray] | None:
    vox = voxelize(points, voxel_size)
    unique, _inverse, counts = unique_voxels(vox.voxels)
    components = connected_components_unique_voxels(
        unique,
        weights=counts,
        min_weight=min_weight,
    )
    if not components:
        return None
    return unique[components[0]], vox.origin


def _face_voxel_density(
    centers: np.ndarray,
    voxel_size: float,
) -> np.ndarray:
    vox = voxelize(centers, voxel_size)
    _unique, inverse, counts = unique_voxels(vox.voxels)
    return counts[inverse]


def _build_mask_from_construction_seed(
    features: FaceFeatures,
    cfg: CleanerConfig,
    strategy: str,
    face_prob: np.ndarray | None = None,
) -> np.ndarray | None:
    rules = cfg.rule_extraction
    if not rules.enabled:
        return None

    seed = construction_color_seed(features, cfg)
    if face_prob is not None:
        if strategy == "strict":
            seed |= face_prob >= 0.70
        elif strategy == "completeness":
            seed |= face_prob >= 0.45
        else:
            seed |= face_prob >= 0.55
    seed_ids = np.nonzero(seed)[0]
    if len(seed_ids) < rules.min_seed_faces:
        return None

    component = _largest_weighted_voxel_component(
        features.centers[seed_ids],
        cfg.geometry.voxel_size,
        min_weight=rules.min_seed_component_faces,
    )
    if component is None:
        return None
    core_voxels, origin = component
    core_points = core_voxels.astype(np.float32) * cfg.geometry.voxel_size + origin
    bbox_min = core_points.min(axis=0)
    bbox_max = core_points.max(axis=0)
    bbox_dims = np.maximum(bbox_max - bbox_min, cfg.geometry.voxel_size)

    strategy_cfg = getattr(rules, strategy, rules.balanced)
    margin_abs = cfg.geometry.voxel_size * strategy_cfg.bbox_margin_voxel_factor
    density_threshold = strategy_cfg.density_threshold
    margin = np.maximum(margin_abs, bbox_dims * rules.bbox_margin_fraction)
    bbox_min = bbox_min - margin
    bbox_max = bbox_max + margin

    mx, _sat = color_stats(features)
    area_max = cfg.geometry.candidate_area_max
    if cfg.recovery.enabled and cfg.recovery.undercarriage.enabled:
        area_max = max(area_max, cfg.recovery.undercarriage.area_max)
        max_color = cfg.recovery.undercarriage.max_color_value
    else:
        max_color = cfg.geometry.max_color_value

    inside_bbox = np.all(
        (features.centers >= bbox_min) & (features.centers <= bbox_max),
        axis=1,
    )
    base_candidate = (
        inside_bbox
        & (features.areas < area_max)
        & (mx < max_color if features.colors is not None else True)
    )
    if cfg.geometry.blue_scene_rejection:
        base_candidate &= ~blue_scene_mask(features)

    fine_voxel = max(cfg.geometry.voxel_size * rules.fine_density_voxel_factor, 1e-4)
    density = _face_voxel_density(features.centers, fine_voxel)
    if face_prob is not None:
        if strategy == "strict":
            semantic_keep = face_prob >= 0.45
        elif strategy == "completeness":
            semantic_keep = face_prob >= 0.25
        else:
            semantic_keep = face_prob >= 0.35
    else:
        semantic_keep = np.zeros(features.face_count, dtype=bool)
    mask = base_candidate & (seed | (density >= density_threshold) | semantic_keep)
    if int(mask.sum()) < cfg.quality.min_faces:
        return None
    return mask


def _build_mask_from_broad_seed_growth(
    features: FaceFeatures,
    cfg: CleanerConfig,
    face_prob: np.ndarray | None = None,
    strategy: str = "balanced",
) -> np.ndarray:
    """Fallback broad seed growth for non-colored or unusual inputs."""
    seed = high_confidence_seed(features, cfg)
    if face_prob is not None:
        if strategy == "strict":
            seed |= face_prob >= 0.70
        elif strategy == "completeness":
            seed |= face_prob >= 0.45
        else:
            seed |= face_prob >= 0.55

    seed_ids = np.nonzero(seed)[0]
    if len(seed_ids) == 0:
        return np.zeros(features.face_count, dtype=bool)

    seed_points = features.centers[seed_ids]
    seed_vox = voxelize(seed_points, cfg.geometry.voxel_size)
    seed_unique_voxels, _seed_inverse, seed_counts = unique_voxels(seed_vox.voxels)
    components = connected_components_unique_voxels(
        seed_unique_voxels,
        weights=seed_counts,
        min_weight=64,
    )
    if not components:
        return np.zeros(features.face_count, dtype=bool)
    core_local = components[0]
    core_voxels = seed_unique_voxels[core_local]

    grow_radius = cfg.geometry.grow_radius_voxels
    if strategy == "strict":
        grow_radius = max(1, grow_radius - 1)
    elif strategy == "completeness":
        grow_radius = grow_radius + 1
    dilated = dilate_voxels_array(core_voxels, grow_radius)

    mx, _ = color_stats(features)
    candidate = (
        (features.areas < cfg.geometry.candidate_area_max)
        & (mx < cfg.geometry.max_color_value if features.colors is not None else True)
    )
    if face_prob is not None:
        candidate |= face_prob >= (0.30 if strategy == "completeness" else 0.45)

    cand_ids = np.nonzero(candidate)[0]
    cand_vox = voxelize(features.centers[cand_ids], cfg.geometry.voxel_size, origin=seed_vox.origin)
    inside = voxel_membership_mask(cand_vox.voxels, dilated)
    mask = np.zeros(features.face_count, dtype=bool)
    mask[cand_ids[inside]] = True

    if cfg.recovery.enabled and strategy in {"balanced", "completeness"}:
        mask = apply_local_recovery(features, cfg, mask)
    return mask


def build_instance_mask(
    features: FaceFeatures,
    cfg: CleanerConfig,
    face_prob: np.ndarray | None = None,
    strategy: str = "balanced",
) -> np.ndarray:
    """Build a target instance mask using high precision seeds and local recovery.

    The rule-only path intentionally uses geometry and color weak cues. If neural
    face_prob is supplied, it is used as an additional seed/candidate cue.
    """
    if cfg.rule_extraction.enabled:
        mask = _build_mask_from_construction_seed(features, cfg, strategy, face_prob=face_prob)
        if mask is not None:
            return mask
        if not cfg.rule_extraction.fallback_to_broad_seed:
            return np.zeros(features.face_count, dtype=bool)
    return _build_mask_from_broad_seed_growth(features, cfg, face_prob=face_prob, strategy=strategy)


def apply_local_recovery(
    features: FaceFeatures,
    cfg: CleanerConfig,
    mask: np.ndarray,
) -> np.ndarray:
    rec = cfg.recovery.undercarriage
    if not rec.enabled:
        return mask
    centers = features.centers
    mx, _ = color_stats(features)
    patch = (
        (centers[:, 0] > rec.x_range[0])
        & (centers[:, 0] < rec.x_range[1])
        & (centers[:, 1] > rec.y_range[0])
        & (centers[:, 1] < rec.y_range[1])
        & (centers[:, 2] > rec.z_range[0])
        & (centers[:, 2] < rec.z_range[1])
        & (features.areas < rec.area_max)
    )
    if features.colors is not None:
        patch &= mx < rec.max_color_value
        patch &= ~blue_scene_mask(features)
    out = mask.copy()
    out |= patch
    return out
