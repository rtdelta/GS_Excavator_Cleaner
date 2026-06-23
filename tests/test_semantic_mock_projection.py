from __future__ import annotations

from pathlib import Path

import numpy as np

from gs_cleaner.config import load_config
from gs_cleaner.geometry.face_features import compute_face_features, save_features
from gs_cleaner.pipeline import run_features_pipeline
from gs_cleaner.semantic.mock_projection import run_semantic_mock_projection


def _box_mesh(min_corner, max_corner):
    x0, y0, z0 = min_corner
    x1, y1, z1 = max_corner
    vertices = np.array(
        [
            [x0, y0, z0],
            [x1, y0, z0],
            [x1, y1, z0],
            [x0, y1, z0],
            [x0, y0, z1],
            [x1, y0, z1],
            [x1, y1, z1],
            [x0, y1, z1],
        ],
        dtype=np.float32,
    )
    faces = np.array(
        [
            [0, 1, 2],
            [0, 2, 3],
            [4, 6, 5],
            [4, 7, 6],
            [0, 4, 5],
            [0, 5, 1],
            [1, 5, 6],
            [1, 6, 2],
            [2, 6, 7],
            [2, 7, 3],
            [3, 7, 4],
            [3, 4, 0],
        ],
        dtype=np.int32,
    )
    return vertices, faces


def _feature_file(tmp_path: Path) -> Path:
    vertices = []
    faces = []
    colors = []
    offset = 0
    specs = [
        ((-1.0, -0.5, -0.3), (0.8, 0.5, 0.4), [0.80, 0.36, 0.08, 1.0]),
        ((-0.1, -0.1, 0.3), (1.4, 0.1, 0.5), [0.75, 0.35, 0.07, 1.0]),
        ((5.0, 5.0, 5.0), (6.0, 6.0, 6.0), [0.04, 0.08, 0.18, 1.0]),
    ]
    for mn, mx, color in specs:
        v, f = _box_mesh(mn, mx)
        vertices.append(v)
        faces.append(f + offset)
        colors.append(np.full((len(v), 4), color, dtype=np.float32))
        offset += len(v)

    features = compute_face_features(
        np.concatenate(vertices, axis=0),
        np.concatenate(faces, axis=0),
        np.concatenate(colors, axis=0),
    )
    feature_path = tmp_path / "mesh_features.npz"
    save_features(feature_path, features)
    return feature_path


def test_semantic_mock_projection_outputs_face_probability(tmp_path: Path):
    feature_path = _feature_file(tmp_path)
    cfg = load_config(Path(__file__).parents[1] / "configs" / "fast.yaml")
    cfg.quality.min_faces = 1
    cfg.geometry.seed_area_max = 10.0
    cfg.geometry.candidate_area_max = 10.0
    cfg.rule_extraction.min_seed_faces = 1
    cfg.rule_extraction.min_seed_component_faces = 1

    result = run_semantic_mock_projection(
        feature_path,
        cfg,
        tmp_path / "semantic",
        views=4,
        resolution=80,
        mask_mode="valid",
        point_radius=0,
    )

    assert Path(result.face_prob_path).exists()
    assert Path(result.metadata_path).exists()
    data = np.load(result.face_prob_path)
    assert data["face_prob"].shape == (36,)
    assert int(data["visible_count"].sum()) > 0
    assert int((data["face_prob"] > 0).sum()) > 0
    assert len(result.face_id_paths) == 4
    assert len(result.mask_png_paths) == 4


def test_run_features_accepts_semantic_mock_face_probability(tmp_path: Path):
    feature_path = _feature_file(tmp_path)
    cfg = load_config(Path(__file__).parents[1] / "configs" / "fast.yaml")
    cfg.quality.min_faces = 1
    cfg.geometry.seed_area_max = 10.0
    cfg.geometry.candidate_area_max = 10.0
    cfg.rule_extraction.min_seed_faces = 1
    cfg.rule_extraction.min_seed_component_faces = 1

    semantic = run_semantic_mock_projection(
        feature_path,
        cfg,
        tmp_path / "semantic",
        views=3,
        resolution=80,
        mask_mode="valid",
        point_radius=0,
    )
    report = run_features_pipeline(
        feature_path,
        cfg,
        tmp_path / "run",
        face_prob_path=semantic.face_prob_path,
    )

    assert Path(report["best_mask"]).exists()
    assert report["input_faces"] == 36
    assert report["best_strategy"] in {"strict", "balanced", "completeness"}
