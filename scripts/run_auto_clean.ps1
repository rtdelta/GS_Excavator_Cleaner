param(
    [string]$InputBlend = "D:\2510wyb\Blender\BlenderProjects\test260618_01\test260618_01.blend",
    [string]$InputPly = "",
    [string]$ObjectName = "MaAnShan_original_noisy_backup",
    [string]$NormalizedObjectName = "ImportedPLY",
    [string]$Config = "configs\balanced.yaml",
    [string]$OutDir = "",
    [string]$BlenderPath = "",
    [string]$Features = "",
    [ValidateSet("auto", "full", "candidate_only")]
    [string]$RenderScope = "auto",
    [string]$Backend = "mock",
    [string[]]$Prompts = @("excavator", "construction excavator", "tracked excavator"),
    [int]$Views = 12,
    [int]$Resolution = 384,
    [int]$ProbeViews = 4,
    [int]$ProbeResolution = 128,
    [double]$ProbeOcclusionThreshold = 0.60,
    [double]$ProbeMinFullCandidateFraction = 0.12,
    [int]$ProbeMinCandidatePixels = 256,
    [string]$Device = "auto",
    [string]$DetectorModel = "IDEA-Research/grounding-dino-tiny",
    [string]$SamModel = "facebook/sam-vit-base",
    [double]$BoxThreshold = 0.30,
    [double]$TextThreshold = 0.25,
    [string]$RetryBoxThresholds = "0.22,0.15",
    [string]$RetryTextThresholds = "0.18,0.12",
    [int]$MaxBoxes = 6,
    [int]$MaxFailedViews = 0,
    [int]$MaxZeroMaskViews = 0,
    [switch]$DisableFallback,
    [int]$FallbackViews = 0,
    [int]$FallbackResolution = 0,
    [double]$FallbackBoxThreshold = 0.22,
    [double]$FallbackTextThreshold = 0.18,
    [string]$FallbackRetryBoxThresholds = "0.18,0.10",
    [string]$FallbackRetryTextThresholds = "0.14,0.08",
    [switch]$ForcePrimaryReject,
    [switch]$SkipAcceptanceReport,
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

function Resolve-Cleaner {
    param([string]$BackendName)

    $visionCleaner = Join-Path $ProjectRoot ".venv_vision\Scripts\gs-cleaner.exe"
    $coreCleaner = Join-Path $ProjectRoot ".venv\Scripts\gs-cleaner.exe"
    $normalized = $BackendName.ToLower().Replace("-", "_")
    if ($normalized -in @("hf_grounded_sam", "grounded_sam", "grounding_sam")) {
        if (Test-Path -LiteralPath $visionCleaner) {
            return $visionCleaner
        }
        throw "Vision backend requires .venv_vision. Run scripts\setup_vision_env.ps1 first."
    }
    if (Test-Path -LiteralPath $coreCleaner) {
        return $coreCleaner
    }
    throw "Missing .venv gs-cleaner executable. Run scripts\setup_core_env.ps1 first."
}

function Resolve-Python {
    $visionPython = Join-Path $ProjectRoot ".venv_vision\Scripts\python.exe"
    $corePython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $visionPython) {
        return $visionPython
    }
    if (Test-Path -LiteralPath $corePython) {
        return $corePython
    }
    throw "Missing Python executable. Run scripts\setup_core_env.ps1 or scripts\setup_vision_env.ps1 first."
}

