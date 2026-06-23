from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class RasterizedView:
    face_id: np.ndarray
    depth: np.ndarray | None = None
    normal: np.ndarray | None = None


class GpuRasterizerUnavailable(RuntimeError):
    pass


class FaceIdRasterizer:
    """Interface for GPU face-id rendering.

    v01 defines the stable API. Production backends can be implemented with
    nvdiffrast or PyTorch3D without touching the downstream fusion code.
    """

    def __init__(self, backend: str = "auto") -> None:
        self.backend = backend
        self._impl = None
        if backend in {"auto", "nvdiffrast"}:
            try:
                import nvdiffrast.torch as dr  # type: ignore

                self._impl = dr
            except Exception:
                self._impl = None
        if self._impl is None:
            raise GpuRasterizerUnavailable(
                "GPU face-id rasterizer is not installed. Use Blender ray_cast fallback."
            )

    def render_face_id_batch(self, *_args, **_kwargs) -> list[RasterizedView]:
        raise NotImplementedError(
            "nvdiffrast/PyTorch3D implementation is intentionally separated from v01 MVP."
        )

