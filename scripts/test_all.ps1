# Run every test layer. Mock tests always; live model + real-extension E2E with -Live.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\test_all.ps1 [-Live] [-Model qwen2.5:1.5b]
param([switch]$Live, [string]$Model = "qwen2.5:1.5b")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $HOME ".accessbridge\venv\Scripts\python.exe"
Push-Location $Root
try {
  Write-Host "== 1. Mock-based unit/integration tests (no LLM needed)" -ForegroundColor Cyan
  & $Py -m unittest discover -s tests -t . -v; if ($LASTEXITCODE) { throw "mock tests failed" }
  if ($Live) {
    $env:ACCESSBRIDGE_LIVE = "1"; $env:ACCESSBRIDGE_MODEL = $Model
    Write-Host "== 2. Live Ollama integration tests ($Model)" -ForegroundColor Cyan
    & $Py -m unittest tests.live.test_live_ollama -v; if ($LASTEXITCODE) { throw "live tests failed" }
    Write-Host "== 3. Real Chrome extension end-to-end test" -ForegroundColor Cyan
    & $Py tests\e2e\run_extension_e2e.py --model $Model; if ($LASTEXITCODE) { throw "E2E failed" }
  }
  Write-Host "All requested test layers passed." -ForegroundColor Green
} finally { Pop-Location }
