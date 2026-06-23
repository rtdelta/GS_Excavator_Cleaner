$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
  py -3.11 -m venv .venv
}

.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,geometry,gpu]"

Write-Host "GPU-capable base environment ready."
Write-Host "Install model-specific repositories and weights separately if GroundingDINO/SAM2 are not available on pip for your platform."

