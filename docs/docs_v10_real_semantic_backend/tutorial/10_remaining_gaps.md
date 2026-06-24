# 10 当前剩余差距

## 1. 多样本泛化仍不足

当前已经在多个样本上跑通，但样本数量仍不足以声称：

```text
任意挖掘机
任意场景
任意 3DGS 质量
任意姿态
任意颜色
```

都能稳定成功。

需要继续验证：

```text
不同挖掘机颜色
不同拍摄路径
不同背景包裹程度
不同 mesh 密度
不同缺失情况
不同姿态
不同尺度
```

优先级：高。

## 2. 当前真实语义多为 1-view 验证

为了快速验证，当前真实 SAM 运行多使用：

```text
Views 1
Resolution 256
```

这已经证明真实后端可用，但还不是多视角高质量融合。

1-view 的问题：

```text
可见面少
容易受单视角遮挡影响
face_prob 覆盖有限
对 final mask 改动可能较小
```

例如 `FangShan_Bucket_state4_current_run_v2`：

```text
visible_faces: 542
hit_faces: 149
```

相对 25,467,758 输入面数，这是非常少的可见样本。

优先级：高。

## 3. GPU batch 和性能优化尚未完成

当前真实模型在 CPU 上已经能跑通，但耗时较长。

还缺少：

```text
CUDA 优先自动检测
多视角 batch inference
渲染批处理
mask 回投 GPU 化
face chunk 分块
显存自适应 batch size
性能日志标准化
```

对于 2,500 万面级别数据，CPU 路径可用但不适合批量生产。

优先级：高。

## 4. point-only PLY 不支持

当前明确拒绝：

```text
只有点、没有面片的 PLY
```

原因：

```text
当前 pipeline 依赖 face-id rendering。
```

要支持 point-only，需要新增：

```text
point-id rendering
point splatting
per-point mask voting
point-level connected components
point cloud output
optional mesh reconstruction
```

优先级：中高，取决于后续输入数据格式。

## 5. 自动失败重跑仍是初版

当前 fallback 包括：

```text
candidate_only
lower thresholds
box-mask fallback
```

但还不够完整。

后续可增加：

```text
自动增加 Views
自动提高 Resolution
自动切换 prompt group
自动减少 max_boxes
自动切换 SAM/SAM2 模型
根据 semantic_diagnostics 选择重跑策略
```

例如：

```text
no_detector_boxes_after_retries
  -> 增加 prompt / 降低阈值 / 改视角

large_mask
  -> 减少 max_boxes / 提高阈值 / 强制 full SAM

tiny_mask
  -> 降低阈值 / 增加视角 / 增大 box padding
```

优先级：中高。

## 6. 质量指标还不是最终评价

当前 acceptance score 是工程验收指标，不是严格语义 IoU。

它能发现：

```text
文件缺失
输出面数不一致
语义 view 失败
mask 全空
连通性异常
bbox 异常
```

但不能完全判断：

```text
是否还有少量环境点
是否漏掉少量履带细节
边界是否足够精确
是否适合部件分割
```

后续需要加入：

```text
rule-only vs semantic mask IoU
多视角 silhouette consistency
人工抽检标注样本 IoU
目标完整性评分
环境残留评分
```

优先级：中。

## 7. 通用目标类别还没完全参数化

当前项目对挖掘机/工程机械有特化：

```text
construction color seed
excavator prompts
tracked excavator prompt
质量指标经验阈值
完整性优先策略
```

如果换成：

```text
装载机
推土机
吊车
普通车辆
家具
建筑构件
```

需要改：

```text
prompts
颜色 seed
目标 bbox 假设
完整性规则
质量阈值
诊断标准
```

优先级：中。

## 8. 部件级分割不属于当前阶段

用户最初需求包含：

```text
履带
车体
大臂
小臂
铲斗
```

当前第一阶段没有做这些。

如果后续要做，需要先补：

```text
姿态归一化
局部坐标系估计
部件 prompt / 2D part segmentation
3D part mask voting
关节和拓扑关系
部件边界平滑
```

优先级：后续阶段。

## 9. 骨骼绑定不属于当前阶段

骨骼绑定需要：

```text
部件已分离
关节位置已知
父子关系已知
旋转轴已知
mesh 权重或刚性绑定策略明确
```

当前只有 clean single mesh，不应直接做骨骼绑定。

优先级：后续阶段。

## 10. 材质纹理重建不属于当前阶段

当前只是保留顶点色数据：

```text
vertex_color_preserved_as_data: Col
```

不代表：

```text
PBR 材质
UV 贴图
纹理烘焙
真实金属/橡胶材质
```

后续如果需要资产级展示，需要单独设计材质阶段。

优先级：后续阶段。

## 11. 文档和实验管理仍可增强

当前已有多版本文档和 result_summary，但还可以增强：

```text
统一实验索引
自动生成对比表
自动保存命令和 git diff
自动记录机器环境
多样本 benchmark 汇总
```

优先级：中。

## 12. 当前优先级建议

如果继续推进，建议顺序是：

```text
1. 多样本验证
2. 多视角真实 SAM
3. rule-only vs semantic 对比脚本
4. GPU/CUDA 性能优化
5. 自动失败重跑策略
6. point-only PLY
7. 第二阶段部件分割
```

