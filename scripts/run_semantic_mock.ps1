param(
    [string]$InputBlend = "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend",
    [string]$ObjectName = "MaAnShan_original_noisy_backup",
    [string]$Config = "configs\balanced.yaml",
    [string]$OutDir = "",
    [string]$BlenderPath = "",
    [string]$Features = "",
    [int]$Views = 12,
    [int]$Resolution = 384,
    [ValidateSet("valid", "seed_pixels", "seed_dilate", "seed_bbox")]
    [string]$MaskMode = "seed_bbox",
    [int]$Dilation = 9,
    [int]$BboxPadding = 12,
    [int]$PointRadius = 1,
    [switch]$SkipRebuild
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

function Show-SemanticSummary {
    param(
        [string]$MetadataPath,
        [string]$ReportPath
    )

    if (Test-Path -LiteralPath $MetadataPath) {
        $meta = Get-Content -LiteralPath $MetadataPath -Raw -Encoding UTF8 | ConvertFrom-Json
        Write-Host ""
        Write-Host "Semantic mock projection"
        Write-Host "  views: $($meta.views)"
        Write-Host "  resolution: $($meta.resolution)"
        Write-Host "  mask_mode: $($meta.mask_mode)"
        Write-Host "  bbox_source: $($meta.bbox_source)"
        Write-Host "  seed_faces: $($meta.seed_faces)"
        Write-Host "  visible_faces: $($meta.visible_faces)"
        Write-Host "  hit_faces: $($meta.hit_faces)"
        Write-Host "  mean_face_prob_visible: $([math]::Round([double]$meta.mean_face_prob_visible, 6))"
    }

    if (Test-Path -LiteralPath $ReportPath) {
        $report = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $q = $report.quality_gate
        Write-Host ""
        Write-Host "Quality gate"
        Write-Host "  accepted: $($q.accepted)"
        Write-Host "  warnings: $($q.warnings -join '; ')"
        Write-Host "  selected_faces: $($q.selected_faces)"
        Write-Host "  selected_ratio: $([math]::Round([double]$q.selected_ratio, 6))"
        Write-Host "  main_component_ratio: $([math]::Round([double]$q.main_component_ratio, 6))"
        Write-Host "  best_mask: $($report.best_mask)"
        Write-Host "  output_blend: $($report.output_blend)"
    }
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

$Cleaner = Join-Path $ProjectRoot ".venv\Scripts\gs-cleaner.exe"
if (-not (Test-Path -LiteralPath $Cleaner)) {
    throw "Missing .venv gs-cleaner executable. Run scripts\setup_core_env.ps1 first."
}
if (-not (Test-Path -LiteralPath $Config)) {
    throw "Config file not found: $Config"
}

if (-not $OutDir) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutDir = "runs\test260618_01_semantic_mock_$stamp"
}

$ResolvedBlender = Resolve-BlenderPath -ExplicitPath $BlenderPath
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

if (-not $Features) {
    if (-not (Test-Path -LiteralPath $InputBlend)) {
        throw "Input blend file not found: $InputBlend"
    }
    $Features = Join-Path $OutDir "mesh_features.npz"
    Write-Host "Exporting mesh features..."
    & $ResolvedBlender --background $InputBlend --python "scripts\blender_export.py" -- --object $ObjectName --out $Features
    if ($LASTEXITCODE -ne 0) {
        throw "Blender feature export failed."
    }
}

if (-not (Test-Path -LiteralPath $Features)) {
    throw "Feature file not found: $Features"
}

Write-Host "Project: $ProjectRoot"
Write-Host "Features: $Features"
Write-Host "Config: $Config"
Write-Host "Out: $OutDir"
Write-Host "Views: $Views"
Write-Host "Resolution: $Resolution"
Write-Host "MaskMode: $MaskMode"

& $Cleaner semantic-mock `
    --features $Features `
    --config $Config `
    --out $OutDir `
    --views $Views `
    --resolution $Resolution `
    --mask-mode $MaskMode `
    --dilation $Dilation `
    --bbox-padding $BboxPadding `
    --point-radius $PointRadius `
    --run-cleaner
if ($LASTEXITCODE -ne 0) {
    throw "Semantic mock pipeline failed."
}

$ReportPath = Join-Path $OutDir "reports\run_report.json"
$MetadataPath = Join-Path $OutDir "fusion\semantic_mock_metadata.json"

if (-not $SkipRebuild) {
    if (-not (Test-Path -LiteralPath $InputBlend)) {
        throw "Input blend file not found for rebuild: $InputBlend"
    }
    $BestMask = Join-Path $OutDir "masks\best_mask.npz"
    $OutputBlend = Join-Path $OutDir "output_clean.blend"
    Write-Host ""
    Write-Host "Rebuilding clean blend..."
    & $ResolvedBlender --background $InputBlend --python "scripts\blender_rebuild.py" -- --object $ObjectName --mask $BestMask --out $OutputBlend
    if ($LASTEXITCODE -ne 0) {
        throw "Blender rebuild failed."
    }
    if (Test-Path -LiteralPath $ReportPath) {
        $report = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $report | Add-Member -NotePropertyName "output_blend" -NotePropertyValue $OutputBlend -Force
        $report | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $ReportPath -Encoding UTF8
    }
}

Show-SemanticSummary -MetadataPath $MetadataPath -ReportPath $ReportPath

Write-Host ""
Write-Host "Semantic mock run completed: $OutDir"
