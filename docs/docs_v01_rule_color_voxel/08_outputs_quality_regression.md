# 输出、质检与回归验证

本页说明项目运行后会产生哪些文件，如何阅读 `run_report.json`，如何通过 `quality_gate` 和 baseline 回归判断结果是否可信。

## 1. run 输出目录

完整运行目录示例：

```text
runs/test260618_01_run_sample_v1/
  mesh_features.npz
  output_clean.blend
  masks/
    strict_mask.npz
    balanced_mask.npz
    completeness_mask.npz
    best_mask.npz
  diagnostics/
    best_clean_instance_xy.png
    best_clean_instance_xz.png
    best_clean_instance_yz.png
  reports/
    run_report.json
    baseline_compare.json
```

## 2. mesh_features.npz

来源：

```text
scripts/blender_export.py
```

作用：

```text
将 Blender mesh 转换成 NumPy 特征文件，供算法阶段反复使用。
```

字段：

| 字段 | shape | 含义 |
|---|---|---|
| `vertices` | `(N_vertices, 3)` | 顶点坐标。 |
| `faces` | `(N_faces, 3)` | 三角面顶点索引。 |
| `centers` | `(N_faces, 3)` | 每个 face 的中心点。 |
| `areas` | `(N_faces,)` | 每个 face 的面积。 |
| `normals` | `(N_faces, 3)` | 每个 face 的法线。 |
| `face_index` | `(N_faces,)` | 对应原始 face 顺序。 |
| `colors` | `(N_faces, 3)` | face 平均颜色，可选。 |

## 3. mask 文件

目录：

```text
masks/
```

文件：

```text
strict_mask.npz
balanced_mask.npz
completeness_mask.npz
best_mask.npz
```

字段：

```text
mask: bool array, shape = (N_faces,)
face_index: int32 array, optional
```

含义：

```text
mask[i] = true:
  原始第 i 个 face 被选入目标单体。
```

`best_mask.npz` 用于：

```text
scripts/blender_rebuild.py
```

## 4. diagnostics 诊断图

目录：

```text
diagnostics/
```

文件：

```text
best_clean_instance_xy.png
best_clean_instance_xz.png
best_clean_instance_yz.png
```

用途：

```text
快速查看目标是否完整、是否带入大范围环境点、bbox 是否异常。
```

读图建议：

```text
XZ:
  最容易查看挖掘机侧面轮廓和长臂完整性。

YZ:
  查看宽度方向是否有环境片层。

XY:
  查看俯视空间分布，判断是否有远离主体的残留。
```

## 5. output_clean.blend

来源：

```text
scripts/blender_rebuild.py
```

包含：

```text
新对象:
  Excavator_Clean_Complete_CleanPointCloud

原始对象:
  MaAnShan_original_noisy_backup
  hide_viewport = true
  hide_render = true
```

当前输出属性：

```text
has_part_segmentation = False
has_rig = False
material_uses_vertex_color = False
```

说明：

```text
当前输出是“完整挖掘机单体点云/mesh”，不是部件分割结果。
```

## 6. run_report.json 顶层结构

示例字段：

```json
{
  "config": {},
  "device": {},
  "input_features": "runs/.../mesh_features.npz",
  "input_faces": 7533385,
  "input_vertices": 3767199,
  "best_strategy": "completeness",
  "quality_gate": {},
  "strategies": [],
  "diagnostics": {},
  "timing": {},
  "best_mask": "runs/.../masks/best_mask.npz",
  "output_blend": "runs/.../output_clean.blend"
}
```

字段说明：

| 字段 | 含义 |
|---|---|
| `config` | 本次运行使用的完整配置快照。 |
| `device` | CPU/CUDA 检测结果。 |
| `input_features` | 特征文件路径。 |
| `input_faces` | 输入 face 数。 |
| `input_vertices` | 输入顶点数。 |
| `best_strategy` | 最终选择的策略。 |
| `quality_gate` | 最终结果质检摘要。 |
| `strategies` | 三个候选的完整指标。 |
| `diagnostics` | 诊断图路径。 |
| `timing` | 各阶段耗时。 |
| `best_mask` | 最终 mask 路径。 |
| `output_blend` | 最终 `.blend` 路径。 |

## 7. quality_gate

示例：

```json
{
  "accepted": true,
  "warnings": [],
  "selected_faces": 3477822,
  "selected_ratio": 0.46165462139529573,
  "main_component_ratio": 0.9999700962268915,
  "bbox_input_volume_ratio": 0.0001248064705386985,
  "faces_per_occupied_voxel": 660.6804711246201,
  "bbox_occupancy_ratio": 0.09906654622101776
}
```

字段解释：

