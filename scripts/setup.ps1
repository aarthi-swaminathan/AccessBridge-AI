# One-time setup on Windows: virtual environment, dependencies, Chromium for automation, Ollama model.
# Usage (from the project folder):  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
param([string]$Model = "qwen2.5:1.5b", [switch]$SkipBrowser)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
# The venv lives in a short path: Playwright's driver fails under long (260+ character) Windows paths.
$Venv = Join-Path $HOME ".accessbridge\venv"
$Py = Join-Path $Venv "Scripts\python.exe"
# Keep Playwright browsers in a normal user folder (the scripts read the same location).
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $HOME ".accessbridge\ms-playwright"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Python 3.10+ is required: https://www.python.org/downloads/" }
if (-not (Test-Path $Py)) { Write-Host "Creating virtual environment at $Venv"; python -m venv $Venv }
& $Py -m pip install --upgrade pip -q
& $Py -m pip install -r (Join-Path $Root "requirements.txt") -q
if (-not $SkipBrowser) { Write-Host "Installing Playwright Chromium (used for automated extension tests and the launcher)"; & $Py -m playwright install chromium }

if (Get-Command ollama -ErrorAction SilentlyContinue) {
  Write-Host "Pulling Ollama model $Model"; ollama pull $Model
} else { Write-Warning "Ollama not found. Install it from https://ollama.com/download and run: ollama pull $Model" }
Write-Host "`nSetup complete. Next: powershell -ExecutionPolicy Bypass -File scripts\start.ps1" -ForegroundColor Green