function Read-JsonIfExists {
    param([string]$Path)

    if (Test-Path -LiteralPath $Path) {
        return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    return $null
}

function Write-AutoReport {
    param(
        [string]$Path,
        [object]$CoarseReport,
        [object]$FinalReport,
        [string]$CoarseDir,
        [string]$FeaturePath,
        [string]$CoarseMaskPath,
        [object[]]$Attempts,
        [object]$SelectedAttempt,
        [object]$InputSummary,
        [string]$StartedAt,
        [string]$FinishedAt
    )

    $finalQuality = $null
    if ($FinalReport -and $FinalReport.quality_gate) {
        $finalQuality = $FinalReport.quality_gate
    }
    $coarseQuality = $null
    if ($CoarseReport -and $CoarseReport.quality_gate) {
        $coarseQuality = $CoarseReport.quality_gate
    }

    $report = [ordered]@{
        schema = "gs_cleaner.auto_clean_report.v1"
        started_at = $StartedAt
        finished_at = $FinishedAt
        input_blend = $InputBlend
        object_name = $ObjectName
        input = if ($InputSummary) {
            $InputSummary
        } else {
            [ordered]@{
                source_type = "blend"
                source_path = $InputBlend
                normalized_blend = $InputBlend
                object_name = $ObjectName
                pipeline_kind = "mesh"
                supported = $true
            }
        }
        config = $Config
        backend = $Backend
        render_scope = $RenderScope
        views = $Views
        resolution = $Resolution
        out_dir = $OutDir
        final_output_blend = if ($FinalReport) { $FinalReport.output_blend } else { $null }
        final_best_mask = if ($FinalReport) { $FinalReport.best_mask } else { $null }
        accepted = if ($finalQuality) { [bool]$finalQuality.accepted } else { $false }
        output_blend_exists = if ($FinalReport -and $FinalReport.output_blend) { Test-Path -LiteralPath $FinalReport.output_blend } else { $false }
        max_failed_views = $MaxFailedViews
        max_zero_mask_views = $MaxZeroMaskViews
        disable_fallback = [bool]$DisableFallback
        force_primary_reject = [bool]$ForcePrimaryReject
        attempt_count = if ($Attempts) { $Attempts.Count } else { 0 }
        selected_attempt = if ($SelectedAttempt) { $SelectedAttempt.name } else { $null }
        selected_attempt_status = if ($SelectedAttempt) { $SelectedAttempt.status } else { $null }
        attempts = $Attempts
        stages = [ordered]@{
            coarse = [ordered]@{
                dir = $CoarseDir
                report = Join-Path $CoarseDir "reports\run_report.json"
                features = $FeaturePath
                best_mask = $CoarseMaskPath
                quality_gate = $coarseQuality
            }
            final = [ordered]@{
                dir = $OutDir
                report = Join-Path $OutDir "reports\run_report.json"
                output_summary = if ($FinalReport) { $FinalReport.output_summary } else { $null }
                render_scope = if ($FinalReport) { $FinalReport.render_scope } else { $null }
                recommended_render_scope = if ($FinalReport) { $FinalReport.recommended_render_scope } else { $null }
                render_scope_confidence = if ($FinalReport) { $FinalReport.render_scope_confidence } else { $null }
                render_scope_decision_reason = if ($FinalReport) { $FinalReport.render_scope_decision_reason } else { $null }
                render_scope_occlusion_ratio = if ($FinalReport) { $FinalReport.render_scope_occlusion_ratio } else { $null }
                render_scope_full_candidate_fraction = if ($FinalReport) { $FinalReport.render_scope_full_candidate_fraction } else { $null }
                render_scope_enough_candidate_signal = if ($FinalReport) { $FinalReport.render_scope_enough_candidate_signal } else { $null }
                visibility_probe = if ($FinalReport) { $FinalReport.visibility_probe } else { $null }
                face_prob = if ($FinalReport) { $FinalReport.face_prob } else { $null }
                mask_manifest = if ($FinalReport) { $FinalReport.mask_manifest } else { $null }
                quality_gate = $finalQuality
            }
        }
    }

    $parent = Split-Path -Parent $Path
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    $report | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $Path -Encoding UTF8
}

function Show-QualityGate {
    param([object]$Report, [string]$Label)

    if (-not $Report -or -not $Report.quality_gate) {
        return
    }
    $q = $Report.quality_gate
    Write-Host ""
    Write-Host "$Label quality gate"
    Write-Host "  accepted: $($q.accepted)"
    Write-Host "  warnings: $($q.warnings -join '; ')"
    Write-Host "  selected_faces: $($q.selected_faces)"
    Write-Host "  selected_ratio: $([math]::Round([double]$q.selected_ratio, 6))"
    Write-Host "  main_component_ratio: $([math]::Round([double]$q.main_component_ratio, 6))"
}

function Invoke-AcceptanceReport {
    param([string]$RunDir)

    if ($SkipAcceptanceReport) {
        return $null
    }
    $acceptanceScript = Join-Path $ProjectRoot "scripts\build_acceptance_report.py"
    if (-not (Test-Path -LiteralPath $acceptanceScript)) {
        Write-Warning "Acceptance report script not found: $acceptanceScript"
        return $null
    }
    try {
        $python = Resolve-Python
        Write-Host ""
        Write-Host "Building acceptance report..."
        & $python $acceptanceScript --run-dir $RunDir | ForEach-Object { Write-Host $_ }
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Acceptance report failed with exit code $LASTEXITCODE"
        }
    } catch {
        Write-Warning "Acceptance report failed: $($_.Exception.Message)"
    }
    $path = Join-Path $RunDir "reports\acceptance_summary.json"
    if (Test-Path -LiteralPath $path) {
        return $path
    }
    return $null
}

