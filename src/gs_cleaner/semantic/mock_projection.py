from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image, ImageFilter

from gs_cleaner.config import CleanerConfig
from gs_cleaner.fusion.face_vote import accumulate_face_votes
from gs_cleaner.geometry.face_features import FaceFeatures, load_features
from gs_cleaner.geometry.instance_growth import construction_color_seed
from gs_cleaner.geometry.target_bbox import estimate_target_bbox_from_seed
from gs_cleaner.render.camera_sampler import CameraView, sample_orbit_views
from gs_cleaner.render.view_manifest import load_view_manifest, write_view_manifest

MaskMode = Literal["valid", "seed_pixels", "seed_dilate", "seed_bbox"]


@dataclass
class SemanticMockResult:
    face_prob_path: str
    metadata_path: str
    face_id_paths: list[str]
    mask_paths: list[str]
    mask_png_paths: list[str]
    views: int
    resolution: int
    mask_mode: str


@dataclass
class MockMaskManifestResult:
    mask_manifest_path: str
    mask_paths: list[str]
    mask_png_paths: list[str]
    views: int
    mask_mode: str


def _normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm < 1e-8:
        return np.zeros_like(vec, dtype=np.float32)
    return (vec / norm).astype(np.float32)


def camera_basis(view: CameraView) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    forward = _normalize(view.target - view.position)
    right = _normalize(np.cross(forward, view.up))
    if float(np.linalg.norm(right)) < 1e-8:
        right = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    up = _normalize(np.cross(right, forward))
    return right, up, forward


