# 关键算法：Rule Color Voxel

当前 v01 的核心目标不是做通用语义分割，而是在没有人工标注、没有人工点选的情况下，从 3DGS/Blender noisy mesh 中自动提取一个尽量完整、尽量干净的挖掘机单体。

核心方法：

```text
强颜色语义种子
  + voxel 加权连通
  + 主体 bbox
  + bbox 内局部密度补全
  + 多策略质检选择
```

## 1. 为什么不能只做几何连通

3DGS 重建出的 noisy mesh 常见问题：

```text
1. 目标和环境点云可能在空间上很接近。
2. 大量环境雾点和主体点颜色/密度混杂。
3. 挖掘机表面局部缺失、稀疏、不连续。
4. 履带、臂端、边缘薄片容易被严格阈值切掉。
5. 如果只找最大连通组件，环境点可能和目标连在一起。
```

因此当前算法不是：

```text
最大连通块 = 挖掘机
```

而是：

```text
先找更可信的挖掘机核心，再围绕核心做完整性补全。
```

## 2. 颜色统计

入口：

```text
color_stats(features)
```

每个 face 有平均颜色：

```text
colors[i] = [r, g, b]
```

计算：

```python
mx = rgb.max(axis=1)
mn = rgb.min(axis=1)
sat = (mx - mn) / np.maximum(mx, 1e-6)
```

含义：

```text
mx:
  face 的最大颜色通道，近似亮度强度。

sat:
  饱和度。越大说明颜色越明显，越小说明越灰。
```

使用原因：

```text
挖掘机常见橙黄/棕锈/暖色表面在 r/g/b 比例和饱和度上比环境雾点更稳定。
```

## 3. 蓝色场景排除

入口：

```text
blue_scene_mask(features)
```

判断条件：

```python
(b > r * 1.18)
& (b > g * 1.03)
& (mx > 0.08)
& (sat > 0.12)
```

目的：

```text
排除明显偏蓝/青蓝的环境点、背景点、重建漂浮点。
```

为什么需要：

```text
当前样本中曾经出现蓝色或浅蓝环境碎片，如果不排除，容易被低密度扩张或 bbox 补全带入。
```

注意：

```text
如果未来目标挖掘机本身是蓝色，这个规则需要关闭或换成语义模型。
```

配置：

```yaml
geometry:
  blue_scene_rejection: true
```

## 4. 强施工机械颜色种子

入口：

```text
construction_color_seed(features, cfg)
```

核心条件：

```python
warm_surface = (r > g * warm_red_green_ratio) & (sat > warm_min_saturation)
seed = warm_surface & (areas < candidate_area_max) & ~blue_scene_mask
```

balanced 配置：

```yaml
rule_extraction:
  warm_red_green_ratio: 1.05
  warm_min_saturation: 0.20
geometry:
  candidate_area_max: 0.0015
```

含义：

```text
r > g * 1.05:
  红通道略强于绿通道，偏橙/棕/锈色。

sat > 0.20:
  排除大量低饱和灰雾点。

area < candidate_area_max:
  排除巨大场景面片或异常大面。

~blue_scene_mask:
  排除偏蓝环境。
```

设计原则：

```text
强种子不是为了覆盖完整挖掘机，而是为了可靠地定位挖掘机主体核心。
```

因此它宁愿保守，也不能把大范围环境当成核心。

## 5. voxel 化

入口：

```text
voxelize(points, voxel_size)
```

将连续坐标映射到整数网格：

```python
origin = points.min(axis=0)
voxels = floor((points - origin) / voxel_size)
```

默认：

```yaml
geometry:
  voxel_size: 0.08
```

作用：

```text
1. 降低数据规模。
2. 让连通分析不直接在 753 万 face 上跑。
3. 将空间邻接转换为整数 voxel 邻接。
```

## 6. unique voxel 压缩

入口：

```text
unique_voxels(voxels)
```

输出：

```text
unique: 唯一 voxel 坐标
inverse: 每个原始 voxel 对应哪个 unique voxel
counts: 每个 unique voxel 中有多少 face
```

为什么关键：

```text
真实样本输入有 7,533,385 个 face。
如果直接对所有 face voxel 做 Python BFS，会非常慢。
压缩后，主体候选可能只有几千到几万个 unique voxel。
```

本项目的性能修复核心就是：

```text
面片级循环 -> unique voxel 加权图
```

## 7. 加权 voxel 连通组件

入口：

```text
connected_components_unique_voxels(unique, weights=counts)
```

逻辑：

```text
1. 对 unique voxel 做 26 邻域 BFS。
2. 每个组件的权重 = counts 之和。
3. 按权重降序排序。
4. 取最大组件作为主体颜色核心。
```

为什么用加权：

```text
组件 voxel 数不一定代表可靠性。
一个小范围实体表面可能有大量 face；
一个大范围稀疏环境雾点可能 voxel 多但 face 密度低。
```

加权后更偏向真实密集表面。

## 8. 主体 bbox 估计

入口：

```text
_build_mask_from_construction_seed()
```

步骤：

```text
1. 得到强颜色种子 seed。
2. 对 seed centers 做 voxelize。
3. 找最大加权连通组件。
4. 将核心 voxel 坐标转回世界坐标。
5. 计算 bbox_min / bbox_max。
6. 按策略扩张 bbox。
```

扩张公式：

