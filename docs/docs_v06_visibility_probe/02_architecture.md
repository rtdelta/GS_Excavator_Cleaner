# V06 Architecture Notes

## 文件级结构

新增模块：

```text
src/gs_cleaner/visibility/
  __init__.py
  probe.py
```

相关修改：

```text
src/gs_cleaner/cli.py
  新增 visibility-probe 命令

scripts/blender_render_views.py
  支持 --face-mask，只构建候选 face 的 BVH 并保留原始 face id

scripts/run_blender_segment_views.ps1
  支持 -RenderScope auto/full/candidate_only
  支持自动 probe
  将 probe 结果写入 run_report.json

scripts/run_blender_raycast_mock.ps1
  同上，用于无视觉模型 smoke test

tests/test_visibility_probe.py
  覆盖遮挡、正常可见、低分辨率弱信号三类判定
```

## 函数级结构

`load_face_mask(mask_path)`

```text
读取 .npz face mask。
支持两种格式：
1. mask: bool array
2. face_indices: selected face index array
```

`_candidate_pixels(face_id_path, candidate_mask)`

```text
读取某个视角的 face_id buffer。
统计其中属于 candidate_mask 的像素数量。
```

`_view_pairs(full_manifest, candidate_manifest)`

```text
按照 view name 配对 full render 和 candidate render。
只有同名视角才参与比较。
```

`analyze_visibility_probe(...)`

```text
主入口。
读取完整渲染 manifest、候选渲染 manifest、候选 face mask。
计算 occlusion_ratio、full_candidate_fraction、candidate_render_candidate_fraction。
输出 visibility_probe.json 和 VisibilityProbeResult。
```

## 执行顺序

自动模式下的执行顺序：

```text
1. make-view-manifest
2. probe full render
3. probe candidate-only render
4. visibility-probe
5. 根据 recommended_render_scope 决定主渲染范围
6. main render
7. segment-views 或 mock-masks
8. fuse face probability
9. run cleaner
10. 写入 run_report.json
```

## 关键代码片段

判定逻辑：

```python
raw_ratio = 1.0 - (full_total / max(candidate_total, 1))
occlusion_ratio = max(0.0, min(1.0, raw_ratio))
full_candidate_fraction = full_total / max(full_visible_total, 1)

if candidate_total == 0:
    recommendation = "full"
elif (
    occlusion_ratio >= occlusion_threshold
    or full_candidate_fraction <= min_full_candidate_fraction
):
    recommendation = "candidate_only"
elif occlusion_ratio <= max(0.0, occlusion_threshold - uncertain_margin):
    recommendation = "full"
else:
    recommendation = "candidate_only"
```

弱信号处理：

```python
enough_candidate_signal = candidate_total >= min_candidate_pixels

if not enough_candidate_signal:
    confidence = "low"
```

这个处理是为了支持低分辨率探测。候选像素少说明置信度低，但只要候选渲染确实能看到目标，就仍然允许根据比例关系做决策。

## 为什么这能检测“荷包蛋”

如果存在外部环境壳，full render 的相机射线会优先打到壳层 face，挖掘机候选 face 在 face-id buffer 中出现很少。candidate-only render 则跳过壳层，只和候选 face 求交，因此能看到挖掘机。

二者差异会体现在：

```text
full_visible_candidate_pixels 很低
candidate_visible_pixels 明显更高
full_candidate_fraction 很低
```

这就是自动切换 candidate-only 渲染的依据。

## 为什么不是直接删除环境壳

直接删除环境壳需要在几何上判断“哪些面是天空壳，哪些面是目标边缘”。3DGS 点云/mesh 的密度和颜色都可能混杂，直接删除风险较高。

本方案把删除动作推迟到最终 mask 阶段：

```text
渲染阶段：临时跳过环境壳，让视觉模型看到目标
融合阶段：把 2D mask 回投到原始 face
清理阶段：根据概率和几何连通性输出 clean mask
重建阶段：只保留 clean mask 对应 face
```

这样更稳，也更容易回溯错误。

