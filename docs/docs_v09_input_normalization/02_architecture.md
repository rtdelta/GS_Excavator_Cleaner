# V09 Input Normalization Architecture

## 文件级结构

```text
scripts/blender_import_ply.py
  在 Blender Python 环境中执行。
  负责导入 PLY、统一对象名、保存 normalized_input.blend、写 input_summary.json。

scripts/run_auto_clean.ps1
  一键流程编排层。
  新增 -InputPly 和 -NormalizedObjectName。
  如果发现 -InputPly，先调用 blender_import_ply.py，再继续原有流水线。

scripts/build_acceptance_report.py
  验收报告生成器。
  现在会把 auto_clean_report.json 中的 input 字段同步写入 acceptance_summary.json。
  同时读取 output_summary.json，把最终 Blender 产物检查纳入 scores.output。

scripts/blender_inspect_output.py
  在 Blender Python 环境中执行。
  负责打开 output_clean.blend，检查 clean 对象是否存在、是否可见、面数是否等于最终 mask 选中面数、是否保留顶点色、源对象是否隐藏。

scripts/run_input_regression.ps1
  输入层回归脚本。
  用于检查 PLY 归一化、point-only PLY 阻断、脚本语法和 pytest。
```

## 函数级结构

### scripts/blender_import_ply.py

`parse_args()`

```text
解析 --input、--out、--object、--summary、--clear-scene。
```

`import_ply(path)`

```text
优先使用 Blender 5.x 的 bpy.ops.wm.ply_import。
如果旧版本 Blender 没有该 operator，则回退到 bpy.ops.import_mesh.ply。
导入前记录已有 objects，导入后返回新增对象。
```

关键代码：

```python
before = set(bpy.data.objects)
if hasattr(bpy.ops.wm, "ply_import"):
    bpy.ops.wm.ply_import(filepath=path)
elif hasattr(bpy.ops.import_mesh, "ply"):
    bpy.ops.import_mesh.ply(filepath=path)
return [obj for obj in bpy.data.objects if obj not in before]
```

`triangle_face_count(mesh)`

```text
统计三角面数量。如果 mesh 本来就是三角面，直接返回 polygon 数。
否则调用 calc_loop_triangles，把四边形或多边形折算成三角面数量。
```

`color_attribute_summary(mesh)`

```text
记录颜色属性名称、domain、data_type。
用于判断输入是否带顶点色。
```

`main()`

```text
1. 检查 input PLY 存在。
2. 可选清空场景。
3. 导入 PLY。
4. 找到 Mesh object。
5. 重命名 object 和 mesh。
6. 统计顶点数、polygon 数、三角面数、颜色属性。
7. 判定 pipeline_kind。
8. 保存 normalized_input.blend。
9. 写 input_summary.json。
```

关键判定：

```python
pipeline_kind = "mesh" if face_count > 0 else "point_cloud"
summary = {
    "source_type": "ply",
    "face_count": face_count,
    "has_faces": face_count > 0,
    "has_vertex_color": bool(color_attrs),
    "pipeline_kind": pipeline_kind,
    "supported": pipeline_kind == "mesh",
}
```

### scripts/run_auto_clean.ps1

新增参数：

```powershell
[string]$InputPly = ""
[string]$NormalizedObjectName = "ImportedPLY"
```

`Invoke-PlyNormalization`

```text
1. 检查 scripts/blender_import_ply.py 是否存在。
2. 检查 PLY 文件是否存在。
3. 创建 runs/job/input。
4. 调用 Blender 后台导入 PLY。
5. 读取 input_summary.json。
6. 如果 pipeline_kind 不是 mesh，直接阻断。
7. 返回干净的 summary object。
```

关键代码：

```powershell
& $BlenderExecutable --background --python $importScript -- `
    --input $PlyPath `
    --out $normalizedBlend `
    --object $TargetObjectName `
    --summary $inputSummary `
    --clear-scene 2>&1 | ForEach-Object { Write-Host $_ }

