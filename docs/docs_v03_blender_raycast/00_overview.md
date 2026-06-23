# V03 Blender Raycast Face-ID Backend

V03 的目标是把 V02 的 CPU face-center mock 投影升级为更准确的三角面命中渲染。

当前实现使用 Blender 后台脚本逐像素 raycast：

```text
view_manifest.json
  -> Blender BVHTree ray_cast
  -> renders/view_0000_face_id.npy
  -> renders/view_0000_depth.npy
  -> renders/render_manifest.json
```

后续真实语义模型只需要读取每个 view 的 RGB 图，输出同尺寸 mask：

```text
semantic_masks/view_0000_mask.npy
```

然后执行：

```text
face_id.npy + mask.npy
  -> fusion/face_prob.npz
  -> run-features --face-prob
```

## 新增能力

1. `make-view-manifest`
   根据 `mesh_features.npz` 和配置生成多视角相机 manifest。

2. `scripts/blender_render_views.py`
   在 Blender 中按 view manifest 渲染 face-id、depth、normal、RGB 预览。

3. `mock-masks`
   对已有 render manifest 生成 mock mask，用于在接入真实 SAM 前验证完整链路。

4. `fuse-masks`
   将外部 mask 和 face-id buffer 融合为 `face_prob.npz`。

5. `scripts/run_blender_raycast_mock.ps1`
   一键串联 manifest、Blender raycast、mock mask、fusion、cleaner。

## 当前后端策略

脚本会优先尝试：

```text
BVHTree.FromObject(evaluated_object, depsgraph)
```

当前测试样本的 3DGS mesh 在 Blender 对象级 BVH 上不可用，因此自动 fallback 到：

```text
BVHTree.FromPolygons(features.vertices, features.faces)
```

这个 fallback 的好处是：

1. face id 与 `mesh_features.npz` 的 face 行号天然一致。
2. 不依赖对象 evaluated mesh 是否可用。
3. 对当前 753 万面样本已经完成 smoke test。

代价是：

1. 建 BVH 需要额外读取 `mesh_features.npz`。
2. 大规模模型启动时有明显 BVH 构建成本。
3. 仍是 CPU raycast，不是最终 GPU raster。

## Smoke Test

已验证命令：

```powershell
.\scripts\run_blender_raycast_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_blender_raycast_mock_smoke_v5" `
  -Views 1 `
  -Resolution 64 `
  -Limit 1 `
  -NoPreview `
  -SkipRebuild
```

结果：

```text
input_faces: 7,533,385
rendered_views: 1
resolution: 64
visible_pixels: 4,069
quality_gate.accepted: true
best_strategy: completeness
selected_faces: 3,489,231
```

这不是最终质量参数，只是验证真实 Blender face-id 后端已经能在大模型上完成端到端链路。
