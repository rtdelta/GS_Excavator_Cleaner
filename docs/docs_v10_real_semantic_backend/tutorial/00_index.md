# GS Excavator Cleaner V10 教程索引

## 文档目标

这一组教程用于完整复盘 `GS_Excavator_Cleaner_v01_260622` 从最初人工辅助式尝试，到当前 V10 真实语义后端闭环的迭代过程。它不是简单的 README，而是面向复盘、交接、继续开发和方法抽象的结构化说明。

核心问题是：

```text
如何从 noisy 3DGS / PLY / Blender mesh 场景中，
在无人为标注、无人为点选、无人为干预的条件下，
自动提取尽量完整、尽量干净的挖掘机目标单体。
```

当前第一阶段不做：

```text
部件级拆分
骨骼绑定
材质纹理重建
动画控制
```

当前第一阶段重点做：

```text
输入归一化
目标单体候选提取
环境和场景点抑制
多视角语义验证
face-id 回投
几何连通优化
输出 clean Blender 文件
自动验收和诊断报告
```

## 文档目录

```text
00_index.md
  当前教程索引和阅读路径。

01_requirement_timeline.md
  按时间顺序复盘用户需求、agent 理解、执行方案、问题暴露和修正方向。

02_failures_and_corrections.md
  单独整理关键失败案例，包括环境点误判、部件分割错误、顶点色误用、履带缺失、mock 误解等。

03_stage1_goal_definition.md
  明确第一阶段目标边界，以及为什么必须先完成目标单体提取。

04_algorithm_evolution.md
  从纯规则到多视角语义 + 3D 几何优化的算法路线演化。

05_project_architecture.md
  从文件和模块角度说明项目结构、职责和主要输入输出。

06_data_flow_and_artifacts.md
  解释 .ply/.blend 到 output_clean.blend 的完整数据流和中间文件含义。

07_core_algorithm_principles.md
  深入解释 face features、construction color seed、voxel components、face-id render、mask voting 等核心原理。

08_cli_usage_guide.md
  汇总主要命令行入口、参数和适用场景。

09_validation_results.md
  汇总真实跑通过的结果、smoke tests、单元测试和关键指标。

10_remaining_gaps.md
  明确当前仍未完成或不应夸大的部分。

11_how_to_do_it_right_next_time.md
  如果重新做一次，如何一次性走正确路线。

12_extensibility.md
  讨论如何扩展到其他工程机械或通用目标单体提取。

13_case_study_fangshan_bucket_state4.md
  记录 FangShan_Bucket_state4.ply 当前版本真实运行结果。
```

## 推荐阅读顺序

第一次阅读建议按顺序阅读：

```text
01 -> 02 -> 03 -> 04 -> 06 -> 07 -> 08 -> 09 -> 10
```

如果只想运行项目：

```text
08_cli_usage_guide.md
13_case_study_fangshan_bucket_state4.md
```

如果要继续开发：

```text
04_algorithm_evolution.md
05_project_architecture.md
06_data_flow_and_artifacts.md
07_core_algorithm_principles.md
10_remaining_gaps.md
```

如果要向他人解释为什么项目这样设计：

```text
01_requirement_timeline.md
02_failures_and_corrections.md
03_stage1_goal_definition.md
11_how_to_do_it_right_next_time.md
```

## 当前真实完成度

截至 V10：

```text
.blend 输入: 已接入
mesh PLY 输入: 已接入并真实验证
point-only PLY 输入: 明确拒绝，尚未支持
rule/color/voxel 粗提取: 已接入并真实验证
candidate-only 渲染: 已接入并真实验证
hf_grounded_sam: 已接入并真实验证
SAM: 已接入并真实验证
box-mask fallback: 已接入并真实验证
output_clean.blend 重建: 已接入并真实验证
output_summary 验收: 已接入并真实验证
semantic_diagnostics: 已接入并真实验证
多样本大规模泛化: 尚未充分验证
GPU batch 高性能: 尚未完成
部件拆分和骨骼绑定: 不属于当前第一阶段
```

不要把当前项目夸大为“任意场景任意物体都能稳定识别”。它当前更准确的定义是：

```text
一个面向 3DGS / PLY / Blender mesh 的目标单体自动提取 pipeline，
在挖掘机类工程机械样本上已经完成第一阶段闭环验证，
并具备继续泛化、加速和扩展的工程基础。
```

