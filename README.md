# GS Excavator Cleaner v01 260622

第一阶段目标：在无人工标注、无人工点选的前提下，从 noisy 3DGS / PLY / Blender mesh 场景中提取一个尽量完整、尽量干净的挖掘机单体 mesh。

当前 v01 只处理“目标单体提取”。不做部件级拆分、不做骨骼绑定、不做顶点色驱动材质。

## 当前能力

已实现并验证：

- 从 `.blend` 中指定原始 mesh 导出百万级面片特征。
- 规则版第一阶段清理：强施工机械颜色种子定位主体，压缩 voxel 连通分析，多尺度局部密度补全，完整性优先策略选择。
- 从 mask 自动重建单体 `.blend`，保留原始对象并隐藏，生成新的 clean mesh 对象。
- 输出诊断图、mask、运行报告和性能日志。
- 支持从已导出的 `mesh_features.npz` 续跑，不必重复打开 Blender。
- 支持自动质检：面数、选中比例、bbox 体积、主连通比例、occupied voxel 密度、bbox 占据率。
- 支持配置化规则提取：颜色种子、bbox margin、局部密度阈值、完整性优先 tiebreak 都可从 YAML 调整。

预留但尚未接入生产默认流程：

- 多视角渲染接口。
- GroundingDINO / Florence / YOLO-World + SAM/SAM2 分割接口。
- face-id 回投融合接口。
- GPU raster / GPU projection 适配层。

## 环境安装

推荐使用项目内隔离虚拟环境：

```powershell
cd D:\2510wyb\Blender\GS_Excavator_Cleaner_v01_260622
.\scripts\setup_core_env.ps1
```

如需安装 GPU / 视觉模型依赖，可再运行：

```powershell
.\scripts\setup_gpu_env.ps1
```

v01 默认不会强制下载大模型权重。未安装视觉模型时，系统使用规则几何流程。

## 完整运行

已验证的真实样本命令：

```powershell
.\.venv\Scripts\gs-cleaner.exe run `
  --input D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend `
  --object MaAnShan_original_noisy_backup `
  --config configs\balanced.yaml `
  --out runs\test260618_01_full_balanced_v1 `
  --blender "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --output-blend runs\test260618_01_full_balanced_v1\output_clean.blend
```

如果已经有 Blender 导出的特征文件，可以只跑几何清理阶段：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features runs\test260618_01_full_balanced_v1\mesh_features.npz `
  --config configs\balanced.yaml `
  --out runs\test260618_01_features_only
```

## 回归验证

日常验证建议优先使用一键脚本：

```powershell
.\scripts\run_sample.ps1
```

它会运行完整 pipeline，并自动和当前基线比较：

```text
baselines/test260618_01_balanced.json
```

如果已经有某次运行结果，可以单独做基线对比：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_full_quality_gate_v1
```

详细说明见：

```text
docs/baseline_validation.md
```

## 验收结果

在 `test260618_01.blend` 的 `MaAnShan_original_noisy_backup` 对象上，已完成一次端到端验收：

```text
输入面数: 7,533,385
输入顶点数: 3,767,199
最佳策略: completeness
输出面数: 3,477,822
输出顶点数: 1,789,371
主连通比例: 0.999970
几何阶段耗时: 约 54 秒
完整 CLI 总耗时: 约 116 秒
```

新增自动质检回归结果：

```text
quality_gate.accepted: true
quality_gate.selected_faces: 3,477,822
quality_gate.selected_ratio: 0.461655
quality_gate.main_component_ratio: 0.999970
quality_gate.bbox_input_volume_ratio: 0.000125
quality_gate.faces_per_occupied_voxel: 660.68
quality_gate.bbox_occupancy_ratio: 0.099067
quality_gate.warnings: []
```

输出文件：

```text
runs/test260618_01_full_balanced_v1/output_clean.blend
runs/test260618_01_full_balanced_v1/reports/run_report.json
runs/test260618_01_full_balanced_v1/diagnostics/best_clean_instance_xz.png
runs/test260618_01_full_balanced_v1/masks/best_mask.npz
```

输出 `.blend` 中的新对象名：

```text
Excavator_Clean_Complete_CleanPointCloud
```

原始对象会保留在文件中，但被隐藏：

```text
MaAnShan_original_noisy_backup
```

## 输出目录结构

```text
runs/job/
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
```

## 方法摘要

v01 规则流程不是简单阈值脚本，而是一个可复跑的自动控制流程：

1. 导出每个三角面的中心、面积、法线、顶点色和原始 face index。
2. 用强施工机械颜色种子定位目标主体核心，避免把大范围暗色环境雾点当成目标。
3. 将百万级 face 压缩为唯一 voxel，再做加权连通组件分析。
4. 由主体核心估计目标 bbox，在 bbox 内做多尺度局部密度补全。
5. 同时评估 `strict`、`balanced`、`completeness` 三个候选。
6. 当质量分接近时，优先选择更完整的候选。
7. 按最佳 mask 重建单体 mesh，并输出诊断图和 JSON 报告。

## 配置重点

`rule_extraction` 控制规则版第一阶段自动提取：

```yaml
rule_extraction:
  enabled: true
  warm_red_green_ratio: 1.05
  warm_min_saturation: 0.20
  bbox_margin_fraction: 0.03
  fine_density_voxel_factor: 0.25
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

`quality` 控制自动验收和候选选择：

```yaml
quality:
  min_faces: 300000
  min_selected_ratio: 0.01
  max_selected_ratio: 0.85
  max_bbox_input_volume_ratio: 0.25
  max_far_component_ratio: 0.15
  min_faces_per_occupied_voxel: 1.0
  min_bbox_occupancy_ratio: 0.0005
  score_tie_epsilon: 0.002
  completeness_tiebreak: true
```

当多个候选分数非常接近时，`completeness_tiebreak: true` 会优先选择更完整的候选；如果要更保守地去噪，可以把它关掉，或提高 `density_threshold`。

## 当前边界

规则版对本批数据有效，但它仍依赖挖掘机表面存在可用顶点色，尤其是橙褐色、锈色或暖色施工机械涂装线索。若输入对象颜色严重失真、挖掘机不是暖色系，或目标与环境颜色高度相似，应接入预留的多视角神经分割 + 3D 回投融合流程。
