from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class FaceVoteResult:
    visible_count: np.ndarray
    hit_count: np.ndarray
    face_prob: np.ndarray


def accumulate_face_votes(
    face_id_paths: list[str | Path],
    mask_paths: list[str | Path],
    face_count: int,
    output_path: str | Path | None = None,
    invalid_face_id: int = -1,
) -> FaceVoteResult:
    """Accumulate per-face visibility and mask hits from face-id images.

    face_id arrays are expected to be int32 HxW, and masks boolean or uint8 HxW.
    The implementation uses numpy bincount and can be swapped with CuPy for GPU.
    """
    visible = np.zeros(face_count, dtype=np.int32)
    hits = np.zeros(face_count, dtype=np.int32)
    if len(face_id_paths) != len(mask_paths):
        raise ValueError("face_id_paths and mask_paths must have equal length")
    for fid_path, mask_path in zip(face_id_paths, mask_paths, strict=True):
        face_id = np.load(fid_path).astype(np.int64).reshape(-1)
        mask = np.load(mask_path).astype(bool).reshape(-1)
        valid = (face_id >= 0) & (face_id != invalid_face_id) & (face_id < face_count)
        if valid.any():
            visible += np.bincount(face_id[valid], minlength=face_count).astype(np.int32)
        hit_valid = valid & mask
        if hit_valid.any():
            hits += np.bincount(face_id[hit_valid], minlength=face_count).astype(np.int32)
    prob = hits.astype(np.float32) / np.maximum(visible, 1).astype(np.float32)
    result = FaceVoteResult(visible, hits, prob)
    if output_path:
        np.savez_compressed(
            output_path,
            visible_count=visible,
            mask_hit_count=hits,
            face_prob=prob,
        )
    return result

