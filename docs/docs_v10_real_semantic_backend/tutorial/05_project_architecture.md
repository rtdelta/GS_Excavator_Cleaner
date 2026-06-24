# 05 项目工程结构

## 1. 顶层目录

项目根目录：

```text
D:\2510wyb\Blender\GS_Excavator_Cleaner_v01_260622
```

主要目录：

```text
configs/
docs/
scripts/
src/gs_cleaner/
tests/
runs/
.venv/
.venv_vision/
```

职责概览：

```text
configs
  保存 fast / balanced 等配置。

docs
  保存项目文档和教程。

scripts
  PowerShell 编排脚本和 Blender Python 脚本。

src/gs_cleaner
  Python 包核心代码。

tests
  单元测试和 smoke tests。

runs
  项目内测试运行输出。

.venv
  核心几何环境。

.venv_vision
  视觉模型环境，包含 torch / transformers。
```

## 2. configs

典型文件：

```text
configs/fast.yaml
configs/balanced.yaml
```

配置内容覆盖：

```text
rule_extraction
geometry
quality
performance
```

它们控制：

```text
颜色种子阈值
体素大小
候选组件过滤
local recovery 强度
质量门阈值
设备选择
```

当前一键脚本默认使用：

```text
configs/balanced.yaml
```

## 3. scripts：编排和 Blender 交互层

### run_auto_clean.ps1

主入口脚本。

支持：

```text
.blend 输入
.ply 输入
coarse 阶段
visibility probe
segment views
fallback attempts
output inspection
acceptance report
```

关键参数：

```text
-InputBlend
-InputPly
-ObjectName
-NormalizedObjectName
-Backend
-Views
-Resolution
-ProbeViews
-ProbeResolution
-Device
-SkipRebuild
```

### run_blender_segment_views.ps1

负责：

```text
生成 view_manifest
执行 visibility probe
调用 Blender 渲染 RGB / face_id
调用 gs-cleaner segment-views
运行 fusion 和 final cleaner
可选重建 output_clean.blend
```

它是 `run_auto_clean.ps1` 的 final stage 子流程。

### blender_import_ply.py

在 Blender 环境中运行。

负责：

```text
导入 PLY
统一对象名
保存 normalized_input.blend
统计 vertex_count / face_count / color attributes
写 input_summary.json
拒绝 point-only PLY
```

### blender_export.py

在 Blender 环境中运行。

负责把 mesh object 导出为：

```text
mesh_features.npz
```

包含：

```text
vertices
faces
colors
face_index
face_centers
face_normals
face_area
```

### blender_render_views.py

在 Blender 环境中运行。

负责：

```text
根据 view_manifest 设置相机
构建 BVH / raster 数据
输出 RGB
输出 face_id.npy
输出 depth 等渲染结果
支持 face_mask 限制 candidate-only 渲染
```

### blender_rebuild.py

在 Blender 环境中运行。

负责：

```text
读取 best_mask.npz
从源 mesh 中提取选中 face
重建 clean mesh
复制顶点色
隐藏源对象
保存 output_clean.blend
```

### blender_inspect_output.py

在 Blender 环境中运行。

负责：

```text
打开 output_clean.blend
检查 clean object 是否存在、可见
检查输出面数是否等于 mask 选中面数
检查是否保留顶点色
检查源对象是否隐藏
写 output_summary.json
```

### build_acceptance_report.py

普通 Python 脚本。

负责整合：

```text
auto_clean_report
run_report
coarse report
face_prob_summary
semantic_diagnostics
visibility_probe
output_summary
diagnostic images
```

输出：

```text
reports/acceptance_summary.json
diagnostics/acceptance/semantic_overlay_contact_sheet.png
```

### run_input_regression.ps1

输入层回归脚本。

检查：

```text
PowerShell 语法
Python py_compile
pytest
mesh PLY normalization
point-only PLY rejection
可选真实 mesh PLY smoke
```

