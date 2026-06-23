# V05 Vision Diagnostics And Fallback

V05 的目标是让真实视觉模型第一次运行时可诊断、可回退、可复盘。

新增能力：

```text
1. segment-views 自动生成 RGB/mask/box overlay
2. semantic_mask_manifest.json 顶层写 mask_summary
3. 每个 view 记录 segment_status / segment_error / boxes / labels / score
4. fuse-masks 额外生成 face_prob_summary.json
5. hf_grounded_sam 支持检测阈值自动回退
6. 新增 vision-check 命令检查 torch / CUDA / transformers / 可选模型加载
```

## 诊断输出

分割阶段输出：

```text
runs/job/
  semantic_masks/
    view_0000_mask.npy
    view_0000_mask.png

  diagnostics/
    semantic_overlays/
      view_0000_overlay.png

  fusion/
    semantic_mask_manifest.json
```

融合阶段输出：

```text
runs/job/fusion/
  face_prob.npz
  face_prob_summary.json
```

## semantic_mask_manifest

manifest 顶层包含：

```json
{
  "mask_generator": "hf_grounded_sam",
  "failed_views": 0,
  "zero_mask_views": 0,
  "mask_summary": {
    "total_views": 4,
    "mask_pixels_min": 1032,
    "mask_pixels_max": 44120,
    "mask_pixels_mean": 18031.5
  }
}
```

每个 view 包含：

```json
{
  "name": "view_0000",
  "mask": "semantic_masks/view_0000_mask.npy",
  "mask_png": "semantic_masks/view_0000_mask.png",
  "overlay": "diagnostics/semantic_overlays/view_0000_overlay.png",
  "segment_status": "ok",
  "segment_error": "",
  "segment_score": 0.78,
  "segment_boxes": [[120.0, 40.0, 300.0, 240.0]],
  "segment_labels": ["excavator"],
  "mask_pixels": 23041
}
```

## face_prob_summary

`face_prob_summary.json` 用于判断 2D mask 回投是否异常：

```json
{
  "face_count": 7533385,
  "views": 4,
  "visible_faces": 18210,
  "hit_faces": 15531,
  "visible_face_ratio": 0.0024,
  "hit_visible_ratio": 0.8529,
  "mean_face_prob_visible": 0.71
}
```

常见异常：

```text
visible_faces 很少
  渲染分辨率太低、视角太少，或相机 bbox 不对。

hit_visible_ratio 接近 0
  视觉模型没识别出挖掘机，mask 基本为空。

hit_visible_ratio 接近 1 且 bbox 膨胀
  mask 过大，可能把环境也纳入目标。

zero_mask_views > 0
  某些视角检测失败，需要看 overlay 和 segment_error。
```

## 阈值回退

`hf_grounded_sam` 默认先使用：

```text
box_threshold: 0.30
text_threshold: 0.25
```

如果没有检测框，会自动尝试：

```text
retry_box_thresholds: 0.22,0.15
retry_text_thresholds: 0.18,0.12
```

可手动覆盖：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe segment-views `
  --backend hf_grounded_sam `
  --retry-box-thresholds "0.25,0.18,0.10" `
  --retry-text-thresholds "0.20,0.15,0.10"
```

每个 view 的 `segment_metadata.detection_attempts` 会记录每次尝试的阈值和框数量。

## 环境检查

轻量检查：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check
```

实际加载模型：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check --load-models
```

当前已检查到 core `.venv` 没有 torch，这是预期状态；真实模型需要先运行：

```powershell
.\scripts\setup_vision_env.ps1
```
