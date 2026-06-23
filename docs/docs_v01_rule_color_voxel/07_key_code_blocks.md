# 关键代码块导读

本页摘录当前项目最关键的代码片段，并说明每段在整体流程中的作用。代码以当前实现为准，文件路径均相对于项目根目录。

## 1. CLI 子命令定义

文件：

```text
src/gs_cleaner/cli.py
```

关键代码：

```python
run = sub.add_parser("run", help="Run the full Blender -> features -> mask -> rebuild pipeline")
run.add_argument("--input", required=True, help="Input .blend file")
run.add_argument("--object", required=True, help="Source mesh object name inside Blender")
run.add_argument("--config", required=True, help="YAML config")
run.add_argument("--out", required=True, help="Run output directory")
run.add_argument("--blender", default=None, help="Blender executable path")
run.add_argument("--output-blend", default=None, help="Optional final .blend output path")

rf = sub.add_parser("run-features", help="Run only from exported mesh_features.npz")
rf.add_argument("--features", required=True, help="mesh_features.npz")
rf.add_argument("--config", required=True, help="YAML config")
rf.add_argument("--out", required=True, help="Run output directory")
rf.add_argument("--face-prob", default=None, help="Optional face probability npz")
```

说明：

```text
run:
  完整流程，从 .blend 到 output_clean.blend。

run-features:
  从 mesh_features.npz 续跑，只执行规则清理和报告生成。
```

## 2. 完整 pipeline 编排

文件：

```text
src/gs_cleaner/pipeline.py
```

关键代码：

```python
subprocess.run(
    [
        blender_exe,
        "--background",
        str(input_blend),
        "--python",
        str(export_script),
        "--",
        "--object",
        object_name,
        "--out",
        str(features_path),
    ],
    check=True,
)
report = run_features_pipeline(features_path, cfg, out_dir)
best_mask = report["best_mask"]
subprocess.run(
    [
        blender_exe,
        "--background",
        str(input_blend),
        "--python",
        str(rebuild_script),
        "--",
        "--object",
        object_name,
        "--mask",
        str(best_mask),
        "--out",
        str(output_blend_path),
    ],
    check=True,
)
```

说明：

```text
这段代码说明 Python 主流程并不直接修改 .blend。
真正读写 Blender 文件的部分交给 Blender 后台脚本。
Python 主流程负责调度和算法。
```

## 3. features-only 主流程

文件：

```text
src/gs_cleaner/pipeline.py
```

关键代码：

```python
features = load_features(features_path)

face_prob = None
if face_prob_path:
    data = np.load(face_prob_path)
    face_prob = data["face_prob"].astype(np.float32)

results = run_strategies(features, cfg, face_prob=face_prob)
best = choose_best(results, cfg)
```

说明：

```text
load_features:
  读取 Blender 导出的面片特征。

face_prob:
  为未来多视角神经分割回投预留。

run_strategies:
  生成 strict/balanced/completeness。

choose_best:
  根据 quality metrics 选择最佳 mask。
```

## 4. 报告中的 quality_gate

文件：

```text
src/gs_cleaner/pipeline.py
```

关键代码：

```python
"quality_gate": {
    "accepted": best.metrics.accepted,
    "warnings": best.metrics.warnings,
    "selected_faces": best.metrics.selected_faces,
    "selected_ratio": best.metrics.selected_ratio,
    "main_component_ratio": best.metrics.main_component_ratio,
    "bbox_input_volume_ratio": best.metrics.bbox_input_volume_ratio,
    "faces_per_occupied_voxel": best.metrics.faces_per_occupied_voxel,
    "bbox_occupancy_ratio": best.metrics.bbox_occupancy_ratio,
}
```

说明：

```text
quality_gate 是给用户和自动回归脚本看的摘要。
完整策略指标仍保存在 strategies 列表中。
```

## 5. Blender 导出 face 特征

文件：

```text
scripts/blender_export.py
```

关键代码：

```python
coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
mesh.vertices.foreach_get("co", coords)
vertices = coords.reshape((-1, 3))
faces, face_index = get_triangle_faces(mesh)
tri = vertices[faces]
centers = tri.mean(axis=1).astype(np.float32)
normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
doubled_area = np.linalg.norm(normals, axis=1)
areas = (doubled_area * 0.5).astype(np.float32)
normals = (normals / np.maximum(doubled_area, 1e-12)[:, None]).astype(np.float32)
colors = get_face_colors(mesh, faces, args.color_attribute)
```

