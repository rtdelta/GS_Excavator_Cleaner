# 配置参数参考

项目配置文件位于：

```text
configs/fast.yaml
configs/balanced.yaml
configs/quality.yaml
```

配置读取入口：

```text
src/gs_cleaner/config.py
  load_config()
  CleanerConfig
```

当前推荐默认配置：

```text
configs/balanced.yaml
```

## 1. 总体结构

YAML 顶层结构：

```yaml
mode: balanced
target: excavator

performance: ...
render: ...
vision: ...
rule_extraction: ...
geometry: ...
recovery: ...
quality: ...
```

对应 Python dataclass：

```text
CleanerConfig
  PerformanceConfig
  RenderConfig
  VisionConfig
  RuleExtractionConfig
  GeometryConfig
  RecoveryConfig
  QualityConfig
```

## 2. mode / target

```yaml
mode: balanced
target: excavator
```

| 参数 | 含义 |
|---|---|
| `mode` | 当前配置模式名，用于报告记录。常见值：`fast`、`balanced`、`quality`。 |
| `target` | 目标语义类别。当前规则版主要用于报告记录；视觉模型接入后会用于 prompt/目标类别。 |

## 3. performance

```yaml
performance:
  device: auto
  fallback: cpu
  mixed_precision: true
  batch_size: auto
  num_workers: auto
  cache_intermediate: true
```

当前 v01 规则流程主要使用 CPU + NumPy。此配置预留给 GPU / 多视角模型流程。

| 参数 | 默认 | 含义 |
|---|---:|---|
| `device` | `auto` | 设备选择。当前 `detect_device()` 会检测 CUDA 是否可用。 |
| `fallback` | `cpu` | GPU 不可用时的回退设备。 |
| `mixed_precision` | `true` | 预留给模型推理和 GPU 计算。 |
| `batch_size` | `auto` | 预留给多视角渲染/模型推理批量大小。 |
| `num_workers` | `auto` | 预留给并行任务。 |
| `cache_intermediate` | `true` | 是否保留中间文件；当前实际会保留 `mesh_features.npz`、mask、报告和诊断图。 |

## 4. render

```yaml
render:
  enabled: false
  views: 72
  resolution: 1536
  face_id_backend: raycast
```

当前规则版不依赖多视角渲染。该配置用于后续神经分割 + 3D 回投流程。

| 参数 | 含义 |
|---|---|
| `enabled` | 是否启用多视角渲染。当前默认 false。 |
| `views` | 视角数量。fast=24、balanced=72、quality=144。 |
| `resolution` | 渲染分辨率。 |
| `face_id_backend` | face-id 生成后端，当前可记录 `raycast` 或 `gpu_rasterizer`。 |

## 5. vision

```yaml
vision:
  enabled: false
  detector: grounding_dino
  segmenter: sam2
  prompts:
    - excavator
    - construction excavator
    - tracked excavator
    - excavator arm and bucket
```

当前 v01 文档对应规则版，视觉模型接口存在但未接入默认生产流程。

| 参数 | 含义 |
|---|---|
| `enabled` | 是否启用视觉模型。当前 balanced/fast 为 false。 |
| `detector` | 开放词汇检测模型名，预留。 |
| `segmenter` | 像素级分割模型名，预留。 |
| `prompts` | 多视角目标检测/分割文本提示，预留。 |

## 6. rule_extraction

这是当前 v01 规则版最关键配置。

```yaml
rule_extraction:
  enabled: true
  min_seed_faces: 1000
  min_seed_component_faces: 1000
  warm_red_green_ratio: 1.05
  warm_min_saturation: 0.20
  bbox_margin_fraction: 0.03
  fine_density_voxel_factor: 0.25
  fallback_to_broad_seed: true
  strict:
    bbox_margin_voxel_factor: 1.0
    density_threshold: 40
  balanced:
    bbox_margin_voxel_factor: 1.0
    density_threshold: 30
  completeness:
    bbox_margin_voxel_factor: 2.0
    density_threshold: 20
```

### 6.1 enabled

```yaml
enabled: true
```

是否启用“强施工机械颜色种子 + bbox + 局部密度”流程。

```text
true:
  优先使用当前已验证的 rule_color_voxel 流程。

false:
  跳过颜色规则流程，直接进入 broad seed fallback。
```

