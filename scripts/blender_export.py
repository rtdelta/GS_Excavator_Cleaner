"""Run inside Blender to export mesh face features.

Usage:
  blender --background input.blend --python scripts/blender_export.py -- \
    --object MaAnShan_original_noisy_backup --out runs/job/mesh_features.npz
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--object", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--color-attribute", default="Col")
    return parser.parse_args(argv)


def get_triangle_faces(mesh: bpy.types.Mesh) -> tuple[np.ndarray, np.ndarray]:
    loop_total = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_total", loop_total)
    if len(loop_total) and np.all(loop_total == 3):
        loop_vi = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loop_vi)
        faces = loop_vi.reshape((len(mesh.polygons), 3)).astype(np.int32)
        polygon_index = np.arange(len(mesh.polygons), dtype=np.int32)
        return faces, polygon_index

    mesh.calc_loop_triangles()
    faces = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    poly_idx = np.empty(len(mesh.loop_triangles), dtype=np.int32)
    for i, tri in enumerate(mesh.loop_triangles):
        faces[i * 3 : i * 3 + 3] = tri.vertices
        poly_idx[i] = tri.polygon_index
    return faces.reshape((-1, 3)), poly_idx


def get_face_colors(mesh: bpy.types.Mesh, faces: np.ndarray, color_name: str) -> np.ndarray | None:
    attr = mesh.color_attributes.get(color_name)
    if attr is None:
        return None

    if attr.domain == "POINT":
        color_data = np.empty(len(attr.data) * 4, dtype=np.float32)
        attr.data.foreach_get("color", color_data)
        vertex_colors = color_data.reshape((-1, 4))
        return vertex_colors[faces, :3].mean(axis=1).astype(np.float32)

    if attr.domain == "CORNER":
        # Map polygon loops to averaged color. This is less exact for triangulated n-gons,
        # but sufficient for feature extraction and diagnostics.
        color_data = np.empty(len(attr.data) * 4, dtype=np.float32)
        attr.data.foreach_get("color", color_data)
        loop_colors = color_data.reshape((-1, 4))
        out = np.zeros((len(faces), 3), dtype=np.float32)
        loop_starts = np.empty(len(mesh.polygons), dtype=np.int32)
        loop_totals = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("loop_start", loop_starts)
        mesh.polygons.foreach_get("loop_total", loop_totals)
        # Use polygon index from calc_loop_triangles when needed.
        mesh.calc_loop_triangles()
        if len(mesh.loop_triangles) == len(faces):
            for i, tri in enumerate(mesh.loop_triangles):
                out[i] = loop_colors[list(tri.loops), :3].mean(axis=0)
        else:
            for i in range(len(faces)):
                # Fallback for simple triangle meshes.
                out[i] = loop_colors[i * 3 : i * 3 + 3, :3].mean(axis=0)
        return out

    return None


def main() -> int:
    args = parse_args()
    obj = bpy.data.objects.get(args.object)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Mesh object not found: {args.object}")
    mesh = obj.data

    coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", coords)
    vertices = coords.reshape((-1, 3))
    faces, face_index = get_triangle_faces(mesh)
    tri = vertices[faces]
    centers = tri.mean(axis=1).astype(np.float32)
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    doubled_area = np.linalg.norm(normals, axis=1)
    areas = (doubled_area * 0.5).astype(np.float32)
    normals = (normals / np.maximum(doubled_area, 1e-12)[:, None]).astype(np.float32)
    colors = get_face_colors(mesh, faces, args.color_attribute)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "vertices": vertices.astype(np.float32),
        "faces": faces.astype(np.int32),
        "centers": centers,
        "areas": areas,
        "normals": normals,
        "face_index": face_index.astype(np.int32),
    }
    if colors is not None:
        payload["colors"] = colors.astype(np.float32)
    np.savez_compressed(out_path, **payload)
    print(f"Exported {len(faces)} triangle faces from {obj.name} to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

