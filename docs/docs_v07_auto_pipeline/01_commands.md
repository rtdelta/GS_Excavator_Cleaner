# V07 Commands

## 1. 最小一键调用

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -OutDir "runs\test260618_01_auto_clean_v1"
```

默认后端是 `mock`，用于验证工程链路。真实语义分割需要显式指定 `hf_grounded_sam`。

## 2. 真实 GroundingDINO + SAM 流程

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -OutDir "runs\test260618_01_auto_clean_hf_v1" `
  -Backend hf_grounded_sam `
  -Device cpu `
  -Views 4 `
  -Resolution 256
```

如果有 CUDA：

```powershell
-Device cuda
```

## 3. 快速 smoke test

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -OutDir "runs\test260618_01_auto_clean_mock_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

`-SkipRebuild` 只跳过最终 `output_clean.blend` 重建，用于快速验证流程。正式输出 clean blend 时不要加。

## 4. 重要参数

`-Backend`

```text
mock
  不调用真实视觉模型，使用已有 mock mask 链路验证渲染、回投、融合和清理。

hf_grounded_sam
  使用 GroundingDINO + SAM 做真实多视角语义分割。
```

`-RenderScope`

```text
auto
  默认。先用 coarse best_mask 做 visibility probe，再自动选择 full 或 candidate_only。

full
  强制完整场景渲染。

candidate_only
  强制只渲染 coarse best_mask 对应候选区域。
```

`-Views` / `-Resolution`

```text
主语义渲染视角数与分辨率。
```

`-ProbeViews` / `-ProbeResolution`

```text
visibility probe 的低成本探测视角数与分辨率。
```

`-Prompts`

```text
真实视觉模型使用的文本提示。默认：
excavator
construction excavator
tracked excavator
```

`-MaxFailedViews` / `-MaxZeroMaskViews`

```text
自动质量门限。默认都是 0。
如果最终报告中的 failed_views 或 zero_mask_views 超过阈值，一键流程会认为本次 final attempt 未通过。
```

`-DisableFallback`

```text
关闭自动回退。默认不关闭。
```

`-ForcePrimaryReject`

```text
开发/验证参数。即使 primary attempt 通过，也强制将它标记为 forced_rejected，用来验证 fallback 是否真的会执行。
正式运行不要使用。
```

`-FallbackViews` / `-FallbackResolution`

```text
真实视觉后端低阈值 fallback 使用的视角数与分辨率。
默认 0 表示自动选择：
FallbackViews = max(Views, min(Views * 2, Views + 4))
FallbackResolution = Resolution
```

`-FallbackBoxThreshold` / `-FallbackTextThreshold`

```text
真实视觉后端 fallback 的第一轮检测阈值。
默认：
FallbackBoxThreshold = 0.22
FallbackTextThreshold = 0.18
```

`-FallbackRetryBoxThresholds` / `-FallbackRetryTextThresholds`

```text
真实视觉后端 fallback 内部继续降阈值重试。
默认：
FallbackRetryBoxThresholds = "0.18,0.10"
FallbackRetryTextThresholds = "0.14,0.08"
```

## 5. 已验证 smoke

已运行：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -OutDir "runs\test260618_01_auto_clean_mock_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

结果：

```text
coarse accepted: true
coarse selected_faces: 3,477,822
final accepted: true
final selected_faces: 3,532,851
final main_component_ratio: 0.999965
render_scope: candidate_only
decision_reason: small_full_scene_candidate_fraction
failed_views: 0
zero_mask_views: 0
```

主渲染 manifest 确认：

```json
{
  "face_mask": "runs\\test260618_01_auto_clean_mock_v1\\coarse\\masks\\best_mask.npz"
}
```

## 6. 已验证 rebuild 输出

已运行：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_auto_clean_mock_rebuild_v2" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

结果：

```text
output_clean.blend: generated
output_blend_exists: true
final accepted: true
selected_faces: 3,532,851
```

## 7. 已验证真实模型一键 smoke

已运行：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_auto_clean_hf_smoke_v1" `
  -Backend hf_grounded_sam `
  -Views 1 `
  -Resolution 256 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

结果：

```text
backend: hf_grounded_sam
render_scope: candidate_only
failed_views: 0
zero_mask_views: 0
overlays: 1
final accepted: true
selected_faces: 3,532,851
```

## 8. 已验证 fallback mock

已运行：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_auto_clean_fallback_mock_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -ForcePrimaryReject `
  -SkipRebuild
```

结果：

```text
attempt_count: 2
attempt_01_primary: forced_rejected
attempt_02_candidate_only: accepted
selected_attempt: attempt_02_candidate_only
final accepted: true
failed_views: 0
zero_mask_views: 0
```

## 9. 已验证真实模型 4-view

已运行：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_auto_clean_hf_4view_v1" `
  -Backend hf_grounded_sam `
  -Views 4 `
  -Resolution 256 `
  -ProbeViews 2 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

结果：

```text
backend: hf_grounded_sam
attempt_count: 1
selected_attempt: attempt_01_primary
render_scope: candidate_only
render_scope_confidence: high
failed_views: 0
zero_mask_views: 0
overlays: 4
selected_faces: 3,599,540
main_component_ratio: 0.999947
```

`face_prob_summary.json` 关键值：

```text
visible_faces: 19,370
hit_faces: 9,857
hit_visible_ratio: 0.5088797
mean_face_prob_visible: 0.5022595
```
