# V04 Vision Segmenter

V04 的目标是把多视角 2D 语义分割变成项目内的一等模块。

现在 3D 侧接口已经固定：

```text
render_manifest.json
  -> segment-views
  -> semantic_masks/view_0000_mask.npy
  -> fusion/semantic_mask_manifest.json
  -> fuse-masks
  -> fusion/face_prob.npz
  -> run-features --face-prob
```

## 新增模块

```text
src/gs_cleaner/vision/
  segmenter.py
    后端协议、上下文、输出结构、后端工厂

  segment_views.py
    按 render manifest 逐视角调用后端，写 mask manifest

  backends/
    mock.py
      用 face-id + 施工色种子生成测试 mask

    external.py
      读取外部已有 mask，适合接任意自定义模型

    hf_grounded_sam.py
      可选 Hugging Face GroundingDINO + SAM 后端
```

## 后端类型

### `mock`

用于测试完整链路，不是真实视觉模型。

输入：

```text
features.npz
config.yaml
render_manifest.json
```

输出：

```text
semantic_masks/view_0000_mask.npy
fusion/semantic_mask_manifest.json
```

### `external`

用于接外部脚本或人工之外的任意模型推理结果。

只要外部系统写出：

```text
semantic_masks/view_0000_mask.npy
```

就能由本项目继续做：

```text
mask + face_id -> face_prob -> clean mesh
```

### `hf_grounded_sam`

可选真实模型后端。

默认模型：

```text
detector: IDEA-Research/grounding-dino-tiny
segmenter: facebook/sam-vit-base
```

该后端只有显式调用时才加载 `torch`、`transformers` 和模型权重。

## Smoke Test

已验证命令：

```powershell
.\.venv\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\test260618_01_blender_raycast_mock_smoke_v5\renders\render_manifest.json" `
  --out "runs\test260618_01_segment_views_mock_smoke_v1" `
  --backend mock `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config configs\balanced.yaml `
  --mask-mode seed_bbox `
  --fuse `
  --run-cleaner
```

结果：

```text
input_faces: 7,533,385
backend: mock
failed_views: 0
views: 1
quality_gate.accepted: true
best_strategy: completeness
selected_faces: 3,489,231
```

这验证了新的 `segment-views` 命令可以消费 Blender raycast face-id 输出，并继续完成 face probability 融合和 3D 清理。