说明：

```text
foreach_get:
  Blender Python 中高效批量读取数据的方式。

centers:
  后续所有 voxel 化和 bbox 都基于 face center。

areas:
  用于过滤异常大面和候选面。

colors:
  当前规则颜色种子的核心输入。
```

## 6. FaceFeatures 数据结构

文件：

```text
src/gs_cleaner/geometry/face_features.py
```

关键代码：

```python
@dataclass
class FaceFeatures:
    vertices: np.ndarray
    faces: np.ndarray
    centers: np.ndarray
    areas: np.ndarray
    colors: np.ndarray | None = None
    normals: np.ndarray | None = None
    face_index: np.ndarray | None = None
```

说明：

```text
FaceFeatures 是算法阶段的统一输入。
Blender 特有对象在导出后转为 NumPy 数组，算法不再依赖 bpy。
```

## 7. 颜色统计

文件：

```text
src/gs_cleaner/geometry/instance_growth.py
```

关键代码：

```python
rgb = features.colors[:, :3]
mx = rgb.max(axis=1)
mn = rgb.min(axis=1)
sat = (mx - mn) / np.maximum(mx, 1e-6)
```

说明：

```text
mx:
  最大颜色通道。

sat:
  饱和度，用于区分明显涂装/锈色和灰雾点。
```

## 8. 蓝色环境点排除

文件：

```text
src/gs_cleaner/geometry/instance_growth.py
```

关键代码：

```python
return (b > r * 1.18) & (b > g * 1.03) & (mx > 0.08) & (sat > 0.12)
```

说明：

```text
用于排除当前样本中明显偏蓝/青蓝的环境重建点。
```

## 9. 强施工机械颜色种子

文件：

```text
src/gs_cleaner/geometry/instance_growth.py
```

关键代码：

```python
rules = cfg.rule_extraction
warm_surface = (r > g * rules.warm_red_green_ratio) & (sat > rules.warm_min_saturation)
return (
    warm_surface
    & (features.areas < cfg.geometry.candidate_area_max)
    & ~blue_scene_mask(features)
)
```

说明：

```text
这个 seed 不是完整目标 mask。
它的作用是找到可靠的挖掘机主体核心。
```

## 10. voxel 压缩

文件：

```text
src/gs_cleaner/geometry/voxel_components.py
```

关键代码：

```python
unique, inverse, counts = np.unique(
    np.ascontiguousarray(voxels, dtype=np.int32),
    axis=0,
    return_inverse=True,
    return_counts=True,
)
```

说明：

```text
把百万级 face voxel 压缩成唯一 voxel。
counts 表示每个 voxel 中有多少 face，是后续加权连通的依据。
```

## 11. 加权 voxel 连通

文件：

```text
src/gs_cleaner/geometry/voxel_components.py
```

关键代码：

```python
components = connected_components_from_voxels(voxels, min_points=1, connectivity=connectivity)
weighted = [(component, int(weights[component].sum())) for component in components]
weighted = [(component, weight) for component, weight in weighted if weight >= min_weight]
weighted.sort(key=lambda item: item[1], reverse=True)
return [component for component, _weight in weighted]
```

说明：

```text
选择组件时按 face 数量权重，而不只是 voxel 数量。
这能偏向真实密集表面，减少稀疏环境雾点影响。
```

## 12. 主体 bbox + 密度补全

文件：

```text
src/gs_cleaner/geometry/instance_growth.py
```

关键代码：

```python
strategy_cfg = getattr(rules, strategy, rules.balanced)
margin_abs = cfg.geometry.voxel_size * strategy_cfg.bbox_margin_voxel_factor
density_threshold = strategy_cfg.density_threshold
margin = np.maximum(margin_abs, bbox_dims * rules.bbox_margin_fraction)
bbox_min = bbox_min - margin
bbox_max = bbox_max + margin
```

说明：

```text
不同策略通过 margin 和 density_threshold 控制完整性/去噪取舍。
```

## 13. 最终 mask 公式

文件：

```text
src/gs_cleaner/geometry/instance_growth.py
```

关键代码：

```python
fine_voxel = max(cfg.geometry.voxel_size * rules.fine_density_voxel_factor, 1e-4)
density = _face_voxel_density(features.centers, fine_voxel)
mask = base_candidate & (seed | (density >= density_threshold))
```

说明：

这是当前规则版最关键的一行：

