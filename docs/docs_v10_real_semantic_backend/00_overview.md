# V10 Real Semantic Backend Overview

## 目标

V10 把工程验证路径从 `mock` 后端推进到真实语义模型：

```text
.ply
  -> normalized_input.blend
  -> coarse candidate mask
  -> candidate-only render
  -> hf_grounded_sam
  -> face probability fusion
  -> output_clean.blend
  -> semantic diagnostics
  -> acceptance report
```

核心目标不是只让模型跑起来，而是让真实后端具备：

```text
1. 可运行
2. 可诊断
3. 可自动重试
4. 可正式重建 output_clean.blend
5. 可通过验收报告量化风险
```

## 新增语义诊断

每次 `segment-views` 现在会额外生成：

```text
runs/job/fusion/semantic_diagnostics.json
```

它从 `semantic_mask_manifest.json` 中抽取关键信息，形成紧凑诊断：

```json
{
  "schema": "gs_cleaner.semantic_diagnostics.v1",
  "backend": "hf_grounded_sam",
  "model": {
    "detector_model": "IDEA-Research/grounding-dino-tiny",
    "sam_model": "facebook/sam-vit-base",
    "use_box_mask": false,
    "device": "cpu"
  },
  "summary": {
    "diagnosis": "ok",
    "total_views": 1,
    "failed_views": 0,
    "zero_mask_views": 0,
    "views_with_boxes": 1,
    "views_with_retries": 0,
    "total_boxes": 3
  }
}
```

每个 view 会记录：

```text
diagnosis
mask_pixels
mask_ratio
boxes
labels
score
selected_attempt
attempt_box_counts
best_detection_score
overlay
```

## 诊断类别

```text
ok
  视角正常，有非空 mask。

segmenter_exception
  模型推理或 mask 生成抛出异常。

no_detector_boxes_after_retries
  降低阈值后仍没有检测框。

no_detector_boxes
  没有检测框，但没有完整 retry 记录。

empty_mask_after_segmentation
  detector 有框，但 SAM 或 mask 后处理得到空 mask。

tiny_mask
  mask 非空但占图像比例过小。

large_mask
  mask 占图像比例过大，可能吞掉环境。
```

这些诊断会进入：

```text
reports/acceptance_summary.json
  scores.semantic.diagnosis
  scores.semantic.diagnosis_counts
  scores.semantic.views_with_boxes
  scores.semantic.views_with_retries
  key_metrics.semantic_diagnosis
```

## 自动 fallback

V10 在 `run_auto_clean.ps1` 中新增真实后端保底路径：

```text
attempt_01_primary
  用户指定配置。

attempt_02_candidate_only
  如果 primary 失败，并且原始 RenderScope 不是 candidate_only，则强制 candidate_only。

attempt_03_low_thresholds
  对 hf_grounded_sam 降低 box/text 阈值，并可增加视角。

attempt_04_box_mask
  如果用户原本使用 full SAM，且前面仍失败，则自动切换 SamModel=none。
  这表示使用 GroundingDINO 检测框作为 mask，不再调用 SAM。
```

`attempt_04_box_mask` 是保守路径。它通常更完整，但也更容易 mask 偏大，因此验收报告可能给出 high risk。

## 当前验证结论

真实 PLY + full SAM 已经验证通过：

```text
run: runs\test260618_01_auto_clean_input_ply_hf_sam_v1
backend: hf_grounded_sam
sam_model: facebook/sam-vit-base
device: cpu
status: accepted
risk_level: low
acceptance_score: 1.0
output_clean.blend: generated
output_validation_status: accepted
selected_faces: 3,533,706
output_faces: 3,533,706
output_face_count_delta: 0
semantic_diagnosis: ok
views_with_boxes: 1
views_with_retries: 0
mask_ratio: 0.067626953125
hit_visible_ratio: 0.5240286298568507
```

真实 PLY + box-mask fallback 也可运行，但风险更高：

```text
run: runs\test260618_01_auto_clean_input_ply_hf_boxmask_v1
backend: hf_grounded_sam
sam_model: none
use_box_mask: true
status: accepted
risk_level: high
acceptance_score: 0.933333
mask_ratio: 0.230712890625
hit_visible_ratio: 0.9997443762781186
high_risk: hit_visible_ratio_high_risk
```

结论：

```text
full SAM 更适合作为默认真实语义路径；
box-mask 更适合作为保守 fallback 或故障诊断路径。
```

