# V02 Semantic Mock Pipeline

本阶段把项目从纯规则几何清理，推进到可接入多视角语义分割的工程结构。

当前实现仍然不是最终的 GroundingDINO / SAM2 版本，而是一个可运行的 mock 语义闭环：

```text
mesh_features.npz
  -> CPU face-center face-id projection
  -> mock 2D excavator mask
  -> mask / face-id 回投统计
  -> face_prob.npz
  -> 现有几何清理与质量选择
```

它的作用是先固定关键数据接口：

```text
多视角渲染输出: face_id.npy / depth.npy
语义分割输出: mask.npy / mask.png
融合输出: fusion/face_prob.npz
清理输入: run-features --face-prob fusion/face_prob.npz
```

之后把 mock mask 生成器替换为真实的视觉模型推理即可：

```text
GroundingDINO / Florence / YOLO-World
  -> 目标框或点提示
SAM / SAM2
  -> 像素级 excavator mask
face-id buffer
  -> 2D mask 准确回投到 3D face
```

## 当前能力

V02 已经具备：

1. 根据挖掘机高置信颜色种子估计目标 bbox。
2. 围绕目标 bbox 采样多视角相机。
3. 将 face center 投影到 2D face-id 图，并用 z-buffer 保留近处 face。
4. 生成 mock 2D mask，支持 `valid`、`seed_pixels`、`seed_dilate`、`seed_bbox`。
5. 将多视角 mask 统计为每个 face 的 `face_prob`。
6. 把 `face_prob` 作为额外语义 cue 注入原有三策略清理管线。
7. 输出渲染、mask、融合概率、诊断图、运行报告和可选 clean blend。

## 当前限制

V02 的 `semantic-mock` 主要用于验证工程接口：

1. face-id 渲染是 CPU face-center splat，不是精确三角形 raster。
2. mask 是规则 mock，不是真实神经网络语义分割。
3. 遮挡关系只有 face center 级 z-buffer，细长三角面边缘可能缺采样。
4. 大规模样本上可运行，但速度和精度不代表最终 GPU 版本。

生产版本需要替换两部分：

```text
CPU face-center renderer -> Blender/GPU/offscreen triangle face-id raster
mock mask generator -> GroundingDINO/Florence + SAM/SAM2
```