function Invoke-PlyNormalization {
    param(
        [string]$PlyPath,
        [string]$TargetObjectName,
        [string]$InputDir,
        [string]$BlenderExecutable
    )

    $importScript = Join-Path $ProjectRoot "scripts\blender_import_ply.py"
    if (-not (Test-Path -LiteralPath $importScript)) {
        throw "PLY import script not found: $importScript"
    }
    if (-not (Test-Path -LiteralPath $PlyPath)) {
        throw "Input PLY file not found: $PlyPath"
    }
    New-Item -ItemType Directory -Force -Path $InputDir | Out-Null
    $normalizedBlend = Join-Path $InputDir "normalized_input.blend"
    $inputSummary = Join-Path $InputDir "input_summary.json"

    Write-Host "Normalizing PLY input..."
    & $BlenderExecutable --background --python $importScript -- `
        --input $PlyPath `
        --out $normalizedBlend `
        --object $TargetObjectName `
        --summary $inputSummary `
        --clear-scene 2>&1 | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $inputSummary)) {
        throw "PLY normalization failed."
    }

    $summary = Read-JsonIfExists -Path $inputSummary
    if (-not $summary) {
        throw "PLY normalization summary was not generated: $inputSummary"
    }
    if ($summary.pipeline_kind -ne "mesh") {
        throw "Unsupported PLY pipeline_kind '$($summary.pipeline_kind)': $($summary.unsupported_reason)"
    }
    if (-not (Test-Path -LiteralPath $normalizedBlend)) {
        throw "Normalized blend was not generated: $normalizedBlend"
    }

    return $summary
}

function Invoke-OutputInspection {
    param(
        [object]$Report,
        [string]$RunDir,
        [string]$BlenderExecutable
    )

    if (-not $Report -or -not $Report.output_blend) {
        return $null
    }
    if (-not (Test-Path -LiteralPath $Report.output_blend)) {
        throw "Output blend was requested but does not exist: $($Report.output_blend)"
    }
    $inspectScript = Join-Path $ProjectRoot "scripts\blender_inspect_output.py"
    if (-not (Test-Path -LiteralPath $inspectScript)) {
        throw "Output inspection script not found: $inspectScript"
    }

    $summaryPath = Join-Path $RunDir "reports\output_summary.json"
    $expectedMask = if ($Report.best_mask) { $Report.best_mask } else { Join-Path $RunDir "masks\best_mask.npz" }
    Write-Host ""
    Write-Host "Inspecting rebuilt output blend..."
    & $BlenderExecutable --background $Report.output_blend --python $inspectScript -- `
        --expected-mask $expectedMask `
        --out $summaryPath 2>&1 | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $summaryPath)) {
        throw "Output blend inspection failed."
    }

    return Read-JsonIfExists -Path $summaryPath
}

function Test-FinalAccepted {
    param([object]$Report)

    if (-not $Report -or -not $Report.quality_gate) {
        return $false
    }
    if (-not [bool]$Report.quality_gate.accepted) {
        return $false
    }
    if ($null -ne $Report.failed_views -and [int]$Report.failed_views -gt $MaxFailedViews) {
        return $false
    }
    if ($null -ne $Report.zero_mask_views -and [int]$Report.zero_mask_views -gt $MaxZeroMaskViews) {
        return $false
    }
    if (-not $SkipRebuild) {
        if (-not $Report.output_blend) {
            return $false
        }
        if (-not (Test-Path -LiteralPath $Report.output_blend)) {
            return $false
        }
    }
    return $true
}

function New-AttemptSummary {
    param(
        [string]$Name,
        [string]$AttemptRenderScope,
        [int]$AttemptViews,
        [int]$AttemptResolution,
        [double]$AttemptBoxThreshold,
        [double]$AttemptTextThreshold,
        [string]$AttemptRetryBoxThresholds,
        [string]$AttemptRetryTextThresholds,
        [string]$AttemptSamModel,
        [object]$Report,
        [string]$ReportSnapshot,
        [string]$ErrorMessage
    )

    $accepted = Test-FinalAccepted -Report $Report
    return [ordered]@{
        name = $Name
        status = if ($ErrorMessage) { "error" } elseif ($accepted) { "accepted" } else { "rejected" }
        accepted = [bool]$accepted
        error = $ErrorMessage
        report = $ReportSnapshot
        render_scope_requested = $AttemptRenderScope
        render_scope_resolved = if ($Report) { $Report.render_scope } else { $null }
        recommended_render_scope = if ($Report) { $Report.recommended_render_scope } else { $null }
        render_scope_confidence = if ($Report) { $Report.render_scope_confidence } else { $null }
        render_scope_decision_reason = if ($Report) { $Report.render_scope_decision_reason } else { $null }
        views = $AttemptViews
        resolution = $AttemptResolution
        box_threshold = $AttemptBoxThreshold
        text_threshold = $AttemptTextThreshold
        retry_box_thresholds = $AttemptRetryBoxThresholds
        retry_text_thresholds = $AttemptRetryTextThresholds
        sam_model = $AttemptSamModel
        selected_faces = if ($Report -and $Report.quality_gate) { $Report.quality_gate.selected_faces } else { $null }
        selected_ratio = if ($Report -and $Report.quality_gate) { $Report.quality_gate.selected_ratio } else { $null }
        main_component_ratio = if ($Report -and $Report.quality_gate) { $Report.quality_gate.main_component_ratio } else { $null }
        failed_views = if ($Report) { $Report.failed_views } else { $null }
        zero_mask_views = if ($Report) { $Report.zero_mask_views } else { $null }
        output_blend = if ($Report) { $Report.output_blend } else { $null }
        forced_reject = $false
        forced_reject_reason = ""
    }
}

function Set-AttemptForcedRejected {
    param(
        [object]$Attempt,
        [string]$Reason
    )

    $Attempt["accepted"] = $false
    $Attempt["status"] = "forced_rejected"
    $Attempt["forced_reject"] = $true
    $Attempt["forced_reject_reason"] = $Reason
    return $Attempt
}

function Invoke-FinalAttempt {
    param(
        [string]$Name,
        [string]$AttemptRenderScope,
        [int]$AttemptViews,
        [int]$AttemptResolution,
        [double]$AttemptBoxThreshold,
        [double]$AttemptTextThreshold,
        [string]$AttemptRetryBoxThresholds,
        [string]$AttemptRetryTextThresholds,
        [string]$AttemptSamModel = $SamModel
    )

    Write-Host ""
    Write-Host "Final attempt: $Name"
    Write-Host "  render_scope: $AttemptRenderScope"
    Write-Host "  views/resolution: $AttemptViews / $AttemptResolution"
    Write-Host "  box/text thresholds: $AttemptBoxThreshold / $AttemptTextThreshold"
    Write-Host "  sam_model: $AttemptSamModel"

    if (Test-Path -LiteralPath $FinalReportPath) {
        Remove-Item -LiteralPath $FinalReportPath -Force
    }

    $segmentParams = @{
        InputBlend = $InputBlend
        ObjectName = $ObjectName
        Config = $Config
        OutDir = $OutDir
        BlenderPath = $ResolvedBlender
        Features = $Features
        RenderFaceMask = $CoarseMask
        RenderScope = $AttemptRenderScope
        ProbeViews = $ProbeViews
        ProbeResolution = $ProbeResolution
        ProbeOcclusionThreshold = $ProbeOcclusionThreshold
        ProbeMinFullCandidateFraction = $ProbeMinFullCandidateFraction
        ProbeMinCandidatePixels = $ProbeMinCandidatePixels
        Backend = $Backend
        Prompts = $Prompts
        Views = $AttemptViews
        Resolution = $AttemptResolution
        Device = $Device
        DetectorModel = $DetectorModel
        SamModel = $AttemptSamModel
        BoxThreshold = $AttemptBoxThreshold
        TextThreshold = $AttemptTextThreshold
        RetryBoxThresholds = $AttemptRetryBoxThresholds
        RetryTextThresholds = $AttemptRetryTextThresholds
        MaxBoxes = $MaxBoxes
    }
    if ($SkipRebuild) {
        $segmentParams["SkipRebuild"] = $true
    }

    $errorMessage = ""
    try {
        & $SegmentScript @segmentParams | ForEach-Object {
            $line = $_
            Write-Host $line
        }
        if ($LASTEXITCODE -ne 0) {
            $errorMessage = "Final stage exited with code $LASTEXITCODE"
        }
    } catch {
        $errorMessage = $_.Exception.Message
    }

    $report = Read-JsonIfExists -Path $FinalReportPath
    $snapshot = Join-Path $OutDir "reports\$($Name)_run_report.json"
    if ($report -and (Test-Path -LiteralPath $FinalReportPath)) {
        Copy-Item -LiteralPath $FinalReportPath -Destination $snapshot -Force
    } else {
        $snapshot = $null
    }

    return New-AttemptSummary `
        -Name $Name `
        -AttemptRenderScope $AttemptRenderScope `
        -AttemptViews $AttemptViews `
        -AttemptResolution $AttemptResolution `
        -AttemptBoxThreshold $AttemptBoxThreshold `
        -AttemptTextThreshold $AttemptTextThreshold `
        -AttemptRetryBoxThresholds $AttemptRetryBoxThresholds `
        -AttemptRetryTextThresholds $AttemptRetryTextThresholds `
        -AttemptSamModel $AttemptSamModel `
        -Report $report `
        -ReportSnapshot $snapshot `
        -ErrorMessage $errorMessage
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

if (-not (Test-Path -LiteralPath $Config)) {
    throw "Config file not found: $Config"
}

if (-not $OutDir) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutDir = "runs\auto_clean_$stamp"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$ResolvedBlender = Resolve-BlenderPath -ExplicitPath $BlenderPath
$InputSummary = $null
if ($InputPly) {
    $InputDir = Join-Path $OutDir "input"
    $InputSummary = Invoke-PlyNormalization `
        -PlyPath $InputPly `
        -TargetObjectName $NormalizedObjectName `
        -InputDir $InputDir `
        -BlenderExecutable $ResolvedBlender
    $InputBlend = $InputSummary.normalized_blend
    $ObjectName = $InputSummary.object_name
} else {
    if (-not (Test-Path -LiteralPath $InputBlend)) {
        throw "Input blend file not found: $InputBlend"
    }
    $InputSummary = [ordered]@{
        source_type = "blend"
        source_path = $InputBlend
        normalized_blend = $InputBlend
        object_name = $ObjectName
        pipeline_kind = "mesh"
        supported = $true
    }
}

$CoreCleaner = Join-Path $ProjectRoot ".venv\Scripts\gs-cleaner.exe"
if (-not (Test-Path -LiteralPath $CoreCleaner)) {
    throw "Missing .venv gs-cleaner executable. Run scripts\setup_core_env.ps1 first."
}
$StageCleaner = Resolve-Cleaner -BackendName $Backend
$SegmentScript = Join-Path $ProjectRoot "scripts\run_blender_segment_views.ps1"
if (-not (Test-Path -LiteralPath $SegmentScript)) {
    throw "Segment script not found: $SegmentScript"
}

$StartedAt = (Get-Date).ToString("o")
$CoarseDir = Join-Path $OutDir "coarse"
$CoarseReportPath = Join-Path $CoarseDir "reports\run_report.json"
$FinalReportPath = Join-Path $OutDir "reports\run_report.json"
$AutoReportPath = Join-Path $OutDir "reports\auto_clean_report.json"
New-Item -ItemType Directory -Force -Path $CoarseDir | Out-Null

if (-not $Features) {
    $Features = Join-Path $CoarseDir "mesh_features.npz"
    Write-Host "Exporting mesh features for coarse stage..."
    & $ResolvedBlender --background $InputBlend --python "scripts\blender_export.py" -- --object $ObjectName --out $Features
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Features)) {
        throw "Blender feature export failed."
    }
} elseif (-not (Test-Path -LiteralPath $Features)) {
    throw "Feature file not found: $Features"
}

Write-Host ""
Write-Host "Running coarse rule/color/voxel candidate extraction..."
& $CoreCleaner run-features `
    --features $Features `
    --config $Config `
    --out $CoarseDir
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $CoarseReportPath)) {
    throw "Coarse candidate extraction failed."
}