```text
base_candidate:
  必须在主体 bbox 内，并通过面积/颜色/蓝色排除。

seed:
  强暖色挖掘机种子，无条件保留。

density >= threshold:
  非暖色点只有局部足够密集才作为目标表面补全。
```

## 14. fallback broad seed

文件：

```text
src/gs_cleaner/geometry/instance_growth.py
```

关键代码：

```python
if face_prob is None and cfg.rule_extraction.enabled:
    mask = _build_mask_from_construction_seed(features, cfg, strategy)
    if mask is not None:
        return mask
    if not cfg.rule_extraction.fallback_to_broad_seed:
        return np.zeros(features.face_count, dtype=bool)
return _build_mask_from_broad_seed_growth(features, cfg, face_prob=face_prob, strategy=strategy)
```

说明：

```text
主路径失败时才进入 broad seed。
这让当前样本优先使用更稳的强颜色核心逻辑。
```

## 15. 质检 accepted 判定

文件：

```text
src/gs_cleaner/quality/metrics.py
```

关键代码：

```python
if selected < cfg.quality.min_faces:
    accepted = False
if selected / total < cfg.quality.min_selected_ratio:
    accepted = False
if selected / total > cfg.quality.max_selected_ratio:
    accepted = False
if bbox_input_ratio > cfg.quality.max_bbox_input_volume_ratio:
    accepted = False
if far_ratio > cfg.quality.max_far_component_ratio:
    accepted = False
```

说明：

```text
这些规则不是为了直接选择最优，而是先排除明显不可信候选。
```

## 16. 质检 score

文件：

```text
src/gs_cleaner/quality/metrics.py
```

关键代码：

```python
score = float(
    face_term * 0.24
    + main_ratio * 0.34
    + compact_term * 0.12
    + density_term * 0.16
    + occupancy_term * 0.08
    + ratio_term * 0.06
)
if not accepted:
    score -= 0.5
```

说明：

```text
score 综合考虑：
  - 面数足够
  - 主体连通
  - bbox 紧凑
  - voxel 密度
  - bbox 占据率
  - 输出比例不过大
```

## 17. 完整性优先选择

文件：

```text
src/gs_cleaner/quality/strategy_selector.py
```

关键代码：

```python
best_score = max(r.metrics.score for r in pool)
tie_epsilon = cfg.quality.score_tie_epsilon if cfg else 0.002
near_best = [r for r in pool if best_score - r.metrics.score <= tie_epsilon]
return max(
    near_best,
    key=lambda r: (
        r.metrics.selected_faces,
        r.metrics.main_component_ratio,
        r.metrics.faces_per_occupied_voxel,
    ),
)
```

说明：

```text
当多个候选分数接近，优先输出 face 更多的候选。
这对应当前阶段“优先保证挖掘机完整性”的目标。
```

## 18. Blender 重建新 mesh

文件：

```text
scripts/blender_rebuild.py
```

关键代码：

```python
selected_ids = np.nonzero(mask)[0]
selected_faces = faces[selected_ids]
unique_vertices, inverse = np.unique(selected_faces.reshape(-1), return_inverse=True)
new_vertices = vertices[unique_vertices].astype(np.float32)
new_faces = inverse.astype(np.int32)
```

说明：

```text
只保留 mask 选中的 face。
重新压缩 vertex index，避免输出 mesh 引用未使用顶点。
```

## 19. 输出对象属性

文件：

```text
scripts/blender_rebuild.py
```

关键代码：

```python
obj["source_object"] = src.name
obj["cleanup_method"] = "gs_cleaner_v01_single_instance"
obj["has_part_segmentation"] = False
obj["has_rig"] = False
obj["vertex_color_preserved_as_data"] = args.color_attribute if attr else ""
obj["material_uses_vertex_color"] = False
```

说明：

```text
明确标记当前输出是第一阶段单体清理结果：
不包含部件分割、不包含骨骼、不使用顶点色驱动材质。
```

## 20. baseline 对比核心

文件：

```text
scripts/compare_runs.py
```

关键代码：

```python
for path, rule in baseline.get("relative_metrics", {}).items():
    expected = float(rule["expected"])
    tolerance = float(rule["max_relative_delta"])
    actual = float(get_nested(report, path))
    delta = abs(actual - expected) / max(abs(expected), 1e-12)
```

说明：

```text
baseline 不要求每个数字完全相同。
它允许合理浮动，但会拦截明显退化。
```

