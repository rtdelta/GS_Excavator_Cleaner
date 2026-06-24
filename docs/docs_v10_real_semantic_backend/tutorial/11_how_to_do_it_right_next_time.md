# 11 如果重新做一次，如何一次性做对

## 1. 先定义阶段目标

不要一开始就把目标写成：

```text
去噪 + 部件分割 + 骨骼绑定 + 材质纹理
```

正确做法是先分阶段：

```text
Stage 1:
  自动提取完整干净的目标单体。

Stage 2:
  部件级分割。

Stage 3:
  骨骼和关节绑定。

Stage 4:
  材质和资产化。
```

第一阶段成功后，再进入下一阶段。

## 2. 先保完整，再去噪

对于 noisy 3DGS 挖掘机，最容易失败的是：

```text
履带缺失
铲斗缺失
臂端缺失
暗色结构被删
```

因此策略应该是：

```text
完整性优先
不要过度严格
用 quality gate 控制环境残留
```

也就是：

```text
先得到完整主体
再逐步压制环境点
```

而不是一开始追求非常干净。

## 3. 不直接在 3D 点云里硬猜语义

不要直接写：

```text
Z 低的是履带
X 右边的是铲斗
长条是大臂
最大连通块是车体
```

原因：

```text
PLY 姿态不固定
相机坐标不统一
环境结构可能相似
3DGS 缺失和噪声不规则
```

正确方法是：

```text
先提取目标单体
再考虑姿态估计和部件语义
```

## 4. 用几何粗筛让目标可见

3DGS 场景经常有“荷包蛋”包裹结构。

所以不要直接：

```text
full scene render -> vision model
```

而要：

```text
rule/color/voxel coarse mask
  -> visibility probe
  -> candidate-only render
  -> vision model
```

这一步解决“模型看不到目标”的问题。

## 5. 用多视角 2D 模型理解目标

视觉模型擅长回答：

```text
这张图里哪里是 excavator？
```

因此应该让：

```text
GroundingDINO / Florence / YOLO-World
  负责开放词汇检测

SAM / SAM2
  负责像素级 mask
```

但 2D 模型结果不能直接作为 3D 结果，需要回投。

## 6. 用 face-id 回投保证 3D 精确性

渲染必须输出：

```text
RGB
face_id
depth / 可选
```

face-id 是关键，因为它让每个 mask 像素能对应到具体三角面。

这样才能得到：

```text
face_prob = mask_hit_count / visible_count
```

这比在 3D 点云里猜语义稳定得多。

## 7. 用几何规则做后处理

深度学习 mask 不应直接决定最终 mesh。

原因：

```text
mask 可能漏
mask 可能过大
单视角可能被遮挡
检测框可能不准
```

因此语义证据应进入几何 pipeline：

```text
face_prob
  -> geometry strategies
  -> connected components
  -> local recovery
  -> quality gate
```

视觉模型负责“看懂”，几何算法负责“三维稳定”。

## 8. 用多策略自动选择

不要只运行一种参数。

应该同时运行：

```text
strict
balanced
completeness
```

再用质量指标选。

这样可以避免手动调参，也能减少单一阈值失败。

## 9. 必须输出诊断和验收报告

自动化 pipeline 必须回答：

```text
输入是什么？
选了多少面？
语义模型是否检测成功？
mask 是否为空？
face 回投是否有效？
输出 Blender 文件是否存在？
输出面数是否等于 mask？
源对象是否隐藏？
风险在哪里？
```

因此必须生成：

```text
input_summary.json
semantic_diagnostics.json
face_prob_summary.json
output_summary.json
acceptance_summary.json
```

没有这些报告，失败时无法复盘。

## 10. 保留可回退、可缓存、可复跑结构

中间文件不应只存在内存中。

应该保留：

```text
mesh_features.npz
view_manifest.json
render_manifest.json
mask.npy
face_prob.npz
best_mask.npz
reports
diagnostics
```

这样可以单独重跑：

```text
只重跑 vision
只重跑 fusion
只重跑 geometry
只重建 Blender
只生成报告
```

这就是工程化 pipeline 和普通脚本的区别。

## 11. 对失败原因分类

不要只写：

```text
失败了
```

要分类：

```text
输入不是 mesh
coarse 选区异常
full scene 遮挡严重
detector 没有 boxes
SAM 输出空 mask
mask 过大
mask 过小
face 回投命中太少
输出文件不一致
```

这样才能自动选择下一步 fallback。

## 12. 对当前项目的“一次做对”流程

如果现在重新做同类项目，我会直接按这个顺序：

```text
1. 定义 Stage 1，只做目标单体提取。
2. 建立 input normalization，支持 .blend 和 mesh .ply。
3. 导出 mesh_features.npz，固定 face index。
4. 做 construction color seed + voxel components 粗候选。
5. 加 strict / balanced / completeness 多策略。
6. 加 quality gate。
7. 加 visibility probe。
8. 加 candidate-only render。
9. 加 RGB + face_id 多视角渲染。
10. 接入 mock backend 测试工程链路。
11. 接入 hf_grounded_sam + SAM。
12. 做 mask-to-face voting 和 face_prob fusion。
13. 用 face_prob 进入 final geometry cleanup。
14. 重建 output_clean.blend。
15. 检查 output_summary。
16. 生成 acceptance_summary。
17. 用真实样本跑通，再谈部件分割。
```

## 13. 最重要的原则

```text
不要过早做部件语义。
不要把 mock 当真实模型。
不要让视觉模型看不到目标。
不要让 2D mask 脱离 face-id 回投。
不要没有报告就声明成功。
不要为了干净牺牲主体完整性。
```

## 14. 当前项目可抽象成的 skill

这个项目可以抽象为一个目标单体提取 skill：

```text
Skill: Noisy 3D Reconstruction Target Extractor

Input:
  noisy mesh / PLY / Blender object
  target prompts
  optional category-specific color priors

Process:
  input normalization
  coarse geometric candidate
  visibility-aware rendering
  open-vocabulary segmentation
  mask-to-face projection
  geometry optimization
  quality validation

Output:
  clean target object
  mask
  diagnostics
  acceptance report
```

挖掘机只是一个实例。真正可复用的是：

```text
多视角语义 + face-id 回投 + 几何后处理 + 自动质检
```

