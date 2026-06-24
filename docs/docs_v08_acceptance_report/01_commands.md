# V08 Commands

## 单独生成验收报告

```powershell
.\.venv_vision\Scripts\python.exe scripts\build_acceptance_report.py `
  --run-dir "runs\test260618_01_auto_clean_hf_4view_v1"
```

默认输出：

```text
runs/job/reports/acceptance_summary.json
runs/job/diagnostics/acceptance/semantic_overlay_contact_sheet.png
```

## 指定输出路径

```powershell
.\.venv_vision\Scripts\python.exe scripts\build_acceptance_report.py `
  --run-dir "runs\test260618_01_auto_clean_hf_4view_v1" `
  --out "runs\test260618_01_auto_clean_hf_4view_v1\reports\acceptance_summary_custom.json" `
  --contact-sheet "runs\test260618_01_auto_clean_hf_4view_v1\diagnostics\acceptance\custom_contact_sheet.png"
```

## 一键流程自动生成

`run_auto_clean.ps1` 现在会在 final attempt 后自动调用验收报告：

```powershell
.\scripts\run_auto_clean.ps1 `
  -InputBlend "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend" `
  -ObjectName "MaAnShan_original_noisy_backup" `
  -Features "runs\test260618_01_run_sample_v1\mesh_features.npz" `
  -OutDir "runs\test260618_01_auto_clean_acceptance_mock_v1" `
  -Backend mock `
  -Views 1 `
  -Resolution 128 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu `
  -SkipRebuild
```

跳过验收报告：

```powershell
-SkipAcceptanceReport
```

## 已验证输出

自动流程验证：

```text
run: runs/test260618_01_auto_clean_acceptance_mock_v1
acceptance_report: reports/acceptance_summary.json
contact_sheet: diagnostics/acceptance/semantic_overlay_contact_sheet.png
status: accepted
risk_level: medium
acceptance_score: 0.882747
```

真实 4-view 验证：

```text
run: runs/test260618_01_auto_clean_hf_4view_v1
status: accepted
risk_level: low
acceptance_score: 1.0
warnings: 1
hard_failures: 0
```

