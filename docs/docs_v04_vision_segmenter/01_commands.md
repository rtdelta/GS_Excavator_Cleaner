# V04 Commands

## 1. 安装独立 vision 环境

```powershell
.\scripts\setup_vision_env.ps1
```

这会创建：

```text
.venv_vision
```

真实模型后端建议使用 `.venv_vision`，避免污染 core 环境。

## 2. 使用 mock 后端验证链路

```powershell
.\.venv\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --out "runs\job" `
  --backend mock `
  --features "runs\job\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --mask-mode seed_bbox `
  --fuse `
  --run-cleaner
```

## 3. 使用外部 mask 后端

当其它程序已经生成 mask：

```text
runs/job/semantic_masks/view_0000_mask.npy
runs/job/semantic_masks/view_0001_mask.npy
```

运行：

```powershell
.\.venv\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --out "runs\job" `
  --backend external `
  --mask-dir "runs\job\semantic_masks" `
  --mask-pattern "{name}_mask.npy" `
  --features "runs\job\mesh_features.npz" `
  --fuse
```

## 4. 使用 Hugging Face GroundingDINO + SAM

先安装：

```powershell
.\scripts\setup_vision_env.ps1
```

然后运行：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --out "runs\job" `
  --backend hf_grounded_sam `
  --features "runs\job\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --prompt "excavator" `
  --prompt "construction excavator" `
  --prompt "tracked excavator" `
  --device cuda `
  --box-threshold 0.30 `
  --text-threshold 0.25 `
  --max-boxes 6 `
  --fuse `
  --run-cleaner
```

首次运行可能下载模型权重。

## 5. 一键多视角运行

```powershell
.\scripts\run_blender_segment_views.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_segment_views_v1" `
  -Backend mock `
  -Views 4 `
  -Resolution 256 `
  -SkipRebuild
```

真实模型版本：

```powershell
.\scripts\run_blender_segment_views.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_segment_views_hf_v1" `
  -Backend hf_grounded_sam `
  -Views 4 `
  -Resolution 256 `
  -Device cuda `
  -SkipRebuild
```

## 6. 输出结构

```text
runs/job/
  renders/
    render_manifest.json
    view_0000_face_id.npy
    view_0000_rgb.png

  semantic_masks/
    view_0000_mask.npy
    view_0000_mask.png

  fusion/
    semantic_mask_manifest.json
    face_prob.npz

  reports/
    run_report.json
```

`semantic_mask_manifest.json` 会记录每个视角：

```text
mask path
mask pixel count
segment_status
segment_error
segment_score
segment_boxes
segment_labels
```
