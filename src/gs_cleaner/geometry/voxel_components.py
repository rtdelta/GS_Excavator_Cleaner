from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass
class Voxelization:
    origin: np.ndarray
    voxel_size: float
    voxels: np.ndarray


def voxelize(points: np.ndarray, voxel_size: float, origin: np.ndarray | None = None) -> Voxelization:
    if len(points) == 0:
        origin_arr = np.zeros(3, dtype=np.float32) if origin is None else origin.astype(np.float32)
        return Voxelization(origin_arr, voxel_size, np.zeros((0, 3), dtype=np.int32))
    origin_arr = points.min(axis=0).astype(np.float32) if origin is None else origin.astype(np.float32)
    voxels = np.floor((points - origin_arr) / voxel_size).astype(np.int32)
    return Voxelization(origin_arr, float(voxel_size), voxels)


def _neighbor_offsets(connectivity: int = 26) -> list[tuple[int, int, int]]:
    offsets: list[tuple[int, int, int]] = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if (dx, dy, dz) == (0, 0, 0):
                    continue
                if connectivity == 6 and abs(dx) + abs(dy) + abs(dz) != 1:
                    continue
                offsets.append((dx, dy, dz))
    return offsets


def connected_components_from_voxels(
    voxels: np.ndarray,
    min_points: int = 1,
    connectivity: int = 26,
) -> list[np.ndarray]:
    """Return component point-index arrays from integer voxel coordinates."""
    if len(voxels) == 0:
        return []
    voxel_to_points: dict[tuple[int, int, int], list[int]] = {}
    for idx, voxel in enumerate(voxels):
        voxel_to_points.setdefault(tuple(int(v) for v in voxel), []).append(idx)
    unvisited = set(voxel_to_points)
    offsets = _neighbor_offsets(connectivity)
    components: list[np.ndarray] = []
    while unvisited:
        start = unvisited.pop()
        queue: deque[tuple[int, int, int]] = deque([start])
        point_ids: list[int] = []
        while queue:
            voxel = queue.pop()
            point_ids.extend(voxel_to_points[voxel])
            vx, vy, vz = voxel
            for dx, dy, dz in offsets:
                neighbor = (vx + dx, vy + dy, vz + dz)
                if neighbor in unvisited:
                    unvisited.remove(neighbor)
                    queue.append(neighbor)
        if len(point_ids) >= min_points:
            components.append(np.asarray(point_ids, dtype=np.int64))
    components.sort(key=len, reverse=True)
    return components


def unique_voxels(
    voxels: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compress per-face voxel coordinates to unique voxel coordinates.

    The first-stage cleaner frequently starts from millions of face centers,
    but only tens of thousands of occupied voxels. Working on unique voxels
    keeps connected component analysis proportional to occupied space instead
    of proportional to face count.
    """
    if len(voxels) == 0:
        empty = np.zeros((0, 3), dtype=np.int32)
        return empty, np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    unique, inverse, counts = np.unique(
        np.ascontiguousarray(voxels, dtype=np.int32),
        axis=0,
        return_inverse=True,
        return_counts=True,
    )
    return unique.astype(np.int32, copy=False), inverse, counts.astype(np.int64, copy=False)


def connected_components_unique_voxels(
    voxels: np.ndarray,
    weights: np.ndarray | None = None,
    min_weight: int = 1,
    connectivity: int = 26,
) -> list[np.ndarray]:
    """Return components over unique voxel indices, sorted by total weight."""
    if len(voxels) == 0:
        return []
    components = connected_components_from_voxels(voxels, min_points=1, connectivity=connectivity)
    if weights is None:
        weighted = [(component, len(component)) for component in components]
    else:
        weighted = [(component, int(weights[component].sum())) for component in components]
    weighted = [(component, weight) for component, weight in weighted if weight >= min_weight]
    weighted.sort(key=lambda item: item[1], reverse=True)
    return [component for component, _weight in weighted]


def dilate_voxels(voxels: np.ndarray, radius: int) -> set[tuple[int, int, int]]:
    result: set[tuple[int, int, int]] = set()
    if radius <= 0:
        return {tuple(int(v) for v in voxel) for voxel in voxels}
    offsets = [
        (dx, dy, dz)
        for dx in range(-radius, radius + 1)
        for dy in range(-radius, radius + 1)
        for dz in range(-radius, radius + 1)
        if dx * dx + dy * dy + dz * dz <= radius * radius
    ]
    for vx, vy, vz in voxels:
        for dx, dy, dz in offsets:
            result.add((int(vx + dx), int(vy + dy), int(vz + dz)))
    return result


def spherical_offsets(radius: int) -> np.ndarray:
    if radius <= 0:
        return np.zeros((1, 3), dtype=np.int32)
    offsets = [
        (dx, dy, dz)
        for dx in range(-radius, radius + 1)
        for dy in range(-radius, radius + 1)
        for dz in range(-radius, radius + 1)
        if dx * dx + dy * dy + dz * dz <= radius * radius
    ]
    return np.asarray(offsets, dtype=np.int32)


def dilate_voxels_array(
    voxels: np.ndarray,
    radius: int,
    chunk_size: int = 4096,
) -> np.ndarray:
    """Vectorized sparse voxel dilation returning unique voxel coordinates."""
    voxels = np.ascontiguousarray(voxels, dtype=np.int32)
    if len(voxels) == 0:
        return np.zeros((0, 3), dtype=np.int32)
    if radius <= 0:
        return unique_voxels(voxels)[0]

    offsets = spherical_offsets(radius)
    chunks: list[np.ndarray] = []
    for start in range(0, len(voxels), chunk_size):
        expanded = voxels[start : start + chunk_size, None, :] + offsets[None, :, :]
        expanded = expanded.reshape(-1, 3)
        chunks.append(unique_voxels(expanded)[0])
    return unique_voxels(np.concatenate(chunks, axis=0))[0]


def _void_view(voxels: np.ndarray) -> np.ndarray:
    voxels = np.ascontiguousarray(voxels, dtype=np.int32)
    if voxels.ndim != 2 or voxels.shape[1] != 3:
        raise ValueError(f"Expected voxel array with shape (N, 3), got {voxels.shape}")
    dtype = np.dtype((np.void, voxels.dtype.itemsize * voxels.shape[1]))
    return voxels.view(dtype).reshape(-1)


def voxel_membership_mask(
    query_voxels: np.ndarray,
    member_voxels: np.ndarray,
    chunk_size: int = 2_000_000,
) -> np.ndarray:
    """Return whether each query voxel exists in member_voxels."""
    if len(query_voxels) == 0:
        return np.zeros(0, dtype=bool)
    if len(member_voxels) == 0:
        return np.zeros(len(query_voxels), dtype=bool)
    member_keys = _void_view(unique_voxels(member_voxels)[0])
    out = np.zeros(len(query_voxels), dtype=bool)
    for start in range(0, len(query_voxels), chunk_size):
        chunk = query_voxels[start : start + chunk_size]
        out[start : start + len(chunk)] = np.isin(_void_view(chunk), member_keys)
    return out