def project_points(
    points: np.ndarray,
    view: CameraView,
    resolution: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    right, up, forward = camera_basis(view)
    rel = points - view.position[None, :]
    cam_x = rel @ right
    cam_y = rel @ up
    depth = rel @ forward
    focal = 0.5 * float(resolution) / np.tan(np.deg2rad(view.fov_degrees) * 0.5)
    px = np.zeros(len(points), dtype=np.int32)
    py = np.zeros(len(points), dtype=np.int32)
    finite_depth = np.isfinite(depth) & (depth > 1e-5)
    if finite_depth.any():
        safe_depth = depth[finite_depth]
        px[finite_depth] = np.floor(
            cam_x[finite_depth] * focal / safe_depth + resolution * 0.5
        ).astype(np.int32)
        py[finite_depth] = np.floor(
            -cam_y[finite_depth] * focal / safe_depth + resolution * 0.5
        ).astype(np.int32)
    valid = (
        finite_depth
        & (px >= 0)
        & (px < resolution)
        & (py >= 0)
        & (py < resolution)
    )
    return px, py, depth.astype(np.float32), valid


def _zbuffer_update(
    face_flat: np.ndarray,
    depth_flat: np.ndarray,
    linear: np.ndarray,
    depth: np.ndarray,
    face_ids: np.ndarray,
) -> None:
    if len(linear) == 0:
        return
    order = np.lexsort((depth, linear))
    linear_sorted = linear[order]
    depth_sorted = depth[order]
    face_sorted = face_ids[order]
    unique_linear, first = np.unique(linear_sorted, return_index=True)
    local_depth = depth_sorted[first]
    local_face = face_sorted[first]
    update = local_depth < depth_flat[unique_linear]
    pixels = unique_linear[update]
    depth_flat[pixels] = local_depth[update]
    face_flat[pixels] = local_face[update]


def render_face_id_from_centers(
    features: FaceFeatures,
    view: CameraView,
    resolution: int = 512,
    chunk_size: int = 500_000,
    point_radius: int = 1,
    invalid_face_id: int = -1,
) -> tuple[np.ndarray, np.ndarray]:
    """Project face centers to a lightweight face-id/depth image.

    This is a deterministic CPU mock renderer. It is intentionally not a
    production rasterizer: it splats face centers into pixels with a z-buffer.
    Its purpose is to validate the 2D-mask-to-3D-face voting pipeline before
    adding a Blender/GPU triangle raster backend.
    """
    face_flat = np.full(resolution * resolution, invalid_face_id, dtype=np.int32)
    depth_flat = np.full(resolution * resolution, np.inf, dtype=np.float32)
    centers = features.centers
    offsets = [
        (dx, dy)
        for dy in range(-point_radius, point_radius + 1)
        for dx in range(-point_radius, point_radius + 1)
    ]
    for start in range(0, features.face_count, chunk_size):
        end = min(start + chunk_size, features.face_count)
        px, py, depth, valid = project_points(centers[start:end], view, resolution)
        if not valid.any():
            continue
        base_face_ids = np.arange(start, end, dtype=np.int32)[valid]
        base_px = px[valid]
        base_py = py[valid]
        base_depth = depth[valid]
        for dx, dy in offsets:
            sx = base_px + dx
            sy = base_py + dy
            inside = (sx >= 0) & (sx < resolution) & (sy >= 0) & (sy < resolution)
            if not inside.any():
                continue
            linear = (sy[inside] * resolution + sx[inside]).astype(np.int64)
            _zbuffer_update(
                face_flat,
                depth_flat,
                linear,
                base_depth[inside],
                base_face_ids[inside],
            )
    return (
        face_flat.reshape((resolution, resolution)),
        depth_flat.reshape((resolution, resolution)),
    )


def make_mock_mask(
    face_id: np.ndarray,
    seed_mask: np.ndarray,
    mode: MaskMode,
    dilation: int = 9,
    bbox_padding: int = 12,
    invalid_face_id: int = -1,
) -> np.ndarray:
    valid = face_id != invalid_face_id
    if mode == "valid":
        return valid

    safe_face_id = np.clip(face_id, 0, len(seed_mask) - 1)
    seed_pixels = valid & seed_mask[safe_face_id]
    if mode == "seed_pixels":
        return seed_pixels
    if mode == "seed_dilate":
        if dilation <= 0:
            return seed_pixels
        image = Image.fromarray((seed_pixels.astype(np.uint8) * 255), mode="L")
        size = max(3, dilation * 2 + 1)
        image = image.filter(ImageFilter.MaxFilter(size=size))
        return np.asarray(image) > 0
    if mode == "seed_bbox":
        ys, xs = np.nonzero(seed_pixels)
        out = np.zeros_like(seed_pixels, dtype=bool)
        if len(xs) == 0:
            return out
        x0 = max(0, int(xs.min()) - bbox_padding)
        x1 = min(face_id.shape[1], int(xs.max()) + bbox_padding + 1)
        y0 = max(0, int(ys.min()) - bbox_padding)
        y1 = min(face_id.shape[0], int(ys.max()) + bbox_padding + 1)
        out[y0:y1, x0:x1] = True
        return out
    raise ValueError(f"Unknown mask mode: {mode}")


def save_mask_png(path: str | Path, mask: np.ndarray) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(path)


def save_depth_png(path: str | Path, depth: np.ndarray) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    finite = np.isfinite(depth)
    if not finite.any():
        image = np.zeros(depth.shape, dtype=np.uint8)
    else:
        lo = float(np.percentile(depth[finite], 2))
        hi = float(np.percentile(depth[finite], 98))
        norm = np.clip((depth - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
        image = ((1.0 - norm) * 255.0).astype(np.uint8)
        image[~finite] = 0
    Image.fromarray(image, mode="L").save(path)


def run_semantic_mock_projection(
    features_path: str | Path,
    cfg: CleanerConfig,
    out_dir: str | Path,
    views: int = 12,
    resolution: int = 384,
    mask_mode: MaskMode = "seed_bbox",
    dilation: int = 9,
    bbox_padding: int = 12,
    point_radius: int = 1,
) -> SemanticMockResult:
    features = load_features(features_path)
    out_root = Path(out_dir)
    render_dir = out_root / "renders"
    semantic_mask_dir = out_root / "semantic_masks"
    fusion_dir = out_root / "fusion"
    render_dir.mkdir(parents=True, exist_ok=True)
    semantic_mask_dir.mkdir(parents=True, exist_ok=True)
    fusion_dir.mkdir(parents=True, exist_ok=True)

    bbox_min, bbox_max, bbox_source = estimate_target_bbox_from_seed(features, cfg)
    sampled_views = sample_orbit_views(bbox_min, bbox_max, views)
    seed_mask = construction_color_seed(features, cfg)

    face_id_paths: list[str] = []
    mask_paths: list[str] = []
    mask_png_paths: list[str] = []
    metadata_views = []
    for view in sampled_views:
        face_id, depth = render_face_id_from_centers(
            features,
            view,
            resolution=resolution,
            point_radius=point_radius,
        )
        mask = make_mock_mask(
            face_id,
            seed_mask,
            mode=mask_mode,
            dilation=dilation,
            bbox_padding=bbox_padding,
        )
        face_id_path = render_dir / f"{view.name}_face_id.npy"
        depth_path = render_dir / f"{view.name}_depth.npy"
        depth_png_path = render_dir / f"{view.name}_depth.png"
        mask_path = semantic_mask_dir / f"{view.name}_mask.npy"
        mask_png_path = semantic_mask_dir / f"{view.name}_mask.png"
        np.save(face_id_path, face_id.astype(np.int32))
        np.save(depth_path, depth.astype(np.float32))
        save_depth_png(depth_png_path, depth)
        np.save(mask_path, mask.astype(bool))
        save_mask_png(mask_png_path, mask)
        face_id_paths.append(str(face_id_path))
        mask_paths.append(str(mask_path))
        mask_png_paths.append(str(mask_png_path))
        metadata_views.append(
            {
                "name": view.name,
                "position": view.position.astype(float).tolist(),
                "target": view.target.astype(float).tolist(),
                "up": view.up.astype(float).tolist(),
                "fov_degrees": view.fov_degrees,
                "face_id": str(face_id_path),
                "depth": str(depth_path),
                "depth_png": str(depth_png_path),
                "mask": str(mask_path),
                "mask_png": str(mask_png_path),
                "visible_pixels": int((face_id >= 0).sum()),
                "mask_pixels": int(mask.sum()),
            }
        )

    face_prob_path = fusion_dir / "face_prob.npz"
    vote_result = accumulate_face_votes(
        face_id_paths,
        mask_paths,
        face_count=features.face_count,
        output_path=face_prob_path,
    )
    metadata = {
        "features_path": str(features_path),
        "face_count": features.face_count,
        "views": views,
        "resolution": resolution,
        "mask_mode": mask_mode,
        "dilation": dilation,
        "bbox_padding": bbox_padding,
        "point_radius": point_radius,
        "bbox_source": bbox_source,
        "bbox_min": bbox_min.astype(float).tolist(),
        "bbox_max": bbox_max.astype(float).tolist(),
        "seed_faces": int(seed_mask.sum()),
        "visible_faces": int((vote_result.visible_count > 0).sum()),
        "hit_faces": int((vote_result.hit_count > 0).sum()),
        "mean_face_prob_visible": float(
            vote_result.face_prob[vote_result.visible_count > 0].mean()
            if (vote_result.visible_count > 0).any()
            else 0.0
        ),
        "views_detail": metadata_views,
    }
    metadata_path = fusion_dir / "semantic_mock_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return SemanticMockResult(
        face_prob_path=str(face_prob_path),
        metadata_path=str(metadata_path),
        face_id_paths=face_id_paths,
        mask_paths=mask_paths,
        mask_png_paths=mask_png_paths,
        views=views,
        resolution=resolution,
        mask_mode=mask_mode,
    )


def run_mock_masks_for_render_manifest(
    features_path: str | Path,
    cfg: CleanerConfig,
    render_manifest_path: str | Path,
    out_dir: str | Path,
    mask_mode: MaskMode = "seed_bbox",
    dilation: int = 9,
    bbox_padding: int = 12,
) -> MockMaskManifestResult:
    """Generate mock masks for an existing render manifest.

    This bridges the new Blender ray-cast face-id renderer with the already
    validated fusion path. Production use should replace this function with a
    real detector/segmenter that writes the same per-view mask files.
    """
    features = load_features(features_path)
    seed_mask = construction_color_seed(features, cfg)
    manifest = load_view_manifest(render_manifest_path)
    out_root = Path(out_dir)
    mask_dir = out_root / "semantic_masks"
    fusion_dir = out_root / "fusion"
    mask_dir.mkdir(parents=True, exist_ok=True)
    fusion_dir.mkdir(parents=True, exist_ok=True)

    mask_paths: list[str] = []
    mask_png_paths: list[str] = []
    masked_views = []
    for view in manifest.get("views", []):
        name = str(view["name"])
        face_id_path = Path(view["face_id"])
        if not face_id_path.exists():
            raise FileNotFoundError(f"face_id not found: {face_id_path}")
        face_id = np.load(face_id_path).astype(np.int32)
        mask = make_mock_mask(
            face_id,
            seed_mask,
            mode=mask_mode,
            dilation=dilation,
            bbox_padding=bbox_padding,
        )
        mask_path = mask_dir / f"{name}_mask.npy"
        mask_png_path = mask_dir / f"{name}_mask.png"
        np.save(mask_path, mask.astype(bool))
        save_mask_png(mask_png_path, mask)
        updated = dict(view)
        updated["mask"] = str(mask_path)
        updated["mask_png"] = str(mask_png_path)
        updated["mask_pixels"] = int(mask.sum())
        masked_views.append(updated)
        mask_paths.append(str(mask_path))
        mask_png_paths.append(str(mask_png_path))

    masked_manifest = dict(manifest)
    masked_manifest["schema"] = "gs_cleaner.semantic_mask_manifest.v1"
    masked_manifest["mask_generator"] = "mock"
    masked_manifest["mask_mode"] = mask_mode
    masked_manifest["dilation"] = int(dilation)
    masked_manifest["bbox_padding"] = int(bbox_padding)
    masked_manifest["views"] = masked_views
    mask_manifest_path = fusion_dir / "semantic_mask_manifest.json"
    write_view_manifest(mask_manifest_path, masked_manifest)
    return MockMaskManifestResult(
        mask_manifest_path=str(mask_manifest_path),
        mask_paths=mask_paths,
        mask_png_paths=mask_png_paths,
        views=len(mask_paths),
        mask_mode=mask_mode,
    )
