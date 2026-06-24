param(
    [string]$MeshPly = "",
    [string]$OutRoot = "runs\input_regression",
    [string]$BlenderPath = "",
    [switch]$SkipPytest,
    [switch]$RunMeshPipeline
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

function Resolve-Python {
    param([string]$ProjectRoot)
    $corePython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $corePython) {
        return $corePython
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    throw "Python executable not found."
}

function Write-TextFile {
    param([string]$Path, [string]$Text)
    $parent = Split-Path -Parent $Path
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    Set-Content -LiteralPath $Path -Value $Text -Encoding ASCII
}

function Assert-JsonField {
    param([string]$Path, [string]$Field, [object]$Expected)
    $data = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    $actual = $data.$Field
    if ($actual -ne $Expected) {
        throw "Unexpected $Field in ${Path}: expected '$Expected', got '$actual'"
    }
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $ProjectRoot
try {
    $ResolvedBlender = Resolve-BlenderPath -ExplicitPath $BlenderPath
    $Python = Resolve-Python -ProjectRoot $ProjectRoot
    New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null

    Write-Host "Checking PowerShell syntax..."
    $tokens = $null
    $errs = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile(
        (Resolve-Path .\scripts\run_auto_clean.ps1),
        [ref]$tokens,
        [ref]$errs
    )
    if ($errs -and $errs.Count) {
        $errs | Format-List
        throw "run_auto_clean.ps1 parse failed."
    }

    Write-Host "Checking Python syntax..."
    & $Python -m py_compile `
        scripts\blender_import_ply.py `
        scripts\blender_inspect_output.py `
        scripts\build_acceptance_report.py
    if ($LASTEXITCODE -ne 0) {
        throw "Python syntax check failed."
    }

    if (-not $SkipPytest) {
        Write-Host "Running pytest..."
        & $Python -m pytest -q
        if ($LASTEXITCODE -ne 0) {
            throw "pytest failed."
        }
    }

    $meshSmokeDir = Join-Path $OutRoot "mesh_ply_normalization"
    $meshPlyPath = Join-Path $meshSmokeDir "tiny_mesh.ply"
    Write-TextFile -Path $meshPlyPath -Text @"
ply
format ascii 1.0
element vertex 4
property float x
property float y
property float z
property uchar red
property uchar green
property uchar blue
property uchar alpha
element face 4
property list uchar int vertex_indices
end_header
0 0 0 220 180 40 255
1 0 0 220 180 40 255
0 1 0 220 180 40 255
0 0 1 220 180 40 255
3 0 1 2
3 0 1 3
3 0 2 3
3 1 2 3
"@

    Write-Host "Checking mesh PLY normalization..."
    & $ResolvedBlender --background --python scripts\blender_import_ply.py -- `
        --input $meshPlyPath `
        --out (Join-Path $meshSmokeDir "normalized_input.blend") `
        --object TinyMeshPLY `
        --summary (Join-Path $meshSmokeDir "input_summary.json") `
        --clear-scene 2>&1 | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) {
        throw "Mesh PLY normalization failed."
    }
    Assert-JsonField -Path (Join-Path $meshSmokeDir "input_summary.json") -Field "pipeline_kind" -Expected "mesh"
    Assert-JsonField -Path (Join-Path $meshSmokeDir "input_summary.json") -Field "supported" -Expected $true

    $pointDir = Join-Path $OutRoot "point_only_rejection"
    $pointPlyPath = Join-Path $pointDir "points_only.ply"
    Write-TextFile -Path $pointPlyPath -Text @"
ply
format ascii 1.0
element vertex 3
property float x
property float y
property float z
property uchar red
property uchar green
property uchar blue
property uchar alpha
end_header
0 0 0 255 0 0 255
1 0 0 255 0 0 255
0 1 0 255 0 0 255
"@

    Write-Host "Checking point-only PLY rejection..."
    try {
        & .\scripts\run_auto_clean.ps1 `
            -InputPly $pointPlyPath `
            -OutDir (Join-Path $pointDir "auto_clean") `
            -Backend mock `
            -Views 1 `
            -Resolution 64 `
            -ProbeViews 1 `
            -ProbeResolution 32 `
            -Device cpu `
            -SkipRebuild
        throw "Point-only PLY unexpectedly passed."
    } catch {
        if ($_.Exception.Message -notlike "*Unsupported PLY pipeline_kind 'point_cloud'*") {
            throw
        }
        Write-Host "Point-only PLY rejected as expected."
    }

    if ($RunMeshPipeline) {
        if (-not $MeshPly) {
            throw "-RunMeshPipeline requires -MeshPly."
        }
        if (-not (Test-Path -LiteralPath $MeshPly)) {
            throw "Mesh PLY not found: $MeshPly"
        }
        Write-Host "Running optional mesh PLY auto-clean smoke..."
        & .\scripts\run_auto_clean.ps1 `
            -InputPly $MeshPly `
            -NormalizedObjectName InputRegressionMeshPLY `
            -OutDir (Join-Path $OutRoot "mesh_ply_auto_clean") `
            -Backend mock `
            -Views 1 `
            -Resolution 128 `
            -ProbeViews 1 `
            -ProbeResolution 64 `
            -Device cpu `
            -SkipRebuild
        if ($LASTEXITCODE -ne 0) {
            throw "Mesh PLY auto-clean smoke failed."
        }
    }

    Write-Host "Input regression passed: $OutRoot"
} finally {
    Pop-Location
}
