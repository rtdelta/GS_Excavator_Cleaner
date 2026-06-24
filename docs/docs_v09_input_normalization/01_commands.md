# V09 Input Commands

## 1. 原有 .blend 输入

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -OutDir "runs\test260618_01_auto_clean_blend_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

这种方式适合输入已经在 Blender 文件中，并且用户知道目标 mesh 对象名。

## 2. 新增 .ply 输入

快速 smoke test，可以加 `-SkipRebuild`：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputPly "runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply" `
  -NormalizedObjectName ImportedNoisyPLY `
  -OutDir "runs\test260618_01_auto_clean_input_ply_noisy_v2" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

正式产出 `output_clean.blend` 时不要加 `-SkipRebuild`：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputPly "runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply" `
  -NormalizedObjectName ImportedNoisyPLY `
  -OutDir "runs\test260618_01_auto_clean_input_ply_rebuild_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

当传入 `-InputPly` 时，`run_auto_clean.ps1` 会自动执行：

```text
PLY
  -> input/normalized_input.blend
  -> input/input_summary.json
  -> 原有 .blend 流水线
  -> output_clean.blend
  -> reports/output_summary.json
  -> reports/acceptance_summary.json
```

此时用户不需要提供 `-InputBlend` 和 `-ObjectName`。如果同时提供了 `-InputPly` 和 `-InputBlend`，当前实现以 `-InputPly` 为准。

## 3. PLY 归一化单独运行

如果只想验证 PLY 是否能被导入，可以直接调用：

```powershell
blender --background --python scripts\blender_import_ply.py -- `
  --input "runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply" `
  --out "runs\ply_import_probe\normalized_input.blend" `
  --object ImportedNoisyPLY `
  --summary "runs\ply_import_probe\input_summary.json" `
  --clear-scene
```

成功后检查：

```powershell
Get-Content "runs\ply_import_probe\input_summary.json"
```

重点字段：

```text
face_count
has_faces
has_vertex_color
pipeline_kind
supported
unsupported_reason
```

## 4. 参数说明

`-InputPly`

```text
PLY 输入文件路径。使用后会自动导入 Blender 并生成 input/normalized_input.blend。
```

`-NormalizedObjectName`

```text
导入 PLY 后在 Blender 中使用的对象名。默认是 ImportedPLY。
后续导出 mesh features、渲染和重建都会使用这个对象名。
```

`-InputBlend`

```text
原有 Blender 文件输入路径。只在未提供 -InputPly 时直接使用。
```

`-ObjectName`

```text
原有 Blender 文件中的目标对象名。只在未提供 -InputPly 时由用户显式指定。
```

`-SkipRebuild`

```text
跳过最终 output_clean.blend 重建，用于快速 smoke test。
正式产出 clean blend 时不要加。
```

其他参数沿用 V07/V08：

```text
-Backend
-Views
-Resolution
-ProbeViews
-ProbeResolution
-RenderScope
-Device
-DisableFallback
-ForcePrimaryReject
-SkipAcceptanceReport
```

## 5. 点云 PLY 的预期失败

如果 PLY 只有点、没有三角面，系统会报错：

```text
Unsupported PLY pipeline_kind 'point_cloud':
Point-only PLY is not supported by the current face-id mesh pipeline.
```

这属于设计内失败。后续若要支持 point-only PLY，需要新增点级或 surfel 级路径，例如：

```text
point splatting render
per-point id buffer
screen-space point mask back-projection
point cloud connected component / voxel graph cleanup
optional Poisson/BPA mesh reconstruction
```

在这些模块完成前，point-only PLY 不应强行进入面级 face-id 流程。

## 6. 输入层回归脚本

轻量回归：

```powershell
.\scripts\run_input_regression.ps1 `
  -OutRoot "runs\input_regression_v1" `
  -SkipPytest
```

默认检查：

```text
run_auto_clean.ps1 PowerShell 语法
run_input_regression.ps1 PowerShell 语法
关键 Python 脚本 py_compile
mesh PLY normalization
point-only PLY rejection
```

如果希望同时跑 pytest：

```powershell
.\scripts\run_input_regression.ps1 `
  -OutRoot "runs\input_regression_v1"
```

如果希望用一个真实 mesh PLY 跑一轮可选 smoke：

```powershell
.\scripts\run_input_regression.ps1 `
  -OutRoot "runs\input_regression_with_mesh_v1" `
  -MeshPly "runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply" `
  -RunMeshPipeline
```
