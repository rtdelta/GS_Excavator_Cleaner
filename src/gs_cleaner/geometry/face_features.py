from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class FaceFeatures:
    vertices: np.ndarray
    faces: np.ndarray
    centers: np.ndarray
    areas: np.ndarray
    colors: np.ndarray | None = None
    normals: np.ndarray | None = None
    face_index: np.ndarray | None = None

    @property
    def face_count(self) -> int:
        return int(self.faces.shape[0])

    @property
    def vertex_count(self) -> int:
        return int(self.vertices.shape[0])

    def bbox(self, mask: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        pts = self.centers if mask is None else self.centers[mask]
        if len(pts) == 0:
            return np.zeros(3, dtype=np.float32), np.zeros(3, dtype=np.float32)
        return pts.min(axis=0), pts.max(axis=0)


def compute_face_features(
    vertices: np.ndarray,
    faces: np.ndarray,
    vertex_colors: np.ndarray | None = None,
) -> FaceFeatures:
    tri = vertices[faces]
    centers = tri.mean(axis=1).astype(np.float32)
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    doubled_area = np.linalg.norm(normals, axis=1)
    areas = (doubled_area * 0.5).astype(np.float32)
    normal_len = np.maximum(doubled_area, 1e-12)[:, None]
    normals = (normals / normal_len).astype(np.float32)
    colors = None
    if vertex_colors is not None:
        colors = vertex_colors[faces, :3].mean(axis=1).astype(np.float32)
    return FaceFeatures(
        vertices=vertices.astype(np.float32),
        faces=faces.astype(np.int32),
        centers=centers,
        areas=areas,
        colors=colors,
        normals=normals,
        face_index=np.arange(len(faces), dtype=np.int32),
    )


def load_features(path: str | Path) -> FaceFeatures:
    data = np.load(path)
    colors = data["colors"] if "colors" in data.files else None
    normals = data["normals"] if "normals" in data.files else None
    face_index = data["face_index"] if "face_index" in data.files else None
    return FaceFeatures(
        vertices=data["vertices"].astype(np.float32),
        faces=data["faces"].astype(np.int32),
        centers=data["centers"].astype(np.float32),
        areas=data["areas"].astype(np.float32),
        colors=colors.astype(np.float32) if colors is not None else None,
        normals=normals.astype(np.float32) if normals is not None else None,
        face_index=face_index.astype(np.int32) if face_index is not None else None,
    )


def save_features(path: str | Path, features: FaceFeatures) -> None:
    payload = {
        "vertices": features.vertices.astype(np.float32),
        "faces": features.faces.astype(np.int32),
        "centers": features.centers.astype(np.float32),
        "areas": features.areas.astype(np.float32),
    }
    if features.colors is not None:
        payload["colors"] = features.colors.astype(np.float32)
    if features.normals is not None:
        payload["normals"] = features.normals.astype(np.float32)
    if features.face_index is not None:
        payload["face_index"] = features.face_index.astype(np.int32)
    np.savez_compressed(path, **payload)

