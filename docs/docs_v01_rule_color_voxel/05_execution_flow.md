# 执行顺序与数据流

本页记录项目从输入 `.blend` 到输出 `output_clean.blend` 的完整执行流程。

## 1. 两种入口

项目有两个主要运行入口：

```text
入口 A：完整流程
  gs-cleaner run
  输入 .blend
  输出 output_clean.blend

入口 B：特征续跑
  gs-cleaner run-features
  输入 mesh_features.npz
  输出 mask / diagnostics / report
```

## 2. 完整流程总览

```text
input.blend
  ↓
scripts/blender_export.py
  ↓
mesh_features.npz
  ↓
run_features_pipeline()
  ↓
strict / balanced / completeness masks
  ↓
quality evaluation
  ↓
best_mask.npz
  ↓
diagnostic projection images
  ↓
scripts/blender_rebuild.py
  ↓
output_clean.blend
```

对应代码：

```text
src/gs_cleaner/pipeline.py
  run_blend_pipeline()
```

## 3. run_blend_pipeline()

位置：

```text
src/gs_cleaner/pipeline.py
```

职责：

```text
协调 Blender 脚本和 Python 清理流程。
```

执行顺序：

```python
def run_blend_pipeline(...):
    dirs = ensure_run_dirs(out_dir)
    blender_exe = find_blender_executable(blender)
    features_path = dirs["root"] / "mesh_features.npz"

    subprocess.run([
        blender_exe,
        "--background",
        str(input_blend),
        "--python",
        str(export_script),
        "--",
        "--object",
        object_name,
        "--out",
        str(features_path),
    ])

    report = run_features_pipeline(features_path, cfg, out_dir)

    subprocess.run([
        blender_exe,
        "--background",
        str(input_blend),
        "--python",
        str(rebuild_script),
        "--",
        "--object",
        object_name,
        "--mask",
        str(best_mask),
        "--out",
        str(output_blend_path),
    ])
```

三个阶段：

| 阶段 | 输入 | 输出 |
|---|---|---|
| Blender 导出 | `.blend` + object name | `mesh_features.npz` |
| Python 清理 | `mesh_features.npz` + config | masks / diagnostics / report |
| Blender 重建 | `.blend` + `best_mask.npz` | `output_clean.blend` |

## 4. Blender 导出阶段

脚本：

```text
scripts/blender_export.py
```

输入：

```text
input.blend
object_name
color_attribute = Col
```

主要步骤：

```text
1. 在 bpy.data.objects 中按名称查找 mesh 对象。
2. 读取 mesh.vertices 坐标。
3. 获取三角面 faces。
4. 计算每个 face 的中心点 centers。
5. 计算每个 face 的面积 areas。
6. 计算每个 face 的法线 normals。
7. 如果存在 color attribute，计算 face 平均颜色 colors。
8. 保存 mesh_features.npz。
```

`mesh_features.npz` 字段：

```text
vertices: float32, shape = (N_vertices, 3)
faces: int32, shape = (N_faces, 3)
centers: float32, shape = (N_faces, 3)
areas: float32, shape = (N_faces,)
normals: float32, shape = (N_faces, 3)
face_index: int32, shape = (N_faces,)
colors: float32, shape = (N_faces, 3), optional
```

重要约束：

```text
face 顺序必须和后续 mask 顺序一致。
blender_export.py 和 blender_rebuild.py 都使用相同的 get_triangle_faces() 逻辑。
```

## 5. Python 清理阶段

入口：

```text
run_features_pipeline()
```

执行顺序：

```text
ensure_run_dirs()
detect_device()
load_features()
optional: load face_prob
run_strategies()
choose_best()
save masks
plot diagnostics
write run_report.json
```

### 5.1 ensure_run_dirs()

创建：

```text
runs/<job>/
  masks/
  diagnostics/
  reports/
  cache/
  renders/
```

### 5.2 load_features()

读取 `mesh_features.npz`，构造：

```text
FaceFeatures
```

### 5.3 run_strategies()

依次执行：

