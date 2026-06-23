param(
    [string]$InputBlend = "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend",
    [string]$ObjectName = "MaAnShan_original_noisy_backup",
    [string]$Config = "configs\balanced.yaml",
    [string]$OutDir = "",
    [string]$BlenderPath = "",
    [string]$Features = "",
    [string]$RenderFaceMask = "",
    [ValidateSet("auto", "full", "candidate_only")]
    [string]$RenderScope = "auto",
    [int]$ProbeViews = 4,
    [int]$ProbeResolution = 128,
    [double]$ProbeOcclusionThreshold = 0.60,
    [double]$ProbeMinFullCandidateFraction = 0.12,
    [int]$ProbeMinCandidatePixels = 256,
    [int]$Views = 12,
    [int]$Resolution = 384,
    [int]$Start = 0,
    [int]$Limit = 0,
    [ValidateSet("valid", "seed_pixels", "seed_dilate", "seed_bbox")]
    [string]$MaskMode = "seed_bbox",
    [int]$Dilation = 9,
    [int]$BboxPadding = 12,
    [switch]$NoPreview,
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

function Show-QualityGate {
    param([string]$ReportPath)

    if (-not (Test-Path -LiteralPath $ReportPath)) {
        return
    }
    $report = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $q = $report.quality_gate
    Write-Host ""
    Write-Host "Quality gate"
    Write-Host "  accepted: $($q.accepted)"
    Write-Host "  warnings: $($q.warnings -join '; ')"
    Write-Host "  selected_faces: $($q.selected_faces)"
    Write-Host "  selected_ratio: $([math]::Round([double]$q.selected_ratio, 6))"
    Write-Host "  main_component_ratio: $([math]::Round([double]$q.main_component_ratio, 6))"
    Write-Host "  face_prob: $($report.face_prob)"
    Write-Host "  output_blend: $($report.output_blend)"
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
if (-not (Test-Path -LiteralPath $InputBlend)) {
    throw "Input blend file not found: $InputBlend"
}

if (-not $OutDir) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutDir = "runs\test260618_01_blender_raycast_mock_$stamp"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$ResolvedBlender = Resolve-BlenderPath -ExplicitPath $BlenderPath

if (-not $Features) {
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

$ViewManifest = Join-Path $OutDir "view_manifest.json"
$RenderManifest = Join-Path $OutDir "renders\render_manifest.json"
$ResolvedRenderScope = $RenderScope
$ProbeReport = ""

Write-Host "Project: $ProjectRoot"
Write-Host "Blender: $ResolvedBlender"
Write-Host "Features: $Features"
Write-Host "Out: $OutDir"
Write-Host "Views: $Views"
Write-Host "Resolution: $Resolution"

& $Cleaner make-view-manifest `
    --features $Features `
    --config $Config `
    --out $ViewManifest `
    --views $Views `
    --resolution $Resolution
if ($LASTEXITCODE -ne 0) {
    throw "View manifest generation failed."
}

if ($RenderScope -eq "candidate_only" -and -not $RenderFaceMask) {
    throw "-RenderScope candidate_only requires -RenderFaceMask."
}

if ($RenderScope -eq "auto") {
    if (-not $RenderFaceMask) {
        $ResolvedRenderScope = "full"
        Write-Host "Render scope auto: no RenderFaceMask provided, using full scene."
    } else {
        $ProbeRoot = Join-Path $OutDir "visibility_probe"
        $ProbeViewManifest = Join-Path $ProbeRoot "probe_view_manifest.json"
        $ProbeFullManifest = Join-Path $ProbeRoot "full_renders\render_manifest.json"
        $ProbeCandidateManifest = Join-Path $ProbeRoot "candidate_renders\render_manifest.json"
        $ProbeReport = Join-Path $ProbeRoot "visibility_probe.json"
        New-Item -ItemType Directory -Force -Path $ProbeRoot | Out-Null

        Write-Host "Render scope auto: probing full scene vs candidate-only visibility..."
        & $Cleaner make-view-manifest `
            --features $Features `
            --config $Config `
            --out $ProbeViewManifest `
            --views $ProbeViews `
            --resolution $ProbeResolution
        if ($LASTEXITCODE -ne 0) {
            throw "Probe view manifest generation failed."
        }

        & $ResolvedBlender --background $InputBlend --python "scripts\blender_render_views.py" -- `
            --object $ObjectName `
            --manifest $ProbeViewManifest `
            --features $Features `
            --out (Join-Path $ProbeRoot "full_renders") `
            --manifest-out $ProbeFullManifest `
            --start 0 `
            --limit $ProbeViews `
            --no-preview
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $ProbeFullManifest)) {
            throw "Full-scene probe render failed."
        }

        & $ResolvedBlender --background $InputBlend --python "scripts\blender_render_views.py" -- `
            --object $ObjectName `
            --manifest $ProbeViewManifest `
            --features $Features `
            --face-mask $RenderFaceMask `
            --out (Join-Path $ProbeRoot "candidate_renders") `
            --manifest-out $ProbeCandidateManifest `
            --start 0 `
            --limit $ProbeViews `
            --no-preview
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $ProbeCandidateManifest)) {
            throw "Candidate-only probe render failed."
        }

        & $Cleaner visibility-probe `
            --full-render-manifest $ProbeFullManifest `
            --candidate-render-manifest $ProbeCandidateManifest `
            --candidate-mask $RenderFaceMask `
            --out $ProbeReport `
            --occlusion-threshold $ProbeOcclusionThreshold `
            --min-full-candidate-fraction $ProbeMinFullCandidateFraction `
            --min-candidate-pixels $ProbeMinCandidatePixels
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $ProbeReport)) {
            throw "Visibility probe failed."
        }
        $probe = Get-Content -LiteralPath $ProbeReport -Raw -Encoding UTF8 | ConvertFrom-Json
        $ResolvedRenderScope = $probe.recommended_render_scope
        Write-Host "Visibility probe: scope=$ResolvedRenderScope occlusion=$([math]::Round([double]$probe.occlusion_ratio, 4)) confidence=$($probe.confidence)"
    }
}

