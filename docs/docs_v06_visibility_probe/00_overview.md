# V06 Visibility Probe And Candidate-Only Rendering

## 目标

V06 解决的是 3DGS 挖掘机场景中常见的“荷包蛋结构”问题：天空、背景、环境面会像外壳一样包住挖掘机。直接从外部相机渲染 RGB 图时，视觉模型看到的是环境壳而不是挖掘机，导致后续 GroundingDINO/SAM 分割失败或只分割到错误区域。

本阶段不直接物理删除 mesh 中的环境壳，而是在渲染阶段自动判断是否需要只渲染粗候选目标区域。这样可以让语义模型优先看到挖掘机，同时保留原始 mesh 和后续几何优化的可追溯性。

## 核心思路

流程分成两个低成本探测渲染：

```text
full render
  使用完整场景渲染 face-id / depth / normal / RGB

candidate-only render
  只使用已有粗候选 face mask 渲染同一批视角
```

然后比较同一视角下候选挖掘机 face 在两种渲染中的可见像素数量：

```text
full_visible_candidate_pixels
  完整场景渲染中，属于候选挖掘机 face 的像素数

candidate_visible_pixels
  候选渲染中，属于候选挖掘机 face 的像素数
```

如果候选渲染能看到挖掘机，但完整场景渲染中候选像素占比很低，说明目标被环境壳遮挡，或者目标在全场景中太小，不适合直接做语义分割。这时主渲染会自动切换为：

```text
candidate_only
```

## 判定指标

关键指标如下：

```text
occlusion_ratio
  1 - full_visible_candidate_pixels / candidate_visible_pixels

full_candidate_fraction
  full_visible_candidate_pixels / full_visible_pixels

candidate_render_candidate_fraction
  candidate_visible_pixels / candidate_render_visible_pixels
```

默认判断：

```text
occlusion_ratio >= 0.60
  认为完整场景明显遮挡候选目标，使用 candidate_only

full_candidate_fraction <= 0.12
  认为目标在完整场景画面中占比过小，使用 candidate_only

candidate_visible_pixels == 0
  无法证明候选渲染有效，退回 full
```

低分辨率探测时，候选像素可能少于 `min_candidate_pixels`。这不会直接否决 candidate-only，只会降低置信度。这个设计用于避免 64x64 或 128x128 探测图因为差几个像素就误判。

## 输出结果

探测报告：

```text
runs/job/visibility_probe/visibility_probe.json
```

主渲染 manifest：

```text
runs/job/renders/render_manifest.json
```

如果自动切换成功，主渲染 manifest 中会出现：

```json
{
  "face_mask": "runs\\test260618_01_run_sample_v1\\masks\\best_mask.npz"
}
```

最终运行报告会额外记录：

```json
{
  "render_scope": "candidate_only",
  "visibility_probe": "runs\\job\\visibility_probe\\visibility_probe.json",
  "recommended_render_scope": "candidate_only",
  "render_scope_confidence": "low",
  "render_scope_decision_reason": "small_full_scene_candidate_fraction",
  "render_scope_occlusion_ratio": 0.4274,
  "render_scope_full_candidate_fraction": 0.0349,
  "render_scope_enough_candidate_signal": false
}
```

## 与真正删除环境壳的关系

本阶段的“去除荷包蛋”是在渲染路径上完成的，不是直接修改原始 mesh。

这样做的原因：

```text
1. 直接删除外壳容易误删挖掘机边缘稀疏点。
2. 语义模型真正需要的是看见目标，而不是先永久改 mesh。
3. 候选渲染可以保留 face-id 回投关系，后续仍然能回到原始 face。
4. 如果探测失败，可以退回 full 或重新调整阈值。
```

后续如果要生成最终 clean blend，仍然由 `best_mask.npz` 控制实际保留哪些 face。

