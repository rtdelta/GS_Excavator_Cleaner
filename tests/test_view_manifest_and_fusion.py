from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from gs_cleaner.config import load_config
from gs_cleaner.geometry.face_features import compute_face_features, save_features
from gs_cleaner.render.view_manifest import build_view_manifest
from gs_cleaner.semantic.fuse_masks import fuse_masks_from_manifest


def _triangle_features(tmp_path: Path) -> Path:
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


def test_build_view_manifest(tmp_path: Path):
    features_path = _triangle_features(tmp_path)
    cfg = load_config(Path(__file__).parents[1] / "configs" / "fast.yaml")
    cfg.rule_extraction.min_seed_faces = 1
    cfg.rule_extraction.min_seed_component_faces = 1
    cfg.geometry.seed_area_max = 10.0
    cfg.geometry.candidate_area_max = 10.0

    manifest = build_view_manifest(features_path, cfg, views=5, resolution=64)

    assert manifest["schema"] == "gs_cleaner.view_manifest.v1"
    assert manifest["face_count"] == 2
    assert manifest["resolution"] == 64
    assert len(manifest["views"]) == 5
    assert manifest["bbox_source"] in {"construction_color_seed", "full_feature_bbox"}


def test_fuse_masks_from_manifest(tmp_path: Path):
    features_path = _triangle_features(tmp_path)
    render_dir = tmp_path / "renders"
    mask_dir = tmp_path / "masks"
    render_dir.mkdir()
    mask_dir.mkdir()

    face_id = np.array([[0, 1], [1, -1]], dtype=np.int32)
    mask = np.array([[1, 0], [1, 0]], dtype=bool)
    face_id_path = render_dir / "view_0000_face_id.npy"
    mask_path = mask_dir / "view_0000_mask.npy"
    np.save(face_id_path, face_id)
    np.save(mask_path, mask)

    manifest = {
        "schema": "gs_cleaner.render_manifest.v1",
        "views": [
            {
                "name": "view_0000",
                "face_id": str(face_id_path),
                "mask": str(mask_path),
            }
        ],
    }
    manifest_path = tmp_path / "render_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = fuse_masks_from_manifest(
        features_path=features_path,
        manifest_path=manifest_path,
        output_path=tmp_path / "fusion" / "face_prob.npz",
    )

    assert Path(result.summary_path).exists()
    assert result.summary["visible_faces"] == 2
    assert result.summary["hit_faces"] == 2
    data = np.load(result.face_prob_path)
    np.testing.assert_array_equal(data["visible_count"], np.array([1, 2], dtype=np.int32))
    np.testing.assert_array_equal(data["mask_hit_count"], np.array([1, 1], dtype=np.int32))
    np.testing.assert_allclose(data["face_prob"], np.array([1.0, 0.5], dtype=np.float32))
