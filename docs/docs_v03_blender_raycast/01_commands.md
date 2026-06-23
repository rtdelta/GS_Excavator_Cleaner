# V03 Commands

## 1. 一键 raycast mock 闭环

```powershell
.\scripts\run_blender_raycast_mock.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Config "configs\balanced.yaml" `
  -OutDir "runs\test260618_01_blender_raycast_mock_v1" `
  -Views 12 `
  -Resolution 384 `
  -MaskMode seed_bbox
```

如果已经有 `mesh_features.npz`：

```powershell
.\scripts\run_blender_raycast_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_blender_raycast_mock_v1" `
  -Views 12 `
  -Resolution 384 `
  -MaskMode seed_bbox
```

快速 smoke test：

```powershell
.\scripts\run_blender_raycast_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\raycast_smoke" `
  -Views 1 `
  -Resolution 64 `
  -Limit 1 `
  -NoPreview `
  -SkipRebuild
```

## 2. 拆分阶段运行

生成相机 manifest：

```powershell
.\.venv\Scripts\gs-cleaner.exe make-view-manifest `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --out "runs\job\view_manifest.json" `
  --views 12 `
  --resolution 384
```

在 Blender 中渲染 face-id：

```powershell
& "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --background "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  --python "scripts\blender_render_views.py" -- `
  --object "MaAnShan_original_noisy_backup" `
  --manifest "runs\job\view_manifest.json" `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --out "runs\job\renders" `
  --manifest-out "runs\job\renders\render_manifest.json"
```

生成 mock mask：

```powershell
.\.venv\Scripts\gs-cleaner.exe mock-masks `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --out "runs\job" `
  --mask-mode seed_bbox `
  --fuse
```

融合真实外部 mask：

```powershell
.\.venv\Scripts\gs-cleaner.exe fuse-masks `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --mask-dir "runs\job\semantic_masks" `
  --mask-pattern "{name}_mask.npy" `
  --out "runs\job\fusion\face_prob.npz"
```

用融合概率运行清理：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --out "runs\job" `
  --face-prob "runs\job\fusion\face_prob.npz"
```

## 3. 与真实 SAM/DINO 的接口约定

真实模型阶段只需要读取：

```text
runs/job/renders/render_manifest.json
runs/job/renders/view_0000_rgb.png
```

然后输出：

```text
runs/job/semantic_masks/view_0000_mask.npy
```

mask 要求：

```text
shape: H x W，与 face_id.npy 一致
dtype: bool 或 uint8
true / 1: 属于 excavator
false / 0: 非 excavator
```

随后 `fuse-masks` 会自动统计每个 face 的：

```text
visible_count
mask_hit_count
face_prob
```
