# 04 算法路线演化

## 1. 早期直觉：纯几何和颜色规则

最初面对的是 noisy 3DGS mesh。最直接的想法是：

```text
根据坐标范围、颜色、点密度、连通性，把挖掘机从环境中筛出来。
```

这种方法的优点：

```text
不需要深度学习模型
速度相对可控
可解释
容易写成普通 Python 脚本
```

但很快暴露出问题：

```text
环境点可能和挖掘机连在一起
天空背景会形成包裹结构
地面和履带颜色相近
3DGS 噪声分布不均
只靠坐标无法知道什么是挖掘机
```

因此纯规则只能作为粗候选，不适合作为最终语义判断。

## 2. construction color seed

挖掘机和工程机械常见颜色包含：

```text
黄色
橙色
棕黄色
暗灰色履带
金属和阴影区域
```

项目中引入 `construction_color_seed` 的想法：

```text
先从顶点色中寻找类似工程机械的颜色区域，
把这些区域作为目标种子。
```

它解决的问题：

```text
比纯坐标范围更有目标先验。
能把工程机械常见暖色区域作为初始候选。
```

留下的问题：

```text
不是所有挖掘机都是黄色。
阴影、泥土、地面可能颜色相近。
履带和暗部容易被漏掉。
彩色环境物体也可能误入。
```

因此 color seed 后面必须接几何和质量策略。

## 3. voxel connected components

3DGS mesh 的面片数量很大，直接在 face graph 上做所有连通分析可能成本高。体素化提供了更稳定的空间聚合方式。

基本思想：

```text
把空间划分为 voxel grid。
统计每个 voxel 中的候选 face。
在 voxel 层面做连通组件。
保留与目标种子相连或靠近的组件。
```

它解决的问题：

```text
降低局部噪声影响
把密集面片聚合成空间块
更容易删除远离主体的孤立环境块
```

留下的问题：

```text
voxel 尺度不好选
尺度太大容易把目标和环境粘在一起
尺度太小容易把履带或细臂打碎
```

因此项目不只用一个规则，而是引入多策略候选。

## 4. local density completion

用户指出履带丢失后，项目目标从“去噪优先”转成“完整性优先”。

local density completion 的思想是：

```text
如果某些区域与主体空间接近，
局部密度合理，
并且不像远处环境噪声，
即使颜色或初始 seed 证据较弱，也可以补回来。
```

它解决的问题：

```text
履带局部缺失
铲斗边缘缺失
暗色结构被误删
稀疏但合理的主体局部被过滤
```

留下的问题：

```text
补全过强会把附近环境也补回来
```

因此需要后续质量门限制 bbox、selected_ratio 和 main_component_ratio。

## 5. strict / balanced / completeness 多策略

项目不再试图用单一参数适配所有情况，而是同时生成多个候选：

```text
strict
  更强调干净，少选噪声，但容易漏目标。

balanced
  在完整性和干净程度之间折中。

completeness
  更强调保留完整主体，允许多保留一些弱证据区域。
```

每个策略都会输出：

```text
masks/{strategy}_mask.npz
metrics
```

再由 `choose_best` 和 quality gate 选择最终结果。

这解决了：

```text
不同样本需要不同保守程度
不能让用户手动调每个参数
可以自动比较候选结果
```

当前样本中，多个真实结果都选择了：

```text
best_strategy: completeness
```

说明完整性优先策略在这些 noisy 3DGS 数据上较重要。

## 6. quality gate

为了避免“输出了文件但不知道好坏”，项目引入质量门。

核心指标包括：

```text
selected_faces
selected_ratio
main_component_ratio
bbox_input_volume_ratio
faces_per_occupied_voxel
bbox_occupancy_ratio
```

这些指标回答：

```text
选了多少面？
占输入比例是否异常？
主体是否基本连通？
输出 bbox 是否异常膨胀？
密度是否过低？
```

quality gate 的作用不是证明语义完全正确，而是阻止明显坏结果进入正式输出。

