from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from gs_cleaner.config import CleanerConfig
from gs_cleaner.geometry.face_features import FaceFeatures
from gs_cleaner.geometry.instance_growth import build_instance_mask
from gs_cleaner.quality.metrics import QualityMetrics, evaluate_mask


@dataclass
class StrategyResult:
    name: str
    mask: np.ndarray
    metrics: QualityMetrics


def run_strategies(
    features: FaceFeatures,
    cfg: CleanerConfig,
    face_prob: np.ndarray | None = None,
    strategies: tuple[str, ...] = ("strict", "balanced", "completeness"),
) -> list[StrategyResult]:
    results: list[StrategyResult] = []
    for name in strategies:
        mask = build_instance_mask(features, cfg, face_prob=face_prob, strategy=name)
        metrics = evaluate_mask(features, mask, cfg, strategy=name)
        results.append(StrategyResult(name=name, mask=mask, metrics=metrics))
    return results


def choose_best(results: list[StrategyResult], cfg: CleanerConfig | None = None) -> StrategyResult:
    if not results:
        raise ValueError("No strategy results to choose from")
    accepted = [r for r in results if r.metrics.accepted]
    pool = accepted or results
    best_score = max(r.metrics.score for r in pool)
    tie_epsilon = cfg.quality.score_tie_epsilon if cfg else 0.002
    near_best = [r for r in pool if best_score - r.metrics.score <= tie_epsilon]
    if cfg is not None and not cfg.quality.completeness_tiebreak:
        return max(near_best, key=lambda r: (r.metrics.score, r.metrics.main_component_ratio))
    return max(
        near_best,
        key=lambda r: (
            r.metrics.selected_faces,
            r.metrics.main_component_ratio,
            r.metrics.faces_per_occupied_voxel,
        ),
    )
