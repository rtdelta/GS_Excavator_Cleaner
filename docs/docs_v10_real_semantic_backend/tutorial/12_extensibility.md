# 12 可扩展性

## 1. 哪些部分是通用的

以下模块与挖掘机类别关系不强，可以复用到其他目标：

```text
input normalization
mesh_features.npz
face-id rendering
view_manifest
visibility probe
candidate-only render
vision backend abstraction
mask-to-face voting
face_prob fusion
multi-strategy geometry cleanup
output_clean.blend rebuild
output_summary
acceptance_summary
semantic_diagnostics
```

这些模块构成通用 pipeline：

```text
noisy 3D reconstruction
  -> target candidate
  -> render visible target views
  -> 2D semantic mask
  -> 3D face mask
  -> clean object
```

## 2. 哪些部分是挖掘机/工程机械特化的

当前特化部分包括：

```text
construction color seed
excavator prompts
tracked excavator prompt
完整性优先策略阈值
履带/臂/铲斗相关经验判断
```

这些不是完全通用的。

例如家具、车辆、建筑构件可能不适合使用工程机械黄色 seed。

## 3. 扩展到其他工程机械

如果换成装载机：

```text
prompts:
  loader
  wheel loader
  construction loader

color priors:
  construction yellow / orange 仍可能有效

quality:
  保完整仍重要
  但履带先验要改成轮胎/车身
```

如果换成推土机：

```text
prompts:
  bulldozer
  tracked bulldozer
  construction bulldozer

geometry:
  履带和铲刀区域需要保完整
```

如果换成吊车：

```text
prompts:
  crane
  construction crane
  mobile crane

geometry:
  细长吊臂容易被当噪声，需要更强 local recovery
```

## 4. 扩展到车辆

车辆目标可复用：

```text
input normalization
face-id render
vision backend
mask fusion
output rebuild
```

需要改：

```text
prompts:
  car
  truck
  vehicle

color seed:
  不能再依赖 construction yellow

quality:
  车辆通常 bbox 更紧凑
  轮胎暗色区域需要完整保留
```

## 5. 扩展到家具

家具场景更不同：

```text
没有工程机械颜色先验
目标可能与室内环境接触
桌腿、椅腿细长易断
材质颜色变化大
```

需要：

```text
更依赖视觉模型
更少依赖 construction color seed
更强的 prompt 和 open-vocabulary detection
更严格的环境平面去除
```

## 6. 如何抽象成通用目标单体提取 pipeline

应把类别相关内容参数化：

```yaml
target:
  prompts:
    - excavator
    - construction excavator
    - tracked excavator
  color_priors:
    mode: construction_machine
  completeness_bias: high
  expected_structure:
    has_tracks: true
    has_long_arm: true
```

对于其他类别：

```yaml
target:
  prompts:
    - car
    - vehicle
  color_priors:
    mode: generic
  completeness_bias: medium
  expected_structure:
    has_tracks: false
```

这样 pipeline 仍然通用，类别知识通过配置注入。

## 7. 当前不适合声称任意物体识别的原因

当前不能声称：

```text
任意物体都能自动提取。
```

原因：

```text
1. coarse color seed 对工程机械有先验。
2. quality gate 阈值基于当前样本经验。
3. prompts 当前是挖掘机。
4. visibility probe 和 bbox 估计依赖候选 seed。
5. 不同物体的完整性标准不同。
6. 没有多类别 benchmark。
```

更准确的说法是：

```text
这个项目已经形成一套可扩展的目标单体提取框架，
当前主要验证对象是挖掘机/工程机械类 3DGS mesh。
```

## 8. 扩展优先级建议

如果要扩展到更多目标，建议顺序：

```text
1. 先把 target prompts 配置化。
2. 把 color seed mode 配置化。
3. 增加 generic color / no-color 模式。
4. 增加多样本 benchmark。
5. 加 rule-only vs semantic 对比报告。
6. 加多视角真实 SAM 默认配置。
7. 再考虑新类别结构先验。
```

## 9. 可复用 skill 定义

项目可抽象为：

```text
Skill: 3D Reconstruction Single Target Cleaner
```

输入：

```text
mesh .ply
.blend + object name
target prompts
optional category priors
```

输出：

```text
clean target blend
target face mask
semantic diagnostics
quality report
```

核心算法：

```text
coarse geometric candidate
visibility-aware rendering
open-vocabulary 2D segmentation
face-id projection
3D connected cleanup
quality-gated output
```

这种 skill 可以嵌入更大的资产处理流程中。

