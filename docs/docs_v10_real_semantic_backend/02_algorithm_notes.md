# V10 Algorithm Notes

## 为什么 full SAM 优于 box-mask

GroundingDINO 负责开放词汇检测，输出目标框；SAM 负责把框内目标细分割出来。

当 `SamModel=none` 时，系统直接把检测框当作 mask：

```text
box mask = detector box 内全部像素都算目标
```

这对完整性友好，但会吞掉框内背景。对于 3D 回投来说，如果一个视角内几乎所有可见目标候选面都被 hit，`hit_visible_ratio` 会接近 1：

```text
hit_visible_ratio: 0.999744
```

这说明语义 mask 几乎没有提供细粒度边界信息，所以验收报告把它标成 high risk。

full SAM 会把 detector box 内的目标轮廓进一步收紧。本次验证中：

```text
box-mask mask_ratio: 0.230713
full-SAM mask_ratio: 0.067627

box-mask hit_visible_ratio: 0.999744
full-SAM hit_visible_ratio: 0.524029
```

因此 full SAM 更像真正的语义 mask，box-mask 更像完整性优先的保守包围。

## 为什么仍保留 box-mask fallback

真实项目中可能遇到：

```text
SAM 权重不可用
CPU 内存不足
SAM 推理异常
SAM 输出空 mask
```

此时如果 detector 已经能识别 excavator，box-mask 至少可以把候选目标保留下来，让后续几何规则继续工作。

所以推荐策略是：

```text
默认：full SAM
失败：candidate_only + lower thresholds
仍失败：box-mask fallback
最终：用 acceptance report 标记风险
```

## 语义诊断如何帮助调参

`no_detector_boxes_after_retries`

```text
模型没有看到挖掘机。
优先检查 candidate-only 渲染图是否可见，或增加 prompts / 降低阈值 / 增加视角。
```

`empty_mask_after_segmentation`

```text
检测框存在，但 SAM 没有得到有效 mask。
可以尝试 SamModel none，或更换 SAM/SAM2 后端。
```

`tiny_mask`

```text
mask 太小，可能只覆盖了局部部件。
优先降低阈值、增加 box 数、提高分辨率。
```

`large_mask`

```text
mask 太大，可能吞掉环境。
优先启用 full SAM，减少 max boxes，或提升 box/text 阈值。
```

`hit_visible_ratio_high_risk`

```text
2D mask 命中了几乎所有可见面。
这可能表示目标完整，也可能表示 mask 太粗。
如果来自 mock 或 box-mask，需要人工看 overlay 或改用 full SAM。
```

## 推荐生产配置

快速验证：

```text
Backend: hf_grounded_sam
Views: 1
Resolution: 256
Device: cpu/cuda
SkipRebuild: false if checking final output
```

默认生产：

```text
Backend: hf_grounded_sam
Views: 4-12
Resolution: 384
RenderScope: auto
SAM: enabled
Fallback: enabled
```

质量优先：

```text
Backend: hf_grounded_sam
Views: 24+
Resolution: 512+
RenderScope: auto
SAM: enabled
Fallback: enabled
Use CUDA if available
```

