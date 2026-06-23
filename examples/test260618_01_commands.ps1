# Example commands for test260618_01.

$BlenderPath = "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
$InputBlend = "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend"
$ObjectName = "MaAnShan_original_noisy_backup"

.\scripts\run_sample.ps1 `
  -InputBlend $InputBlend `
  -ObjectName $ObjectName `
  -Config "configs\balanced.yaml" `
  -OutDir "runs\test260618_01_example_balanced" `
  -BlenderPath $BlenderPath

.\.venv\Scripts\python.exe scripts\compare_runs.py `
  --baseline baselines\test260618_01_balanced.json `
  --run runs\test260618_01_example_balanced `
  --write-summary runs\test260618_01_example_balanced\reports\baseline_compare.json
