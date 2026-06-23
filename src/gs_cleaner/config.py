from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - exercised only in minimal environments
    yaml = None


@dataclass
class PerformanceConfig:
    device: str = "auto"
    fallback: str = "cpu"
    mixed_precision: bool = True
    batch_size: str | int = "auto"
    num_workers: str | int = "auto"
    cache_intermediate: bool = True


@dataclass
class RenderConfig:
    enabled: bool = False
    views: int = 72
    resolution: int = 1536
    face_id_backend: str = "raycast"


@dataclass
class VisionConfig:
    enabled: bool = False
    detector: str = "grounding_dino"
    segmenter: str = "sam2"
    prompts: list[str] = field(default_factory=lambda: ["excavator"])


@dataclass
class RuleStrategyConfig:
    bbox_margin_voxel_factor: float = 1.0
    density_threshold: int = 30


@dataclass
class RuleExtractionConfig:
    enabled: bool = True
    min_seed_faces: int = 1000
    min_seed_component_faces: int = 1000
    warm_red_green_ratio: float = 1.05
    warm_min_saturation: float = 0.20
    bbox_margin_fraction: float = 0.03
    fine_density_voxel_factor: float = 0.25
    fallback_to_broad_seed: bool = True
    strict: RuleStrategyConfig = field(
        default_factory=lambda: RuleStrategyConfig(
            bbox_margin_voxel_factor=1.0,
            density_threshold=40,
        )
    )
    balanced: RuleStrategyConfig = field(
        default_factory=lambda: RuleStrategyConfig(
            bbox_margin_voxel_factor=1.0,
            density_threshold=30,
        )
    )
    completeness: RuleStrategyConfig = field(
        default_factory=lambda: RuleStrategyConfig(
            bbox_margin_voxel_factor=2.0,
            density_threshold=20,
        )
    )


@dataclass
class GeometryConfig:
    voxel_size: float = 0.08
    seed_area_max: float = 0.00025
    candidate_area_max: float = 0.0015
    grow_radius_voxels: int = 5
    max_color_value: float = 0.85
    blue_scene_rejection: bool = True


@dataclass
class UndercarriageRecoveryConfig:
    enabled: bool = True
    x_range: tuple[float, float] = (-2.72, 0.48)
    y_range: tuple[float, float] = (-0.82, 0.70)
    z_range: tuple[float, float] = (-0.78, 0.06)
    area_max: float = 0.0045
    max_color_value: float = 0.95


@dataclass
class RecoveryConfig:
    enabled: bool = True
    undercarriage: UndercarriageRecoveryConfig = field(
        default_factory=UndercarriageRecoveryConfig
    )


@dataclass
class QualityConfig:
    min_faces: int = 300_000
    min_selected_ratio: float = 0.01
    max_selected_ratio: float = 0.85
    max_bbox_volume_growth: float = 1.6
    max_bbox_input_volume_ratio: float = 0.25
    max_far_component_ratio: float = 0.15
    min_faces_per_occupied_voxel: float = 1.0
    min_bbox_occupancy_ratio: float = 0.0005
    score_tie_epsilon: float = 0.002
    completeness_tiebreak: bool = True


@dataclass
class CleanerConfig:
    mode: str = "balanced"
    target: str = "excavator"
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)
    render: RenderConfig = field(default_factory=RenderConfig)
    vision: VisionConfig = field(default_factory=VisionConfig)
    rule_extraction: RuleExtractionConfig = field(default_factory=RuleExtractionConfig)
    geometry: GeometryConfig = field(default_factory=GeometryConfig)
    recovery: RecoveryConfig = field(default_factory=RecoveryConfig)
    quality: QualityConfig = field(default_factory=QualityConfig)


def _as_tuple(value: Any, size: int) -> tuple[float, ...]:
    if value is None:
        raise ValueError("Expected sequence, got None")
    items = tuple(float(v) for v in value)
    if len(items) != size:
        raise ValueError(f"Expected sequence of length {size}, got {len(items)}")
    return items


def _merge_dataclass(cls: type, data: dict[str, Any] | None):
    obj = cls()
    if not data:
        return obj
    for key, value in data.items():
        if not hasattr(obj, key):
            continue
        current = getattr(obj, key)
        if hasattr(current, "__dataclass_fields__"):
            setattr(obj, key, _merge_dataclass(type(current), value))
        elif key.endswith("_range"):
            setattr(obj, key, _as_tuple(value, 2))
        else:
            setattr(obj, key, value)
    return obj


def load_config(path: str | Path) -> CleanerConfig:
    text = Path(path).read_text(encoding="utf-8")
    data = yaml.safe_load(text) if yaml is not None else _minimal_yaml_load(text)
    data = data or {}
    cfg = CleanerConfig()
    for key, value in data.items():
        if key in {
            "performance",
            "render",
            "vision",
            "rule_extraction",
            "geometry",
            "recovery",
            "quality",
        }:
            current = getattr(cfg, key)
            setattr(cfg, key, _merge_dataclass(type(current), value))
        elif hasattr(cfg, key):
            setattr(cfg, key, value)
    return cfg


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value in {"true", "True"}:
        return True
    if value in {"false", "False"}:
        return False
    if value in {"null", "None", "~"}:
        return None
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item.strip()) for item in inner.split(",")]
    try:
        if any(ch in value for ch in [".", "e", "E"]):
            return float(value)
        return int(value)
    except ValueError:
        return value.strip("\"'")


def _minimal_yaml_load(text: str) -> dict[str, Any]:
    """Tiny YAML subset loader for this project's config files.

    It supports nested dictionaries, scalar values, inline lists, and simple
    block lists. PyYAML remains the recommended parser in the deployed env.
    """
    raw_lines = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].rstrip()
        if line.strip():
            raw_lines.append((len(line) - len(line.lstrip(" ")), line.strip()))

    def next_is_list(index: int, indent: int) -> bool:
        j = index + 1
        while j < len(raw_lines):
            nindent, content = raw_lines[j]
            if nindent <= indent:
                return False
            return content.startswith("- ")
        return False

    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    for i, (indent, content) in enumerate(raw_lines):
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if content.startswith("- "):
            if not isinstance(parent, list):
                raise ValueError("List item found outside list context")
            parent.append(_parse_scalar(content[2:]))
            continue
        key, sep, value = content.partition(":")
        if not sep:
            raise ValueError(f"Invalid config line: {content}")
        key = key.strip()
        value = value.strip()
        if value == "":
            container: Any = [] if next_is_list(i, indent) else {}
            parent[key] = container
            stack.append((indent, container))
        else:
            parent[key] = _parse_scalar(value)
    return root


def config_to_dict(cfg: CleanerConfig) -> dict[str, Any]:
    def convert(obj):
        if hasattr(obj, "__dataclass_fields__"):
            return {key: convert(getattr(obj, key)) for key in obj.__dataclass_fields__}
        if isinstance(obj, tuple):
            return list(obj)
        if isinstance(obj, list):
            return [convert(v) for v in obj]
        return obj

    return convert(cfg)