$CoarseReport = Read-JsonIfExists -Path $CoarseReportPath
$CoarseMask = Join-Path $CoarseDir "masks\best_mask.npz"
if (-not (Test-Path -LiteralPath $CoarseMask)) {
    throw "Coarse best mask was not generated: $CoarseMask"
}
Show-QualityGate -Report $CoarseReport -Label "Coarse"

Write-Host ""
Write-Host "Running render-scope probe, multi-view segmentation, fusion, and final cleanup..."
$Attempts = @()
$primary = Invoke-FinalAttempt `
    -Name "attempt_01_primary" `
    -AttemptRenderScope $RenderScope `
    -AttemptViews $Views `
    -AttemptResolution $Resolution `
    -AttemptBoxThreshold $BoxThreshold `
    -AttemptTextThreshold $TextThreshold `
    -AttemptRetryBoxThresholds $RetryBoxThresholds `
    -AttemptRetryTextThresholds $RetryTextThresholds
$Attempts += $primary
if ($ForcePrimaryReject -and [bool]$primary.accepted) {
    Write-Host "ForcePrimaryReject enabled: marking attempt_01_primary as forced_rejected."
    $primary = Set-AttemptForcedRejected -Attempt $primary -Reason "ForcePrimaryReject"
    $Attempts[$Attempts.Count - 1] = $primary
}

