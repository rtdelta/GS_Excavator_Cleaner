# 09 验证结果

## 1. 验证分类

本项目的验证结果分为几类：

```text
单元测试
  验证 Python 模块接口和基础算法。

smoke test
  验证工程链路是否能跑通。

mock 后端测试
  验证 mask -> face_prob -> cleaner 的链路，不验证真实语义能力。

真实模型测试
  验证 hf_grounded_sam / SAM 是否能真实推理。

正式样本输出
  生成 output_clean.blend，并通过 output_summary 和 acceptance_summary 验收。
```

必须区分：

```text
代码已接入
工程链路跑通
真实模型跑通
真实样本通过
大规模泛化验证通过
```

当前项目已经达到真实样本通过，但还没有达到大规模泛化验证。

## 2. 单元测试

当前单元测试：

```text
tests/test_geometry_pipeline.py
tests/test_semantic_mock_projection.py
tests/test_segment_views.py
tests/test_view_manifest_and_fusion.py
tests/test_visibility_probe.py
```

最近回归结果：

```text
pytest: 10 passed
```

覆盖内容：

```text
geometry pipeline
mock semantic projection
external mask segment views
mock segment views
view manifest
mask fusion
visibility probe
semantic diagnostics 生成
```

不能覆盖：

```text
所有真实 3DGS 数据
所有 Blender 版本
所有 GPU 环境
所有真实模型推理异常
```

## 3. PLY 输入验证

mesh PLY 已验证：

```text
blender_import_ply.py
run_auto_clean.ps1 -InputPly
input/normalized_input.blend
input/input_summary.json
```

验证过的输入类型：

```text
小型 mesh PLY
test260618_01 导出的 noisy mesh PLY
FangShan_Bucket_state4.ply
```

point-only PLY 已验证为明确拒绝：

```text
pipeline_kind: point_cloud
supported: false
unsupported_reason: Point-only PLY is not supported by the current face-id mesh pipeline.
```

这属于设计内失败，不是 bug。

## 4. test260618_01 mock 正式重建

验证目录：

```text
runs\test260618_01_auto_clean_input_ply_rebuild_v1
```

结果：

```text
status: accepted
risk_level: low
acceptance_score: 0.906109
output_clean.blend: generated
output_validation_status: accepted
input_faces: 7,533,385
selected_faces: 3,533,706
output_faces: 3,533,706
output_face_count_delta: 0
```

说明：

```text
PLY 输入、coarse、candidate-only、mock mask、fusion、重建、验收全部跑通。
```

局限：

```text
mock 后端不代表真实视觉模型。
```

## 5. test260618_01 hf_grounded_sam + box-mask

验证目录：

```text
runs\test260618_01_auto_clean_input_ply_hf_boxmask_v1
```

结果：

```text
status: accepted
risk_level: high
acceptance_score: 0.933333
backend: hf_grounded_sam
sam_model: none
use_box_mask: true
selected_faces: 3,565,797
output_faces: 3,565,797
output_face_count_delta: 0
mask_ratio: 0.230713
hit_visible_ratio: 0.999744
```

说明：

```text
GroundingDINO 能检测目标。
box-mask fallback 能生成可重建结果。
```

风险：

```text
box mask 过粗，hit_visible_ratio 接近 1。
验收报告标为 high risk。
```

## 6. test260618_01 hf_grounded_sam + full SAM

验证目录：

```text
runs\test260618_01_auto_clean_input_ply_hf_sam_v1
```

结果：

```text
status: accepted
risk_level: low
acceptance_score: 1.0
backend: hf_grounded_sam
sam_model: facebook/sam-vit-base
use_box_mask: false
selected_faces: 3,533,706
output_faces: 3,533,706
output_face_count_delta: 0
semantic_diagnosis: ok
views_with_boxes: 1
views_with_retries: 0
mask_ratio: 0.067627
hit_visible_ratio: 0.524029
```

说明：

```text
真实 GroundingDINO + SAM 路径已跑通。
SAM 相比 box-mask 明显收紧 mask。
风险等级降为 low。
```

## 7. FangShan_Bucket_state4.ply 正式验证

验证目录：

```text
D:\2510wyb\Blender\BlenderProjects\test260624_01\FangShan_Bucket_state4_current_run_v2
```

输入：

```text
source: FangShan_Bucket_state4.ply
PLY size: 644.09 MiB
input vertices: 12,751,602
input triangle faces: 25,467,758
has_vertex_color: true
pipeline_kind: mesh
```

总体验收：

```text
status: accepted
risk_level: low
acceptance_score: 0.930948
hard_failures: 0
warnings: 1
```

coarse：

```text
best_strategy: completeness
selected_faces: 17,562,904
selected_ratio: 0.689613
main_component_ratio: 0.984285
bbox_input_volume_ratio: 0.017346
```

visibility probe：

```text
recommended_render_scope: candidate_only
confidence: low
decision_reason: small_full_scene_candidate_fraction
occlusion_ratio: 0.558824
full_candidate_fraction: 0.010497
```

semantic：

```text
backend: hf_grounded_sam
sam_model: facebook/sam-vit-base
device: cpu
diagnosis: ok
failed_views: 0
zero_mask_views: 0
views_with_boxes: 1
views_with_retries: 0
mask_pixels: 785
mask_ratio: 0.011978
score: 0.430685
```

face probability：

```text
visible_faces: 542
hit_faces: 149
visible_face_ratio: 0.00002128
hit_face_ratio: 0.00000585
hit_visible_ratio: 0.274908
mean_face_prob_visible: 0.274908
```

output：

```text
output_clean.blend: generated
output size: 1426.28 MiB
clean vertices: 8,883,133
clean faces: 17,562,904
expected selected faces: 17,562,904
face_count_delta: 0
visible: true
has_vertex_color: true
source_object hidden: true
```

warning：

```text
main_component_ratio below 0.995
current value: 0.984285
```

解释：

```text
输出通过验收，但主连通块占比不是非常理想。
这表示结果中可能存在一些与主体弱分离的小区域。
当前没有触发 hard failure，因此总体验收仍为 accepted / low risk。
```

## 8. 当前已真实验证的能力

```text
mesh PLY 自动导入
input_summary 生成
顶点色检测
coarse rule/color/voxel 提取
candidate-only 渲染
visibility probe
hf_grounded_sam 检测
SAM 分割
semantic_diagnostics 生成
face_prob fusion
final cleaner
output_clean.blend 重建
output_summary 验收
acceptance_summary 验收
```

## 9. 已接入但尚未充分验证的能力

```text
多视角真实 SAM 大规模质量提升
CUDA 推理
GPU batch 流水线
更多工程机械类别泛化
真实失败后的多轮 fallback 大规模统计
参数自动搜索
```

## 10. 未支持能力

```text
point-only PLY
原生 Gaussian splat 输入
部件级拆分
骨骼绑定
材质纹理重建
任意物体无参数泛化
```

## 11. 对当前结果的谨慎解读

`accepted / low risk` 的含义是：

```text
当前自动指标没有发现 hard failure，
输出文件结构正确，
语义模型没有失败，
几何质量在阈值内。
```

它不等于：

```text
模型绝对完美
没有任何残余环境点
没有任何目标缺失
可直接进入部件分割和绑定
```

后续如果要进入第二阶段，仍应先增加：

```text
多视角真实 SAM
更多样本验证
人工抽检报告
rule-only vs semantic 对比
```

