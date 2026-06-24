# 07 核心算法原理

## 1. face feature extraction

当前 pipeline 的基础不是原始点云列表，而是面级 features。

对于每个三角面，系统会计算：

```text
face center
face normal
face area
face color
face index
```

这样做的原因：

```text
1. 当前输入是 mesh PLY / Blender mesh
2. face-id 渲染需要稳定 face index
3. mask 回投最终是面级投票
4. 输出 clean mesh 也是按面选取和重建
```

如果只在点级做处理，后续重建 mesh 会更复杂；如果只在 Blender 对象上隐式操作，face index 容易在 evaluated mesh 状态中变化。

因此 `mesh_features.npz` 是项目中的稳定数据锚点。

## 2. construction color seed

工程机械通常有较明显的颜色先验，例如黄色、橙色、棕黄色和暗色履带。

`construction_color_seed` 的思想是：

```text
从顶点色/面颜色中找到可能属于工程机械的候选面。
```

它不是最终判断，而是 seed。

优点：

```text
不用人工点选
比纯空间 bbox 更有目标倾向
可以快速找到主体附近区域
```

缺点：

```text
颜色不是语义
泥土和背景可能相似
暗色履带可能漏掉
不同设备涂装差异大
```

所以它只能作为粗候选第一步。

## 3. voxel connected components

face 数量可能达到几百万到几千万。直接做精细 face 邻接图成本高，也容易受局部破碎影响。

体素化步骤：

```text
face center -> voxel coordinate
voxel occupancy -> connected components
component statistics -> keep / reject
```

它的本质是空间降采样和连通性平滑。

解决的问题：

```text
删除远处孤立点
降低局部破碎噪声影响
识别目标主体空间团块
```

风险：

```text
voxel 太大会把目标和背景连起来
voxel 太小会把细长部件切断
```

因此体素只是候选组织方式，不是单独最终算法。

## 4. bbox estimation

很多后续步骤需要知道目标大概在哪里：

```text
视角采样
candidate-only render
质量评估
bbox_input_volume_ratio
```

bbox estimation 来自 seed 或 coarse candidate。

它不是简单使用全输入 bbox，因为全输入 bbox 往往包含环境壳。如果用全输入 bbox 采样相机，挖掘机可能只占画面很小区域。

正确做法是：

```text
估计目标候选 bbox
围绕候选 bbox 采样视角
让目标在图像中可见且占据合理比例
```

## 5. local density completion

3DGS mesh 常见局部缺失或密度不均。

如果严格删除所有弱证据区域，会出现：

```text
履带缺块
铲斗边缘缺失
大臂局部断开
```

local density completion 的原则是：

```text
靠近主体
局部密度合理
与候选目标空间相关
即使颜色证据弱，也允许补入
```

它体现了第一阶段的优先级：

```text
先保完整，再尽量去噪。
```

## 6. multi-strategy selection

单一阈值策略不可避免会在不同样本上失效。

因此项目运行多个策略：

```text
strict
balanced
completeness
```

每个策略会产生一个 mask 和一组 metrics。

选择逻辑不是“哪个面数最多就选哪个”，而是综合：

```text
是否通过 quality gate
main_component_ratio
selected_ratio
bbox_input_volume_ratio
faces_per_occupied_voxel
bbox_occupancy_ratio
完整性优先程度
```

当前多个样本都倾向选择 `completeness`，说明在这些 noisy 3DGS 数据上，保完整比极端干净更关键。

## 7. quality gate

quality gate 是自动化系统的刹车。

它不能证明结果一定语义正确，但能过滤明显异常。

关键指标含义：

```text
selected_faces
  最终选中多少面。

selected_ratio
  选中面占输入面比例。太小可能漏目标，太大可能保留环境。

main_component_ratio
  最大连通主体占选中区域比例。越高说明越像一个单体。

bbox_input_volume_ratio
  输出 bbox 相对输入 bbox 的体积比例。太大说明可能包含大环境。

faces_per_occupied_voxel
  空间密度指标。太低可能是稀疏噪声。

bbox_occupancy_ratio
  bbox 内实际占用比例。
```

例如 `FangShan_Bucket_state4_current_run_v2`：

```text
selected_ratio: 0.689613
main_component_ratio: 0.984285
bbox_input_volume_ratio: 0.017346
```

其中 `main_component_ratio` 低于 0.995，产生 warning，但仍高于 hard failure 阈值。

## 8. face-id rendering

face-id rendering 是 2D 和 3D 连接的关键。

渲染结果中：

```text
RGB 图给视觉模型看
face_id 图给回投算法用
```

每个像素知道自己来自哪个三角面。

当 SAM 产生 2D mask 后：

```text
mask[y, x] == true
face_id[y, x] == i
=> face i 获得一次语义命中
```

如果没有 face-id，2D mask 只能停留在图像层，不能准确影响 3D mesh。

## 9. mask-to-face voting

单个 view 的投票：

```text
visible_count[i] += 1
if mask pixel hits face i:
    mask_hit_count[i] += 1
```

多个 view 之后：

```text
face_prob[i] = mask_hit_count[i] / visible_count[i]
```

含义：

```text
一个 face 被视觉模型认为属于目标的概率证据。
```

它比直接用 2D mask 稳，因为最终决策仍在 3D face 层完成。

## 10. face probability fusion

`face_prob.npz` 不直接替代几何规则，而是作为几何策略的额外输入。

原因：

```text
视觉模型可能漏分
视觉模型可能过分
单视角可能遮挡
2D mask 边界可能粗糙
```

因此最终仍要经过：

```text
geometry cleanup
connected components
quality gate
multi-strategy selection
```

也就是说，深度学习提供语义证据，几何提供三维一致性。

## 11. vision segmentation backend

`hf_grounded_sam` 分两步：

```text
GroundingDINO:
  输入 RGB + prompts
  输出 bounding boxes / scores / labels

SAM:
  输入 RGB + boxes
  输出 pixel mask
```

prompts 当前默认：

```text
excavator
construction excavator
tracked excavator
```

V10 还支持：

```text
SamModel none
```

这时不用 SAM，而是把 boxes 合成 mask。它更粗，但可以作为 fallback。

## 12. semantic overlay and diagnostics

真实模型失败时，最重要的是知道为什么失败。

因此项目输出：

```text
semantic_overlays/*.png
semantic_mask_manifest.json
semantic_diagnostics.json
face_prob_summary.json
```

可以判断：

```text
模型有没有检测框？
检测框分数是多少？
SAM mask 是否为空？
mask 是否过大？
mask 是否过小？
face 回投是否命中？
```

这比只看最终 `output_clean.blend` 更有用，因为能定位失败层。

## 13. 为什么比普通脚本更稳

普通脚本往往是：

```text
读文件
套几个阈值
输出结果
```

当前 pipeline 的差别在于：

```text
输入归一化
中间数据缓存
多策略候选
真实语义模型
face-id 精确回投
自动 fallback
结构化诊断
质量验收
输出文件检查
```

它不是靠一次阈值猜答案，而是通过多阶段证据逐步收敛目标。

## 14. 当前算法仍然不完美

需要明确：

```text
1-view 真实语义验证还不等同于高质量多视角融合。
```

在 `FangShan_Bucket_state4_current_run_v2` 中：

```text
views: 1
visible_faces: 542
hit_faces: 149
hit_visible_ratio: 0.274908
```

这说明语义模型确实命中了目标，但可见 face 数较少。最终结果仍高度依赖 coarse geometry。

因此后续质量提升应考虑：

```text
增加 Views
提高 Resolution
使用 CUDA
多视角真实 SAM 融合
更精细的 geometry selection
```

