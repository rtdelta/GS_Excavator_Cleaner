"""Run inside Blender to inspect a rebuilt clean output blend.

Usage:
  blender --background runs/job/output_clean.blend --python scripts/blender_inspect_output.py -- \
    --object Excavator_Clean_Complete_CleanPointCloud \
    --expected-mask runs/job/masks/best_mask.npz \
    --out runs/job/reports/output_summary.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import mathutils
import numpy as np


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--object", default="Excavator_Clean_Complete_CleanPointCloud")
    parser.add_argument("--expected-mask", default="")
    parser.add_argument("--out", required=True)
    return parser.parse_args(argv)


def triangle_face_count(mesh: bpy.types.Mesh) -> int:
    loop_total = [poly.loop_total for poly in mesh.polygons]
    if loop_total and all(count == 3 for count in loop_total):
        return len(mesh.polygons)
    mesh.calc_loop_triangles()
    return len(mesh.loop_triangles)


def color_attribute_summary(mesh: bpy.types.Mesh) -> list[dict[str, str]]:
    return [
        {
            "name": attr.name,
            "domain": str(attr.domain),
            "data_type": str(attr.data_type),
            "count": len(attr.data),
        }
        for attr in mesh.color_attributes
    ]


def selected_faces_from_mask(path: str) -> int | None:
    if not path:
        return None
    mask_path = Path(path)
    if not mask_path.exists():
        return None
    data = np.load(mask_path)
    if "mask" in data.files:
        return int(data["mask"].astype(bool).sum())
    if "face_indices" in data.files:
        return int(len(data["face_indices"]))
    return None


def object_bbox_volume(obj: bpy.types.Object) -> float:
    if not obj.bound_box:
        return 0.0
    coords = np.array([obj.matrix_world @ mathutils.Vector(corner) for corner in obj.bound_box], dtype=np.float64)
    dims = coords.max(axis=0) - coords.min(axis=0)
    return float(np.prod(np.maximum(dims, 0.0)))


def find_clean_object(name: str) -> bpy.types.Object | None:
    obj = bpy.data.objects.get(name)
    if obj and obj.type == "MESH":
        return obj
    candidates = [
        item
        for item in bpy.data.objects
        if item.type == "MESH" and item.get("cleanup_method") == "gs_cleaner_v01_single_instance"
    ]
    if candidates:
        return max(candidates, key=lambda item: len(item.data.polygons))
    visible_meshes = [item for item in bpy.context.scene.objects if item.type == "MESH" and item.visible_get()]
    if visible_meshes:
        return max(visible_meshes, key=lambda item: len(item.data.polygons))
    return None


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    args = parse_args()
    clean_obj = find_clean_object(args.object)
    mesh_objects = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    visible_mesh_objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.visible_get()]
    expected_faces = selected_faces_from_mask(args.expected_mask)

    clean_payload = None
    hard_failures: list[str] = []
    warnings: list[str] = []
    if clean_obj is None:
        hard_failures.append("clean_object_missing")
    else:
        mesh = clean_obj.data
        face_count = triangle_face_count(mesh)
        color_attrs = color_attribute_summary(mesh)
        face_delta = None if expected_faces is None else int(face_count - expected_faces)
        face_match = expected_faces is not None and abs(face_delta or 0) == 0
        if expected_faces is not None and not face_match:
            hard_failures.append("face_count_mismatch")
        if not clean_obj.visible_get():
            hard_failures.append("clean_object_hidden")
        if not color_attrs:
            warnings.append("missing_vertex_color")
        clean_payload = {
            "object_name": clean_obj.name,
            "mesh_name": mesh.name,
            "visible": bool(clean_obj.visible_get()),
            "selected": bool(clean_obj.select_get()),
            "vertex_count": len(mesh.vertices),
            "polygon_count": len(mesh.polygons),
            "face_count": face_count,
            "expected_selected_faces": expected_faces,
            "face_count_delta": face_delta,
            "face_count_matches_mask": face_match,
            "color_attributes": color_attrs,
            "has_vertex_color": bool(color_attrs),
            "bbox_volume": object_bbox_volume(clean_obj),
            "source_object": clean_obj.get("source_object", ""),
            "cleanup_method": clean_obj.get("cleanup_method", ""),
            "has_part_segmentation": bool(clean_obj.get("has_part_segmentation", False)),
            "has_rig": bool(clean_obj.get("has_rig", False)),
            "vertex_color_preserved_as_data": clean_obj.get("vertex_color_preserved_as_data", ""),
        }

    source_name = clean_payload.get("source_object") if clean_payload else ""
    source_obj = bpy.data.objects.get(source_name) if source_name else None
    if source_obj and (not source_obj.hide_viewport or not source_obj.hide_render):
        warnings.append("source_object_not_fully_hidden")

    payload = {
        "schema": "gs_cleaner.output_summary.v1",
        "blend_path": bpy.data.filepath,
        "requested_object": args.object,
        "expected_mask": args.expected_mask,
        "status": "failed" if hard_failures else "accepted",
        "clean_object": clean_payload,
        "mesh_object_count": len(mesh_objects),
        "visible_mesh_object_count": len(visible_mesh_objects),
        "visible_mesh_objects": [obj.name for obj in visible_mesh_objects],
        "source_object": {
            "name": source_obj.name if source_obj else "",
            "exists": source_obj is not None,
            "hide_viewport": bool(source_obj.hide_viewport) if source_obj else None,
            "hide_render": bool(source_obj.hide_render) if source_obj else None,
            "visible": bool(source_obj.visible_get()) if source_obj else None,
        },
        "hard_failures": hard_failures,
        "warnings": warnings,
    }
    write_json(Path(args.out), payload)
    print(
        f"Output summary: status={payload['status']} "
        f"object={clean_payload['object_name'] if clean_payload else '<missing>'} "
        f"faces={clean_payload['face_count'] if clean_payload else 0}"
    )
    return 0 if not hard_failures else 2


if __name__ == "__main__":
    raise SystemExit(main())