$selectedAttempt = $primary
if (-not [bool]$selectedAttempt.accepted -and -not $DisableFallback) {
    if ($RenderScope -ne "candidate_only") {
        $fallbackScope = Invoke-FinalAttempt `
            -Name "attempt_02_candidate_only" `
            -AttemptRenderScope "candidate_only" `
            -AttemptViews $Views `
            -AttemptResolution $Resolution `
            -AttemptBoxThreshold $BoxThreshold `
            -AttemptTextThreshold $TextThreshold `
            -AttemptRetryBoxThresholds $RetryBoxThresholds `
            -AttemptRetryTextThresholds $RetryTextThresholds
        $Attempts += $fallbackScope
        if ([bool]$fallbackScope.accepted) {
            $selectedAttempt = $fallbackScope
        }
    }
}

if (-not [bool]$selectedAttempt.accepted -and -not $DisableFallback) {
    $normalizedBackend = $Backend.ToLower().Replace("-", "_")
    if ($normalizedBackend -in @("hf_grounded_sam", "grounded_sam", "grounding_sam")) {
        $expandedViews = $FallbackViews
        if ($expandedViews -le 0) {
            $expandedViews = [Math]::Max($Views, [Math]::Min($Views * 2, $Views + 4))
        }
        $expandedResolution = $FallbackResolution
        if ($expandedResolution -le 0) {
            $expandedResolution = $Resolution
        }
        $fallbackVision = Invoke-FinalAttempt `
            -Name "attempt_03_low_thresholds" `
            -AttemptRenderScope "candidate_only" `
            -AttemptViews $expandedViews `
            -AttemptResolution $expandedResolution `
            -AttemptBoxThreshold $FallbackBoxThreshold `
            -AttemptTextThreshold $FallbackTextThreshold `
            -AttemptRetryBoxThresholds $FallbackRetryBoxThresholds `
            -AttemptRetryTextThresholds $FallbackRetryTextThresholds
        $Attempts += $fallbackVision
        if ([bool]$fallbackVision.accepted) {
            $selectedAttempt = $fallbackVision
        }
    }
}

