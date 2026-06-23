# v01 Rule Color Voxel 文档索引

本文档集合记录 `GS_Excavator_Cleaner_v01_260622` 当前可运行版本：**规则颜色种子 + voxel 连通 + 局部密度补全** 的第一阶段挖掘机单体提取流程。

当前文档对应能力边界：

```text
已完成：
  - 从 .blend 指定 mesh 导出 face 特征
  - 基于顶点色/面颜色的施工机械强种子定位
  - voxel 压缩连通组件分析
  - bbox 内多尺度局部密度补全
  - strict / balanced / completeness 多策略选择
  - quality_gate 自动质检
  - 输出 clean 单体 .blend
  - 一键运行和 baseline 回归验证

未作为当前默认生产流程完成：
  - 多视角神经分割
  - SAM/SAM2 回投融合
  - GPU raster face-id 回投
  - 部件级拆分
  - 骨骼绑定
  - 材质贴图生成
```

## 文档列表

建议按顺序阅读：

1. [01_quickstart_cli.md](01_quickstart_cli.md)  
   最短路径：如何安装、运行、复现当前样本。

2. [02_command_line_reference.md](02_command_line_reference.md)  
   完整命令行说明：`gs-cleaner`、PowerShell 脚本、Blender 子脚本、回归对比脚本。

3. [03_configuration_reference.md](03_configuration_reference.md)  
   所有 YAML 参数含义、默认值、影响范围、调参建议。

4. [04_architecture_file_function.md](04_architecture_file_function.md)  
   文件级与函数级架构说明，说明每个文件、类、函数负责什么。

5. [05_execution_flow.md](05_execution_flow.md)  
   从 `.blend` 到 `output_clean.blend` 的完整执行顺序和数据流。

6. [06_algorithm_rule_color_voxel.md](06_algorithm_rule_color_voxel.md)  
   关键算法原理：颜色种子、蓝色环境排除、voxel 连通、密度补全、质检选择。

7. [07_key_code_blocks.md](07_key_code_blocks.md)  
   关键代码块摘录和解释，便于快速定位实现。

8. [08_outputs_quality_regression.md](08_outputs_quality_regression.md)  
   输出文件、报告字段、`quality_gate`、baseline 回归验证说明。

9. [09_development_and_extension.md](09_development_and_extension.md)  
   后续扩展建议：如何接入多视角神经分割、如何新增样本基线、如何定位失败。

## 当前推荐日常命令

一键完整运行并做基线回归：

```powershell
cd D:\2510wyb\Blender\GS_Excavator_Cleaner_v01_260622
.\scripts\run_sample.ps1
```

只对已有 run 做基线对比：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_run_sample_v1
```

当前已验证的最新 run：

```text
runs/test260618_01_run_sample_v1
```

关键结果：

```text
best_strategy: completeness
quality_gate.accepted: true
selected_faces: 3,477,822
main_component_ratio: 0.999970
baseline comparison: PASS 22/22
```

