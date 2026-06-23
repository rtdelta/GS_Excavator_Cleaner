from __future__ import annotations

import argparse
from pathlib import Path

from gs_cleaner.config import load_config
from gs_cleaner.pipeline import print_report_summary, run_blend_pipeline, run_features_pipeline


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

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)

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
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2
    print_report_summary(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

