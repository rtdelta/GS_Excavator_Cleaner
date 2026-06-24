# 02 错误与修正

## 1. 把环境点和场景点误当作挖掘机表面

### 现象

早期结果中，模型看起来“有东西被选中”，但用户指出：

```text
大范围杂点和场景点被当成挖掘机表面的顶点。
最终并没有找到正确的挖掘机点云。
```

### 原因

3DGS 场景中，挖掘机不是一个干净孤立 mesh，而是和下列内容混在一起：

```text
天空背景
地面
墙面或环境结构
摄影路径造成的伪表面
漂浮点
低密度大片噪声
包裹目标的“荷包蛋”壳状结构
```

纯几何规则如果只看：

```text
坐标范围
点密度
局部连通性
单一颜色阈值
```

很容易把大块背景表面误认为目标。

### 暴露方式

用户通过查看输出 Blender 文件和分割图发现：

```text
目标区域过大
环境表面仍在
挖掘机边界不可信
渲染图和用户认知不一致
```

### 修正方法

项目后来引入多层约束：

```text
construction color seed
voxel connected components
local density completion
strict / balanced / completeness 多策略
quality gate
visibility probe
candidate-only render
semantic mask 回投
```

修正后的基本思想是：

```text
不要只用一个规则决定目标。
先粗筛，再用可见性判断，再用语义模型验证，再用几何连通性稳定结果。
```

### 经验教训

3DGS 目标提取不能把“最大连通块”直接当目标，也不能把“颜色相近”直接当目标。必须结合：

```text
语义
几何
可见性
连通性
质量指标
```

## 2. 部件级语义分割错误

### 现象

用户反馈：

```text
挖掘机模型整体接近正确，
但从第一张图到第二张图的部件级语义分割开始错误。
渲染出的部件分割图看不懂。
```

### 原因

部件拆分比目标单体提取更难，因为它要求：

```text
知道挖掘机姿态
知道履带、车体、大臂、小臂、铲斗的空间关系
知道关节和连接处
能够处理遮挡和缺失
能够区分臂架和背景中相似细长结构
```

当输入 PLY 没有被调整到标准三视图，固定坐标规则很容易失败。

例如：

```text
假设 X 是车长方向
假设 Z 是高度方向
假设履带永远在低 Z 区域
假设臂永远朝某个方向伸出
```

这些假设对随意导入的 3DGS PLY 不可靠。

### 修正方法

用户明确将目标退化为第一阶段：

```text
先不要做部件级拆分和骨骼绑定。
优先保证挖掘机模型完整性。
```

项目因此停止在当前阶段做：

```text
tracks/body/boom/stick/bucket 拆分
骨骼绑定
关节估计
材质纹理重建
```

### 经验教训

部件分割必须建立在正确目标单体之上。目标单体都不稳定时，部件语义没有可靠输入。

正确顺序应是：

```text
目标单体提取
  -> 姿态归一化
  -> 部件级语义分割
  -> 骨骼和关节
  -> 材质与动画
```

## 3. 没有正确利用挖掘机顶点色

### 现象

用户指出：

```text
并未使用挖掘机的顶点色，而是强行着色。
```

### 原因

早期流程更关注“选出哪些点/面”，没有把顶点色作为数据属性严肃保留下来。可视化颜色和原始顶点色混淆，导致输出看起来像有颜色，但并不是来自原始 3DGS 数据。

### 修正方法

当前重建脚本 `scripts/blender_rebuild.py` 会：

```text
读取源 mesh 的 color attribute
默认属性名 Col
如果 domain == POINT，则按 unique_vertices 复制到 clean mesh
记录 vertex_color_preserved_as_data
```

输出检查 `scripts/blender_inspect_output.py` 会检查：

```text
has_vertex_color
color_attributes
vertex_color_preserved_as_data
```

例如 `FangShan_Bucket_state4_current_run_v2`：

```text
has_vertex_color: true
vertex_color_preserved_as_data: Col
```

### 经验教训

颜色既是视觉展示，也是目标识别的重要信号。不能用“人为材质颜色”伪装成“保留原始顶点色”。

## 4. 履带部分缺失

### 现象

用户指出：

```text
模型整体识别是对的，只是履带那里丢了一块。
优先保证完整性。
```

### 原因

履带区域容易缺失，原因包括：

```text
低矮，靠近地面
颜色暗，和阴影或地面相近
3DGS 重建密度不均
局部被遮挡
细节重复，容易被当成噪声
```

严格去噪规则会倾向删除这些“看起来不稳定”的局部。

