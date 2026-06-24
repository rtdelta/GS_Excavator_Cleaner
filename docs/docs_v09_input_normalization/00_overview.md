# V09 Input Normalization Overview

## 目标

V09 增加输入归一化层，使一键流水线支持两种入口：

```text
方式一：用户提供 .blend + object_name
方式二：用户只提供 .ply
```

对于 `.ply` 输入，系统会先自动调用 Blender 导入 PLY，保存成标准 `.blend`，再把得到的对象名传入后续已有流程。这样后续粗筛、遮挡检测、candidate-only 渲染、多视角分割、face-id 回投、融合、质量验收都不需要再区分原始输入格式。

## 当前支持范围

当前支持的是 mesh PLY：

```text
PLY 中必须包含面片或可被 Blender 导入为 Mesh polygons 的结构。
```

当前不支持 point-only PLY：

```text
只有点、没有面片的 PLY 会被识别为 pipeline_kind = point_cloud，并在清理流程开始前明确阻断。
```

阻断原因不是 PLY 不能导入，而是当前主流程依赖 face-id 渲染和面级 mask 回投。没有面片时，每个像素无法稳定回投到三角面 ID，所以不能沿用现有面级概率融合链路。

## 新增产物

当使用 `-InputPly` 时，运行目录会新增：

```text
runs/job/input/normalized_input.blend
runs/job/input/input_summary.json
```

`input_summary.json` 记录：

```json
{
  "schema": "gs_cleaner.input_summary.v1",
  "source_type": "ply",
  "source_path": "runs\\ply_input_noisy_mesh_smoke_v1\\noisy_scene_mesh.ply",
  "normalized_blend": "runs\\job\\input\\normalized_input.blend",
  "object_name": "ImportedNoisyPLY",
  "vertex_count": 3767199,
  "face_count": 7533385,
  "has_vertex_color": true,
  "pipeline_kind": "mesh",
  "supported": true
}
```

同时：

```text
reports/auto_clean_report.json
reports/acceptance_summary.json
reports/output_summary.json
```

`auto_clean_report.json` 和 `acceptance_summary.json` 都会包含同一个 `input` 字段，便于追溯本次任务来自 `.blend` 还是 `.ply`。

当正式生成 `output_clean.blend` 时，系统还会新增 `output_summary.json`，用于检查最终 Blender 产物本身：

```json
{
  "schema": "gs_cleaner.output_summary.v1",
  "status": "accepted",
  "clean_object": {
    "object_name": "Excavator_Clean_Complete_CleanPointCloud",
    "vertex_count": 1819098,
    "face_count": 3533706,
    "expected_selected_faces": 3533706,
    "face_count_delta": 0,
    "visible": true,
    "has_vertex_color": true
  }
}
```

## 设计原则

输入归一化层只负责“把输入整理成后续流水线能理解的标准形态”，不在这里做复杂清理。

具体边界：

```text
输入层：
  - 检查文件存在
  - 导入 PLY
  - 统一对象名
  - 保存 normalized_input.blend
  - 统计 mesh/point_cloud 类型
  - 检查是否有面片、顶点色
  - 生成 input_summary.json

清理层：
  - 导出 mesh features
  - rule/color/voxel 粗候选
  - visibility probe
  - candidate-only 渲染
  - 2D mask/语义后端
  - face probability 融合
  - 几何优化
  - 质量验收
```

这样做的好处是：新增其他输入格式时，也只需要再写一个归一化器，把输入转成标准 `.blend + object_name + input_summary`。

## 验证结果

已经验证真实噪声 PLY 输入：

```text
input: runs\ply_input_noisy_mesh_smoke_v1\noisy_scene_mesh.ply
vertices: 3,767,199
faces: 7,533,385
pipeline_kind: mesh
has_vertex_color: true
```

一键流水线结果：

```text
run: runs\test260618_01_auto_clean_input_ply_rebuild_v1
status: accepted
risk_level: low
acceptance_score: 0.906109
render_scope: candidate_only
selected_faces: 3,533,706
main_component_ratio: 0.999968
output_clean.blend: generated
output_validation_status: accepted
output_face_count: 3,533,706
output_expected_faces: 3,533,706
output_face_count_delta: 0
visible_mesh_objects: Excavator_Clean_Complete_CleanPointCloud
```

也验证了 point-only PLY：

```text
pipeline_kind: point_cloud
supported: false
unsupported_reason: Point-only PLY is not supported by the current face-id mesh pipeline.
```

系统会在正式清理前清楚报错，不会生成伪结果。