| 字段 | 好结果特征 | 异常含义 |
|---|---|---|
| `accepted` | `true` | `false` 表示未通过自动质检。 |
| `warnings` | 空列表 | 有警告说明某些质量条件失败。 |
| `selected_faces` | 接近 baseline | 太小可能切掉目标，太大可能保留环境。 |
| `selected_ratio` | 不极端 | 过高说明保留过多场景，过低说明目标缺失。 |
| `main_component_ratio` | 接近 1 | 低说明有远离主体的噪声组件或断裂。 |
| `bbox_input_volume_ratio` | 很小 | 大说明 bbox 膨胀，可能保留环境点。 |
| `faces_per_occupied_voxel` | 足够高 | 低说明输出过稀疏，可能是雾点。 |
| `bbox_occupancy_ratio` | 足够高 | 低说明 bbox 中大部分为空，可能框太大。 |

当前 baseline：

```text
selected_faces: 3,477,822
selected_ratio: 0.461655
main_component_ratio: 0.999970
bbox_input_volume_ratio: 0.000125
faces_per_occupied_voxel: 660.68
bbox_occupancy_ratio: 0.099067
```

## 8. strategies

`strategies` 中每个候选都有完整 `QualityMetrics`。

示例候选：

```json
{
  "strategy": "completeness",
  "selected_faces": 3477822,
  "selected_ratio": 0.46165462139529573,
  "bbox_min": [-2.623, -2.353, -0.736],
  "bbox_max": [1.697, 0.863, 1.184],
  "component_count": 2,
  "main_component_ratio": 0.999970,
  "score": 1.364326,
  "accepted": true,
  "warnings": []
}
```

用途：

```text
1. 对比 strict / balanced / completeness 哪个更完整。
2. 查看被拒绝候选为什么失败。
3. 调参时观察 selected_faces 和 bbox 是否变化。
```

## 9. baseline JSON

文件：

```text
baselines/test260618_01_balanced.json
```

核心结构：

```json
{
  "expected_best_strategy": "completeness",
  "expect_quality_gate_accepted": true,
  "required_files": [],
  "relative_metrics": {},
  "absolute_metrics": {},
  "minimum_metrics": {},
  "maximum_metrics": {}
}
```

检查类型：

| 类型 | 含义 |
|---|---|
| `required_files` | 检查输出文件是否存在。 |
| `relative_metrics` | 相对误差检查。 |
| `absolute_metrics` | 绝对误差检查。 |
| `minimum_metrics` | 指标必须不低于某值。 |
| `maximum_metrics` | 指标必须不高于某值。 |

## 10. compare_runs.py 输出

命令：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_run_sample_v1 `
  --write-summary runs\test260618_01_run_sample_v1\reports\baseline_compare.json
```

成功输出：

```text
[PASS] quality_gate.accepted: actual=True expected=True
[PASS] best_strategy: actual=completeness expected=completeness
...
Result: PASS (22/22 checks)
```

失败输出示例：

```text
[FAIL] maximum:quality_gate.bbox_input_volume_ratio:
actual=0.012 maximum=0.001
```

含义：

```text
输出 bbox 相对输入场景过大，可能重新保留了大范围环境点。
```

## 11. baseline_compare.json

示例：

```json
{
  "passed": true,
  "checks": [
    {
      "name": "quality_gate.accepted",
      "ok": true,
      "message": "actual=True expected=True"
    }
  ]
}
```

用途：

```text
给后续脚本、CI、批处理或日志系统读取。
```

## 12. 常见失败项与处理

### selected_faces 太低

可能原因：

```text
目标被切掉。
颜色种子太严格。
density_threshold 太高。
bbox margin 太小。
```

可尝试：

```yaml
rule_extraction:
  completeness:
    bbox_margin_voxel_factor: 2.5
    density_threshold: 16
```

### selected_faces 太高

可能原因：

```text
环境雾点被保留。
bbox margin 过大。
density_threshold 太低。
```

可尝试：

```yaml
rule_extraction:
  balanced:
    density_threshold: 40
quality:
  max_selected_ratio: 0.60
```

### bbox_input_volume_ratio 太高

可能原因：

```text
主体 bbox 被错误核心拉大。
强颜色种子选中了环境结构。
```

可尝试：

```yaml
rule_extraction:
  warm_red_green_ratio: 1.08
  warm_min_saturation: 0.25
  bbox_margin_fraction: 0.02
```

### main_component_ratio 太低

可能原因：

```text
输出中存在多个远离主体的组件。
```

可尝试：

```yaml
quality:
  max_far_component_ratio: 0.05
```

或者检查诊断图是否有远端漂浮块。

## 13. 判断一次结果是否可接受

最低判断：

```text
quality_gate.accepted = true
warnings = []
diagnostics 图中没有大范围环境点
output_clean.blend 可打开
```

工程判断：

```text
compare_runs.py PASS
```

人工最终判断：

```text
在 Blender 中查看 output_clean.blend：
  目标是否完整
  履带是否缺块
  是否残留明显场景结构
  原始对象是否隐藏
```