### 修正方法

项目引入：

```text
completeness 策略
local recovery
主连通组件附近补全
selected_ratio 和 main_component_ratio 质量门
```

目标从“尽可能干净”调整为：

```text
完整性优先，在可控范围内保留靠近主体的弱证据区域。
```

### 经验教训

对于第一阶段，完整性比过度干净更重要。后续可以再做精修，但被删掉的履带很难自动恢复。

## 5. mock mask 被误解为真实语义分割

### 现象

工程早期使用 `mock` 后端验证：

```text
render
mask
face-id 回投
fusion
cleaner
```

但 mock mask 不能代表真实视觉模型能力。

### 原因

mock 的作用是验证接口链路，不是验证语义理解。

它回答的问题是：

```text
如果我已经有一张 mask，系统能否回投到 3D face？
```

它不能回答：

```text
视觉模型能否从图像中识别挖掘机？
mask 是否精确？
是否会把背景分进去？
```

### 修正方法

V10 已真实接入并验证：

```text
hf_grounded_sam
GroundingDINO
SAM
semantic_diagnostics.json
```

真实验证结果之一：

```text
run: FangShan_Bucket_state4_current_run_v2
backend: hf_grounded_sam
sam_model: facebook/sam-vit-base
semantic_diagnosis: ok
failed_views: 0
zero_mask_views: 0
```

### 经验教训

mock 是工程测试，不是算法效果证明。文档和报告必须区分：

```text
mock smoke test
真实模型推理验证
真实样本正式输出
```

## 6. Blender Object ray_cast / BVHTree.FromObject 不适用于当前数据路径

### 现象

早期尝试从 Blender 对象直接做 ray cast 或 BVHTree.FromObject，结果对当前 3DGS mesh 不稳定。

### 原因

可能因素包括：

```text
对象变换复杂
mesh 数据量巨大
Blender evaluated object 状态和原始 mesh 不一致
face index 映射难保持稳定
对后续 face-id 回投来说，必须保持面索引一致
```

一旦渲染时 face id 和清理时 face index 不一致，mask 回投就会错位。

### 修正方法

项目改为：

```text
先导出 mesh_features.npz
用 numpy 数组保存 vertices / faces / colors / face_index
渲染时基于 features 构建 BVH / raster 数据
使用稳定 face index 贯穿渲染、mask、fusion、rebuild
```

关键文件：

```text
scripts/blender_export.py
scripts/blender_render_views.py
src/gs_cleaner/geometry/face_features.py
```

### 经验教训

对于这种 pipeline，最重要的是 face id 一致性。宁可先导出结构化 features，也不要在多个 Blender evaluated 状态之间隐式传递面索引。

## 7. 全场景外部渲染看不到挖掘机

### 现象

用户解释：

```text
3DGS 天空背景经常像荷包蛋一样包裹挖掘机。
直接外部垂直渲染 2D 画面，很难使挖掘机可视。
```

### 原因

如果 full scene 中：

```text
目标被环境壳遮挡
目标只占极小像素比例
背景面挡在相机和目标之间
```

那么 2D 语义模型即使能力很强，也看不到目标。

### 修正方法

引入：

```text
visibility_probe
candidate-only render
RenderScope auto
```

当前 `FangShan_Bucket_state4_current_run_v2` 的 probe 结果：

```text
recommended_render_scope: candidate_only
decision_reason: small_full_scene_candidate_fraction
full_candidate_fraction: 0.010497
occlusion_ratio: 0.558824
```

这说明 full scene 中候选目标可见比例太小，因此系统自动使用 candidate-only 渲染。

### 经验教训

视觉模型不应该被直接喂全场景 3DGS 外壳图。应先用几何粗筛让目标可见，再做语义判断。

## 8. 日志重定向造成第一次 FangShan 运行中断

### 现象

对 `FangShan_Bucket_state4.ply` 第一次运行时，使用：

```powershell
2>&1 | Tee-Object
```

保存日志，导致 PowerShell 把 `gs-cleaner` 正常写到 stderr 的摘要当成 `NativeCommandError`，提前中断。

### 修正方法

第二次运行只改变日志保存方式：

```powershell
Start-Transcript
```

算法参数保持不变，输出目录改为：

```text
FangShan_Bucket_state4_current_run_v2
```

### 经验教训

这不是算法失败，而是 PowerShell 日志捕获方式影响了 native command 的错误处理。正式评测必须清楚区分：

```text
运行环境/脚本包装问题
算法结果问题
```

