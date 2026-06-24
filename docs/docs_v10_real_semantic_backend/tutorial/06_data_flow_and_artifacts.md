# 06 关键数据流和中间产物

## 1. 总体数据流

当前 V10 数据流：

```text
.ply / .blend
  -> normalized_input.blend
  -> input_summary.json
  -> mesh_features.npz
  -> coarse best_mask.npz
  -> view_manifest.json
  -> visibility_probe.json
  -> RGB / face_id render outputs
  -> semantic mask
  -> semantic_mask_manifest.json
  -> semantic_diagnostics.json
  -> face_prob.npz
  -> face_prob_summary.json
  -> final best_mask.npz
  -> output_clean.blend
  -> output_summary.json
  -> auto_clean_report.json
  -> acceptance_summary.json
```

这条链路的设计目标是：

```text
每一步都有明确输入输出
每个关键决策可追溯
失败时可以定位是哪一层出问题
```

## 2. input_summary.json

位置：

```text
runs/job/input/input_summary.json
```

生成者：

```text
scripts/blender_import_ply.py
```

消费者：

```text
scripts/run_auto_clean.ps1
reports/auto_clean_report.json
reports/acceptance_summary.json
```

记录内容：

```text
source_type
source_path
normalized_blend
object_name
vertex_count
face_count
has_faces
color_attributes
has_vertex_color
pipeline_kind
supported
unsupported_reason
```

作用：

```text
确认输入是 mesh 还是 point cloud
确认是否有面片
确认是否有顶点色
记录归一化后的 Blender 文件路径
```

如果 `pipeline_kind = point_cloud`，当前流程会停止。

## 3. normalized_input.blend

位置：

```text
runs/job/input/normalized_input.blend
```

生成者：

```text
scripts/blender_import_ply.py
```

消费者：

```text
scripts/blender_export.py
scripts/blender_render_views.py
scripts/blender_rebuild.py
```

作用：

```text
把 PLY 输入统一转成 Blender mesh object
让后续流程不再关心原始输入是 .ply 还是 .blend
```

如果输入本来就是 `.blend + object_name`，则不会生成新的 normalized blend，而是直接使用用户提供的 blend。

## 4. mesh_features.npz

位置：

```text
runs/job/coarse/mesh_features.npz
```

生成者：

```text
scripts/blender_export.py
```

消费者：

```text
gs-cleaner run-features
gs-cleaner make-view-manifest
scripts/blender_render_views.py
gs-cleaner fuse-masks
```

典型内容：

```text
vertices
faces
vertex_colors
face_centers
face_normals
face_area
face_index
```

作用：

```text
把 Blender mesh 转成稳定的 numpy 数据
保证 face index 在后续几何、渲染、融合、重建阶段一致
```

这是当前项目中最重要的中间格式之一。

## 5. coarse best_mask.npz

位置：

```text
runs/job/coarse/masks/best_mask.npz
```

生成者：

```text
gs-cleaner run-features
```

消费者：

```text
visibility probe
candidate-only render
后续 final stage 的 RenderFaceMask
```

作用：

```text
规则几何粗提取出的目标候选区域
```

它不是最终语义结果，但非常重要，因为它让视觉模型看到目标，而不是被全场景背景壳遮挡。

## 6. view_manifest.json

位置：

```text
runs/job/view_manifest.json
```

生成者：

```text
gs-cleaner make-view-manifest
```

消费者：

```text
scripts/blender_render_views.py
```

内容：

```text
views
camera position
target
up
fov
resolution
bbox_source
bbox_min
bbox_max
```

作用：

```text
定义多视角渲染相机。
```

当前样本多使用 `Views 1` 做快速验证，但结构支持多视角。

## 7. visibility_probe.json

位置：

```text
runs/job/visibility_probe/visibility_probe.json
```

生成者：

```text
gs-cleaner visibility-probe
```

消费者：

```text
scripts/run_blender_segment_views.ps1
reports/acceptance_summary.json
```

关键字段：

```text
recommended_render_scope
confidence
decision_reason
occlusion_ratio
full_candidate_fraction
full_visible_candidate_pixels
candidate_visible_pixels
```

作用：

```text
判断 full scene 渲染是否能看到目标。
如果目标在 full scene 中占比太小或被遮挡，则使用 candidate_only。
```

## 8. face_id.npy / rgb.png

位置：

```text
runs/job/renders/view_0000_rgb.png
runs/job/renders/view_0000_face_id.npy
```

生成者：

```text
scripts/blender_render_views.py
```

消费者：

```text
gs-cleaner segment-views
gs-cleaner fuse-masks
```

`rgb.png` 用于视觉模型输入。

`face_id.npy` 用于把 2D mask 回投到 3D face。

它的含义是：

```text
face_id[y, x] = 当前像素对应的三角面索引
```

如果像素没有命中 mesh，则通常为负值。

## 9. semantic_masks

位置：

```text
runs/job/semantic_masks/view_0000_mask.npy
runs/job/semantic_masks/view_0000_mask.png
```

生成者：

```text
gs-cleaner segment-views
vision backend
```

消费者：

```text
gs-cleaner fuse-masks
diagnostics
```

`mask.npy` 是布尔数组。

`mask.png` 是可视化图。

