$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv_vision")) {
  py -3.11 -m venv .venv_vision
}

.\.venv_vision\Scripts\python.exe -m pip install --upgrade pip
.\.venv_vision\Scripts\python.exe -m pip install -e ".[dev,vision]"

Write-Host "Vision environment ready: $root\.venv_vision"
Write-Host "First hf_grounded_sam run may download model weights."
