"""Run inside Blender to render multi-view face-id/depth buffers by ray casting.

Usage:
  blender --background input.blend --python scripts/blender_render_views.py -- \
    --object MaAnShan_original_noisy_backup \
    --manifest runs/job/view_manifest.json \
    --features runs/job/mesh_features.npz \
    --out runs/job/renders \
    --manifest-out runs/job/render_manifest.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--object", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--features", default=None)
    parser.add_argument("--face-mask", default=None)
    parser.add_argument("--manifest-out", default=None)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--clip-distance", type=float, default=1.0e6)
    parser.add_argument("--save-preview", action="store_true", default=True)
    parser.add_argument("--no-preview", action="store_false", dest="save_preview")
    return parser.parse_args(argv)


def normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm < 1.0e-8:
        return np.zeros_like(vec, dtype=np.float32)
    return (vec / norm).astype(np.float32)


def camera_basis(view: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    position = np.asarray(view["position"], dtype=np.float32)
    target = np.asarray(view["target"], dtype=np.float32)
    up_hint = np.asarray(view.get("up", [0.0, 0.0, 1.0]), dtype=np.float32)
    forward = normalize(target - position)
    right = normalize(np.cross(forward, up_hint))
    if float(np.linalg.norm(right)) < 1.0e-8:
        right = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    up = normalize(np.cross(right, forward))
    return right, up, forward


def load_polygon_to_feature_face(features_path: str | None, polygon_count: int) -> np.ndarray:
    if not features_path:
        return np.arange(polygon_count, dtype=np.int32)

    data = np.load(features_path)
    if "face_index" not in data.files:
        return np.arange(polygon_count, dtype=np.int32)

    face_index = data["face_index"].astype(np.int64)
    size = max(polygon_count, int(face_index.max()) + 1 if len(face_index) else polygon_count)
    mapping = np.full(size, -1, dtype=np.int32)
    for feature_face_id, polygon_id in enumerate(face_index):
        if 0 <= polygon_id < size and mapping[polygon_id] < 0:
            mapping[polygon_id] = feature_face_id
    return mapping


def load_feature_colors(features_path: str | None) -> np.ndarray | None:
    if not features_path:
        return None
    data = np.load(features_path)
    if "colors" not in data.files:
        return None
    return np.clip(data["colors"].astype(np.float32), 0.0, 1.0)


def load_face_mask(mask_path: str | None, face_count: int) -> np.ndarray | None:
    if not mask_path:
        return None
    data = np.load(mask_path)
    if "mask" in data.files:
        mask = data["mask"].astype(bool)
    elif "face_indices" in data.files:
        mask = np.zeros(face_count, dtype=bool)
        mask[data["face_indices"].astype(np.int64)] = True
    else:
        raise RuntimeError(f"Face mask lacks 'mask' or 'face_indices': {mask_path}")
    if len(mask) != face_count:
        raise RuntimeError(f"Face mask length {len(mask)} does not match {face_count}")
    return mask


def build_bvh_backend(
    obj: bpy.types.Object,
    eval_obj: bpy.types.Object,
    depsgraph: bpy.types.Depsgraph,
    features_path: str | None,
    face_mask_path: str | None = None,
) -> tuple[BVHTree, np.ndarray]:
    if features_path:
        data = np.load(features_path)
        vertices = data["vertices"].astype(np.float32)
        faces = data["faces"].astype(np.int32)
        source_face_ids = np.arange(len(faces), dtype=np.int32)
        face_mask = load_face_mask(face_mask_path, len(faces))
        if face_mask is not None:
            source_face_ids = source_face_ids[face_mask]
            faces = faces[face_mask]
            if len(faces) == 0:
                raise RuntimeError(f"Face mask selected zero faces: {face_mask_path}")
        print(
            f"Building BVH tree from features: {len(vertices)} vertices, {len(faces)} faces",
            flush=True,
        )
        bvh = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
        mapping = source_face_ids.astype(np.int32)
        return bvh, mapping

    try:
        print("Building BVH tree from Blender object...", flush=True)
        bvh = BVHTree.FromObject(eval_obj, depsgraph)
        mapping = load_polygon_to_feature_face(features_path, len(eval_obj.data.polygons))
        return bvh, mapping
    except Exception as exc:
        print(f"Object BVH unavailable, falling back to mesh_features.npz: {exc}", flush=True)

    raise RuntimeError(f"Cannot build BVH for object without --features: {obj.name}")


def save_png_from_rgb(path: str | Path, rgb: np.ndarray) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    abs_path = path.resolve()
    height, width = rgb.shape[:2]
    image = bpy.data.images.new(path.stem, width=width, height=height, alpha=True)
    rgba = np.ones((height, width, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb.astype(np.float32) / 255.0, 0.0, 1.0)
    image.pixels.foreach_set(rgba.reshape(-1))
    image.filepath_raw = str(abs_path)
    image.file_format = "PNG"
    image.save_render(filepath=str(abs_path))
    bpy.data.images.remove(image)


def depth_to_rgb(depth: np.ndarray) -> np.ndarray:
    finite = np.isfinite(depth)
    if not finite.any():
        return np.zeros((*depth.shape, 3), dtype=np.uint8)
    lo = float(np.percentile(depth[finite], 2))
    hi = float(np.percentile(depth[finite], 98))
    norm = np.clip((depth - lo) / max(hi - lo, 1.0e-6), 0.0, 1.0)
    gray = ((1.0 - norm) * 255.0).astype(np.uint8)
    gray[~finite] = 0
    return np.repeat(gray[:, :, None], 3, axis=2)


def render_view(
    bvh: BVHTree,
    view: dict,
    resolution: int,
    polygon_to_feature_face: np.ndarray,
    feature_colors: np.ndarray | None,
    clip_distance: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    position = np.asarray(view["position"], dtype=np.float32)
    right, up, forward = camera_basis(view)
    tan_half = math.tan(math.radians(float(view.get("fov_degrees", 45.0))) * 0.5)

    face_id = np.full((resolution, resolution), -1, dtype=np.int32)
    depth = np.full((resolution, resolution), np.inf, dtype=np.float32)
    normal = np.zeros((resolution, resolution, 3), dtype=np.float32)
    rgb = np.full((resolution, resolution, 3), 255, dtype=np.uint8)

    origin_vec = Vector((float(position[0]), float(position[1]), float(position[2])))
    for y in range(resolution):
        ndc_y = (0.5 - (y + 0.5) / resolution) * 2.0
        for x in range(resolution):
            ndc_x = ((x + 0.5) / resolution - 0.5) * 2.0
            direction_np = normalize(forward + right * ndc_x * tan_half + up * ndc_y * tan_half)
            if float(np.linalg.norm(direction_np)) < 1.0e-8:
                continue
            direction = Vector(
                (float(direction_np[0]), float(direction_np[1]), float(direction_np[2]))
            )
            location, hit_normal, polygon_id, hit_depth = bvh.ray_cast(
                origin_vec,
                direction,
                clip_distance,
            )
            if location is None or polygon_id is None:
                continue
            if polygon_id < 0 or polygon_id >= len(polygon_to_feature_face):
                continue
            feature_face_id = int(polygon_to_feature_face[polygon_id])
            if feature_face_id < 0:
                continue
            face_id[y, x] = feature_face_id
            depth[y, x] = float(hit_depth)
            normal[y, x] = [hit_normal.x, hit_normal.y, hit_normal.z]
            if feature_colors is not None and feature_face_id < len(feature_colors):
                rgb[y, x] = (feature_colors[feature_face_id] * 255.0).astype(np.uint8)
            else:
                n = np.asarray([hit_normal.x, hit_normal.y, hit_normal.z], dtype=np.float32)
                rgb[y, x] = ((np.clip(n * 0.5 + 0.5, 0.0, 1.0)) * 255.0).astype(np.uint8)

    return face_id, depth, normal, rgb


def main() -> int:
    args = parse_args()
    obj = bpy.data.objects.get(args.object)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Mesh object not found: {args.object}")
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)

    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    views = list(manifest.get("views", []))
    if args.limit > 0:
        views = views[args.start : args.start + args.limit]
    else:
        views = views[args.start :]
    if not views:
        raise RuntimeError("View manifest contains no views to render")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    resolution = int(manifest.get("resolution", 512))
    feature_colors = load_feature_colors(args.features)
    bvh, polygon_to_feature_face = build_bvh_backend(
        obj,
        eval_obj,
        depsgraph,
        args.features,
        args.face_mask,
    )
    if bvh is None:
        raise RuntimeError(f"Cannot build BVH for object: {obj.name}")

    rendered_views = []
    for view in views:
        name = str(view["name"])
        print(f"Rendering {name} at {resolution}x{resolution}", flush=True)
        face_id, depth, normal, rgb = render_view(
            bvh,
            view,
            resolution=resolution,
            polygon_to_feature_face=polygon_to_feature_face,
            feature_colors=feature_colors,
            clip_distance=args.clip_distance,
        )
        face_id_path = out_dir / f"{name}_face_id.npy"
        depth_path = out_dir / f"{name}_depth.npy"
        normal_path = out_dir / f"{name}_normal.npy"
        rgb_path = out_dir / f"{name}_rgb.png"
        depth_png_path = out_dir / f"{name}_depth.png"
        np.save(face_id_path, face_id)
        np.save(depth_path, depth)
        np.save(normal_path, normal)
        if args.save_preview:
            save_png_from_rgb(rgb_path, rgb)
            save_png_from_rgb(depth_png_path, depth_to_rgb(depth))
        rendered = dict(view)
        rendered.update(
            {
                "face_id": str(face_id_path),
                "depth": str(depth_path),
                "normal": str(normal_path),
                "rgb": str(rgb_path),
                "depth_png": str(depth_png_path),
                "visible_pixels": int((face_id >= 0).sum()),
            }
        )
        rendered_views.append(rendered)

    render_manifest = dict(manifest)
    render_manifest["schema"] = "gs_cleaner.render_manifest.v1"
    render_manifest["renderer"] = "blender_object_ray_cast"
    render_manifest["object"] = obj.name
    render_manifest["face_mask"] = str(args.face_mask) if args.face_mask else None
    render_manifest["views"] = rendered_views
    output_manifest = Path(args.manifest_out) if args.manifest_out else out_dir / "render_manifest.json"
    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    output_manifest.write_text(json.dumps(render_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Rendered {len(rendered_views)} views to {out_dir}")
    print(f"Render manifest: {output_manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