## 7. 为什么需要多视角语义

纯几何方法的根本局限是：

```text
它不知道什么是挖掘机。
```

如果环境结构刚好满足颜色、密度和连通规则，纯几何会误判。

因此引入 2D 视觉模型：

```text
GroundingDINO
  根据文本 prompt 找到 excavator。

SAM
  在检测框内生成细粒度 mask。
```

但单视角 2D mask 也有局限：

```text
遮挡
局部缺失
mask 漏分
mask 过大
没有三维一致性
```

所以不能直接把 2D mask 当最终结果，而要回投到 3D face。

## 8. face-id rendering

face-id 渲染是当前 pipeline 的关键。

渲染时不仅输出 RGB，还输出：

```text
face_id.npy
```

每个像素记录它来自哪个三角面。

这样 2D mask 可以准确变成 3D face 投票：

```text
mask 像素为 true
  -> 查 face_id
  -> 给对应 face 增加 hit_count
```

如果没有 face-id，只靠深度图或坐标反投，工程复杂度和误差都会更高。

## 9. mask-to-face voting 和 face_prob

多视角融合时，每个 face 会统计：

```text
visible_count
mask_hit_count
face_prob = mask_hit_count / visible_count
```

含义：

```text
这个 face 在可见视角中，有多大比例被语义 mask 认为属于目标。
```

这比单视角判断稳，因为：

```text
某个视角漏了，其他视角可以补证据。
某个视角错了，多视角投票可以稀释。
```

当前为了快速验证，很多运行只用了 `Views 1`。项目结构已经支持多视角，但多视角真实大规模验证仍是后续重点。

## 10. candidate-only 渲染

用户指出的“荷包蛋结构”让 full scene 渲染不可靠。

因此当前流程是：

```text
先用 coarse mask 得到候选目标区域
对 full scene 和 candidate-only 做 visibility probe
如果 full scene 目标占比太小或被遮挡
就使用 candidate-only render
```

`FangShan_Bucket_state4_current_run_v2` 结果：

```text
recommended_render_scope: candidate_only
decision_reason: small_full_scene_candidate_fraction
full_candidate_fraction: 0.010497
```

这说明如果把完整场景直接渲染给模型，目标只占极小像素比例，语义模型可能看不到。

## 11. vision backend 抽象

项目支持三类 vision backend：

```text
mock
  工程链路测试，不代表真实语义能力。

external
  使用外部已有 mask 文件。

hf_grounded_sam
  真实 GroundingDINO + SAM 后端。
```

这种抽象让同一条后续链路可以复用：

```text
mask.npy
  -> semantic_mask_manifest.json
  -> face_prob.npz
  -> run_cleaner
```

不管 mask 来自 mock、外部文件，还是真实深度学习模型。

## 12. semantic diagnostics

V10 新增：

```text
fusion/semantic_diagnostics.json
```

它汇总：

```text
每个视角是否成功
是否有 detection boxes
是否发生 retry
mask_ratio
诊断类别
模型信息
```

常见诊断：

```text
ok
no_detector_boxes_after_retries
empty_mask_after_segmentation
tiny_mask
large_mask
segmenter_exception
```

这解决了一个非常实际的问题：

```text
失败时不能只说“没跑好”，必须知道是看不到、检测不到、SAM 为空，还是 mask 过大。
```

## 13. 当前完整算法路线

当前 V10 路线是：

```text
.ply / .blend
  -> input normalization
  -> mesh_features.npz
  -> rule/color/voxel coarse mask
  -> visibility probe
  -> candidate-only render
  -> hf_grounded_sam / SAM mask
  -> mask-to-face voting
  -> face_prob.npz
  -> geometry cleanup
  -> best_mask.npz
  -> output_clean.blend
  -> output_summary + acceptance_summary
```

它不是纯规则，也不是纯深度学习，而是：

```text
规则几何提供候选和稳定性
深度学习提供语义判断
face-id 回投保证 2D 到 3D 的精确连接
质量门和诊断报告保证结果可复盘
```