$RenderArgs = @(
    "--background", $InputBlend,
    "--python", "scripts\blender_render_views.py",
    "--",
    "--object", $ObjectName,
    "--manifest", $ViewManifest,
    "--features", $Features,
    "--out", (Join-Path $OutDir "renders"),
    "--manifest-out", $RenderManifest,
    "--start", "$Start",
    "--limit", "$Limit"
)
if ($ResolvedRenderScope -eq "candidate_only") {
    if (-not $RenderFaceMask) {
        throw "Resolved candidate_only render scope requires RenderFaceMask."
    }
    $RenderArgs += @("--face-mask", $RenderFaceMask)
}
if ($NoPreview) {
    $RenderArgs += "--no-preview"
}
Write-Host ""
Write-Host "Rendering face-id buffers with Blender ray_cast scope: $ResolvedRenderScope"
& $ResolvedBlender @RenderArgs
if ($LASTEXITCODE -ne 0) {
    throw "Blender raycast render failed."
}
if (-not (Test-Path -LiteralPath $RenderManifest)) {
    throw "Blender raycast render did not generate manifest: $RenderManifest"
}

& $Cleaner mock-masks `
    --features $Features `
    --config $Config `
    --render-manifest $RenderManifest `
    --out $OutDir `
    --mask-mode $MaskMode `
    --dilation $Dilation `
    --bbox-padding $BboxPadding `
    --fuse `
    --run-cleaner
if ($LASTEXITCODE -ne 0) {
    throw "Mock mask fusion / cleaner failed."
}

$ReportPath = Join-Path $OutDir "reports\run_report.json"
if (Test-Path -LiteralPath $ReportPath) {
    $report = Get-Content -LiteralPath $ReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $report | Add-Member -NotePropertyName "render_scope" -NotePropertyValue $ResolvedRenderScope -Force
    if ($ProbeReport -and (Test-Path -LiteralPath $ProbeReport)) {
        $probe = Get-Content -LiteralPath $ProbeReport -Raw -Encoding UTF8 | ConvertFrom-Json
        $report | Add-Member -NotePropertyName "visibility_probe" -NotePropertyValue $ProbeReport -Force
        $report | Add-Member -NotePropertyName "recommended_render_scope" -NotePropertyValue $probe.recommended_render_scope -Force
        $report | Add-Member -NotePropertyName "render_scope_confidence" -NotePropertyValue $probe.confidence -Force
        $report | Add-Member -NotePropertyName "render_scope_decision_reason" -NotePropertyValue $probe.decision_reason -Force
        $report | Add-Member -NotePropertyName "render_scope_occlusion_ratio" -NotePropertyValue $probe.occlusion_ratio -Force
        $report | Add-Member -NotePropertyName "render_scope_full_candidate_fraction" -NotePropertyValue $probe.full_candidate_fraction -Force
        $report | Add-Member -NotePropertyName "render_scope_enough_candidate_signal" -NotePropertyValue $probe.enough_candidate_signal -Force
    }
    $report | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $ReportPath -Encoding UTF8
}
if (-not $SkipRebuild) {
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

Show-QualityGate -ReportPath $ReportPath

Write-Host ""
Write-Host "Blender raycast mock run completed: $OutDir"
