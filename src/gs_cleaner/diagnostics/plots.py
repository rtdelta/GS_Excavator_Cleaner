from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from gs_cleaner.geometry.face_features import FaceFeatures


AXES = {
    "xy": (0, 1),
    "xz": (0, 2),
    "yz": (1, 2),
}


def plot_mask_projection(
    features: FaceFeatures,
    mask: np.ndarray,
    output_dir: str | Path,
    prefix: str,
    max_points: int = 300_000,
) -> dict[str, str]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    ids = np.nonzero(mask)[0]
    if len(ids) == 0:
        return {}
    rng = np.random.default_rng(260622)
    if len(ids) > max_points:
        ids = rng.choice(ids, max_points, replace=False)
    pts = features.centers[ids]
    if features.colors is not None:
        colors = np.clip(features.colors[ids] * 4.0, 0.0, 1.0)
    else:
        colors = np.full((len(ids), 3), 0.75, dtype=np.float32)
    paths: dict[str, str] = {}
    for name, axes in AXES.items():
        fig, ax = plt.subplots(figsize=(12, 8), dpi=150)
        ax.scatter(
            pts[:, axes[0]],
            pts[:, axes[1]],
            s=0.2,
            c=colors,
            alpha=0.65,
            linewidths=0,
        )
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("xyz"[axes[0]])
        ax.set_ylabel("xyz"[axes[1]])
        ax.set_title(f"{prefix} {name}")
        fig.tight_layout()
        path = output / f"{prefix}_{name}.png"
        fig.savefig(path)
        plt.close(fig)
        paths[name] = str(path)
    return paths

