from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from gs_cleaner.config import CleanerConfig, config_to_dict
from gs_cleaner.diagnostics.plots import plot_mask_projection
from gs_cleaner.geometry.face_features import load_features
from gs_cleaner.quality.strategy_selector import choose_best, run_strategies
from gs_cleaner.runtime import StageTimer, detect_device, ensure_run_dirs, write_json


def save_mask(path: str | Path, mask: np.ndarray, face_index: np.ndarray | None = None) -> None:
    payload: dict[str, Any] = {"mask": mask.astype(bool)}
    if face_index is not None:
        payload["face_index"] = face_index.astype(np.int32)
    np.savez_compressed(path, **payload)


def run_features_pipeline(
    features_path: str | Path,
    cfg: CleanerConfig,
    out_dir: str | Path,
    face_prob_path: str | Path | None = None,
) -> dict[str, Any]:
    dirs = ensure_run_dirs(out_dir)
    timer = StageTimer()
    device_info = detect_device(cfg.performance.device)

    timer.start("load_features")
    features = load_features(features_path)
    timer.stop("load_features")

    face_prob = None
    if face_prob_path:
        data = np.load(face_prob_path)
        face_prob = data["face_prob"].astype(np.float32)
        if len(face_prob) != features.face_count:
            raise ValueError(
                "face_prob length does not match feature face count: "
                f"{len(face_prob)} != {features.face_count}"
            )

    timer.start("geometry_strategies")
    results = run_strategies(features, cfg, face_prob=face_prob)
    best = choose_best(results, cfg)
    timer.stop("geometry_strategies")

    timer.start("write_outputs")
    metrics = []
    for result in results:
        mask_path = dirs["masks"] / f"{result.name}_mask.npz"
        save_mask(mask_path, result.mask, features.face_index)
        metrics.append(result.metrics.to_dict())
    best_path = dirs["masks"] / "best_mask.npz"
    save_mask(best_path, best.mask, features.face_index)
    diag = plot_mask_projection(features, best.mask, dirs["diagnostics"], "best_clean_instance")
    timer.stop("write_outputs")

    report = {
        "config": config_to_dict(cfg),
        "device": device_info,
        "input_features": str(features_path),
        "input_faces": features.face_count,
        "input_vertices": features.vertex_count,
        "best_strategy": best.name,
        "quality_gate": {
            "accepted": best.metrics.accepted,
            "warnings": best.metrics.warnings,
            "selected_faces": best.metrics.selected_faces,
            "selected_ratio": best.metrics.selected_ratio,
            "main_component_ratio": best.metrics.main_component_ratio,
            "bbox_input_volume_ratio": best.metrics.bbox_input_volume_ratio,
            "faces_per_occupied_voxel": best.metrics.faces_per_occupied_voxel,
            "bbox_occupancy_ratio": best.metrics.bbox_occupancy_ratio,
        },
        "strategies": metrics,
        "diagnostics": diag,
        "timing": timer.timing,
        "best_mask": str(best_path),
    }
    write_json(dirs["reports"] / "run_report.json", report)
    return report


def find_blender_executable(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    candidate = shutil.which("blender")
    if candidate:
        return candidate
    raise FileNotFoundError("Cannot find blender executable. Pass --blender explicitly.")


def run_blend_pipeline(
    input_blend: str | Path,
    object_name: str,
    cfg: CleanerConfig,
    out_dir: str | Path,
    blender: str | None = None,
    output_blend: str | Path | None = None,
) -> dict[str, Any]:
    dirs = ensure_run_dirs(out_dir)
    blender_exe = find_blender_executable(blender)
    root = Path(__file__).resolve().parents[2]
    export_script = root / "scripts" / "blender_export.py"
    rebuild_script = root / "scripts" / "blender_rebuild.py"
    features_path = dirs["root"] / "mesh_features.npz"
    output_blend_path = Path(output_blend) if output_blend else dirs["root"] / "output_clean.blend"

    subprocess.run(
        [
            blender_exe,
            "--background",
            str(input_blend),
            "--python",
            str(export_script),
            "--",
            "--object",
            object_name,
            "--out",
            str(features_path),
        ],
        check=True,
    )
    report = run_features_pipeline(features_path, cfg, out_dir)
    best_mask = report["best_mask"]
    subprocess.run(
        [
            blender_exe,
            "--background",
            str(input_blend),
            "--python",
            str(rebuild_script),
            "--",
            "--object",
            object_name,
            "--mask",
            str(best_mask),
            "--out",
            str(output_blend_path),
        ],
        check=True,
    )
    report["output_blend"] = str(output_blend_path)
    write_json(Path(out_dir) / "reports" / "run_report.json", report)
    return report


def print_report_summary(report: dict[str, Any]) -> None:
    summary = {
        "best_strategy": report.get("best_strategy"),
        "input_faces": report.get("input_faces"),
        "best_mask": report.get("best_mask"),
        "output_blend": report.get("output_blend"),
        "device": report.get("device"),
        "torch": report.get("torch"),
        "transformers": report.get("transformers"),
        "cuda_available": report.get("cuda_available"),
        "errors": report.get("errors"),
        "face_prob": report.get("face_prob"),
        "face_prob_summary": report.get("face_prob_summary"),
        "metadata": report.get("metadata"),
        "view_manifest": report.get("view_manifest"),
        "mask_manifest": report.get("mask_manifest"),
        "semantic_diagnostics": report.get("semantic_diagnostics"),
        "visibility_probe": report.get("visibility_probe"),
        "recommended_render_scope": report.get("recommended_render_scope"),
        "confidence": report.get("confidence"),
        "occlusion_ratio": report.get("occlusion_ratio"),
        "bbox_source": report.get("bbox_source"),
        "backend": report.get("backend"),
        "failed_views": report.get("failed_views"),
        "zero_mask_views": report.get("zero_mask_views"),
        "overlays": report.get("overlays"),
        "views": report.get("views"),
        "resolution": report.get("resolution"),
        "mask_mode": report.get("mask_mode"),
        "timing": report.get("timing"),
    }
    print(summary, file=sys.stderr)
