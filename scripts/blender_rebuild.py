"""Run inside Blender to rebuild a single clean mesh from a face mask.

Usage:
  blender --background input.blend --python scripts/blender_rebuild.py -- \
    --object MaAnShan_original_noisy_backup --mask runs/job/masks/best_mask.npz \
    --out runs/job/output_clean.blend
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
    parser.add_argument("--mask", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--name", default="Excavator_Clean_Complete_CleanPointCloud")
    parser.add_argument("--collection", default="Excavator_Clean_Complete")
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


def load_mask(path: str | Path, face_count: int) -> np.ndarray:
    data = np.load(path)
    if "mask" in data.files:
        mask = data["mask"].astype(bool)
        if len(mask) != face_count:
            raise RuntimeError(f"Mask length {len(mask)} does not match face count {face_count}")
        return mask
    if "face_indices" in data.files:
        mask = np.zeros(face_count, dtype=bool)
        mask[data["face_indices"].astype(np.int64)] = True
        return mask
    raise RuntimeError(f"Mask file lacks 'mask' or 'face_indices': {path}")


def make_neutral_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("Clean_Complete_Neutral_Material")
    mat.diffuse_color = (0.72, 0.72, 0.70, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.72, 0.72, 0.70, 1.0)
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = 0.82
    return mat


def main() -> int:
    args = parse_args()
    src = bpy.data.objects.get(args.object)
    if src is None or src.type != "MESH":
        raise RuntimeError(f"Mesh object not found: {args.object}")
    src_mesh = src.data
    faces, _ = get_triangle_faces(src_mesh)
    mask = load_mask(args.mask, len(faces))
    selected_ids = np.nonzero(mask)[0]
    if len(selected_ids) == 0:
        raise RuntimeError("Mask selected zero faces")

    coords = np.empty(len(src_mesh.vertices) * 3, dtype=np.float32)
    src_mesh.vertices.foreach_get("co", coords)
    vertices = coords.reshape((-1, 3))
    selected_faces = faces[selected_ids]
    unique_vertices, inverse = np.unique(selected_faces.reshape(-1), return_inverse=True)
    new_vertices = vertices[unique_vertices].astype(np.float32)
    new_faces = inverse.astype(np.int32)

    for cname in ["Excavator_Clean_Complete", "Excavator_Auto_Clean_Segmented"]:
        old = bpy.data.collections.get(cname)
        if old:
            for obj in list(old.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(old)

    coll = bpy.data.collections.new(args.collection)
    bpy.context.scene.collection.children.link(coll)

    mesh = bpy.data.meshes.new(args.name + "_Mesh")
    mesh.vertices.add(len(new_vertices))
    mesh.vertices.foreach_set("co", new_vertices.reshape(-1))
    nfaces = len(selected_ids)
    nloops = nfaces * 3
    mesh.loops.add(nloops)
    mesh.polygons.add(nfaces)
    mesh.loops.foreach_set("vertex_index", new_faces)
    mesh.polygons.foreach_set("loop_start", np.arange(0, nloops, 3, dtype=np.int32))
    mesh.polygons.foreach_set("loop_total", np.full(nfaces, 3, dtype=np.int32))

    attr = src_mesh.color_attributes.get(args.color_attribute)
    if attr is not None and attr.domain == "POINT":
        src_colors = np.empty(len(attr.data) * 4, dtype=np.float32)
        attr.data.foreach_get("color", src_colors)
        src_colors = src_colors.reshape((-1, 4))
        dst_attr = mesh.color_attributes.new(name=args.color_attribute, type="FLOAT_COLOR", domain="POINT")
        dst_attr.data.foreach_set("color", src_colors[unique_vertices].astype(np.float32).reshape(-1))

    mesh.materials.append(make_neutral_material())
    mesh.update(calc_edges=False)
    obj = bpy.data.objects.new(args.name, mesh)
    obj["source_object"] = src.name
    obj["cleanup_method"] = "gs_cleaner_v01_single_instance"
    obj["has_part_segmentation"] = False
    obj["has_rig"] = False
    obj["vertex_color_preserved_as_data"] = args.color_attribute if attr else ""
    obj["material_uses_vertex_color"] = False
    coll.objects.link(obj)

    src.hide_viewport = True
    src.hide_render = True
    for item in bpy.context.scene.objects:
        item.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.out)))
    print(f"Saved clean single mesh with {nfaces} faces to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
