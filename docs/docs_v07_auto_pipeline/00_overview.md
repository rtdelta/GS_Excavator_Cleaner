# V07 Auto Clean Pipeline

## 目标

V07 把已经验证过的阶段串成一个一键自动流水线。当前版本先固定 `.blend + object name` 输入，不加入 PLY 入口，避免在算法主链路尚未完全稳定时扩大输入复杂度。

一键流程负责：

```text
input blend + object name
  -> export mesh features
  -> coarse rule/color/voxel candidate extraction
  -> use coarse best_mask as render candidate
  -> visibility probe
  -> auto choose full or candidate_only render scope
  -> render RGB/depth/normal/face-id views
  -> segment views with mock or hf_grounded_sam
  -> fuse masks back to face probability
  -> run final geometric cleanup
  -> optionally rebuild clean blend
  -> write auto_clean_report.json
```

V07 还加入了轻量质量回退：

```text
primary attempt
  使用用户指定 RenderScope，默认 auto

candidate_only fallback
  如果 primary 未通过质量门限，且初始不是 candidate_only，则强制 candidate_only 重跑

low-threshold vision fallback
  如果真实视觉后端仍失败，则使用更低 GroundingDINO 阈值和候选渲染重试
```

## 设计原则

`scripts/run_auto_clean.ps1` 是薄编排层，不重新实现已有算法。它调用已有模块：

```text
scripts/blender_export.py
gs-cleaner run-features
scripts/run_blender_segment_views.ps1
scripts/blender_rebuild.py
```

这样做的好处：

```text
1. 已验证阶段不重复造轮子。
2. 每个阶段仍然可以单独调试。
3. 总报告能把阶段结果汇总到一个入口。
4. 后续 PLY 支持可以作为输入归一化层接入，不影响主流程。
```

## 输出目录

默认输出结构：

```text
runs/job/
  coarse/
    mesh_features.npz
    masks/best_mask.npz
    reports/run_report.json
    diagnostics/

  visibility_probe/
    full_renders/
    candidate_renders/
    visibility_probe.json

  renders/
  semantic_masks/
  fusion/
  masks/
  diagnostics/
  reports/
    run_report.json
    auto_clean_report.json

  output_clean.blend
```

其中：

```text
coarse/masks/best_mask.npz
  第一阶段自动生成的粗候选 mask。

renders/render_manifest.json
  后续主渲染记录。如果自动切换到 candidate_only，里面会包含 face_mask 字段。

reports/run_report.json
  最终清理阶段报告。

reports/auto_clean_report.json
  一键流程总报告，汇总 coarse 与 final 两个阶段。
```

## 总报告字段

`auto_clean_report.json` 记录输入、输出、质量状态和每次尝试：

```json
{
  "schema": "gs_cleaner.auto_clean_report.v1",
  "input_blend": "...",
  "object_name": "...",
  "backend": "mock",
  "accepted": true,
  "output_blend_exists": true,
  "final_best_mask": "runs/job/masks/best_mask.npz",
  "final_output_blend": "runs/job/output_clean.blend",
  "attempt_count": 1,
  "selected_attempt": "attempt_01_primary",
  "selected_attempt_status": "accepted",
  "attempts": [
    {
      "name": "attempt_01_primary",
      "status": "accepted",
      "render_scope_requested": "auto",
      "render_scope_resolved": "candidate_only",
      "failed_views": 0,
      "zero_mask_views": 0
    }
  ],
  "stages": {
    "coarse": {
      "features": "runs/job/coarse/mesh_features.npz",
      "best_mask": "runs/job/coarse/masks/best_mask.npz",
      "quality_gate": {}
    },
    "final": {
      "render_scope": "candidate_only",
      "recommended_render_scope": "candidate_only",
      "render_scope_decision_reason": "small_full_scene_candidate_fraction",
      "render_scope_occlusion_ratio": 0.4274,
      "visibility_probe": "runs/job/visibility_probe/visibility_probe.json",
      "quality_gate": {}
    }
  }
}
```

## 质量接受条件

默认接受条件：

```text
final quality_gate.accepted == true
failed_views <= MaxFailedViews
zero_mask_views <= MaxZeroMaskViews
如果没有 SkipRebuild，则 output_clean.blend 必须真实存在
```

默认：

```text
MaxFailedViews = 0
MaxZeroMaskViews = 0
```

这意味着自动流程默认要求所有视角都成功分割。如果后续处理更复杂的数据集，可以放宽为允许少量失败视角。

## Fallback 验证模式

`-ForcePrimaryReject` 是开发/验证参数。它会让 primary attempt 在真实跑完后被标记为：

```text
status: forced_rejected
accepted: false
forced_reject: true
forced_reject_reason: ForcePrimaryReject
```

然后流程会进入 fallback。这个参数用于验证 fallback 代码路径，不建议在正式生产运行中使用。

已验证的 fallback 结构：

```json
{
  "attempt_count": 2,
  "selected_attempt": "attempt_02_candidate_only",
  "attempts": [
    {
      "name": "attempt_01_primary",
      "status": "forced_rejected"
    },
    {
      "name": "attempt_02_candidate_only",
      "status": "accepted"
    }
  ]
}
```

## 当前边界

当前 V07 只承诺 `.blend + object name` 自动化。

PLY 后续作为输入归一化层加入：

```text
ply -> normalized_input.blend + object_name -> run_auto_clean.ps1 equivalent flow
```

这一层应等主算法链路稳定后再做。
