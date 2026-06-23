# V05 Commands

## 1. 安装 vision 环境

```powershell
.\scripts\setup_vision_env.ps1
```

## 2. 检查环境

不加载权重：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check
```

加载权重：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --load-models `
  --out "runs\vision_check.json"
```

## 3. 真实模型单视角 smoke test

建议先使用已有低分辨率 render manifest：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\test260618_01_blender_raycast_mock_smoke_v5\renders\render_manifest.json" `
  --out "runs\test260618_01_hf_grounded_sam_smoke_v1" `
  --backend hf_grounded_sam `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --prompt "excavator" `
  --prompt "construction excavator" `
  --prompt "tracked excavator" `
  --prompt "construction machine" `
  --device cuda `
  --box-threshold 0.30 `
  --text-threshold 0.25 `
  --retry-box-thresholds "0.22,0.15" `
  --retry-text-thresholds "0.18,0.12" `
  --fuse `
  --run-cleaner
```

如果 CUDA 不可用，把 `--device cuda` 改成：

```powershell
--device cpu
```

## 4. 生成 overlay

`segment-views` 默认生成 overlay：

```text
runs/job/diagnostics/semantic_overlays/view_0000_overlay.png
```

大量视角调试完毕后可关闭：

```powershell
--no-overlays
```

## 5. 一键真实模型流程

```powershell
.\scripts\run_blender_segment_views.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -RenderFaceMask "runs\test260618_01_run_sample_v1\masks\best_mask.npz" `
  -OutDir "runs\test260618_01_hf_grounded_sam_v1" `
  -Backend hf_grounded_sam `
  -Views 4 `
  -Resolution 256 `
  -Device cuda `
  -SkipRebuild
```

## 6. 本阶段已验证命令

使用 mock 后端验证诊断链路：

```powershell
.\.venv\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\test260618_01_blender_raycast_mock_smoke_v5\renders\render_manifest.json" `
  --out "runs\test260618_01_segment_views_diagnostics_smoke_v1" `
  --backend mock `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config configs\balanced.yaml `
  --mask-mode seed_bbox `
  --no-cache `
  --fuse `
  --run-cleaner
```

结果：

```text
tests: 7 passed
failed_views: 0
zero_mask_views: 0
face_prob_summary: generated
quality_gate.accepted: true
```

实际成功的 4-view GroundingDINO + SAM 命令使用候选 face-mask 渲染，以避免环境面遮挡目标：

```powershell
.\scripts\run_blender_segment_views.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -RenderFaceMask "runs\test260618_01_run_sample_v1\masks\best_mask.npz" `
  -OutDir "runs\test260618_01_hf_grounded_sam_4view_256_v1" `
  -Backend hf_grounded_sam `
  -Views 4 `
  -Resolution 256 `
  -Device cpu `
  -SkipRebuild
```

已验证结果：

```text
failed_views: 0
zero_mask_views: 0
overlays: 4
quality_gate.accepted: true
selected_faces: 3,599,540
```