## 4. src/gs_cleaner/config.py

负责：

```text
加载 YAML 配置
转成 dataclass
提供 CleanerConfig
```

主要配置结构：

```text
RuleExtractionConfig
GeometryConfig
QualityConfig
PerformanceConfig
```

## 5. src/gs_cleaner/geometry

### face_features.py

负责 mesh feature 结构：

```text
compute_face_features
save_features
load_features
```

它把 Blender mesh 转成 pipeline 中稳定使用的数据结构。

### instance_growth.py

负责核心规则几何候选：

```text
construction_color_seed
grow candidate
apply_local_recovery
strict / balanced / completeness
```

### voxel_components.py

负责体素连通组件：

```text
把 face center 映射到 voxel
做组件连通
过滤小组件和远组件
```

### target_bbox.py

负责根据 seed 或候选区域估计目标 bbox。

## 6. src/gs_cleaner/render

### camera_sampler.py

负责围绕目标 bbox 采样视角。

### view_manifest.py

负责：

```text
build_view_manifest
write_view_manifest
load_view_manifest
```

`view_manifest.json` 是渲染和语义阶段的视角协议。

### gpu_rasterizer.py

为后续 GPU raster 或快速渲染预留基础。当前主要渲染仍通过 Blender 脚本执行。

## 7. src/gs_cleaner/semantic

### fuse_masks.py

负责从 `semantic_mask_manifest.json` 和 `face_id.npy` 生成：

```text
face_prob.npz
face_prob_summary.json
```

### mock_projection.py

负责 mock mask 生成。

作用：

```text
验证工程链路
测试 face-id 回投
测试 fusion
```

注意：mock 不能代表真实语义效果。

## 8. src/gs_cleaner/vision

### segmenter.py

定义 vision backend 抽象：

```text
SegmenterContext
SegmenterOutput
ViewSegmenter protocol
create_segmenter
```

### segment_views.py

执行每个 view 的分割。

输出：

```text
semantic_masks/*.npy
semantic_masks/*.png
diagnostics/semantic_overlays/*.png
fusion/semantic_mask_manifest.json
fusion/semantic_diagnostics.json
```

### diagnostics.py

负责：

```text
overlay 图绘制
mask_summary
semantic_diagnostics 汇总
诊断类别分类
```

### backends/mock.py

mock 后端。

### backends/external.py

外部 mask 后端。

### backends/hf_grounded_sam.py

真实视觉后端。

负责：

```text
加载 GroundingDINO
加载 SAM 或启用 box_mask
阈值 retry
输出 boxes / labels / score / mask / metadata
```

### env_check.py

负责检查：

```text
torch
transformers
CUDA
模型加载
```

## 9. src/gs_cleaner/quality

### metrics.py

计算 mask 质量指标：

```text
selected_faces
selected_ratio
main_component_ratio
bbox_input_volume_ratio
faces_per_occupied_voxel
bbox_occupancy_ratio
```

### strategy_selector.py

运行和选择：

```text
strict
balanced
completeness
```

## 10. src/gs_cleaner/pipeline.py

普通 Python pipeline 层。

提供：

```text
run_features_pipeline
run_blend_pipeline
print_report_summary
```

`run_features_pipeline` 是核心几何清理入口。

## 11. src/gs_cleaner/cli.py

命令行入口 `gs-cleaner`。

主要子命令：

```text
run
run-features
semantic-mock
make-view-manifest
mock-masks
fuse-masks
segment-views
vision-check
visibility-probe
```

`run_auto_clean.ps1` 实际上就是把这些命令和 Blender 脚本编排成一键流程。

## 12. tests

当前测试覆盖：

```text
geometry pipeline
semantic mock projection
segment views
view manifest and fusion
visibility probe
```

当前验证结果：

```text
pytest: 10 passed
```

测试不能证明所有真实样本都成功，但可以保证核心接口和数据流不被改坏。

