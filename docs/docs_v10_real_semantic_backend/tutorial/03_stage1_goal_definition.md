# 03 第一阶段目标定义

## 当前第一阶段目标

当前项目的第一阶段目标是：

```text
输入 noisy 3DGS / PLY / Blender mesh 场景，
在无人为标注、无人为点选、无人为干预的条件下，
自动输出尽量完整、尽量干净的挖掘机目标单体。
```

更具体地说，输入可以是：

```text
.blend + object_name
mesh .ply
```

输出应包括：

```text
output_clean.blend
reports/acceptance_summary.json
reports/output_summary.json
fusion/semantic_diagnostics.json
fusion/face_prob_summary.json
diagnostics/semantic_overlays/*.png
diagnostics/best_clean_instance_*.png
```

第一阶段成功不是靠肉眼一句“看起来还行”，而是至少要有：

```text
quality_gate.accepted = true
acceptance_summary.status = accepted
output_summary.status = accepted
output_face_count_delta = 0
failed_views = 0
zero_mask_views = 0
source_object hidden = true
clean object visible = true
```

## 第一阶段不包含什么

当前明确不做：

```text
部件级拆分
骨骼绑定
关节轴估计
动画控制
材质纹理重建
真实 PBR 材质恢复
可编辑 CAD 级拓扑重建
```

这些能力不是不重要，而是依赖第一阶段结果。

如果目标单体仍包含环境背景或缺失履带，那么后续：

```text
履带分割
车体分割
大臂/小臂/铲斗分割
骨骼绑定
```

都会基于错误输入，结果不可控。

## 为什么必须先完成第一阶段

部件分割和骨骼绑定需要更强前提：

```text
目标是完整挖掘机
环境点已经大部分去掉
挖掘机姿态可估计
主要结构没有缺失
部件边界没有被背景污染
```

如果这些前提不满足，就会出现：

```text
把背景长条当成大臂
把地面或阴影当成履带
把车体和天空壳连成一体
把铲斗尖端删掉
把缺失点当成真实结构断开
```

因此当前项目采用阶段化目标：

```text
Stage 1:
  目标单体提取。

Stage 2:
  姿态归一化和部件级语义分割。

Stage 3:
  骨骼、关节、可动结构。

Stage 4:
  材质纹理和展示质量。
```

## 第一阶段的质量优先级

用户明确提出：

```text
优先保证挖掘机模型完整性。
```

因此第一阶段不是单纯“删得越干净越好”。

质量排序是：

```text
1. 不要漏掉挖掘机主体和关键结构
2. 尽量删除大块环境点
3. 保持主要连通性
4. 保留顶点色数据
5. 输出 Blender 文件结构正确
6. 用报告标记风险，而不是伪装成完美
```

例如履带、铲斗尖端、臂端等区域如果证据弱，但靠近主体、与主体连通，应倾向保留。

这就是为什么项目中存在 `completeness` 策略。

## 输入边界

当前支持：

```text
Blender mesh object
mesh PLY
带面片的 3DGS 导出 mesh
带顶点色的 mesh
```

当前不支持：

```text
point-only PLY
没有面片的纯点云
原生 Gaussian splat 文件
需要人工点选目标的多对象场景
```

point-only PLY 不支持的核心原因是：

```text
当前 pipeline 依赖 face-id rendering。
没有三角面时无法把 2D mask 稳定回投到 face index。
```

要支持 point-only PLY，需要新的：

```text
point-id rendering
surfel-id rendering
screen-space point splatting
point cloud connected component
point-level output rebuild
```

## 输出边界

`output_clean.blend` 中当前输出的是：

```text
一个 clean mesh object
保留源顶点色数据
隐藏源对象
不做部件拆分
不做 rig
不声明材质纹理已重建
```

对象属性会记录：

```text
source_object
cleanup_method
has_part_segmentation = false
has_rig = false
vertex_color_preserved_as_data
```

这避免把第一阶段结果误解为完整资产制作结果。

## 第一阶段当前完成度

已经真实验证：

```text
mesh PLY 自动导入
normalized_input.blend 生成
coarse rule/color/voxel 提取
candidate-only 渲染
hf_grounded_sam + SAM 真实推理
face_prob 融合
output_clean.blend 重建
output_summary 验收
acceptance_summary 验收
FangShan_Bucket_state4.ply 正式运行
```

仍未充分完成：

```text
大量不同场景泛化验证
GPU batch 加速
point-only PLY
多视角高质量真实 SAM 批处理
任意目标类别参数化
部件级拆分
```

因此最准确的表述是：

```text
第一阶段在当前样本和工程链路上已经完成闭环。
但它还不是任意输入都保证成功的生产级系统。
```

