# V02 Command Usage

## 1. 一键运行样例

从 `.blend` 导出特征、生成 mock semantic face probability、运行清理、重建 clean blend：

```powershell
.\scripts\run_semantic_mock.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Config "configs\balanced.yaml" `
  -OutDir "runs\test260618_01_semantic_mock_v1" `
  -Views 12 `
  -Resolution 384 `
  -MaskMode seed_bbox
```

如果已经有 `mesh_features.npz`，可以跳过 Blender 导出：

```powershell
.\scripts\run_semantic_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_semantic_mock_v1" `
  -Views 12 `
  -Resolution 384 `
  -MaskMode seed_bbox
```

快速验证可降低视角数和分辨率：

```powershell
.\scripts\run_semantic_mock.ps1 `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\quick_semantic_mock" `
  -Views 4 `
  -Resolution 256 `
  -PointRadius 0 `
  -SkipRebuild
```

## 2. 直接调用 CLI

只生成 `face_prob.npz`，不运行清理：

```powershell
.\.venv\Scripts\gs-cleaner.exe semantic-mock `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --out "runs\semantic_only" `
  --views 12 `
  --resolution 384 `
  --mask-mode seed_bbox
```

生成 `face_prob.npz` 后立刻运行清理：

```powershell
.\.venv\Scripts\gs-cleaner.exe semantic-mock `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --out "runs\semantic_clean" `
  --views 12 `
  --resolution 384 `
  --mask-mode seed_bbox `
  --run-cleaner
```

也可以分两步运行：

```powershell
.\.venv\Scripts\gs-cleaner.exe semantic-mock `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --out "runs\semantic_only"

.\.venv\Scripts\gs-cleaner.exe run-features `
  --features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  --config "configs\balanced.yaml" `
  --out "runs\semantic_clean" `
  --face-prob "runs\semantic_only\fusion\face_prob.npz"
```

## 3. 关键参数

`-Views` / `--views`

多视角数量。数量越多，face 被看见和投票的机会越多，速度越慢。

`-Resolution` / `--resolution`

face-id 图和 mask 图的边长。分辨率越高，投影更细，但 CPU mock 更慢。

`-MaskMode` / `--mask-mode`

mock 2D mask 的生成方式：

```text
valid       所有可见 face 都作为目标；用于验证回投管线
seed_pixels 只保留颜色种子投影到的像素；非常严格
seed_dilate 对 seed_pixels 做像素膨胀；比 seed_pixels 完整
seed_bbox   用种子像素外接框作为目标 mask；完整性优先
```

`-PointRadius` / `--point-radius`

face center 投影时每个 face 扩散到周围多少像素。`0` 最快，`1` 更容易覆盖稀疏面。

`-BboxPadding` / `--bbox-padding`

`seed_bbox` 模式下，种子像素外接框的像素扩张量。

`-Dilation` / `--dilation`

`seed_dilate` 模式下，种子像素膨胀半径。

`-SkipRebuild`

只跑到 mask 和报告，不生成最终 `.blend`。

## 4. 输出文件

典型输出结构：

```text
runs/<run_name>/
  renders/
    view_0000_face_id.npy
    view_0000_depth.npy
    view_0000_depth.png
  semantic_masks/
    view_0000_mask.npy
    view_0000_mask.png
  fusion/
    face_prob.npz
    semantic_mock_metadata.json
  masks/
    strict_mask.npz
    balanced_mask.npz
    completeness_mask.npz
    best_mask.npz
  diagnostics/
    best_clean_instance_xz.png
    best_clean_instance_yz.png
  reports/
    run_report.json
  output_clean.blend
```

其中 `fusion/face_prob.npz` 包含：

```text
visible_count   每个 face 在多少个视角可见
mask_hit_count  每个 face 在多少个视角被 mask 覆盖
face_prob       mask_hit_count / visible_count
```
