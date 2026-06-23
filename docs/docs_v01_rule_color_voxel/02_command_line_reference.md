# 命令行调用参考

本页完整记录当前项目所有常用命令行入口、参数含义和使用场景。

## 1. 主 CLI：gs-cleaner

可执行文件：

```powershell
.\.venv\Scripts\gs-cleaner.exe
```

等价 Python 模块入口：

```powershell
.\.venv\Scripts\python.exe -m gs_cleaner.cli
```

帮助命令：

```powershell
.\.venv\Scripts\gs-cleaner.exe --help
```

当前支持两个子命令：

```text
run
run-features
```

## 2. gs-cleaner run

用途：完整流程，从 `.blend` 导出特征，执行规则清理，再重建 clean `.blend`。

命令模板：

```powershell
.\.venv\Scripts\gs-cleaner.exe run `
  --input <input.blend> `
  --object <source_mesh_object_name> `
  --config <config.yaml> `
  --out <run_output_dir> `
  --blender <blender.exe> `
  --output-blend <output_clean.blend>
```

参数说明：

| 参数 | 必填 | 含义 |
|---|---:|---|
| `--input` | 是 | 输入 `.blend` 文件路径。 |
| `--object` | 是 | Blender 文件中要清理的原始 mesh 对象名。 |
| `--config` | 是 | YAML 配置文件路径，例如 `configs\balanced.yaml`。 |
| `--out` | 是 | 本次运行输出目录。 |
| `--blender` | 否 | Blender 可执行文件路径；如果 PATH 中没有 Blender，必须传入。 |
| `--output-blend` | 否 | 最终输出 `.blend` 路径；不传时默认 `<out>\output_clean.blend`。 |

示例：

```powershell
.\.venv\Scripts\gs-cleaner.exe run `
  --input D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend `
  --object MaAnShan_original_noisy_backup `
  --config configs\balanced.yaml `
  --out runs\manual_balanced_run `
  --blender "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --output-blend runs\manual_balanced_run\output_clean.blend
```

内部调用顺序：

```text
run_blend_pipeline
  -> blender --background input.blend --python scripts/blender_export.py
  -> run_features_pipeline
  -> blender --background input.blend --python scripts/blender_rebuild.py
```

## 3. gs-cleaner run-features

用途：从已经导出的 `mesh_features.npz` 直接执行规则清理。

命令模板：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features <mesh_features.npz> `
  --config <config.yaml> `
  --out <run_output_dir> `
  --face-prob <optional_face_prob.npz>
```

参数说明：

| 参数 | 必填 | 含义 |
|---|---:|---|
| `--features` | 是 | 已导出的面片特征文件。 |
| `--config` | 是 | YAML 配置文件。 |
| `--out` | 是 | 输出目录。 |
| `--face-prob` | 否 | 可选的 face probability 文件，预留给多视角神经分割回投。 |

示例：

```powershell
.\.venv\Scripts\gs-cleaner.exe run-features `
  --features runs\test260618_01_run_sample_v1\mesh_features.npz `
  --config configs\balanced.yaml `
  --out runs\features_only_validation
```

适合场景：

```text
1. 调参时反复跑规则清理。
2. 不想重复启动 Blender。
3. 对比 fast / balanced / quality 配置。
```

## 4. 一键脚本：scripts/run_sample.ps1

用途：面向当前样本的一键完整验证入口。

命令：

```powershell
.\scripts\run_sample.ps1
```

参数：

| 参数 | 默认值 | 含义 |
|---|---|---|
| `-InputBlend` | `D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend` | 输入 `.blend`。 |
| `-ObjectName` | `MaAnShan_original_noisy_backup` | 原始 mesh 对象名。 |
| `-Config` | `configs\balanced.yaml` | 配置文件。 |
| `-OutDir` | 自动时间戳目录 | 输出目录。 |
| `-BlenderPath` | 自动查找 | Blender 可执行文件。 |
| `-Baseline` | `baselines\test260618_01_balanced.json` | 对比基线。 |
| `-SkipCompare` | false | 只运行，不做 baseline 对比。 |

示例：

```powershell
.\scripts\run_sample.ps1 `
  -OutDir runs\test260618_01_custom_run `
  -BlenderPath "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

查找 Blender 的顺序：

```text
1. -BlenderPath
2. 环境变量 BLENDER_PATH
3. PATH 中的 blender
4. 脚本内置常见安装路径
```

## 5. 回归脚本：scripts/compare_runs.py

用途：把一次运行结果和 baseline JSON 做指标对比。

命令模板：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline <baseline.json> `
  --run <run_dir> `
  --report <optional_run_report.json> `
  --write-summary <optional_summary.json>
```

参数：

| 参数 | 必填 | 含义 |
|---|---:|---|
| `--baseline` | 是 | baseline JSON。 |
| `--run` | 是 | run 输出目录。 |
| `--report` | 否 | 显式指定 `run_report.json`；不传则用 `<run>\reports\run_report.json`。 |
| `--write-summary` | 否 | 写出机器可读对比结果。 |

示例：

```powershell
.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_run_sample_v1 `
  --write-summary runs\test260618_01_run_sample_v1\reports\baseline_compare.json
```

失败时返回非零退出码，可用于自动化门禁。

## 6. Blender 导出脚本：scripts/blender_export.py

通常由 `gs-cleaner run` 自动调用，也可以手动调用。

模板：

```powershell
& "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --background input.blend `
  --python scripts\blender_export.py `
  -- `
  --object MaAnShan_original_noisy_backup `
  --out runs\job\mesh_features.npz `
  --color-attribute Col
```

参数：

| 参数 | 含义 |
|---|---|
| `--object` | 要导出的 mesh 对象名。 |
| `--out` | 输出 `.npz` 特征文件路径。 |
| `--color-attribute` | Blender color attribute 名，默认 `Col`。 |

输出字段：

```text
vertices
faces
centers
areas
normals
face_index
colors  # 如果存在 color attribute
```

## 7. Blender 重建脚本：scripts/blender_rebuild.py

通常由 `gs-cleaner run` 自动调用，也可以手动调用。

模板：

```powershell
& "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" `
  --background input.blend `
  --python scripts\blender_rebuild.py `
  -- `
  --object MaAnShan_original_noisy_backup `
  --mask runs\job\masks\best_mask.npz `
  --out runs\job\output_clean.blend `
  --name Excavator_Clean_Complete_CleanPointCloud
```

参数：

| 参数 | 含义 |
|---|---|
| `--object` | 原始 mesh 对象名。 |
| `--mask` | `best_mask.npz` 或包含 mask 的 npz。 |
| `--out` | 输出 `.blend` 路径。 |
| `--name` | 新 clean mesh 对象名，默认 `Excavator_Clean_Complete_CleanPointCloud`。 |
| `--collection` | 新 collection 名，默认 `Excavator_Clean_Complete`。 |
| `--color-attribute` | 需要保留的数据属性名，默认 `Col`。 |

## 8. 环境脚本

核心环境：

```powershell
.\scripts\setup_core_env.ps1
```

GPU / 视觉模型环境：

```powershell
.\scripts\setup_gpu_env.ps1
```

当前 v01 规则流程只需要核心环境。