### 6.2 min_seed_faces

```yaml
min_seed_faces: 1000
```

强颜色种子至少需要多少 face 才认为可靠。

```text
调大：
  更保守，不容易被少量环境暖色误触发。
  但颜色稀疏的挖掘机可能 fallback。

调小：
  更容易触发颜色流程。
  但小块暖色噪声可能被当成目标核心。
```

### 6.3 min_seed_component_faces

```yaml
min_seed_component_faces: 1000
```

强颜色种子最大 voxel 连通组件的最小加权面数。

用途：

```text
过滤远处小块橙色/棕色噪声。
```

### 6.4 warm_red_green_ratio

```yaml
warm_red_green_ratio: 1.05
```

暖色种子条件中的红绿通道比例：

```python
r > g * warm_red_green_ratio
```

调参影响：

```text
调大：
  只接受更红/更橙/更棕的点，去噪更强。

调小：
  接受更多偏黄、偏灰暖色点，完整性更强。
```

### 6.5 warm_min_saturation

```yaml
warm_min_saturation: 0.20
```

暖色种子的最小饱和度。

饱和度计算：

```python
sat = (max_rgb - min_rgb) / max(max_rgb, 1e-6)
```

调参影响：

```text
调大：
  更偏向涂装、锈色、机械边缘，减少灰雾点。

调小：
  会接受更多低饱和表面，有助于颜色淡的模型。
```

### 6.6 bbox_margin_fraction

```yaml
bbox_margin_fraction: 0.03
```

主体核心 bbox 的相对扩张比例。

实际 margin：

```python
margin = max(
  voxel_size * bbox_margin_voxel_factor,
  bbox_dims * bbox_margin_fraction
)
```

调参影响：

```text
调大：
  保留更多边缘和稀疏部位，但也更容易带入环境点。

调小：
  更干净，但可能切掉履带、臂端、边缘薄片。
```

### 6.7 fine_density_voxel_factor

```yaml
fine_density_voxel_factor: 0.25
```

局部密度检测用的小 voxel 尺寸：

```python
fine_voxel = geometry.voxel_size * fine_density_voxel_factor
```

balanced 默认：

```text
geometry.voxel_size = 0.08
fine_density_voxel_factor = 0.25
fine_voxel = 0.02
```

调参影响：

```text
调大：
  密度统计更粗，更多点会被认为有支撑。

调小：
  密度统计更细，更容易过滤稀疏雾点，但可能伤害稀疏表面。
```

### 6.8 fallback_to_broad_seed

```yaml
fallback_to_broad_seed: true
```

当颜色流程失败时是否回退到 broad seed 流程。

```text
true:
  输入颜色不可靠时仍尝试纯规则几何/颜色弱线索。

false:
  颜色流程失败直接输出空 mask，适合严格验证。
```

### 6.9 strict / balanced / completeness

三个候选策略：

```yaml
strict:
  bbox_margin_voxel_factor: 1.0
  density_threshold: 40

balanced:
  bbox_margin_voxel_factor: 1.0
  density_threshold: 30

completeness:
  bbox_margin_voxel_factor: 2.0
  density_threshold: 20
```

| 策略 | 目标 | 特点 |
|---|---|---|
| `strict` | 更干净 | margin 小、密度阈值高。 |
| `balanced` | 默认平衡 | 介于 strict 和 completeness。 |
| `completeness` | 更完整 | margin 更大、密度阈值更低。 |

`density_threshold` 含义：

```text
在 fine voxel 中，该 face 所在 voxel 至少有多少 face 才算有局部支撑。
```

调参影响：

```text
调大：
  去噪更强，环境雾点少。

调小：
  完整性更强，稀疏部位更多保留。
```

## 7. geometry

```yaml
geometry:
  voxel_size: 0.08
  seed_area_max: 0.00025
  candidate_area_max: 0.0015
  grow_radius_voxels: 5
  max_color_value: 0.85
  blue_scene_rejection: true
```