```python
margin_abs = voxel_size * bbox_margin_voxel_factor
margin = max(margin_abs, bbox_dims * bbox_margin_fraction)
bbox_min -= margin
bbox_max += margin
```

三种策略：

```text
strict:
  bbox_margin_voxel_factor = 1.0
  density_threshold = 40

balanced:
  bbox_margin_voxel_factor = 1.0
  density_threshold = 30

completeness:
  bbox_margin_voxel_factor = 2.0
  density_threshold = 20
```

## 9. bbox 内候选点

候选条件：

```python
inside_bbox
& (areas < area_max)
& (mx < max_color)
& ~blue_scene_mask
```

其中：

```text
inside_bbox:
  只在主体 bbox 附近补全，不允许回到大范围场景。

area_max:
  来自 geometry.candidate_area_max，或 recovery.undercarriage.area_max 的较大值。

max_color:
  控制过亮点或异常点。
```

这一步的作用：

```text
将“补全”限制在目标主体附近，避免大范围环境点重新进入 mask。
```

## 10. 多尺度局部密度补全

入口：

```text
_face_voxel_density(features.centers, fine_voxel)
```

fine voxel：

```python
fine_voxel = geometry.voxel_size * rule_extraction.fine_density_voxel_factor
```

balanced：

```text
0.08 * 0.25 = 0.02
```

每个 face 得到一个密度：

```text
density[i] = 该 face 所在 fine voxel 中的 face 数
```

最终 mask：

```python
mask = base_candidate & (seed | (density >= density_threshold))
```

这句话是当前算法的核心：

```text
强颜色种子：
  即使局部密度低，也保留。

非强颜色点：
  必须在主体 bbox 内，且局部密度足够高，才作为表面补全保留。
```

这样能同时满足：

```text
完整性：
  保留挖掘机表面低颜色但密集的点。

去噪：
  删除 bbox 内外稀疏环境雾点。
```

## 11. fallback broad seed

入口：

```text
_build_mask_from_broad_seed_growth()
```

当颜色流程失败时启用。

大致逻辑：

```text
1. high_confidence_seed()
2. 找最大 seed voxel 组件
3. voxel 膨胀
4. 候选点落在膨胀 voxel 内则保留
5. balanced/completeness 可做 local recovery
```

用途：

```text
处理没有颜色属性或暖色种子不足的输入。
```

风险：

```text
比强颜色种子流程更容易保留环境点。
```

因此当前主流程优先使用：

```text
_build_mask_from_construction_seed()
```

## 12. 三策略并行评估

入口：

```text
run_strategies()
```

执行：

```text
strict -> build_instance_mask -> evaluate_mask
balanced -> build_instance_mask -> evaluate_mask
completeness -> build_instance_mask -> evaluate_mask
```

三策略不是三种完全不同算法，而是同一算法不同完整性/去噪取舍：

```text
strict:
  更高密度阈值，更少保留。

balanced:
  默认折中。

completeness:
  更低密度阈值，更大 margin，优先完整。
```

当前用户目标已经退化为：

```text
优先保证完整挖掘机单体点云。
```

因此分数接近时优先 `completeness`。

## 13. 自动质检

入口：

```text
evaluate_mask()
```

指标：

```text
selected_faces:
  输出 face 数。

selected_ratio:
  输出 face / 输入 face。

bbox_input_volume_ratio:
  输出 bbox 体积 / 输入场景 bbox 体积。

main_component_ratio:
  主连通组件 face 比例。

faces_per_occupied_voxel:
  输出点云在 occupied voxel 中的平均密度。

bbox_occupancy_ratio:
  输出 bbox 中 occupied voxel 的比例。
```

拒绝条件：

```text
face 数太少
selected_ratio 太低或太高
bbox 占输入场景体积过大
远离主体的组件比例过高
occupied voxel 平均 face 密度过低
bbox occupancy 太稀疏
```

## 14. 候选选择

入口：

```text
choose_best()
```

算法：

```text
1. accepted=true 的候选优先。
2. 找 score 最高。
3. 找 score 差距在 score_tie_epsilon 内的候选。
4. 如果 completeness_tiebreak=true，则选 selected_faces 最大者。
```

当前样本：

```text
strict selected_faces: 3,144,469
balanced selected_faces: 3,264,413
completeness selected_faces: 3,477,822

best_strategy: completeness
```

## 15. 当前算法优势

相对纯几何：

```text
利用顶点色中的施工机械暖色线索，避免大范围环境点被当作目标核心。
```

相对纯颜色：

```text
用 voxel 连通和局部密度补全低颜色/暗色结构，避免只留下橙色边缘。
```

相对单阈值：

```text
同时生成 strict/balanced/completeness，并由 quality gate 自动选择。
```

相对人工调参：

```text
参数写入 YAML，结果写入 run_report 和 baseline_compare，可复现。
```

## 16. 当前算法边界

可能失败的情况：

```text
1. 挖掘机不是暖色，且没有可靠顶点色。
2. 环境中存在大量相同暖色高密度结构。
3. 输入 mesh 姿态、尺度、密度与当前样本差异极大。
4. 目标表面过于稀疏，局部密度阈值无法区分目标与环境。
5. 原始 3DGS 几何不是三角面或 face/color 对应关系异常。
```

对应解决方向：

```text
多视角神经分割 + face-id 回投 + 3D 图优化。
```

