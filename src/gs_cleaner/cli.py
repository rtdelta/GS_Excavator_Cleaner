from __future__ import annotations

import argparse
from pathlib import Path

from gs_cleaner.config import load_config
from gs_cleaner.pipeline import print_report_summary, run_blend_pipeline, run_features_pipeline
from gs_cleaner.render.view_manifest import build_view_manifest, write_view_manifest
from gs_cleaner.runtime import write_json
from gs_cleaner.semantic.fuse_masks import fuse_masks_from_manifest
from gs_cleaner.semantic.mock_projection import (
    run_mock_masks_for_render_manifest,
    run_semantic_mock_projection,
)
from gs_cleaner.vision.segment_views import segment_views
from gs_cleaner.vision.env_check import check_vision_environment
from gs_cleaner.vision.segmenter import create_segmenter
from gs_cleaner.visibility.probe import analyze_visibility_probe


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gs-cleaner")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the full Blender -> features -> mask -> rebuild pipeline")
    run.add_argument("--input", required=True, help="Input .blend file")
    run.add_argument("--object", required=True, help="Source mesh object name inside Blender")
    run.add_argument("--config", required=True, help="YAML config")
    run.add_argument("--out", required=True, help="Run output directory")
    run.add_argument("--blender", default=None, help="Blender executable path")
    run.add_argument("--output-blend", default=None, help="Optional final .blend output path")

    rf = sub.add_parser("run-features", help="Run only from exported mesh_features.npz")
    rf.add_argument("--features", required=True, help="mesh_features.npz")
    rf.add_argument("--config", required=True, help="YAML config")
    rf.add_argument("--out", required=True, help="Run output directory")
    rf.add_argument("--face-prob", default=None, help="Optional face probability npz")

    sm = sub.add_parser(
        "semantic-mock",
        help="Generate mock multi-view face probabilities from exported features",
    )
    sm.add_argument("--features", required=True, help="mesh_features.npz")
    sm.add_argument("--config", required=True, help="YAML config")
    sm.add_argument("--out", required=True, help="Run output directory")
    sm.add_argument("--views", type=int, default=12, help="Number of orbit views")
    sm.add_argument("--resolution", type=int, default=384, help="Square face-id image resolution")
    sm.add_argument(
        "--mask-mode",
        choices=["valid", "seed_pixels", "seed_dilate", "seed_bbox"],
        default="seed_bbox",
        help="Mock 2D mask mode",
    )
    sm.add_argument("--dilation", type=int, default=9, help="Pixel dilation for seed_dilate")
    sm.add_argument("--bbox-padding", type=int, default=12, help="Pixel padding for seed_bbox")
    sm.add_argument("--point-radius", type=int, default=1, help="Face-center splat radius in pixels")
    sm.add_argument(
        "--run-cleaner",
        action="store_true",
        help="Run run-features with the generated face_prob.npz",
    )

    mvm = sub.add_parser(
        "make-view-manifest",
        help="Build deterministic multi-view camera manifest from exported features",
    )
    mvm.add_argument("--features", required=True, help="mesh_features.npz")
    mvm.add_argument("--config", required=True, help="YAML config")
    mvm.add_argument("--out", required=True, help="Output view_manifest.json")
    mvm.add_argument("--views", type=int, default=12, help="Number of orbit views")
    mvm.add_argument("--resolution", type=int, default=384, help="Square render resolution")

    mm = sub.add_parser(
        "mock-masks",
        help="Generate mock masks for an existing render manifest",
    )
    mm.add_argument("--features", required=True, help="mesh_features.npz")
    mm.add_argument("--config", required=True, help="YAML config")
    mm.add_argument("--render-manifest", required=True, help="render_manifest.json with face_id paths")
    mm.add_argument("--out", required=True, help="Run output directory")
    mm.add_argument(
        "--mask-mode",
        choices=["valid", "seed_pixels", "seed_dilate", "seed_bbox"],
        default="seed_bbox",
        help="Mock 2D mask mode",
    )
    mm.add_argument("--dilation", type=int, default=9, help="Pixel dilation for seed_dilate")
    mm.add_argument("--bbox-padding", type=int, default=12, help="Pixel padding for seed_bbox")
    mm.add_argument("--fuse", action="store_true", help="Also write fusion/face_prob.npz")
    mm.add_argument(
        "--run-cleaner",
        action="store_true",
        help="Run run-features with the fused face_prob.npz",
    )

    fm = sub.add_parser(
        "fuse-masks",
        help="Fuse rendered face-id buffers and external masks into face_prob.npz",
    )
    fm.add_argument("--features", required=True, help="mesh_features.npz")
    fm.add_argument("--render-manifest", required=True, help="render or mask manifest")
    fm.add_argument("--out", required=True, help="Output face_prob.npz")
    fm.add_argument("--mask-dir", default=None, help="Directory containing per-view masks")
    fm.add_argument("--mask-pattern", default="{name}_mask.npy", help="Mask file pattern")
    fm.add_argument("--config", default=None, help="YAML config, required with --run-cleaner")
    fm.add_argument("--clean-out", default=None, help="Output directory for run-features")
    fm.add_argument(
        "--run-cleaner",
        action="store_true",
        help="Run run-features with the fused face_prob.npz",
    )

    sv = sub.add_parser(
        "segment-views",
        help="Segment rendered RGB views and write semantic mask manifest",
    )
    sv.add_argument("--render-manifest", required=True, help="render_manifest.json")
    sv.add_argument("--out", required=True, help="Run output directory")
    sv.add_argument("--backend", default="mock", help="mock, external, or hf_grounded_sam")
    sv.add_argument("--features", default=None, help="mesh_features.npz")
    sv.add_argument("--config", default=None, help="YAML config")
    sv.add_argument(
        "--prompt",
        action="append",
        dest="prompts",
        default=None,
        help="Text prompt. Can be repeated.",
    )
    sv.add_argument("--device", default="auto", help="auto, cpu, cuda, cuda:0")
    sv.add_argument("--detector-model", default="IDEA-Research/grounding-dino-tiny")
    sv.add_argument("--sam-model", default="facebook/sam-vit-base")
    sv.add_argument("--box-threshold", type=float, default=0.30)
    sv.add_argument("--text-threshold", type=float, default=0.25)
    sv.add_argument(
        "--retry-box-thresholds",
        default="0.22,0.15",
        help="Comma separated fallback box thresholds for hf_grounded_sam",
    )
    sv.add_argument(
        "--retry-text-thresholds",
        default="0.18,0.12",
        help="Comma separated fallback text thresholds for hf_grounded_sam",
    )
    sv.add_argument("--max-boxes", type=int, default=6)
    sv.add_argument("--mask-dir", default=None, help="External mask directory")
    sv.add_argument("--mask-pattern", default="{name}_mask.npy", help="External mask pattern")
    sv.add_argument(
        "--mask-mode",
        choices=["valid", "seed_pixels", "seed_dilate", "seed_bbox"],
        default="seed_bbox",
        help="Mock backend mask mode",
    )
    sv.add_argument("--dilation", type=int, default=9, help="Mock seed_dilate radius")
    sv.add_argument("--bbox-padding", type=int, default=12, help="Mock seed_bbox padding")
    sv.add_argument("--no-cache", action="store_true", help="Regenerate existing masks")
    sv.add_argument("--no-overlays", action="store_true", help="Skip RGB/mask overlay previews")
    sv.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop at the first failed view instead of writing empty masks",
    )
    sv.add_argument("--fuse", action="store_true", help="Also write fusion/face_prob.npz")
    sv.add_argument("--face-prob-out", default=None, help="Optional face_prob output path")
    sv.add_argument("--clean-out", default=None, help="Output directory for run-features")
    sv.add_argument(
        "--run-cleaner",
        action="store_true",
        help="Run run-features with the fused face_prob.npz",
    )

    vc = sub.add_parser(
        "vision-check",
        help="Check optional vision model environment",
    )
    vc.add_argument("--device", default="auto", help="auto, cpu, cuda, cuda:0")
    vc.add_argument("--detector-model", default="IDEA-Research/grounding-dino-tiny")
    vc.add_argument("--sam-model", default="facebook/sam-vit-base")
    vc.add_argument("--load-models", action="store_true", help="Actually load model weights")
    vc.add_argument("--out", default=None, help="Optional JSON report path")

    vp = sub.add_parser(
        "visibility-probe",
        help="Detect whether full-scene views hide candidate target faces",
    )
    vp.add_argument("--full-render-manifest", required=True, help="Full-scene render manifest")
    vp.add_argument(
        "--candidate-render-manifest",
        required=True,
        help="Candidate-only render manifest",
    )
    vp.add_argument("--candidate-mask", required=True, help="Candidate face mask npz")
    vp.add_argument("--out", required=True, help="Output visibility_probe.json")
    vp.add_argument("--occlusion-threshold", type=float, default=0.60)
    vp.add_argument("--uncertain-margin", type=float, default=0.12)
    vp.add_argument("--min-candidate-pixels", type=int, default=256)
    vp.add_argument("--min-full-candidate-fraction", type=float, default=0.12)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config) if getattr(args, "config", None) else None

    if args.command == "run":
        report = run_blend_pipeline(
            input_blend=Path(args.input),
            object_name=args.object,
            cfg=cfg,
            out_dir=Path(args.out),
            blender=args.blender,
            output_blend=args.output_blend,
        )
    elif args.command == "run-features":
        report = run_features_pipeline(
            features_path=Path(args.features),
            cfg=cfg,
            out_dir=Path(args.out),
            face_prob_path=args.face_prob,
        )
    elif args.command == "semantic-mock":
        result = run_semantic_mock_projection(
            features_path=Path(args.features),
            cfg=cfg,
            out_dir=Path(args.out),
            views=args.views,
            resolution=args.resolution,
            mask_mode=args.mask_mode,
            dilation=args.dilation,
            bbox_padding=args.bbox_padding,
            point_radius=args.point_radius,
        )
        report = {
            "face_prob": result.face_prob_path,
            "metadata": result.metadata_path,
            "views": result.views,
            "resolution": result.resolution,
            "mask_mode": result.mask_mode,
        }
        if args.run_cleaner:
            report = run_features_pipeline(
                features_path=Path(args.features),
                cfg=cfg,
                out_dir=Path(args.out),
                face_prob_path=result.face_prob_path,
            )
            report["face_prob"] = result.face_prob_path
            report["metadata"] = result.metadata_path
            report["views"] = result.views
            report["resolution"] = result.resolution
            report["mask_mode"] = result.mask_mode
            write_json(Path(args.out) / "reports" / "run_report.json", report)
    elif args.command == "make-view-manifest":
        manifest = build_view_manifest(
            features_path=Path(args.features),
            cfg=cfg,
            views=args.views,
            resolution=args.resolution,
        )
        write_view_manifest(args.out, manifest)
        report = {
            "view_manifest": str(args.out),
            "features": str(args.features),
            "views": args.views,
            "resolution": args.resolution,
            "bbox_source": manifest.get("bbox_source"),
        }
    elif args.command == "mock-masks":
        result = run_mock_masks_for_render_manifest(
            features_path=Path(args.features),
            cfg=cfg,
            render_manifest_path=Path(args.render_manifest),
            out_dir=Path(args.out),
            mask_mode=args.mask_mode,
            dilation=args.dilation,
            bbox_padding=args.bbox_padding,
        )
        report = {
            "mask_manifest": result.mask_manifest_path,
            "views": result.views,
            "mask_mode": result.mask_mode,
        }
        face_prob_path = Path(args.out) / "fusion" / "face_prob.npz"
        if args.fuse or args.run_cleaner:
            fused = fuse_masks_from_manifest(
                features_path=Path(args.features),
                manifest_path=result.mask_manifest_path,
                output_path=face_prob_path,
            )
            report["face_prob"] = fused.face_prob_path
            report["face_prob_summary"] = fused.summary_path
            report["face_prob_stats"] = fused.summary
        if args.run_cleaner:
            clean_report = run_features_pipeline(
                features_path=Path(args.features),
                cfg=cfg,
                out_dir=Path(args.out),
                face_prob_path=face_prob_path,
            )
            clean_report["mask_manifest"] = result.mask_manifest_path
            clean_report["face_prob"] = str(face_prob_path)
            clean_report["face_prob_summary"] = fused.summary_path
            clean_report["face_prob_stats"] = fused.summary
            clean_report["views"] = result.views
            clean_report["mask_mode"] = result.mask_mode
            write_json(Path(args.out) / "reports" / "run_report.json", clean_report)
            report = clean_report
    elif args.command == "fuse-masks":
        fused = fuse_masks_from_manifest(
            features_path=Path(args.features),
            manifest_path=Path(args.render_manifest),
            output_path=Path(args.out),
            mask_dir=Path(args.mask_dir) if args.mask_dir else None,
            mask_pattern=args.mask_pattern,
        )
        report = {
            "face_prob": fused.face_prob_path,
            "face_prob_summary": fused.summary_path,
            "face_prob_stats": fused.summary,
            "features": str(args.features),
            "views": fused.views,
        }
        if args.run_cleaner:
            if cfg is None:
                raise ValueError("--config is required when using fuse-masks --run-cleaner")
            clean_out = Path(args.clean_out) if args.clean_out else Path(args.out).parent.parent
            clean_report = run_features_pipeline(
                features_path=Path(args.features),
                cfg=cfg,
                out_dir=clean_out,
                face_prob_path=fused.face_prob_path,
            )
            clean_report["face_prob"] = fused.face_prob_path
            clean_report["face_prob_summary"] = fused.summary_path
            clean_report["face_prob_stats"] = fused.summary
            clean_report["views"] = fused.views
            write_json(clean_out / "reports" / "run_report.json", clean_report)
            report = clean_report
    elif args.command == "segment-views":
        prompts = args.prompts or [
            "excavator",
            "construction excavator",
            "tracked excavator",
            "construction machine",
        ]
        if args.backend.lower().replace("-", "_") in {"mock"} and (args.features is None or cfg is None):
            raise ValueError("segment-views --backend mock requires --features and --config")
        if (args.fuse or args.run_cleaner) and args.features is None:
            raise ValueError("segment-views --fuse/--run-cleaner requires --features")
        if args.run_cleaner and cfg is None:
            raise ValueError("segment-views --run-cleaner requires --config")
        segmenter = create_segmenter(
            args.backend,
            features_path=Path(args.features) if args.features else None,
            cfg=cfg,
            mask_dir=Path(args.mask_dir) if args.mask_dir else None,
            mask_pattern=args.mask_pattern,
            mask_mode=args.mask_mode,
            dilation=args.dilation,
            bbox_padding=args.bbox_padding,
            device=args.device,
            detector_model=args.detector_model,
            sam_model=args.sam_model,
            box_threshold=args.box_threshold,
            text_threshold=args.text_threshold,
            retry_box_thresholds=args.retry_box_thresholds,
            retry_text_thresholds=args.retry_text_thresholds,
            max_boxes=args.max_boxes,
        )
        result = segment_views(
            render_manifest_path=Path(args.render_manifest),
            out_dir=Path(args.out),
            segmenter=segmenter,
            prompts=prompts,
            features_path=Path(args.features) if args.features else None,
            cfg=cfg,
            cache=not args.no_cache,
            continue_on_error=not args.fail_fast,
            save_overlays=not args.no_overlays,
        )
        report = {
            "mask_manifest": result.mask_manifest_path,
            "semantic_diagnostics": result.semantic_diagnostics_path,
            "views": result.views,
            "failed_views": result.failed_views,
            "zero_mask_views": result.zero_mask_views,
            "overlays": len(result.overlay_paths),
            "backend": result.backend,
        }
        face_prob_path = Path(args.face_prob_out) if args.face_prob_out else Path(args.out) / "fusion" / "face_prob.npz"
        if args.fuse or args.run_cleaner:
            fused = fuse_masks_from_manifest(
                features_path=Path(args.features),
                manifest_path=result.mask_manifest_path,
                output_path=face_prob_path,
            )
            report["face_prob"] = fused.face_prob_path
            report["face_prob_summary"] = fused.summary_path
            report["face_prob_stats"] = fused.summary
        if args.run_cleaner:
            clean_out = Path(args.clean_out) if args.clean_out else Path(args.out)
            clean_report = run_features_pipeline(
                features_path=Path(args.features),
                cfg=cfg,
                out_dir=clean_out,
                face_prob_path=face_prob_path,
            )
            clean_report["mask_manifest"] = result.mask_manifest_path
            clean_report["semantic_diagnostics"] = result.semantic_diagnostics_path
            clean_report["face_prob"] = str(face_prob_path)
            clean_report["face_prob_summary"] = fused.summary_path
            clean_report["face_prob_stats"] = fused.summary
            clean_report["views"] = result.views
            clean_report["failed_views"] = result.failed_views
            clean_report["zero_mask_views"] = result.zero_mask_views
            clean_report["overlays"] = len(result.overlay_paths)
            clean_report["backend"] = result.backend
            write_json(clean_out / "reports" / "run_report.json", clean_report)
            report = clean_report
    elif args.command == "vision-check":
        report = check_vision_environment(
            detector_model=args.detector_model,
            sam_model=args.sam_model,
            device=args.device,
            load_models=args.load_models,
        )
        if args.out:
            write_json(Path(args.out), report)
    elif args.command == "visibility-probe":
        result = analyze_visibility_probe(
            full_render_manifest=Path(args.full_render_manifest),
            candidate_render_manifest=Path(args.candidate_render_manifest),
            candidate_mask_path=Path(args.candidate_mask),
            output_path=Path(args.out),
            occlusion_threshold=args.occlusion_threshold,
            uncertain_margin=args.uncertain_margin,
            min_candidate_pixels=args.min_candidate_pixels,
            min_full_candidate_fraction=args.min_full_candidate_fraction,
        )
        report = {
            "visibility_probe": result.report_path,
            "recommended_render_scope": result.recommended_render_scope,
            "confidence": result.confidence,
            "occlusion_ratio": result.occlusion_ratio,
            "full_visible_candidate_pixels": result.full_visible_candidate_pixels,
            "candidate_visible_pixels": result.candidate_visible_pixels,
            "views": result.views,
        }
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2
    print_report_summary(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
