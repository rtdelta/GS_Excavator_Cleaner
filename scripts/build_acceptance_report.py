"""Build acceptance metrics and visual summary for an auto-clean run.

Usage:
  python scripts/build_acceptance_report.py --run-dir runs/job
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True, help="Run directory produced by run_auto_clean.ps1")
    parser.add_argument(
        "--out",
        default=None,
        help="Optional acceptance_summary.json path. Defaults to reports/acceptance_summary.json",
    )
    parser.add_argument(
        "--contact-sheet",
        default=None,
        help="Optional contact sheet path. Defaults to diagnostics/acceptance/semantic_overlay_contact_sheet.png",
    )
    return parser.parse_args()


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def add_issue(issues: list[dict[str, Any]], code: str, message: str, severity: str) -> None:
    issues.append({"code": code, "message": message, "severity": severity})


def score_range(value: float | None, good_min: float, good_max: float, hard_min: float, hard_max: float) -> float:
    if value is None or not math.isfinite(float(value)):
        return 0.0
    value = float(value)
    if good_min <= value <= good_max:
        return 1.0
    if value < good_min:
        if value <= hard_min:
            return 0.0
        return clamp01((value - hard_min) / max(good_min - hard_min, 1e-9))
    if value >= hard_max:
        return 0.0
    return clamp01((hard_max - value) / max(hard_max - good_max, 1e-9))


def score_minimum(value: float | None, good: float, hard: float) -> float:
    if value is None or not math.isfinite(float(value)):
        return 0.0
    value = float(value)
    if value >= good:
        return 1.0
    if value <= hard:
        return 0.0
    return clamp01((value - hard) / max(good - hard, 1e-9))


def score_maximum(value: float | None, good: float, hard: float) -> float:
    if value is None or not math.isfinite(float(value)):
        return 0.0
    value = float(value)
    if value <= good:
        return 1.0
    if value >= hard:
        return 0.0
    return clamp01((hard - value) / max(hard - good, 1e-9))


def get_quality(report: dict[str, Any] | None) -> dict[str, Any]:
    if not report:
        return {}
    return report.get("quality_gate") or {}


def score_artifacts(run_dir: Path, reports: dict[str, dict[str, Any] | None]) -> dict[str, Any]:
    auto_report = reports["auto"]
    final_report = reports["final"]
    semantic_manifest = reports["semantic_manifest"]
    semantic_diagnostics = reports.get("semantic_diagnostics")
    face_prob_summary = reports["face_prob_summary"]
    visibility_probe = reports["visibility_probe"]

    final_stage = ((auto_report or {}).get("stages") or {}).get("final", {})
    semantic_manifest_path = final_stage.get("mask_manifest") or run_dir / "fusion" / "semantic_mask_manifest.json"
    visibility_probe_path = final_stage.get("visibility_probe") or run_dir / "visibility_probe" / "visibility_probe.json"

    checks = {
        "auto_clean_report": run_dir / "reports" / "auto_clean_report.json",
        "run_report": run_dir / "reports" / "run_report.json",
        "coarse_run_report": run_dir / "coarse" / "reports" / "run_report.json",
        "output_summary": run_dir / "reports" / "output_summary.json",
        "final_best_mask": Path(auto_report.get("final_best_mask", "")) if auto_report else run_dir / "masks" / "best_mask.npz",
        "coarse_best_mask": run_dir / "coarse" / "masks" / "best_mask.npz",
        "semantic_mask_manifest": Path(semantic_manifest_path),
        "semantic_diagnostics": run_dir / "fusion" / "semantic_diagnostics.json",
        "face_prob_summary": run_dir / "fusion" / "face_prob_summary.json",
        "visibility_probe": Path(visibility_probe_path),
    }
    exists = {name: path.exists() for name, path in checks.items()}
    missing = [name for name, ok in exists.items() if not ok]

    required = [
        "auto_clean_report",
        "run_report",
        "coarse_run_report",
        "final_best_mask",
        "coarse_best_mask",
    ]
    score = sum(1 for name, ok in exists.items() if ok) / max(len(exists), 1)
    hard_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for name in required:
        if not exists[name]:
            add_issue(hard_failures, f"missing_{name}", f"Missing required artifact: {name}", "failed")

    output_blend = (auto_report or {}).get("final_output_blend") or (final_report or {}).get("output_blend")
    output_required = bool(output_blend)
    output_exists = bool(output_blend and Path(output_blend).exists())
    if output_required and not output_exists:
        add_issue(hard_failures, "missing_output_blend", "output_clean.blend was requested but not found", "failed")
    elif not output_required:
        add_issue(warnings, "output_blend_skipped", "output_clean.blend was not requested or was skipped", "warning")
        missing = [name for name in missing if name != "output_summary"]
        exists["output_summary"] = False

    if semantic_manifest is None:
        add_issue(warnings, "missing_semantic_manifest", "Semantic mask manifest is missing", "warning")
    if semantic_diagnostics is None:
        add_issue(warnings, "missing_semantic_diagnostics", "semantic_diagnostics.json is missing", "warning")
    if face_prob_summary is None:
        add_issue(warnings, "missing_face_prob_summary", "face_prob_summary.json is missing", "warning")
    if visibility_probe is None:
        add_issue(warnings, "missing_visibility_probe", "visibility_probe.json is missing", "warning")

    return {
        "score": round(clamp01(score), 6),
        "exists": exists,
        "missing_artifacts": missing,
        "output_blend_required": output_required,
        "output_blend_exists": output_exists,
        "hard_failures": hard_failures,
        "warnings": warnings,
    }


def score_geometry(final_report: dict[str, Any] | None) -> dict[str, Any]:
    q = get_quality(final_report)
    selected_faces = q.get("selected_faces")
    selected_ratio = q.get("selected_ratio")
    main_component_ratio = q.get("main_component_ratio")
    bbox_input_volume_ratio = q.get("bbox_input_volume_ratio")
    faces_per_occupied_voxel = q.get("faces_per_occupied_voxel")
    bbox_occupancy_ratio = q.get("bbox_occupancy_ratio")

    components = {
        "main_component": score_minimum(main_component_ratio, good=0.995, hard=0.98),
        "selected_ratio": score_range(selected_ratio, 0.01, 0.85, 0.002, 0.95),
        "bbox_input_volume": score_maximum(bbox_input_volume_ratio, good=0.25, hard=0.60),
        "faces_per_occupied_voxel": score_minimum(faces_per_occupied_voxel, good=1.0, hard=0.25),
        "bbox_occupancy": score_minimum(bbox_occupancy_ratio, good=0.0005, hard=0.0001),
    }
    score = sum(components.values()) / len(components)
    warnings: list[dict[str, Any]] = []
    high_risk: list[dict[str, Any]] = []
    hard_failures: list[dict[str, Any]] = []

    if not q.get("accepted", False):
        add_issue(hard_failures, "quality_gate_rejected", "Final geometry quality_gate rejected the result", "failed")
    if main_component_ratio is not None and main_component_ratio < 0.98:
        add_issue(high_risk, "low_main_component_ratio", "Main component ratio is below 0.98", "high")
    elif main_component_ratio is not None and main_component_ratio < 0.995:
        add_issue(warnings, "main_component_warning", "Main component ratio is below 0.995", "warning")
    if selected_ratio is not None and (selected_ratio < 0.01 or selected_ratio > 0.85):
        add_issue(high_risk, "selected_ratio_extreme", "Selected face ratio is outside expected range", "high")

    return {
        "score": round(clamp01(score), 6),
        "components": {k: round(v, 6) for k, v in components.items()},
        "selected_faces": selected_faces,
        "selected_ratio": selected_ratio,
        "main_component_ratio": main_component_ratio,
        "bbox_input_volume_ratio": bbox_input_volume_ratio,
        "faces_per_occupied_voxel": faces_per_occupied_voxel,
        "bbox_occupancy_ratio": bbox_occupancy_ratio,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "high_risk": high_risk,
    }


def score_coarse_final(coarse_report: dict[str, Any] | None, final_report: dict[str, Any] | None) -> dict[str, Any]:
    coarse_q = get_quality(coarse_report)
    final_q = get_quality(final_report)
    coarse_faces = coarse_q.get("selected_faces")
    final_faces = final_q.get("selected_faces")
    ratio = None
    if coarse_faces:
        ratio = float(final_faces or 0) / float(coarse_faces)
    score = score_range(ratio, 0.75, 1.35, 0.60, 1.80)
    warnings: list[dict[str, Any]] = []
    high_risk: list[dict[str, Any]] = []
    if ratio is not None:
        if ratio < 0.60 or ratio > 1.80:
            add_issue(high_risk, "coarse_final_ratio_high_risk", "Final/coarse face ratio is extreme", "high")
        elif ratio < 0.75:
            add_issue(warnings, "final_smaller_than_coarse", "Final result is much smaller than coarse candidate", "warning")
        elif ratio > 1.35:
            add_issue(warnings, "final_larger_than_coarse", "Final result is much larger than coarse candidate", "warning")
    else:
        add_issue(warnings, "missing_coarse_final_ratio", "Cannot compute final/coarse face ratio", "warning")

    return {
        "score": round(clamp01(score), 6),
        "coarse_selected_faces": coarse_faces,
        "final_selected_faces": final_faces,
        "coarse_to_final_face_ratio": ratio,
        "warnings": warnings,
        "high_risk": high_risk,
        "hard_failures": [],
    }


def score_semantic(
    final_report: dict[str, Any] | None,
    face_prob_summary: dict[str, Any] | None,
    semantic_manifest: dict[str, Any] | None,
    semantic_diagnostics: dict[str, Any] | None,
) -> dict[str, Any]:
    final_report = final_report or {}
    face_prob_summary = face_prob_summary or {}
    semantic_manifest = semantic_manifest or {}
    semantic_diagnostics = semantic_diagnostics or {}
    semantic_diag_summary = semantic_diagnostics.get("summary") or {}
    failed_views = final_report.get("failed_views", semantic_manifest.get("failed_views"))
    zero_mask_views = final_report.get("zero_mask_views", semantic_manifest.get("zero_mask_views"))
    overlays = final_report.get("overlays")
    views = final_report.get("views") or semantic_manifest.get("mask_summary", {}).get("total_views")
    hit_visible_ratio = face_prob_summary.get("hit_visible_ratio")
    mean_face_prob_visible = face_prob_summary.get("mean_face_prob_visible")
    visible_face_ratio = face_prob_summary.get("visible_face_ratio")

    components = {
        "failed_views": 1.0 if failed_views in (None, 0) else 0.0,
        "zero_mask_views": 1.0 if zero_mask_views in (None, 0) else 0.0,
        "overlay_count": score_minimum((overlays or 0) / max(views or 1, 1), good=1.0, hard=0.5),
        "hit_visible_ratio": score_range(hit_visible_ratio, 0.20, 0.90, 0.05, 0.98),
        "mean_face_prob_visible": score_range(mean_face_prob_visible, 0.20, 0.90, 0.02, 0.98),
        "visible_face_ratio": score_minimum(visible_face_ratio, good=0.0005, hard=0.00005),
    }
    score = sum(components.values()) / len(components)
    hard_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    high_risk: list[dict[str, Any]] = []

    if failed_views is not None and int(failed_views) > 0:
        add_issue(hard_failures, "failed_views", "One or more semantic views failed", "failed")
    if zero_mask_views is not None and int(zero_mask_views) > 0:
        add_issue(hard_failures, "zero_mask_views", "One or more semantic views produced an empty mask", "failed")
    backend = str(final_report.get("backend") or semantic_manifest.get("mask_generator") or "")
    is_mock_backend = backend.lower() == "mock"
    if hit_visible_ratio is not None:
        if hit_visible_ratio < 0.05 or hit_visible_ratio > 0.98:
            if is_mock_backend and hit_visible_ratio > 0.98:
                add_issue(
                    warnings,
                    "mock_hit_visible_ratio_extreme",
                    "mock backend produced an all-visible mask; this is expected for pipeline smoke tests",
                    "warning",
                )
            else:
                add_issue(high_risk, "hit_visible_ratio_high_risk", "hit_visible_ratio is outside safe range", "high")
        elif hit_visible_ratio < 0.20 or hit_visible_ratio > 0.90:
            add_issue(warnings, "hit_visible_ratio_warning", "hit_visible_ratio is near an edge range", "warning")
    if overlays is not None and views is not None and int(overlays) < int(views):
        add_issue(warnings, "missing_overlays", "Not every view has an overlay image", "warning")
    diagnosis_counts = semantic_diag_summary.get("diagnosis_counts") or {}
    if diagnosis_counts.get("no_detector_boxes_after_retries", 0):
        add_issue(warnings, "no_detector_boxes_after_retries", "One or more views produced no detector boxes after retries", "warning")
    if diagnosis_counts.get("empty_mask_after_segmentation", 0):
        add_issue(warnings, "empty_mask_after_segmentation", "One or more views had boxes but an empty final mask", "warning")
    if diagnosis_counts.get("large_mask", 0):
        add_issue(warnings, "large_semantic_mask", "One or more views produced a very large semantic mask", "warning")
    if diagnosis_counts.get("tiny_mask", 0):
        add_issue(warnings, "tiny_semantic_mask", "One or more views produced a very small semantic mask", "warning")

    return {
        "score": round(clamp01(score), 6),
        "components": {k: round(v, 6) for k, v in components.items()},
        "failed_views": failed_views,
        "zero_mask_views": zero_mask_views,
        "overlays": overlays,
        "views": views,
        "hit_visible_ratio": hit_visible_ratio,
        "mean_face_prob_visible": mean_face_prob_visible,
        "visible_face_ratio": visible_face_ratio,
        "hit_faces": face_prob_summary.get("hit_faces"),
        "visible_faces": face_prob_summary.get("visible_faces"),
        "diagnosis": semantic_diag_summary.get("diagnosis"),
        "diagnosis_counts": diagnosis_counts,
        "views_with_boxes": semantic_diag_summary.get("views_with_boxes"),
        "views_with_retries": semantic_diag_summary.get("views_with_retries"),
        "selected_attempt_counts": semantic_diag_summary.get("selected_attempt_counts"),
        "semantic_diagnostics": final_report.get("semantic_diagnostics"),
        "hard_failures": hard_failures,
        "warnings": warnings,
        "high_risk": high_risk,
    }


def score_visibility(
    auto_report: dict[str, Any] | None,
    final_report: dict[str, Any] | None,
    visibility_probe: dict[str, Any] | None,
) -> dict[str, Any]:
    auto_report = auto_report or {}
    final_report = final_report or {}
    final_stage = (auto_report.get("stages") or {}).get("final") or {}
    recommended = final_report.get("recommended_render_scope") or final_stage.get("recommended_render_scope")
    render_scope = final_report.get("render_scope") or final_stage.get("render_scope")
    confidence = final_report.get("render_scope_confidence") or final_stage.get("render_scope_confidence")
    reason = final_report.get("render_scope_decision_reason") or final_stage.get("render_scope_decision_reason")
    occlusion_ratio = final_report.get("render_scope_occlusion_ratio") or final_stage.get("render_scope_occlusion_ratio")
    full_candidate_fraction = final_report.get("render_scope_full_candidate_fraction") or final_stage.get(
        "render_scope_full_candidate_fraction"
    )
    if visibility_probe:
        recommended = recommended or visibility_probe.get("recommended_render_scope")
        confidence = confidence or visibility_probe.get("confidence")
        reason = reason or visibility_probe.get("decision_reason")
        occlusion_ratio = occlusion_ratio if occlusion_ratio is not None else visibility_probe.get("occlusion_ratio")
        full_candidate_fraction = (
            full_candidate_fraction
            if full_candidate_fraction is not None
            else visibility_probe.get("full_candidate_fraction")
        )

    hard_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    high_risk: list[dict[str, Any]] = []
    score = 1.0
    if recommended == "candidate_only" and confidence == "high" and render_scope != "candidate_only":
        score = 0.0
        add_issue(
            hard_failures,
            "render_scope_mismatch",
            "Visibility probe strongly recommended candidate_only but final render scope did not follow it",
            "failed",
        )
    elif recommended and render_scope and recommended != render_scope:
        score = 0.6
        add_issue(warnings, "render_scope_warning", "Final render scope differs from visibility recommendation", "warning")
    if full_candidate_fraction is not None and full_candidate_fraction < 0.05 and render_scope != "candidate_only":
        score = min(score, 0.4)
        add_issue(high_risk, "tiny_full_scene_candidate", "Candidate occupies very little full-scene render area", "high")

    return {
        "score": round(clamp01(score), 6),
        "render_scope": render_scope,
        "recommended_render_scope": recommended,
        "confidence": confidence,
        "decision_reason": reason,
        "occlusion_ratio": occlusion_ratio,
        "full_candidate_fraction": full_candidate_fraction,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "high_risk": high_risk,
    }


def score_output(
    auto_report: dict[str, Any] | None,
    final_report: dict[str, Any] | None,
    output_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    auto_report = auto_report or {}
    final_report = final_report or {}
    output_blend = auto_report.get("final_output_blend") or final_report.get("output_blend")
    output_required = bool(output_blend)
    hard_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if not output_required:
        add_issue(warnings, "output_validation_skipped", "Output blend validation was skipped", "warning")
        return {
            "score": 1.0,
            "output_required": False,
            "output_blend": output_blend,
            "summary_exists": False,
            "hard_failures": hard_failures,
            "warnings": warnings,
            "high_risk": [],
        }

    if not output_summary:
        add_issue(hard_failures, "missing_output_summary", "output_summary.json is missing", "failed")
        return {
            "score": 0.0,
            "output_required": True,
            "output_blend": output_blend,
            "summary_exists": False,
            "hard_failures": hard_failures,
            "warnings": warnings,
            "high_risk": [],
        }

    clean = output_summary.get("clean_object") or {}
    face_count = clean.get("face_count")
    expected_faces = clean.get("expected_selected_faces")
    face_match = clean.get("face_count_matches_mask")
    visible = clean.get("visible")
    vertex_count = clean.get("vertex_count")
    has_vertex_color = clean.get("has_vertex_color")
    source = output_summary.get("source_object") or {}
    source_hidden = bool(source.get("exists")) and bool(source.get("hide_viewport")) and bool(source.get("hide_render"))

    if output_summary.get("status") != "accepted":
        for failure in output_summary.get("hard_failures") or ["output_summary_failed"]:
            add_issue(hard_failures, str(failure), f"Output validation failed: {failure}", "failed")
    if not visible:
        add_issue(hard_failures, "clean_object_hidden", "Clean output object is hidden", "failed")
    if face_match is False:
        add_issue(hard_failures, "output_face_count_mismatch", "Output face count does not match selected mask faces", "failed")
    if not has_vertex_color:
        add_issue(warnings, "output_missing_vertex_color", "Clean output object has no vertex color data", "warning")
    if source.get("exists") and not source_hidden:
        add_issue(warnings, "source_object_visible", "Source object exists and is not fully hidden", "warning")

    components = {
        "summary_status": 1.0 if output_summary.get("status") == "accepted" else 0.0,
        "face_count_match": 1.0 if face_match else 0.0,
        "clean_visible": 1.0 if visible else 0.0,
        "nonempty_mesh": 1.0 if (vertex_count or 0) > 0 and (face_count or 0) > 0 else 0.0,
        "vertex_color": 1.0 if has_vertex_color else 0.75,
        "source_hidden": 1.0 if not source.get("exists") or source_hidden else 0.75,
    }
    score = sum(components.values()) / len(components)
    return {
        "score": round(clamp01(score), 6),
        "components": {k: round(v, 6) for k, v in components.items()},
        "output_required": True,
        "output_blend": output_blend,
        "summary_exists": True,
        "status": output_summary.get("status"),
        "object_name": clean.get("object_name"),
        "vertex_count": vertex_count,
        "face_count": face_count,
        "expected_selected_faces": expected_faces,
        "face_count_delta": clean.get("face_count_delta"),
        "visible": visible,
        "has_vertex_color": has_vertex_color,
        "source_object": source,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "high_risk": [],
    }


def build_contact_sheet(run_dir: Path, output_path: Path) -> dict[str, Any]:
    overlay_dir = run_dir / "diagnostics" / "semantic_overlays"
    overlays = sorted(overlay_dir.glob("*_overlay.png"))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not overlays:
        return {"path": str(output_path), "created": False, "overlay_count": 0}

    images = [Image.open(path).convert("RGB") for path in overlays]
    thumb_w = 360
    thumb_h = 240
    label_h = 24
    cols = min(4, max(1, math.ceil(math.sqrt(len(images)))))
    rows = math.ceil(len(images) / cols)
    sheet = Image.new("RGB", (cols * thumb_w, rows * (thumb_h + label_h)), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for index, (path, image) in enumerate(zip(overlays, images)):
        image.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        x = (index % cols) * thumb_w
        y = (index // cols) * (thumb_h + label_h)
        sheet.paste(image, (x + (thumb_w - image.width) // 2, y))
        draw.text((x + 8, y + thumb_h + 5), path.name, fill=(0, 0, 0), font=font)
    sheet.save(output_path)
    return {"path": str(output_path), "created": True, "overlay_count": len(overlays)}


def score_diagnostics(run_dir: Path, semantic_manifest: dict[str, Any] | None, contact_sheet: dict[str, Any]) -> dict[str, Any]:
    expected = 0
    if semantic_manifest:
        expected = int(semantic_manifest.get("mask_summary", {}).get("total_views") or len(semantic_manifest.get("views", [])))
    overlay_count = int(contact_sheet.get("overlay_count") or 0)
    projection_paths = [
        run_dir / "diagnostics" / "best_clean_instance_xy.png",
        run_dir / "diagnostics" / "best_clean_instance_xz.png",
        run_dir / "diagnostics" / "best_clean_instance_yz.png",
    ]
    projection_count = sum(1 for path in projection_paths if path.exists())
    overlay_score = score_minimum(overlay_count / max(expected or 1, 1), good=1.0, hard=0.5)
    projection_score = projection_count / 3.0
    contact_score = 1.0 if contact_sheet.get("created") else 0.0
    score = 0.5 * overlay_score + 0.3 * projection_score + 0.2 * contact_score
    warnings: list[dict[str, Any]] = []
    if expected and overlay_count < expected:
        add_issue(warnings, "diagnostic_overlay_count", "Overlay count is lower than expected view count", "warning")
    if projection_count < 3:
        add_issue(warnings, "missing_projection_diagnostics", "One or more clean projection diagnostics are missing", "warning")
    if not contact_sheet.get("created"):
        add_issue(warnings, "missing_contact_sheet", "Semantic overlay contact sheet was not generated", "warning")

    return {
        "score": round(clamp01(score), 6),
        "overlay_count": overlay_count,
        "expected_overlays": expected,
        "projection_count": projection_count,
        "contact_sheet": contact_sheet,
        "warnings": warnings,
        "hard_failures": [],
        "high_risk": [],
    }


def collect_issues(section_scores: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    hard_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    high_risk: list[dict[str, Any]] = []
    for section, payload in section_scores.items():
        for key, target in (
            ("hard_failures", hard_failures),
            ("warnings", warnings),
            ("high_risk", high_risk),
        ):
            for issue in payload.get(key, []):
                item = dict(issue)
                item["section"] = section
                target.append(item)
    return hard_failures, warnings, high_risk


def build_acceptance(run_dir: Path, out_path: Path, contact_sheet_path: Path) -> dict[str, Any]:
    auto_report = load_json(run_dir / "reports" / "auto_clean_report.json")
    final_report = load_json(run_dir / "reports" / "run_report.json")
    coarse_report = load_json(run_dir / "coarse" / "reports" / "run_report.json")
    face_prob_summary = load_json(run_dir / "fusion" / "face_prob_summary.json")
    semantic_manifest = load_json(run_dir / "fusion" / "semantic_mask_manifest.json")
    semantic_diagnostics = load_json(run_dir / "fusion" / "semantic_diagnostics.json")
    visibility_probe = load_json(run_dir / "visibility_probe" / "visibility_probe.json")
    output_summary = load_json(run_dir / "reports" / "output_summary.json")
    reports = {
        "auto": auto_report,
        "final": final_report,
        "coarse": coarse_report,
        "face_prob_summary": face_prob_summary,
        "semantic_manifest": semantic_manifest,
        "semantic_diagnostics": semantic_diagnostics,
        "visibility_probe": visibility_probe,
        "output_summary": output_summary,
    }

    contact_sheet = build_contact_sheet(run_dir, contact_sheet_path)
    scores = {
        "artifacts": score_artifacts(run_dir, reports),
        "geometry": score_geometry(final_report),
        "coarse_final_consistency": score_coarse_final(coarse_report, final_report),
        "semantic": score_semantic(final_report, face_prob_summary, semantic_manifest, semantic_diagnostics),
        "visibility": score_visibility(auto_report, final_report, visibility_probe),
        "output": score_output(auto_report, final_report, output_summary),
        "diagnostics": score_diagnostics(run_dir, semantic_manifest, contact_sheet),
    }
    hard_failures, warnings, high_risk = collect_issues(scores)
    weighted_score = (
        0.25 * scores["geometry"]["score"]
        + 0.15 * scores["coarse_final_consistency"]["score"]
        + 0.20 * scores["semantic"]["score"]
        + 0.15 * scores["visibility"]["score"]
        + 0.15 * scores["output"]["score"]
        + 0.10 * scores["diagnostics"]["score"]
    )
    status = "failed" if hard_failures else "accepted"
    if hard_failures:
        risk_level = "failed"
    elif weighted_score < 0.65 or high_risk:
        risk_level = "high"
    elif weighted_score < 0.82 or len(warnings) >= 2:
        risk_level = "medium"
    else:
        risk_level = "low"

    selected_attempt = (auto_report or {}).get("selected_attempt")
    selected_attempt_status = (auto_report or {}).get("selected_attempt_status")
    summary = {
        "schema": "gs_cleaner.acceptance_summary.v1",
        "run_dir": str(run_dir),
        "status": status,
        "risk_level": risk_level,
        "acceptance_score": round(clamp01(weighted_score), 6),
        "input": (auto_report or {}).get("input"),
        "selected_attempt": selected_attempt,
        "selected_attempt_status": selected_attempt_status,
        "backend": (auto_report or {}).get("backend") or (final_report or {}).get("backend"),
        "hard_failures": hard_failures,
        "high_risk_warnings": high_risk,
        "warnings": warnings,
        "scores": scores,
        "key_metrics": {
            "coarse_to_final_face_ratio": scores["coarse_final_consistency"].get("coarse_to_final_face_ratio"),
            "selected_faces": scores["geometry"].get("selected_faces"),
            "main_component_ratio": scores["geometry"].get("main_component_ratio"),
            "failed_views": scores["semantic"].get("failed_views"),
            "zero_mask_views": scores["semantic"].get("zero_mask_views"),
            "semantic_diagnosis": scores["semantic"].get("diagnosis"),
            "semantic_views_with_boxes": scores["semantic"].get("views_with_boxes"),
            "semantic_views_with_retries": scores["semantic"].get("views_with_retries"),
            "hit_visible_ratio": scores["semantic"].get("hit_visible_ratio"),
            "mean_face_prob_visible": scores["semantic"].get("mean_face_prob_visible"),
            "render_scope": scores["visibility"].get("render_scope"),
            "render_scope_confidence": scores["visibility"].get("confidence"),
            "output_blend_exists": scores["artifacts"].get("output_blend_exists"),
            "output_validation_status": scores["output"].get("status"),
            "output_face_count": scores["output"].get("face_count"),
            "output_expected_faces": scores["output"].get("expected_selected_faces"),
            "output_face_count_delta": scores["output"].get("face_count_delta"),
            "overlay_count": scores["diagnostics"].get("overlay_count"),
        },
    }
    write_json(out_path, summary)
    return summary


def main() -> int:
    args = parse_args()
    run_dir = Path(args.run_dir)
    out_path = Path(args.out) if args.out else run_dir / "reports" / "acceptance_summary.json"
    contact_sheet_path = (
        Path(args.contact_sheet)
        if args.contact_sheet
        else run_dir / "diagnostics" / "acceptance" / "semantic_overlay_contact_sheet.png"
    )
    summary = build_acceptance(run_dir, out_path, contact_sheet_path)
    print(
        json.dumps(
            {
                "acceptance_summary": str(out_path),
                "status": summary["status"],
                "risk_level": summary["risk_level"],
                "acceptance_score": summary["acceptance_score"],
                "warnings": len(summary["warnings"]),
                "hard_failures": len(summary["hard_failures"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
