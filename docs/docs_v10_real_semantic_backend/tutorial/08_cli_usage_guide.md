# 08 命令行使用方式

## 1. 进入项目目录

```powershell
cd D:\2510wyb\Blender\GS_Excavator_Cleaner_v01_260622
```

## 2. 一键运行 mesh PLY + 真实 SAM

推荐正式命令：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputPly "D:\path\your_input.ply" `
  -NormalizedObjectName ImportedExcavatorPLY `
  -OutDir "D:\path\your_output_run" `
  -Backend hf_grounded_sam `
  -Views 1 `
  -Resolution 256 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

输出：

```text
output_clean.blend
reports/acceptance_summary.json
reports/output_summary.json
fusion/semantic_diagnostics.json
fusion/face_prob_summary.json
run_console.log
```

如果有 CUDA：

```powershell
-Device cuda
```

## 3. 一键运行 .blend + object name

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\path\scene.blend" `
  -ObjectName "YourMeshObjectName" `
  -OutDir "D:\path\your_output_run" `
  -Backend hf_grounded_sam `
  -Views 1 `
  -Resolution 256 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

适用于用户已经知道 Blender 文件中的目标 mesh 对象名。

## 4. 快速 mock smoke

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputPly "D:\path\your_input.ply" `
  -OutDir "runs\smoke_test_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

用途：

```text
验证输入导入
验证 coarse
验证 render / face-id / fusion 工程链路
不验证真实语义模型效果
不生成 output_clean.blend
```

## 5. vision-check

轻量检查：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --device cpu
```

加载 GroundingDINO，不加载 SAM：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --device cpu `
  --sam-model none `
  --load-models
```

加载 GroundingDINO + SAM：

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe vision-check `
  --device cpu `
  --load-models
```

用途：

```text
检查 torch / transformers / CUDA / 模型权重是否可用。
```

## 6. gs-cleaner run

```powershell
.\.venv\Scripts\gs-cleaner.exe run `
  --input "D:\path\scene.blend" `
  --object "ObjectName" `
  --config configs\balanced.yaml `
  --out "runs\run_blend_v1"
```

作用：

```text
执行较基础的 Blender -> features -> geometry cleaner -> rebuild 流程。
```

当前更推荐使用 `scripts/run_auto_clean.ps1`，因为它包含 PLY 输入、visibility probe、语义后端和验收报告。

## 7. gs-cleaner run-features

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features "runs\job\coarse\mesh_features.npz" `
  --config configs\balanced.yaml `
  --out "runs\job\coarse"
```

可选 face probability：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features "runs\job\coarse\mesh_features.npz" `
  --config configs\balanced.yaml `
  --out "runs\job" `
  --face-prob "runs\job\fusion\face_prob.npz"
```

用途：

```text
只运行几何清理和多策略选择。
```

## 8. gs-cleaner make-view-manifest

```powershell
.\.venv\Scripts\gs-cleaner.exe make-view-manifest `
  --features "runs\job\coarse\mesh_features.npz" `
  --config configs\balanced.yaml `
  --out "runs\job\view_manifest.json" `
  --views 4 `
  --resolution 384
```

用途：

```text
根据目标候选 bbox 生成多视角相机配置。
```

## 9. gs-cleaner segment-views

```powershell
.\.venv_vision\Scripts\gs-cleaner.exe segment-views `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --out "runs\job" `
  --backend hf_grounded_sam `
  --features "runs\job\coarse\mesh_features.npz" `
  --config configs\balanced.yaml `
  --device cpu `
  --detector-model "IDEA-Research/grounding-dino-tiny" `
  --sam-model "facebook/sam-vit-base" `
  --box-threshold 0.30 `
  --text-threshold 0.25 `
  --retry-box-thresholds "0.22,0.15" `
  --retry-text-thresholds "0.18,0.12" `
  --max-boxes 6 `
  --fuse `
  --run-cleaner
```

用途：

```text
对已渲染视图执行视觉分割、mask 保存、face_prob 融合和 final cleaner。
```

一般用户不用直接调用这个命令，除非调试视觉后端。

## 10. gs-cleaner semantic-mock

```powershell
.\.venv\Scripts\gs-cleaner.exe semantic-mock `
  --features "runs\job\coarse\mesh_features.npz" `
  --config configs\balanced.yaml `
  --out "runs\semantic_mock_v1" `
  --views 4 `
  --resolution 256 `
  --run-cleaner
```

用途：

