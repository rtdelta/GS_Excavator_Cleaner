# V06 Commands

## 1. 自动渲染范围

真实语义流程默认使用：

```powershell
.\scripts\run_blender_segment_views.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -RenderFaceMask "runs\test260618_01_run_sample_v1\masks\best_mask.npz" `
  -RenderScope auto `
  -OutDir "runs\test260618_01_hf_auto_scope_v1" `
  -Backend hf_grounded_sam `
  -Views 4 `
  -Resolution 256 `
  -Device cpu `
  -SkipRebuild
```

`-RenderScope auto` 会先运行 visibility probe，再决定主渲染使用完整场景还是候选区域。

## 2. 只运行 raycast/mock 验证链路

这个命令不调用真实视觉模型，适合快速验证自动探测、face-id 渲染、mask 回投和 cleaner 是否能跑通：

```powershell
.\scripts\run_blender_raycast_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -RenderFaceMask "runs\test260618_01_run_sample_v1\masks\best_mask.npz" `
  -RenderScope auto `
  -OutDir "runs\test260618_01_auto_scope_probe_mock_v1" `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -NoPreview `
  -SkipRebuild
```

## 3. 手动运行 visibility-probe

如果已经有完整渲染和候选渲染 manifest，可以单独比较：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe visibility-probe `
  --full-render-manifest "runs\job\visibility_probe\full_renders\render_manifest.json" `
  --candidate-render-manifest "runs\job\visibility_probe\candidate_renders\render_manifest.json" `
  --candidate-mask "runs\test260618_01_run_sample_v1\masks\best_mask.npz" `
  --out "runs\job\visibility_probe\visibility_probe.json" `
  --occlusion-threshold 0.60 `
  --min-full-candidate-fraction 0.12 `
  --min-candidate-pixels 256
```

## 4. 参数说明

`-RenderScope`

```text
auto
  自动探测，推荐默认值。

full
  强制完整场景渲染。适合没有外壳、粗候选 mask 不可靠、或需要检查环境遮挡影响的场景。

candidate_only
  强制只渲染候选 mask。必须提供 -RenderFaceMask。
```

`-RenderFaceMask`

```text
粗候选 face mask，通常来自第一阶段 rule/color/voxel cleaner 的 best_mask.npz。
auto 和 candidate_only 模式都需要它。
```

`-ProbeViews`

```text
探测视角数量。默认 4。
视角越多，判断越稳定；视角越少，速度越快。
```

`-ProbeResolution`

```text
探测渲染分辨率。默认 128。
64 可用于 smoke test；正式运行建议 128 或 256。
```

`-ProbeOcclusionThreshold`

```text
遮挡比例阈值。默认 0.60。
如果 occlusion_ratio 超过该值，说明完整场景中候选 face 大量不可见。
```

`-ProbeMinFullCandidateFraction`

```text
完整场景画面中候选 face 最小占比。默认 0.12。
低于该值时，即使不是强遮挡，也认为直接全场景语义分割风险较高。
```

`-ProbeMinCandidatePixels`

```text
候选渲染中的最小候选像素参考值。默认 256。
低于该值不会直接改变结论，只会降低 confidence。
```

## 5. 已验证样例

已验证命令：

```powershell
.\scripts\run_blender_raycast_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -RenderFaceMask "runs\test260618_01_run_sample_v1\masks\best_mask.npz" `
  -RenderScope auto `
  -OutDir "runs\test260618_01_auto_scope_probe_mock_v3" `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -NoPreview `
  -SkipRebuild
```

关键结果：

```text
recommended_render_scope: candidate_only
confidence: low
decision_reason: small_full_scene_candidate_fraction
occlusion_ratio: 0.4274
full_candidate_fraction: 0.0349
quality_gate.accepted: true
selected_faces: 3,532,851
main_component_ratio: 0.999965
```

主渲染 manifest 已确认：

```json
{
  "face_mask": "runs\\test260618_01_run_sample_v1\\masks\\best_mask.npz"
}
```