## 10. semantic_mask_manifest.json

位置：

```text
runs/job/fusion/semantic_mask_manifest.json
```

生成者：

```text
src/gs_cleaner/vision/segment_views.py
```

消费者：

```text
gs-cleaner fuse-masks
reports/acceptance_summary.json
```

内容包括：

```text
mask_generator
prompts
failed_views
zero_mask_views
mask_summary
views
```

每个 view 包含：

```text
mask
mask_png
overlay
mask_pixels
mask_ratio
segment_status
segment_error
segment_score
segment_boxes
segment_labels
segment_metadata
```

## 11. semantic_diagnostics.json

位置：

```text
runs/job/fusion/semantic_diagnostics.json
```

生成者：

```text
src/gs_cleaner/vision/diagnostics.py
```

消费者：

```text
scripts/build_acceptance_report.py
人工复盘
```

作用：

```text
把很长的 semantic_mask_manifest 提炼成诊断摘要。
```

关键字段：

```text
diagnosis
views_with_boxes
views_with_retries
diagnosis_counts
selected_attempt_counts
model
```

## 12. face_prob.npz 和 face_prob_summary.json

位置：

```text
runs/job/fusion/face_prob.npz
runs/job/fusion/face_prob_summary.json
```

生成者：

```text
gs-cleaner fuse-masks
src/gs_cleaner/semantic/fuse_masks.py
```

消费者：

```text
gs-cleaner run-features --face-prob
reports/acceptance_summary.json
```

`face_prob.npz` 包含：

```text
face_prob
visible_count
mask_hit_count
```

`face_prob_summary.json` 包含：

```text
visible_faces
hit_faces
visible_face_ratio
hit_visible_ratio
mean_face_prob_visible
prob_percentiles_visible
```

这些指标说明语义 mask 是否有效回投到 3D。

## 13. final best_mask.npz

位置：

```text
runs/job/masks/best_mask.npz
```

生成者：

```text
final gs-cleaner run-features
```

消费者：

```text
scripts/blender_rebuild.py
scripts/blender_inspect_output.py
```

作用：

```text
最终被选中并重建为 clean mesh 的 face mask。
```

注意：

```text
coarse/masks/best_mask.npz 是粗候选。
masks/best_mask.npz 是最终结果。
```

在某些样本中，两者可能相同；在真实多视角语义更强时，两者会产生差异。

## 14. output_clean.blend

位置：

```text
runs/job/output_clean.blend
```

生成者：

```text
scripts/blender_rebuild.py
```

消费者：

```text
Blender
scripts/blender_inspect_output.py
人工检查
后续阶段
```

内容：

```text
clean mesh object
隐藏的 source object
保留的顶点色数据
对象自定义属性
```

当前 clean object 默认名：

```text
Excavator_Clean_Complete_CleanPointCloud
```

## 15. output_summary.json

位置：

```text
runs/job/reports/output_summary.json
```

生成者：

```text
scripts/blender_inspect_output.py
```

作用：

```text
检查 output_clean.blend 本身是否结构正确。
```

关键字段：

```text
status
clean_object.face_count
clean_object.expected_selected_faces
clean_object.face_count_delta
clean_object.visible
clean_object.has_vertex_color
source_object.hide_viewport
source_object.hide_render
```

如果 `face_count_delta != 0`，说明重建结果和 mask 不一致，应视为严重问题。

## 16. auto_clean_report.json

位置：

```text
runs/job/reports/auto_clean_report.json
```

生成者：

```text
scripts/run_auto_clean.ps1
```

内容：

```text
输入摘要
参数
attempts
selected_attempt
coarse stage
final stage
output paths
```

作用：

```text
记录一键流程做了什么。
```

## 17. acceptance_summary.json

位置：

```text
runs/job/reports/acceptance_summary.json
```

生成者：

```text
scripts/build_acceptance_report.py
```

这是最终验收汇总。

它包含：

```text
status
risk_level
acceptance_score
hard_failures
warnings
scores.artifacts
scores.geometry
scores.coarse_final_consistency
scores.semantic
scores.visibility
scores.output
scores.diagnostics
key_metrics
```

最终判断应该优先看：

```text
status
risk_level
hard_failures
warnings
key_metrics
```

## 18. diagnostics 图像

常见位置：

```text
runs/job/diagnostics/semantic_overlays/*.png
runs/job/diagnostics/best_clean_instance_xy.png
runs/job/diagnostics/best_clean_instance_xz.png
runs/job/diagnostics/best_clean_instance_yz.png
runs/job/diagnostics/acceptance/semantic_overlay_contact_sheet.png
```

用途：

```text
查看语义 mask 是否覆盖目标
查看清理结果在三视图投影中的形态
辅助判断报告 warning 是否严重
```

## 19. 为什么要保存这么多中间文件

因为这个问题很容易出现：

```text
最终输出看起来不对，但不知道错在哪里。
```

中间文件可以定位：

```text
输入是否正确导入？
coarse 是否选错？
full scene 是否遮挡？
视觉模型是否检测到？
SAM mask 是否为空？
face_id 回投是否命中？
final cleaner 是否过度扩张或收缩？
rebuild 是否正确？
```

这就是项目从普通脚本变成 pipeline 的核心原因。

