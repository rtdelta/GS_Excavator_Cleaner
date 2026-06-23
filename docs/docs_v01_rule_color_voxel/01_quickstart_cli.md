# 快速开始

本页说明如何从零开始运行当前项目，并复现已验证的 `test260618_01` 样本结果。

## 1. 进入项目目录

```powershell
cd D:\2510wyb\Blender\GS_Excavator_Cleaner_v01_260622
```

## 2. 创建或确认虚拟环境

项目使用本地 `.venv` 隔离 Python 依赖。

```powershell
.\scripts\setup_core_env.ps1
```

安装内容来自：

```text
requirements-core.txt
pyproject.toml
```

当前核心依赖包括：

```text
numpy
matplotlib
pillow
pyyaml
tqdm
pytest
ruff
```

GPU / 视觉模型依赖不是当前规则版必须项。需要时再运行：

```powershell
.\scripts\setup_gpu_env.ps1
```

## 3. 最推荐运行方式：一键脚本

```powershell
.\scripts\run_sample.ps1
```

默认输入：

```text
InputBlend: D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend
ObjectName: MaAnShan_original_noisy_backup
Config: configs\balanced.yaml
Baseline: baselines\test260618_01_balanced.json
```

一键脚本会执行：

```text
1. 检查 .venv
2. 查找 blender.exe
3. 调用 gs-cleaner run
4. 输出 mesh_features.npz
5. 生成 strict/balanced/completeness/best mask
6. 生成诊断图
7. 重建 output_clean.blend
8. 打印 quality_gate 摘要
9. 调用 compare_runs.py 做 baseline 回归
```

指定 Blender 路径：

```powershell
.\scripts\run_sample.ps1 `
  -BlenderPath "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

指定输出目录：

```powershell
.\scripts\run_sample.ps1 `
  -OutDir runs\my_cleaner_validation
```

只运行，不做 baseline 对比：

```powershell
.\scripts\run_sample.ps1 -SkipCompare
```

## 4. 直接调用 gs-cleaner 完整流程

如果需要手动控制参数，可以直接调用 CLI：

```powershell
.\.venv\Scripts\gs-cleaner.exe run `
  --input D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend `
  --object MaAnShan_original_noisy_backup `
  --config configs\balanced.yaml `
  --out runs\manual_balanced_run `
  --blender "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --output-blend runs\manual_balanced_run\output_clean.blend
```

## 5. 从 mesh_features.npz 续跑

如果已经导出过特征，不需要重复打开 Blender：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features runs\test260618_01_run_sample_v1\mesh_features.npz `
  --config configs\balanced.yaml `
  --out runs\features_only_validation
```

这会跳过：

```text
Blender 打开 .blend
Blender 导出 mesh_features.npz
Blender 重建 output_clean.blend
```

只执行：

```text
读取特征 -> 规则清理 -> 质检 -> mask 和诊断图输出
```

## 6. 单独做 baseline 对比

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_run_sample_v1 `
  --write-summary runs\test260618_01_run_sample_v1\reports\baseline_compare.json
```

成功时会看到：

```text
Result: PASS (22/22 checks)
```

## 7. 期望输出

一次完整 run 的目录结构：

```text
runs/<job>/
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

输出 `.blend` 中应包含：

```text
Excavator_Clean_Complete_CleanPointCloud
```

原始噪声对象保留但隐藏：

```text
MaAnShan_original_noisy_backup
```

## 8. 当前样本验收指标

当前规则版在已验证样本上的基线：

```text
input_faces: 7,533,385
input_vertices: 3,767,199
best_strategy: completeness
selected_faces: 3,477,822
selected_ratio: 0.461655
main_component_ratio: 0.999970
quality_gate.accepted: true
baseline comparison: PASS
```

