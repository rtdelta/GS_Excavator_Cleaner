# 文件级与函数级架构

本页说明项目源码结构、文件职责、核心类和函数之间的关系。

## 1. 顶层目录

```text
GS_Excavator_Cleaner_v01_260622/
  configs/
  scripts/
  src/gs_cleaner/
  tests/
  baselines/
  docs/
  examples/
  runs/
```

| 目录 | 作用 |
|---|---|
| `configs/` | fast / balanced / quality YAML 配置。 |
| `scripts/` | PowerShell 脚本、Blender 后台脚本、回归对比脚本。 |
| `src/gs_cleaner/` | Python 包主体。 |
| `tests/` | 单元测试。 |
| `baselines/` | 回归基线 JSON。 |
| `docs/` | 文档。 |
| `examples/` | 可复制运行的示例命令。 |
| `runs/` | 运行输出，不应当作为算法源码依赖。 |

## 2. scripts/

### scripts/run_sample.ps1

一键样本验证脚本。

主要职责：

```text
1. 检查 .venv
2. 自动查找 Blender
3. 调用 gs-cleaner run
4. 打印 quality_gate
5. 调用 compare_runs.py
6. 写出 baseline_compare.json
```

关键函数：

| 函数 | 作用 |
|---|---|
| `Resolve-BlenderPath` | 根据参数、环境变量、PATH、内置路径查找 Blender。 |
| `Show-QualityGate` | 从 `run_report.json` 读取并打印质检摘要。 |

### scripts/compare_runs.py

回归对比脚本。

核心数据结构：

```text
CheckResult
  name
  ok
  message
```

关键函数：

| 函数 | 作用 |
|---|---|
| `load_json()` | 读取 baseline 或 report。 |
| `get_nested()` | 用点路径读取嵌套字段，如 `quality_gate.selected_faces`。 |
| `check_required_files()` | 检查输出文件是否存在。 |
| `check_quality_gate()` | 检查 `quality_gate.accepted` 和 warnings。 |
| `check_best_strategy()` | 检查最佳策略是否符合预期。 |
| `check_relative_metrics()` | 相对误差检查。 |
| `check_absolute_metrics()` | 绝对误差检查。 |
| `check_minimum_metrics()` | 下限检查。 |
| `check_maximum_metrics()` | 上限检查。 |
| `run_checks()` | 汇总所有检查。 |
| `write_summary()` | 写出 `baseline_compare.json`。 |

### scripts/blender_export.py

Blender 后台导出脚本。

主要职责：

```text
.blend mesh -> mesh_features.npz
```

关键函数：

| 函数 | 作用 |
|---|---|
| `parse_args()` | 解析 Blender `--` 后面的脚本参数。 |
| `get_triangle_faces()` | 获取三角面索引；如果是 n-gon 则使用 Blender loop triangles。 |
| `get_face_colors()` | 从 color attribute 读取 face 平均颜色。 |
| `main()` | 查找对象、读取顶点、计算中心/面积/法线/颜色并保存 `.npz`。 |

### scripts/blender_rebuild.py

Blender 后台重建脚本。

主要职责：

```text
原始 mesh + best_mask.npz -> output_clean.blend
```

关键函数：

| 函数 | 作用 |
|---|---|
| `parse_args()` | 解析重建参数。 |
| `get_triangle_faces()` | 获取原始 mesh 的三角面顺序。 |
| `load_mask()` | 读取 `mask` 或 `face_indices`。 |
| `make_neutral_material()` | 创建中性材质。 |
| `main()` | 按 mask 提取 face，重建新 mesh，隐藏原始对象，保存 `.blend`。 |

### scripts/blender_import_ply.py

PLY 导入辅助脚本。

用途：

```text
将 PLY 导入 Blender，方便生成 .blend 输入。
```

当前主流程不直接依赖它。

## 3. src/gs_cleaner/cli.py

CLI 入口文件。

关键函数：

| 函数 | 作用 |
|---|---|
| `build_parser()` | 定义 `run` 和 `run-features` 两个子命令。 |
| `main()` | 读取配置，根据子命令调用 pipeline。 |

关系：

```text
gs-cleaner run
  -> load_config()
  -> run_blend_pipeline()

gs-cleaner run-features
  -> load_config()
  -> run_features_pipeline()
```

## 4. src/gs_cleaner/config.py

配置系统。

核心 dataclass：

| 类 | 作用 |
|---|---|
| `PerformanceConfig` | 设备、batch、缓存等运行参数。 |
| `RenderConfig` | 多视角渲染预留配置。 |
| `VisionConfig` | 视觉模型预留配置。 |
| `RuleStrategyConfig` | 单个策略的 bbox margin 和 density threshold。 |
| `RuleExtractionConfig` | 当前规则版核心参数。 |
| `GeometryConfig` | voxel、面积阈值、蓝色排除等几何参数。 |
| `UndercarriageRecoveryConfig` | 履带/底盘局部恢复配置。 |
| `RecoveryConfig` | recovery 总开关。 |
| `QualityConfig` | 自动质检和候选选择参数。 |
| `CleanerConfig` | 顶层配置对象。 |

关键函数：

| 函数 | 作用 |
|---|---|
| `load_config()` | 读取 YAML 并合并进 dataclass。 |
| `_merge_dataclass()` | 递归合并嵌套 dataclass。 |
| `_minimal_yaml_load()` | PyYAML 不可用时的简化 YAML 解析器。 |
| `config_to_dict()` | 将 dataclass 转成可写入报告的 dict。 |

