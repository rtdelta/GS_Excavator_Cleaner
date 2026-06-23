from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from gs_cleaner.visibility.probe import analyze_visibility_probe


def _write_manifest(tmp_path: Path, name: str, face_id: np.ndarray) -> Path:
    render_dir = tmp_path / name
    render_dir.mkdir()
    face_id_path = render_dir / "view_0000_face_id.npy"
    np.save(face_id_path, face_id.astype(np.int32))
    manifest = {
        "schema": "gs_cleaner.render_manifest.v1",
        "views": [
            {
                "name": "view_0000",
                "face_id": str(face_id_path),
                "visible_pixels": int((face_id >= 0).sum()),
            }
        ],
    }
    manifest_path = render_dir / "render_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path


def _candidate_mask(tmp_path: Path) -> Path:
    path = tmp_path / "candidate_mask.npz"
    np.savez_compressed(path, mask=np.array([True, True, False, False], dtype=bool))
    return path


def test_visibility_probe_recommends_candidate_only_for_occlusion(tmp_path: Path):
    mask_path = _candidate_mask(tmp_path)
    full = _write_manifest(
        tmp_path,
        "full",
        np.array([[2, 2, 2, 2], [2, 2, 2, 2]], dtype=np.int32),
    )
    candidate = _write_manifest(
        tmp_path,
        "candidate",
        np.array([[0, 0, 1, 1], [0, 1, 1, 0]], dtype=np.int32),
    )

    result = analyze_visibility_probe(
        full,
        candidate,
        mask_path,
        tmp_path / "probe.json",
        occlusion_threshold=0.60,
        min_candidate_pixels=1,
    )

    assert result.recommended_render_scope == "candidate_only"
    assert result.confidence == "high"
    assert result.occlusion_ratio == 1.0


def test_visibility_probe_recommends_full_when_candidate_visible(tmp_path: Path):
    mask_path = _candidate_mask(tmp_path)
    full = _write_manifest(
        tmp_path,
        "full",
        np.array([[0, 0, 1, 2], [0, 1, 2, 2]], dtype=np.int32),
    )
    candidate = _write_manifest(
        tmp_path,
        "candidate",
        np.array([[0, 0, 1, 2], [0, 1, 2, 2]], dtype=np.int32),
    )

    result = analyze_visibility_probe(
        full,
        candidate,
        mask_path,
        tmp_path / "probe.json",
        occlusion_threshold=0.60,
        min_candidate_pixels=1,
    )

    assert result.recommended_render_scope == "full"
    assert result.occlusion_ratio == 0.0


def test_visibility_probe_keeps_candidate_scope_when_low_resolution_signal_is_small(
    tmp_path: Path,
):
    mask_path = _candidate_mask(tmp_path)
    full = _write_manifest(
        tmp_path,
        "full",
        np.array([[0, 2, 2, 2], [2, 2, 2, 2]], dtype=np.int32),
    )
    candidate = _write_manifest(
        tmp_path,
        "candidate",
        np.array([[0, 0, 1, 1], [0, 1, 1, 0]], dtype=np.int32),
    )

    result = analyze_visibility_probe(
        full,
        candidate,
        mask_path,
        tmp_path / "probe.json",
        occlusion_threshold=0.60,
        min_candidate_pixels=64,
    )

    assert result.recommended_render_scope == "candidate_only"
    assert result.confidence == "low"