$summary = Read-JsonIfExists -Path $inputSummary
if ($summary.pipeline_kind -ne "mesh") {
    throw "Unsupported PLY pipeline_kind '$($summary.pipeline_kind)': $($summary.unsupported_reason)"
}
return $summary
```

这里有一个重要细节：Blender 控制台输出必须通过 `Write-Host` 打印，不能混入 PowerShell 函数返回值。否则 `$InputSummary` 会变成“日志行 + JSON 对象”的数组，污染自动报告。

输入归一化入口：

```powershell
if ($InputPly) {
    $InputDir = Join-Path $OutDir "input"
    $InputSummary = Invoke-PlyNormalization `
        -PlyPath $InputPly `
        -TargetObjectName $NormalizedObjectName `
        -InputDir $InputDir `
        -BlenderExecutable $ResolvedBlender
    $InputBlend = $InputSummary.normalized_blend
    $ObjectName = $InputSummary.object_name
}
```

这样后续所有已有阶段继续使用 `$InputBlend` 和 `$ObjectName`，不需要知道原始输入来自 `.blend` 还是 `.ply`。

`Write-AutoReport`

```text
把 input summary 写入 reports/auto_clean_report.json。
如果不是 PLY 输入，则生成 source_type = blend 的 input 字段。
```

### scripts/build_acceptance_report.py

验收报告同步记录输入：

```python
summary = {
    "schema": "gs_cleaner.acceptance_summary.v1",
    "input": (auto_report or {}).get("input"),
    ...
}
```

这样最终报告可以直接回答：

```text
这次任务从什么文件开始？
是否经过 PLY 归一化？
输入是 mesh 还是 point cloud？
有多少顶点和面？
有没有顶点色？
```

新增 `scores.output`：

```text
summary_status
  output_summary.json 自身是否 accepted。

face_count_match
  output_clean.blend 中 clean 对象的三角面数是否等于最终 best_mask 选中面数。

clean_visible
  clean 对象是否在 Blender 中可见。

nonempty_mesh
  clean 对象是否有顶点和面。

vertex_color
  是否保留顶点色数据。

source_hidden
  原始输入对象如果仍留在文件中，是否已经隐藏。
```

### scripts/blender_inspect_output.py

`find_clean_object(name)`

```text
优先按默认 clean 对象名查找。
如果找不到，则查找带 cleanup_method = gs_cleaner_v01_single_instance 的 mesh。
再失败时，回退到当前场景里最大的可见 mesh。
```

`selected_faces_from_mask(path)`

```text
读取最终 best_mask.npz。
如果包含 mask，则统计 True 数量。
如果包含 face_indices，则统计索引数量。
```

`main()`

```text
1. 找到 clean mesh object。
2. 统计顶点数、polygon 数、三角面数。
3. 对比 clean face_count 和 expected_selected_faces。
4. 检查 clean object visible_get。
5. 检查 color_attributes。
6. 检查 source_object 是否隐藏。
7. 写 reports/output_summary.json。
8. 如果存在 hard_failures，以非零退出码终止主流程。
```

## 执行顺序

`.blend` 输入：

```text
run_auto_clean.ps1
  -> export_mesh_features.py
  -> gs-cleaner coarse
  -> run_segment_views.ps1
  -> visibility probe
  -> render face-id/RGB
  -> semantic mask
  -> face probability fusion
  -> final geometry cleanup
  -> output_clean.blend
  -> output_summary.json
  -> build_acceptance_report.py
```

`.ply` 输入：

```text
run_auto_clean.ps1
  -> blender_import_ply.py
  -> input/normalized_input.blend
  -> input/input_summary.json
  -> export_mesh_features.py
  -> gs-cleaner coarse
  -> run_segment_views.ps1
  -> visibility probe
  -> render face-id/RGB
  -> semantic mask
  -> face probability fusion
  -> final geometry cleanup
  -> build_acceptance_report.py
```

## 后续扩展点

未来可新增：

```text
OBJ input normalizer
GLB/GLTF input normalizer
point-only PLY point-id renderer
3DGS native splat renderer
automatic object discovery for multi-object .blend
```

其中 point-only PLY 是最重要但也最不同的一条，因为它不是“换一个导入器”就能解决，而是要把 face-id 面级回投抽象成 point-id 或 surfel-id 回投。