## 5. src/gs_cleaner/pipeline.py

流程编排层。

关键函数：

| 函数 | 作用 |
|---|---|
| `save_mask()` | 保存 bool mask 和 face_index。 |
| `run_features_pipeline()` | 从 `mesh_features.npz` 执行清理、质检、输出 mask/报告/诊断图。 |
| `find_blender_executable()` | 查找 Blender。 |
| `run_blend_pipeline()` | 完整 `.blend -> features -> mask -> output.blend` 流程。 |
| `print_report_summary()` | 在 stderr 打印简短摘要。 |

主流程：

```text
run_blend_pipeline()
  -> blender_export.py
  -> run_features_pipeline()
  -> blender_rebuild.py
```

## 6. src/gs_cleaner/geometry/

### face_features.py

面片特征结构与读写。

核心类：

```text
FaceFeatures
  vertices
  faces
  centers
  areas
  colors
  normals
  face_index
```

关键函数：

| 函数 | 作用 |
|---|---|
| `compute_face_features()` | 从 vertices/faces/vertex_colors 计算 face 特征。 |
| `load_features()` | 读取 `.npz`。 |
| `save_features()` | 写入 `.npz`。 |

### voxel_components.py

voxel 化、连通组件、膨胀、查表。

核心类：

```text
Voxelization
  origin
  voxel_size
  voxels
```

关键函数：

| 函数 | 作用 |
|---|---|
| `voxelize()` | 将 3D 点映射成整数 voxel 坐标。 |
| `connected_components_from_voxels()` | 对 voxel 坐标做 BFS 连通组件。 |
| `unique_voxels()` | 将百万 face voxel 压缩为唯一 voxel + inverse + counts。 |
| `connected_components_unique_voxels()` | 对唯一 voxel 做加权连通分析。 |
| `spherical_offsets()` | 生成球形邻域 offset。 |
| `dilate_voxels_array()` | 向量化稀疏 voxel 膨胀。 |
| `voxel_membership_mask()` | 判断 query voxel 是否在 member voxel 集合中。 |

### instance_growth.py

当前核心算法实现。

关键函数：

| 函数 | 作用 |
|---|---|
| `color_stats()` | 计算每个 face 的最大 RGB 和饱和度。 |
| `blue_scene_mask()` | 检测蓝色/青蓝色环境点。 |
| `construction_color_seed()` | 强施工机械暖色种子。 |
| `high_confidence_seed()` | fallback 的宽松种子。 |
| `_largest_weighted_voxel_component()` | 找最大加权 voxel 连通组件。 |
| `_face_voxel_density()` | 计算每个 face 所在 fine voxel 的 face 密度。 |
| `_build_mask_from_construction_seed()` | 当前主算法：颜色核心 -> bbox -> 密度补全。 |
| `_build_mask_from_broad_seed_growth()` | fallback：宽松种子 -> voxel 膨胀。 |
| `build_instance_mask()` | 对外入口，根据策略生成 mask。 |
| `apply_local_recovery()` | 样本相关的底盘/履带局部补全。 |

## 7. src/gs_cleaner/quality/

### metrics.py

质检指标计算。

核心类：

```text
QualityMetrics
```

字段包括：

```text
selected_faces
selected_ratio
bbox_volume
bbox_input_volume_ratio
occupied_voxels
bbox_occupancy_ratio
faces_per_occupied_voxel
component_count
main_component_ratio
far_component_ratio
score
accepted
warnings
```

关键函数：

| 函数 | 作用 |
|---|---|
| `evaluate_mask()` | 计算单个候选 mask 的全部质检指标、score 和 accepted 状态。 |

### strategy_selector.py

多策略生成与选择。

关键函数：

| 函数 | 作用 |
|---|---|
| `run_strategies()` | 依次执行 strict / balanced / completeness。 |
| `choose_best()` | 先过滤 accepted，再按 score 和完整性 tiebreak 选择最佳。 |

## 8. src/gs_cleaner/diagnostics/

### plots.py

生成诊断投影图。

关键函数：

| 函数 | 作用 |
|---|---|
| `plot_mask_projection()` | 输出 XY / XZ / YZ 三视图散点诊断图。 |

## 9. src/gs_cleaner/runtime.py

运行辅助。

关键类/函数：

| 名称 | 作用 |
|---|---|
| `StageTimer` | 分阶段计时。 |
| `ensure_run_dirs()` | 创建 run 输出目录结构。 |
| `detect_device()` | 检测 CPU/CUDA。 |
| `write_json()` | 写 JSON 报告。 |

## 10. 预留模块

这些模块为后续多视角神经分割准备，目前不是当前规则版默认执行路径。

| 文件 | 作用 |
|---|---|
| `render/camera_sampler.py` | 生成环绕相机视角。 |
| `render/gpu_rasterizer.py` | GPU face-id rasterizer 接口占位。 |
| `vision/detector.py` | 开放词汇检测接口与 mock detector。 |
| `vision/segmenter.py` | SAM/SAM2 分割接口与 bbox fallback segmenter。 |
| `fusion/face_vote.py` | 多视角 mask -> face probability 投票融合。 |

## 11. tests/

### tests/test_geometry_pipeline.py

当前测试构造几个 box 和远处噪声，验证：

```text
1. compute_face_features() 可生成特征。
2. run_features_pipeline() 可输出 best_mask。
3. best_strategy 在 strict/balanced/completeness 中。
```

运行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

