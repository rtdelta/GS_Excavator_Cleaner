from __future__ import annotations

from pathlib import Path

import numpy as np

from gs_cleaner.config import load_config
from gs_cleaner.geometry.face_features import compute_face_features, save_features
from gs_cleaner.pipeline import run_features_pipeline


def _box_mesh(min_corner, max_corner):
    x0, y0, z0 = min_corner
    x1, y1, z1 = max_corner
    v = np.array(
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
    f = np.array(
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
    return v, f


def test_run_features_pipeline(tmp_path: Path):
    # Build a simple object made from several boxes plus far-away noise.
    vertices = []
    faces = []
    colors = []
    offset = 0
    for mn, mx in [
        ((-2.0, -0.4, -0.2), (0.0, 0.4, 0.8)),
        ((-2.1, -0.5, -0.5), (0.2, 0.5, -0.2)),
        ((-0.4, -1.2, -0.1), (1.4, -0.9, 0.1)),
    ]:
        v, f = _box_mesh(mn, mx)
        vertices.append(v)
        faces.append(f + offset)
        colors.append(np.full((len(v), 4), [0.08, 0.06, 0.05, 1.0], dtype=np.float32))
        offset += len(v)
    noise_v, noise_f = _box_mesh((8, 8, 8), (9, 9, 9))
    vertices.append(noise_v)
    faces.append(noise_f + offset)
    colors.append(np.full((len(noise_v), 4), [0.05, 0.07, 0.12, 1.0], dtype=np.float32))

    vertices_arr = np.concatenate(vertices, axis=0)
    faces_arr = np.concatenate(faces, axis=0)
    colors_arr = np.concatenate(colors, axis=0)
    features = compute_face_features(vertices_arr, faces_arr, colors_arr)
    feature_path = tmp_path / "features.npz"
    save_features(feature_path, features)

    cfg = load_config(Path(__file__).parents[1] / "configs" / "fast.yaml")
    cfg.quality.min_faces = 1
    cfg.geometry.seed_area_max = 10.0
    cfg.geometry.candidate_area_max = 10.0
    report = run_features_pipeline(feature_path, cfg, tmp_path / "run")
    assert Path(report["best_mask"]).exists()
    assert report["input_faces"] == len(faces_arr)
    assert report["best_strategy"] in {"strict", "balanced", "completeness"}

