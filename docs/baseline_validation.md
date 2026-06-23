# Baseline Validation

本项目现在有两层验证：

1. `quality_gate`：单次运行内部自检，判断本次结果是否可信。
2. `compare_runs.py`：跨版本回归对比，判断本次结果是否相对基线退化。

## 一键运行

```powershell
.\scripts\run_sample.ps1
```

默认运行：

```text
input: D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend
object: MaAnShan_original_noisy_backup
config: configs\balanced.yaml
baseline: baselines\test260618_01_balanced.json
```

脚本会自动完成：

```text
1. 检查 .venv 和 gs-cleaner
2. 查找 Blender
3. 运行完整 Blender -> features -> mask -> rebuild 流程
4. 打印 quality_gate 摘要
5. 调用 baseline 对比
```

指定输出目录：

```powershell
.\scripts\run_sample.ps1 -OutDir runs\my_validation_run
```

只运行样本，不做基线比较：

```powershell
.\scripts\run_sample.ps1 -SkipCompare
```

指定 Blender 路径：

```powershell
.\scripts\run_sample.ps1 -BlenderPath "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

## 手动对比

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_full_quality_gate_v1
```

写出机器可读摘要：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_full_quality_gate_v1 `
  --write-summary runs\test260618_01_full_quality_gate_v1\reports\baseline_compare.json
```

## 当前基线

`baselines/test260618_01_balanced.json` 固化了当前已接受结果：

```text
best_strategy: completeness
quality_gate.accepted: true
selected_faces: 3,477,822
selected_ratio: 0.461655
main_component_ratio: 0.999970
bbox_input_volume_ratio: 0.000125
faces_per_occupied_voxel: 660.68
bbox_occupancy_ratio: 0.099067
```

## 失败意味着什么

常见失败项：

```text
quality_gate.accepted = false
  单次运行自检失败，通常说明结果过少、过大、太稀疏或连通性变差。

file:* = FAIL
  输出文件缺失，例如 output_clean.blend、best_mask.npz 或诊断图没有生成。

relative:quality_gate.selected_faces = FAIL
  输出面数偏离基线过大，可能是目标被切掉或环境点被大量保留。

minimum:quality_gate.main_component_ratio = FAIL
  主体连通性下降，可能出现断裂或远离主体的噪声块。

maximum:quality_gate.bbox_input_volume_ratio = FAIL
  bbox 相对原始场景膨胀，通常意味着环境点又被选入。
```

## 调参建议

如果目标被切掉：

```yaml
rule_extraction:
  completeness:
    bbox_margin_voxel_factor: 2.5
    density_threshold: 16
```

如果环境雾点过多：

```yaml
rule_extraction:
  balanced:
    density_threshold: 40
quality:
  max_bbox_input_volume_ratio: 0.001
```

如果不同版本算法确实改进了结果，需要更新基线时，先人工检查诊断图和输出 `.blend`，再修改 baseline 的 expected 值和容差。
