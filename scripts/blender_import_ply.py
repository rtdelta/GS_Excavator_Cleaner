"""Run inside Blender to import a PLY file and save a normalized blend file.

Usage:
  blender --background --python scripts/blender_import_ply.py -- \
    --input path/to/Mesh_fs2.ply \
    --out path/to/Mesh_fs2_imported.blend \
    --object Mesh_fs2 \
    --summary runs/job/input/input_summary.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--object", default="Imported_PLY_Mesh")
    parser.add_argument("--summary", default="")
    parser.add_argument("--clear-scene", action="store_true")
    return parser.parse_args(argv)


def import_ply(path: str) -> list[bpy.types.Object]:
    before = set(bpy.data.objects)
    if hasattr(bpy.ops.wm, "ply_import"):
        bpy.ops.wm.ply_import(filepath=path)
    elif hasattr(bpy.ops.import_mesh, "ply"):
        bpy.ops.import_mesh.ply(filepath=path)
    else:
        raise RuntimeError("This Blender build does not expose a PLY import operator")
    return [obj for obj in bpy.data.objects if obj not in before]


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
        }
        for attr in mesh.color_attributes
    ]


def write_summary(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.out)
    summary_path = Path(args.summary) if args.summary else output_path.with_name("input_summary.json")
    if not input_path.exists():
        raise FileNotFoundError(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if args.clear_scene:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete()

    imported = import_ply(str(input_path))
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if not meshes:
        meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"No mesh object was imported from {input_path}")

    obj = meshes[0]
    obj.name = args.object
    obj.data.name = f"{args.object}_Mesh"
    obj.hide_viewport = False
    obj.hide_render = False
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    mesh = obj.data
    face_count = triangle_face_count(mesh)
    color_attrs = color_attribute_summary(mesh)
    pipeline_kind = "mesh" if face_count > 0 else "point_cloud"
    summary = {
        "schema": "gs_cleaner.input_summary.v1",
        "source_type": "ply",
        "source_path": str(input_path),
        "normalized_blend": str(output_path),
        "object_name": obj.name,
        "mesh_name": mesh.name,
        "vertex_count": len(mesh.vertices),
        "polygon_count": len(mesh.polygons),
        "face_count": face_count,
        "has_faces": face_count > 0,
        "color_attributes": color_attrs,
        "has_vertex_color": bool(color_attrs),
        "pipeline_kind": pipeline_kind,
        "supported": pipeline_kind == "mesh",
        "unsupported_reason": ""
        if pipeline_kind == "mesh"
        else "Point-only PLY is not supported by the current face-id mesh pipeline.",
    }

    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    write_summary(summary_path, summary)
    print(
        f"Imported {input_path} as {obj.name}: "
        f"{summary['vertex_count']} vertices, {summary['face_count']} triangle faces. "
        f"pipeline_kind={pipeline_kind}. "
        f"Saved to {output_path}"
    )
    print(f"Input summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