```text
strict
balanced
completeness
```

每个策略：

```text
build_instance_mask()
evaluate_mask()
```

输出：

```text
StrategyResult(name, mask, metrics)
```

### 5.4 build_instance_mask()

当前主路径：

```text
_build_mask_from_construction_seed()
```

如果该路径失败且允许 fallback：

```text
_build_mask_from_broad_seed_growth()
```

### 5.5 evaluate_mask()

计算指标：

```text
selected_faces
selected_ratio
bbox
bbox_input_volume_ratio
occupied_voxels
bbox_occupancy_ratio
faces_per_occupied_voxel
main_component_ratio
far_component_ratio
score
accepted
warnings
```

### 5.6 choose_best()

选择逻辑：

```text
1. 如果存在 accepted=true 的候选，只在 accepted 候选里选。
2. 找 score 最高候选。
3. 找 score 差距在 score_tie_epsilon 内的 near-best 候选。
4. 如果 completeness_tiebreak=true，优先 selected_faces 更多的候选。
```

当前样本最终：

```text
best_strategy: completeness
```

### 5.7 写出文件

mask：

```text
masks/strict_mask.npz
masks/balanced_mask.npz
masks/completeness_mask.npz
masks/best_mask.npz
```

诊断图：

```text
diagnostics/best_clean_instance_xy.png
diagnostics/best_clean_instance_xz.png
diagnostics/best_clean_instance_yz.png
```

报告：

```text
reports/run_report.json
```

## 6. Blender 重建阶段

脚本：

```text
scripts/blender_rebuild.py
```

输入：

```text
input.blend
source object name
best_mask.npz
output_clean.blend
```

执行顺序：

```text
1. 查找原始 mesh 对象。
2. 获取原始 faces。
3. 读取 best_mask。
4. 找出 selected face ids。
5. 从原始 faces 中取 selected_faces。
6. 提取被使用的 unique_vertices。
7. 将 selected_faces 重映射到新 vertex index。
8. 新建 collection。
9. 新建 mesh。
10. 写入 vertices / loops / polygons。
11. 如果原始 POINT color attribute 存在，则复制到新 mesh。
12. 创建中性材质。
13. 设置自定义属性。
14. 隐藏原始对象。
15. 保存 output_clean.blend。
```

新对象名：

```text
Excavator_Clean_Complete_CleanPointCloud
```

自定义属性：

```text
source_object
cleanup_method
has_part_segmentation = False
has_rig = False
vertex_color_preserved_as_data
material_uses_vertex_color = False
```

## 7. run-features 流程

`run-features` 跳过 Blender。

```text
mesh_features.npz
  ↓
run_features_pipeline()
  ↓
masks / diagnostics / run_report.json
```

不会生成：

```text
output_clean.blend
```

除非之后手动调用 `scripts/blender_rebuild.py`。

适合：

```text
调参
算法开发
快速回归
不同 YAML 配置对比
```

## 8. 一键 run_sample.ps1 流程

```text
scripts/run_sample.ps1
  ↓
Resolve-BlenderPath
  ↓
gs-cleaner run
  ↓
Show-QualityGate
  ↓
compare_runs.py
  ↓
reports/baseline_compare.json
```

它不仅检查单次结果，还检查相对 baseline 是否退化。

## 9. 数据文件关系

```text
mesh_features.npz
  是算法阶段的输入。

best_mask.npz
  是重建阶段的输入。

run_report.json
  是质检和回归阶段的输入。

baseline_compare.json
  是 compare_runs.py 的机器可读输出。

output_clean.blend
  是最终给用户查看/使用的 Blender 文件。
```

## 10. 当前真实样本执行时间

在当前环境中一次完整 CLI 大致：

```text
Blender 导出: 数秒到十几秒
geometry_strategies: 约 55 秒
write_outputs: 约 18 秒
完整 run_sample: 约 2 分钟
```

报告字段：

```json
"timing": {
  "load_features": 2.65,
  "geometry_strategies": 55.05,
  "write_outputs": 18.30
}
```

