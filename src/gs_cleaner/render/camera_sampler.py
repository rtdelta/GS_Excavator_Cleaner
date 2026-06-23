from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class CameraView:
    name: str
    position: np.ndarray
    target: np.ndarray
    up: np.ndarray
    fov_degrees: float = 45.0


def sample_orbit_views(
    bbox_min: np.ndarray,
    bbox_max: np.ndarray,
    count: int,
    elevation_degrees: tuple[float, ...] = (10.0, 25.0, 45.0),
) -> list[CameraView]:
    """Generate deterministic orbit views around an object bbox."""
    center = (bbox_min + bbox_max) * 0.5
    dims = bbox_max - bbox_min
    radius = float(np.linalg.norm(dims) * 1.8 + 1e-3)
    views: list[CameraView] = []
    rings = max(1, len(elevation_degrees))
    per_ring = max(1, int(np.ceil(count / rings)))
    for ring, elev in enumerate(elevation_degrees):
        elev_rad = np.deg2rad(elev)
        for i in range(per_ring):
            if len(views) >= count:
                break
            az = 2.0 * np.pi * i / per_ring + ring * np.pi / per_ring
            direction = np.array(
                [
                    np.cos(elev_rad) * np.cos(az),
                    np.cos(elev_rad) * np.sin(az),
                    np.sin(elev_rad),
                ],
                dtype=np.float32,
            )
            position = center + direction * radius
            views.append(
                CameraView(
                    name=f"view_{len(views):04d}",
                    position=position.astype(np.float32),
                    target=center.astype(np.float32),
                    up=np.array([0.0, 0.0, 1.0], dtype=np.float32),
                )
            )
    return views

