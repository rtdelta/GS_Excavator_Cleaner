# 开发、扩展与故障定位

本页面向后续开发：如何调参、如何新增样本、如何定位失败、如何向多视角神经分割扩展。

## 1. 当前版本定位

当前版本是：

```text
v01_rule_color_voxel
```

它解决的是第一阶段：

```text
从 noisy 3DGS / Blender mesh 场景中自动提取完整挖掘机单体。
```

它不解决：

```text
部件级语义分割
骨骼绑定
贴图材质生成
任意颜色/任意场景下的完美通用识别
```

## 2. 开发时推荐循环

### 2.1 只改 Python 算法

如果只改：

```text
src/gs_cleaner/geometry/
src/gs_cleaner/quality/
configs/*.yaml
```

推荐使用已有特征续跑：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features runs\test260618_01_run_sample_v1\mesh_features.npz `
  --config configs\balanced.yaml `
  --out runs\dev_features_test
```

这样不需要重复打开 Blender。

### 2.2 改 Blender 导出或重建脚本

如果改：

```text
scripts/blender_export.py
scripts/blender_rebuild.py
```

必须跑完整流程：

```powershell
.\scripts\run_sample.ps1 -OutDir runs\dev_full_test
```

### 2.3 改回归逻辑

如果改：

```text
scripts/compare_runs.py
baselines/*.json
```

先对已有 run 做比较：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_run_sample_v1
```

## 3. 新增一个样本基线

假设新样本：

```text
input: D:\data\new_scene.blend
object: OriginalNoisyMesh
config: configs\balanced.yaml
```

### 3.1 运行样本

```powershell
.\scripts\run_sample.ps1 `
  -InputBlend D:\data\new_scene.blend `
  -ObjectName OriginalNoisyMesh `
  -OutDir runs\new_scene_balanced `
  -SkipCompare
```

### 3.2 人工检查

检查：

```text
runs/new_scene_balanced/output_clean.blend
runs/new_scene_balanced/diagnostics/best_clean_instance_xz.png
runs/new_scene_balanced/reports/run_report.json
```

确认：

```text
1. 挖掘机主体完整。
2. 没有明显大范围环境点。
3. 履带和臂端没有明显切掉。
4. quality_gate.accepted=true。
```

### 3.3 建立 baseline

复制当前 baseline：

```powershell
Copy-Item baselines\test260618_01_balanced.json baselines\new_scene_balanced.json
```

根据新 run 的 `quality_gate` 修改：

```text
expected_best_strategy
relative_metrics
absolute_metrics
minimum_metrics
maximum_metrics
```

### 3.4 验证 baseline

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\new_scene_balanced.json `
  --run runs\new_scene_balanced
```

## 4. 调参路径

### 4.1 目标被切掉

症状：

```text
selected_faces 明显低于 baseline
履带/铲斗/臂端缺失
diagnostics 中轮廓不完整
```

优先调：

```yaml
rule_extraction:
  completeness:
    bbox_margin_voxel_factor: 2.5
    density_threshold: 16
  bbox_margin_fraction: 0.04
```

也可以：

```yaml
quality:
  score_tie_epsilon: 0.005
  completeness_tiebreak: true
```

### 4.2 环境雾点过多

症状：

```text
bbox_input_volume_ratio 上升
diagnostics 中目标周围有大片雾状点
selected_faces 明显过高
```

优先调：

```yaml
rule_extraction:
  balanced:
    density_threshold: 40
  completeness:
    density_threshold: 28
  bbox_margin_fraction: 0.02
```

如果环境暖色误入：

```yaml
rule_extraction:
  warm_red_green_ratio: 1.08
  warm_min_saturation: 0.25
```

### 4.3 颜色种子失败

症状：

```text
规则主路径返回 None
进入 broad seed fallback
结果变得很宽或很不稳定
```

可尝试：

```yaml
rule_extraction:
  min_seed_faces: 300
  min_seed_component_faces: 300
  warm_red_green_ratio: 1.02
  warm_min_saturation: 0.12
```

如果目标不是暖色：

```text
规则版可能不适合，应接入多视角视觉模型。
```

### 4.4 输出过碎

症状：

```text
component_count 高
main_component_ratio 下降
far_component_ratio 上升
```

可尝试：

```yaml
geometry:
  voxel_size: 0.10
quality:
  max_far_component_ratio: 0.05
```

## 5. 常见错误定位

### 5.1 Blender executable not found

解决：

```powershell
.\scripts\run_sample.ps1 `
  -BlenderPath "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

或设置环境变量：

```powershell
$env:BLENDER_PATH = "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

### 5.2 Mesh object not found

原因：

```text
--object 或 -ObjectName 与 Blender 中对象名不一致。
```

解决：

```powershell
& "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --background input.blend `
  --python-expr "import bpy; print([o.name for o in bpy.data.objects])"
```

### 5.3 Mask length does not match face count

原因：

```text
best_mask.npz 与当前输入 .blend / object 不匹配。
```

常见情况：

```text
1. 用旧 mask 重建新 mesh。
2. 输入对象换了。
3. 导出和重建使用的对象不同。
```

解决：

```text
重新运行完整 gs-cleaner run。
```

### 5.4 quality_gate accepted=false

先看：

```text
reports/run_report.json
quality_gate.warnings
strategies[].warnings
```

再看：

```text
diagnostics/best_clean_instance_xz.png
```

根据 warning 调参。

### 5.5 compare_runs.py FAIL

说明：

```text
本次结果相对 baseline 发生退化或超出容差。
```

不一定是程序错误，也可能是算法参数确实改变了。

处理顺序：

```text
1. 打开 diagnostics。
2. 打开 output_clean.blend。
3. 判断结果是否真的更好。
4. 如果更好，更新 baseline。
5. 如果更差，回退算法或调参。
```

## 6. 如何接入多视角神经分割

当前已有预留模块：

```text
src/gs_cleaner/render/
src/gs_cleaner/vision/
src/gs_cleaner/fusion/
```

目标流程：

```text
.blend / mesh
  ↓
多视角 RGB / depth / face-id
  ↓
开放词汇检测 excavator
  ↓
SAM/SAM2 mask
  ↓
face-id 回投
  ↓
face_prob
  ↓
build_instance_mask(..., face_prob=face_prob)
  ↓
规则几何融合与质检
```

已有接口：

```text
run-features --face-prob <npz>
```

`face_prob.npz` 预期字段：

```text
face_prob: float32 array, shape = (N_faces,)
```

当前 `build_instance_mask()` 已支持：

```python
build_instance_mask(features, cfg, face_prob=face_prob, strategy=name)
```

但完整多视角渲染、模型推理和 face-id 回投尚未作为默认生产流程实现。

## 7. 如何保持可回归

每次改动后至少运行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

然后运行：

```powershell
.\scripts\run_sample.ps1 -OutDir runs\validation_after_change
```

如果只改算法不改 Blender 脚本：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features runs\test260618_01_run_sample_v1\mesh_features.npz `
  --config configs\balanced.yaml `
  --out runs\validation_features_only

.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\validation_features_only
```

注意：

```text
run-features 不生成 output_clean.blend。
如果 baseline required_files 包含 output_clean.blend，对比会失败。
这种情况下需要使用完整 run，或为 features-only 单独建 baseline。
```

## 8. 文档更新原则

当修改以下内容时，应同步更新文档：

```text
CLI 参数变化:
  02_command_line_reference.md

YAML 参数变化:
  03_configuration_reference.md

源码结构变化:
  04_architecture_file_function.md

流程顺序变化:
  05_execution_flow.md

算法逻辑变化:
  06_algorithm_rule_color_voxel.md
  07_key_code_blocks.md

报告字段或 baseline 变化:
  08_outputs_quality_regression.md
```

## 9. 下一阶段建议

建议顺序：

```text
1. 增加 features-only baseline 类型。
2. 增加多样本 batch_run.ps1。
3. 接入真实多视角渲染 RGB/depth/face-id。
4. 接入 GroundingDINO / YOLO-World + SAM2。
5. 生成 face_prob.npz。
6. 将 face_prob 与当前 rule_color_voxel 融合。
7. 对每个样本建立 baseline。
```

核心原则：

```text
每引入一个新能力，都必须能被 run_report 和 compare_runs 量化。
```