```text
早期验证 2D mask -> 3D face voting 工程链路。
```

不代表真实模型能力。

## 11. gs-cleaner mock-masks

```powershell
.\.venv\Scripts\gs-cleaner.exe mock-masks `
  --features "runs\job\coarse\mesh_features.npz" `
  --config configs\balanced.yaml `
  --render-manifest "runs\job\renders\render_manifest.json" `
  --out "runs\job" `
  --fuse `
  --run-cleaner
```

用途：

```text
对已有 render_manifest 生成 mock masks 并测试 fusion。
```

## 12. gs-cleaner fuse-masks

```powershell
.\.venv\Scripts\gs-cleaner.exe fuse-masks `
  --features "runs\job\coarse\mesh_features.npz" `
  --render-manifest "runs\job\fusion\semantic_mask_manifest.json" `
  --out "runs\job\fusion\face_prob.npz" `
  --config configs\balanced.yaml `
  --run-cleaner
```

用途：

```text
把已有 mask 和 face_id 融合为 face_prob。
```

## 13. gs-cleaner visibility-probe

```powershell
.\.venv\Scripts\gs-cleaner.exe visibility-probe `
  --full-render-manifest "runs\job\visibility_probe\full_renders\render_manifest.json" `
  --candidate-render-manifest "runs\job\visibility_probe\candidate_renders\render_manifest.json" `
  --candidate-mask "runs\job\coarse\masks\best_mask.npz" `
  --out "runs\job\visibility_probe\visibility_probe.json"
```

用途：

```text
判断 full scene 渲染是否被环境壳遮挡，是否应使用 candidate_only。
```

## 14. setup_core_env.ps1

```powershell
.\scripts\setup_core_env.ps1
```

用途：

```text
创建 .venv，安装核心几何 pipeline 依赖。
```

## 15. setup_vision_env.ps1

```powershell
.\scripts\setup_vision_env.ps1
```

用途：

```text
创建 .venv_vision，安装 torch / transformers / vision backend 依赖。
```

## 16. run_input_regression.ps1

```powershell
.\scripts\run_input_regression.ps1 `
  -OutRoot "runs\input_regression_v1"
```

用途：

```text
检查输入层、脚本语法、Python 编译、pytest、mesh PLY 归一化和 point-only PLY 拒绝逻辑。
```

如果跳过 pytest：

```powershell
.\scripts\run_input_regression.ps1 `
  -OutRoot "runs\input_regression_v1" `
  -SkipPytest
```

## 17. run_sample.ps1

```powershell
.\scripts\run_sample.ps1
```

用途：

```text
早期样本运行脚本，用于快速触发基础几何流程。
```

当前正式使用建议优先 `run_auto_clean.ps1`。

## 18. run_semantic_mock.ps1

```powershell
.\scripts\run_semantic_mock.ps1
```

用途：

```text
运行 semantic mock 流程。
```

它主要用于工程验证，不作为真实语义效果指标。

## 19. run_blender_raycast_mock.ps1

```powershell
.\scripts\run_blender_raycast_mock.ps1
```

用途：

```text
早期 Blender raycast / mock 验证脚本。
```

后续发现直接依赖 Blender Object ray_cast / FromObject 对当前数据不够稳，因此主路径已经转向 features + face-id rendering。

## 20. run_blender_segment_views.ps1

```powershell
.\scripts\run_blender_segment_views.ps1 `
  -InputBlend "runs\job\input\normalized_input.blend" `
  -ObjectName "ImportedPLY" `
  -Features "runs\job\coarse\mesh_features.npz" `
  -RenderFaceMask "runs\job\coarse\masks\best_mask.npz" `
  -OutDir "runs\job" `
  -Backend hf_grounded_sam `
  -Views 1 `
  -Resolution 256 `
  -Device cpu
```

用途：

```text
单独调试 final stage：visibility probe、render、segment、fusion、rebuild。
```

一般由 `run_auto_clean.ps1` 自动调用。

## 21. 读取结果的推荐顺序

运行完成后，推荐按顺序看：

```text
reports/acceptance_summary.json
reports/output_summary.json
fusion/semantic_diagnostics.json
fusion/face_prob_summary.json
diagnostics/semantic_overlays/*.png
output_clean.blend
```

如果 `acceptance_summary.status = accepted`，仍要看：

```text
risk_level
warnings
high_risk_warnings
key_metrics
```

accepted 不等于完美，只表示当前自动验收未发现 hard failure。

