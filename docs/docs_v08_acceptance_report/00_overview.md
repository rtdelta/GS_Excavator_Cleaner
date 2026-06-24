# V08 Acceptance Report

## 目标

V08 增加自动验收层，用来回答：

```text
结果是否存在？
目标是否足够完整？
环境点是否被压下去？
语义证据是否可靠？
candidate_only 是否按 visibility probe 正确执行？
诊断材料是否足够复核？
```

输出：

```text
runs/job/reports/acceptance_summary.json
runs/job/diagnostics/acceptance/semantic_overlay_contact_sheet.png
```

## 验收分层

验收报告分 6 类指标：

```text
artifacts
  检查 run_report、auto_clean_report、best_mask、semantic manifest、face_prob summary 等产物。

geometry
  检查 selected_faces、selected_ratio、main_component_ratio、bbox_input_volume_ratio 等几何质量。

coarse_final_consistency
  检查 final_selected_faces / coarse_selected_faces，避免最终结果相对粗候选异常缩水或膨胀。

semantic
  检查 failed_views、zero_mask_views、overlay_count、hit_visible_ratio、mean_face_prob_visible。

visibility
  检查 visibility probe 推荐的 render scope 是否被遵循。

diagnostics
  检查 semantic overlay contact sheet 和 clean XY/XZ/YZ 投影图是否存在。
```

## 总评分

产物完整性包含硬失败项，不直接进入加权分数。

加权分数：

```text
geometry_score                 0.30
coarse_final_consistency_score 0.20
semantic_score                 0.25
visibility_score               0.15
diagnostic_score               0.10
```

风险等级：

```text
failed
  存在 hard_failures

high
  acceptance_score < 0.65
  或存在 high_risk_warnings

medium
  acceptance_score < 0.82
  或 warnings >= 2

low
  其他情况
```

## 当前样例结果

真实 4-view 结果：

```text
run: runs/test260618_01_auto_clean_hf_4view_v1
status: accepted
risk_level: low
acceptance_score: 1.0
selected_attempt: attempt_01_primary
backend: hf_grounded_sam
selected_faces: 3,599,540
coarse_to_final_face_ratio: 1.034998
main_component_ratio: 0.999947
failed_views: 0
zero_mask_views: 0
hit_visible_ratio: 0.5088797
render_scope: candidate_only
render_scope_confidence: high
```

fallback mock 结果：

```text
run: runs/test260618_01_auto_clean_fallback_mock_v1
status: accepted
risk_level: medium
acceptance_score: 0.882747
selected_attempt: attempt_02_candidate_only
backend: mock
```

mock 的 `hit_visible_ratio` 接近 1.0 属于工程 smoke 的预期现象，因此降为 warning，不作为 high risk。