| 参数 | 含义 |
|---|---|
| `voxel_size` | 主体连通和 bbox 估计使用的 voxel 尺寸。 |
| `seed_area_max` | fallback broad seed 的最大面片面积。 |
| `candidate_area_max` | 候选 face 最大面积，也是强颜色种子的一部分。 |
| `grow_radius_voxels` | fallback broad seed 的 voxel 膨胀半径。 |
| `max_color_value` | fallback 候选最大亮度。 |
| `blue_scene_rejection` | 是否启用蓝色场景/环境点排除。 |

调参重点：

```text
voxel_size 小：
  空间更精细，但更碎、更慢。

voxel_size 大：
  连通更容易，速度可能更快，但容易把近邻噪声连进去。
```

## 8. recovery

```yaml
recovery:
  enabled: true
  undercarriage:
    enabled: true
    x_range: [-2.72, 0.48]
    y_range: [-0.82, 0.70]
    z_range: [-0.78, 0.06]
    area_max: 0.0045
    max_color_value: 0.95
```

这是早期为当前样本履带/底盘区域补全准备的局部恢复配置。

当前主流程中：

```text
rule_extraction 流程：
  使用 recovery.undercarriage.area_max 和 max_color_value 放宽 bbox 内候选条件。

broad seed fallback：
  balanced/completeness 会调用 apply_local_recovery()。
```

注意：

```text
x_range/y_range/z_range 是样本相关坐标范围。
如果换数据集，建议不要依赖这个固定范围，而优先使用 rule_extraction 的主体 bbox 流程。
```

## 9. quality

```yaml
quality:
  min_faces: 300000
  min_selected_ratio: 0.01
  max_selected_ratio: 0.85
  max_bbox_volume_growth: 1.6
  max_bbox_input_volume_ratio: 0.25
  max_far_component_ratio: 0.15
  min_faces_per_occupied_voxel: 1.0
  min_bbox_occupancy_ratio: 0.0005
  score_tie_epsilon: 0.002
  completeness_tiebreak: true
```

这些参数控制 `evaluate_mask()` 和 `choose_best()`。

| 参数 | 含义 |
|---|---|
| `min_faces` | 输出 face 数下限。 |
| `min_selected_ratio` | 输出 face 占输入 face 比例下限。 |
| `max_selected_ratio` | 输出 face 占输入 face 比例上限。 |
| `max_bbox_volume_growth` | 旧字段，当前主要保留兼容。 |
| `max_bbox_input_volume_ratio` | 输出 bbox 体积占输入场景 bbox 体积的上限。 |
| `max_far_component_ratio` | 非主连通部分最大比例。 |
| `min_faces_per_occupied_voxel` | 每个 occupied voxel 的平均 face 密度下限。 |
| `min_bbox_occupancy_ratio` | 输出 bbox 内 occupied voxel 占比下限。 |
| `score_tie_epsilon` | 分数接近阈值。 |
| `completeness_tiebreak` | 分数接近时是否优先完整性。 |

### 9.1 max_bbox_input_volume_ratio

这是防止把大范围场景点选进来的关键指标。

```text
如果输出 bbox 占输入场景 bbox 的比例过大，说明可能把环境点也纳入了目标。
```

### 9.2 max_far_component_ratio

```text
far_component_ratio = 1 - main_component_ratio
```

若该值过大，说明输出中有较多远离主体的小组件。

### 9.3 score_tie_epsilon / completeness_tiebreak

候选选择逻辑：

```text
1. 先过滤 accepted=false 的候选。
2. 找最高 score。
3. 找到 score 差距在 score_tie_epsilon 内的候选。
4. 如果 completeness_tiebreak=true，优先 selected_faces 更多的候选。
```

这就是当前为什么会选择：

```text
best_strategy: completeness
```

## 10. fast / balanced / quality 差异

### fast

目标：

```text
快速预览，参数更宽松。
```

特点：

```text
render.views: 24
quality.min_faces: 100000
quality.max_selected_ratio: 0.90
rule_extraction density 更低
```

### balanced

目标：

```text
默认生产规则版。
```

特点：

```text
当前真实样本 baseline 使用该配置。
```

### quality

目标：

```text
未来接入视觉/GPU 后的高质量模式。
```

特点：

```text
render.enabled: true
vision.enabled: true
views: 144
resolution: 2048
```

注意：

```text
当前默认代码路径尚未真正执行多视角视觉模型。
quality.yaml 中的 render/vision 是架构预留配置。
```

