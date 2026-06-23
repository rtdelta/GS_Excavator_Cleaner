"""Run inside Blender to import a PLY mesh and save a blend file.

Usage:
  blender --background --python scripts/blender_import_ply.py -- \
    --input path/to/Mesh_fs2.ply \
    --out path/to/Mesh_fs2_imported.blend \
    --object Mesh_fs2
"""

from __future__ import annotations

import argparse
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


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.out)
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

    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    print(
        f"Imported {input_path} as {obj.name}: "
        f"{len(obj.data.vertices)} vertices, {len(obj.data.polygons)} faces. "
        f"Saved to {output_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
