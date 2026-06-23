param(
    [string]$InputBlend = "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend",
    [string]$ObjectName = "MaAnShan_original_noisy_backup",
    [string]$Config = "configs\balanced.yaml",
    [string]$OutDir = "",
    [string]$BlenderPath = "",
    [string]$Baseline = "baselines\test260618_01_balanced.json",
    [switch]$SkipCompare
)

$ErrorActionPreference = "Stop"

function Resolve-BlenderPath {
    param([string]$ExplicitPath)

    if ($ExplicitPath -and (Test-Path -LiteralPath $ExplicitPath)) {
        return (Resolve-Path -LiteralPath $ExplicitPath).Path
    }
    if ($env:BLENDER_PATH -and (Test-Path -LiteralPath $env:BLENDER_PATH)) {
        return (Resolve-Path -LiteralPath $env:BLENDER_PATH).Path
    }

    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }

    $known = @(
        "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
        "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
        "C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
        "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
    )
    foreach ($candidate in $known) {
        if (Test-Path -LiteralPath $candidate) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    throw "Blender executable not found. Pass -BlenderPath or set BLENDER_PATH."
}

function Show-QualityGate {
    param([string]$ReportPath)

    $report = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $q = $report.quality_gate
    Write-Host ""
    Write-Host "Quality gate"
    Write-Host "  accepted: $($q.accepted)"
    Write-Host "  warnings: $($q.warnings -join '; ')"
    Write-Host "  selected_faces: $($q.selected_faces)"
    Write-Host "  selected_ratio: $([math]::Round([double]$q.selected_ratio, 6))"
    Write-Host "  main_component_ratio: $([math]::Round([double]$q.main_component_ratio, 6))"
    Write-Host "  bbox_input_volume_ratio: $([math]::Round([double]$q.bbox_input_volume_ratio, 9))"
    Write-Host "  faces_per_occupied_voxel: $([math]::Round([double]$q.faces_per_occupied_voxel, 3))"
    Write-Host "  output_blend: $($report.output_blend)"
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

$Cleaner = Join-Path $ProjectRoot ".venv\Scripts\gs-cleaner.exe"
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Cleaner)) {
    throw "Missing .venv gs-cleaner executable. Run scripts\setup_core_env.ps1 first."
}
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Missing .venv python executable. Run scripts\setup_core_env.ps1 first."
}

if (-not (Test-Path -LiteralPath $InputBlend)) {
    throw "Input blend file not found: $InputBlend"
}
if (-not (Test-Path -LiteralPath $Config)) {
    throw "Config file not found: $Config"
}

if (-not $OutDir) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutDir = "runs\test260618_01_sample_$stamp"
}

$ResolvedBlender = Resolve-BlenderPath -ExplicitPath $BlenderPath
$OutputBlend = Join-Path $OutDir "output_clean.blend"

Write-Host "Project: $ProjectRoot"
Write-Host "Blender: $ResolvedBlender"
Write-Host "Input: $InputBlend"
Write-Host "Object: $ObjectName"
Write-Host "Config: $Config"
Write-Host "Out: $OutDir"

& $Cleaner run `
    --input $InputBlend `
    --object $ObjectName `
    --config $Config `
    --out $OutDir `
    --blender $ResolvedBlender `
    --output-blend $OutputBlend

$ReportPath = Join-Path $OutDir "reports\run_report.json"
if (-not (Test-Path -LiteralPath $ReportPath)) {
    throw "Run report was not generated: $ReportPath"
}

Show-QualityGate -ReportPath $ReportPath

if (-not $SkipCompare) {
    if (-not (Test-Path -LiteralPath $Baseline)) {
        throw "Baseline file not found: $Baseline"
    }
    Write-Host ""
    Write-Host "Running baseline comparison..."
    $CompareSummary = Join-Path $OutDir "reports\baseline_compare.json"
    & $Python "scripts\compare_runs.py" --baseline $Baseline --run $OutDir --write-summary $CompareSummary
    if ($LASTEXITCODE -ne 0) {
        throw "Baseline comparison failed."
    }
}

Write-Host ""
Write-Host "Sample run completed: $OutDir"
