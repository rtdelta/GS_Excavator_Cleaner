# V10 Real Semantic Backend Commands

## 1. 检查真实视觉环境

轻量检查：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --device cpu
```

检查 GroundingDINO，不加载 SAM：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --device cpu `
  --sam-model none `
  --load-models
```

检查 GroundingDINO + SAM：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --device cpu `
  --load-models
```

当前验证环境：

```text
torch: 2.12.1+cpu
transformers: 5.12.1
cuda_available: false
device: cpu
model_load.detector: ok
model_load.sam: ok
```

## 2. PLY + full SAM 正式输出

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputPly "runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply" `
  -NormalizedObjectName ImportedNoisyPLY `
  -OutDir "runs\test260618_01_auto_clean_input_ply_hf_sam_v1" `
  -Backend hf_grounded_sam `
  -Views 1 `
  -Resolution 256 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

关键结果：

```text
acceptance_report: reports/acceptance_summary.json
semantic_diagnostics: fusion/semantic_diagnostics.json
output_blend: output_clean.blend
status: accepted
risk_level: low
acceptance_score: 1.0
```

## 3. PLY + detector box-mask 快速路径

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputPly "runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply" `
  -NormalizedObjectName ImportedNoisyPLY `
  -OutDir "runs\test260618_01_auto_clean_input_ply_hf_boxmask_v1" `
  -Backend hf_grounded_sam `
  -SamModel none `
  -Views 1 `
  -Resolution 256 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

该模式不调用 SAM，而是把 detector boxes 合成 mask。优点是快、稳、依赖少；缺点是 mask 往往偏大。

本次结果：

```text
status: accepted
risk_level: high
acceptance_score: 0.933333
mask_ratio: 0.230712890625
hit_visible_ratio: 0.9997443762781186
```

## 4. 提高成功率的参数

更多视角：

```powershell
-Views 4
```

更高分辨率：

```powershell
-Resolution 384
```

降低初始阈值：

```powershell
-BoxThreshold 0.22 `
-TextThreshold 0.18
```

增加 retry 阈值：

```powershell
-RetryBoxThresholds "0.22,0.15,0.10" `
-RetryTextThresholds "0.18,0.12,0.08"
```

保守完整性 fallback：

```powershell
-SamModel none
```

关闭自动 fallback：

```powershell
-DisableFallback
```

## 5. 快速读取诊断

```powershell
Get-Content `
  "runs\test260618_01_auto_clean_input_ply_hf_sam_v1\fusion\semantic_diagnostics.json"
```

检查最终验收：

```powershell
Get-Content `
  "runs\test260618_01_auto_clean_input_ply_hf_sam_v1\reports\acceptance_summary.json"
```

需要关注：

```text
scores.semantic.diagnosis
scores.semantic.diagnosis_counts
scores.semantic.hit_visible_ratio
scores.semantic.views_with_boxes
scores.semantic.views_with_retries
scores.output.status
key_metrics.output_face_count_delta
```

