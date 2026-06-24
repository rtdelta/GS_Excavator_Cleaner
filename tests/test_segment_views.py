from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from gs_cleaner.config import load_config
from gs_cleaner.geometry.face_features import compute_face_features, save_features
from gs_cleaner.vision.segment_views import segment_views
from gs_cleaner.vision.segmenter import create_segmenter


def _feature_file(tmp_path: Path) -> Path:
    vertices = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [2.0, 0.0, 0.0],
            [3.0, 0.0, 0.0],
            [2.0, 1.0, 0.0],
        ],
        dtype=np.float32,
    )
    faces = np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int32)
    colors = np.array(
        [
            [0.8, 0.35, 0.08, 1.0],
            [0.8, 0.35, 0.08, 1.0],
            [0.8, 0.35, 0.08, 1.0],
            [0.1, 0.1, 0.1, 1.0],
            [0.1, 0.1, 0.1, 1.0],
            [0.1, 0.1, 0.1, 1.0],
        ],
        dtype=np.float32,
    )
    features = compute_face_features(vertices, faces, colors)
    path = tmp_path / "features.npz"
    save_features(path, features)
    return path


def _render_manifest(tmp_path: Path) -> Path:
    render_dir = tmp_path / "renders"
    render_dir.mkdir()
    face_id = np.array([[0, 1], [0, -1]], dtype=np.int32)
    face_id_path = render_dir / "view_0000_face_id.npy"
    rgb_path = render_dir / "view_0000_rgb.png"
    np.save(face_id_path, face_id)
    Image.new("RGB", (2, 2), (180, 120, 80)).save(rgb_path)
    manifest = {
        "schema": "gs_cleaner.render_manifest.v1",
        "resolution": 2,
        "views": [
            {
                "name": "view_0000",
                "face_id": str(face_id_path),
                "rgb": str(rgb_path),
            }
        ],
    }
    path = tmp_path / "render_manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_segment_views_external_backend(tmp_path: Path):
    manifest_path = _render_manifest(tmp_path)
    mask_dir = tmp_path / "external_masks"
    mask_dir.mkdir()
    np.save(mask_dir / "view_0000_mask.npy", np.array([[1, 0], [1, 0]], dtype=bool))

    segmenter = create_segmenter("external", mask_dir=mask_dir)
    result = segment_views(
        render_manifest_path=manifest_path,
        out_dir=tmp_path / "run",
        segmenter=segmenter,
        prompts=["excavator"],
    )

    assert result.backend == "external"
    assert result.failed_views == 0
    assert result.zero_mask_views == 0
    assert len(result.overlay_paths) == 1
    assert Path(result.overlay_paths[0]).exists()
    assert Path(result.semantic_diagnostics_path).exists()
    data = json.loads(Path(result.mask_manifest_path).read_text(encoding="utf-8"))
    assert data["views"][0]["mask_pixels"] == 2
    assert data["views"][0]["mask_ratio"] == 0.5
    assert data["mask_summary"]["mask_pixels_max"] == 2
    assert Path(data["views"][0]["mask"]).exists()
    diag = json.loads(Path(result.semantic_diagnostics_path).read_text(encoding="utf-8"))
    assert diag["summary"]["total_views"] == 1
    assert diag["summary"]["diagnosis_counts"]["ok"] == 1


def test_segment_views_mock_backend(tmp_path: Path):
    features_path = _feature_file(tmp_path)
    manifest_path = _render_manifest(tmp_path)
    cfg = load_config(Path(__file__).parents[1] / "configs" / "fast.yaml")
    cfg.rule_extraction.min_seed_faces = 1
    cfg.rule_extraction.min_seed_component_faces = 1
    cfg.geometry.candidate_area_max = 10.0
    cfg.geometry.seed_area_max = 10.0

    segmenter = create_segmenter(
        "mock",
        features_path=features_path,
        cfg=cfg,
        mask_mode="seed_pixels",
    )
    result = segment_views(
        render_manifest_path=manifest_path,
        out_dir=tmp_path / "run",
        segmenter=segmenter,
        prompts=["excavator"],
        features_path=features_path,
        cfg=cfg,
    )

    mask = np.load(result.mask_paths[0])
    expected = np.array([[1, 0], [1, 0]], dtype=bool)
    np.testing.assert_array_equal(mask, expected)
    assert Path(result.overlay_paths[0]).exists()
    assert Path(result.semantic_diagnostics_path).exists()