if (-not [bool]$selectedAttempt.accepted -and -not $DisableFallback) {
    $normalizedBackend = $Backend.ToLower().Replace("-", "_")
    $normalizedSam = $SamModel.ToLower().Replace("-", "_")
    if (
        $normalizedBackend -in @("hf_grounded_sam", "grounded_sam", "grounding_sam") -and
        $normalizedSam -notin @("none", "box", "box_mask", "disabled")
    ) {
        $boxMaskViews = $FallbackViews
        if ($boxMaskViews -le 0) {
            $boxMaskViews = [Math]::Max($Views, [Math]::Min($Views * 2, $Views + 4))
        }
        $boxMaskResolution = $FallbackResolution
        if ($boxMaskResolution -le 0) {
            $boxMaskResolution = $Resolution
        }
        $fallbackBoxMask = Invoke-FinalAttempt `
            -Name "attempt_04_box_mask" `
            -AttemptRenderScope "candidate_only" `
            -AttemptViews $boxMaskViews `
            -AttemptResolution $boxMaskResolution `
            -AttemptBoxThreshold $FallbackBoxThreshold `
            -AttemptTextThreshold $FallbackTextThreshold `
            -AttemptRetryBoxThresholds $FallbackRetryBoxThresholds `
            -AttemptRetryTextThresholds $FallbackRetryTextThresholds `
            -AttemptSamModel "none"
        $Attempts += $fallbackBoxMask
        if ([bool]$fallbackBoxMask.accepted) {
            $selectedAttempt = $fallbackBoxMask
        }
    }
}

$FinalReport = Read-JsonIfExists -Path $FinalReportPath
$OutputSummary = Invoke-OutputInspection -Report $FinalReport -RunDir $OutDir -BlenderExecutable $ResolvedBlender
if ($OutputSummary -and $FinalReport) {
    $OutputSummaryPath = Join-Path $OutDir "reports\output_summary.json"
    $FinalReport | Add-Member -NotePropertyName "output_summary" -NotePropertyValue $OutputSummaryPath -Force
    $FinalReport | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $FinalReportPath -Encoding UTF8
}
$FinishedAt = (Get-Date).ToString("o")
Write-AutoReport `
    -Path $AutoReportPath `
    -CoarseReport $CoarseReport `
    -FinalReport $FinalReport `
    -CoarseDir $CoarseDir `
    -FeaturePath $Features `
    -CoarseMaskPath $CoarseMask `
    -Attempts $Attempts `
    -SelectedAttempt $selectedAttempt `
    -InputSummary $InputSummary `
    -StartedAt $StartedAt `
    -FinishedAt $FinishedAt

$AcceptanceReportPath = Invoke-AcceptanceReport -RunDir $OutDir

Show-QualityGate -Report $FinalReport -Label "Final"

if (-not [bool]$selectedAttempt.accepted) {
    throw "Auto clean final quality gate failed. See $AutoReportPath"
}

Write-Host ""
Write-Host "Auto clean completed: $OutDir"
Write-Host "  coarse_mask: $CoarseMask"
Write-Host "  final_report: $FinalReportPath"
Write-Host "  auto_report: $AutoReportPath"
if ($AcceptanceReportPath) {
    Write-Host "  acceptance_report: $AcceptanceReportPath"
}
if ($FinalReport -and $FinalReport.output_blend) {
    Write-Host "  output_blend: $($FinalReport.output_blend)"
}
