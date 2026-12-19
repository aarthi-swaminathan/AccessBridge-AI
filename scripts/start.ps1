# Start AccessBridge: backend + (optionally) a Chromium window with the extension already loaded.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\start.ps1 [-Model qwen2.5:1.5b] [-NoBrowser]
param([string]$Model = "qwen2.5:1.5b", [switch]$NoBrowser)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $HOME ".accessbridge\venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "Run scripts\setup.ps1 first." }
try { Invoke-RestMethod http://127.0.0.1:11434/api/tags -TimeoutSec 3 | Out-Null } catch { Write-Warning "Ollama is not responding on 127.0.0.1:11434. Start the Ollama app first." }

$env:ACCESSBRIDGE_MODEL = $Model
$backend = Start-Process -FilePath $Py -ArgumentList "-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765" -WorkingDirectory $Root -PassThru -NoNewWindow
for ($i = 0; $i -lt 40; $i++) { try { Invoke-RestMethod http://127.0.0.1:8765/ping -TimeoutSec 1 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } }
$TokenFile = Join-Path $HOME ".accessbridge\token"
Write-Host "`nBackend running (PID $($backend.Id)) at http://127.0.0.1:8765  · model $Model" -ForegroundColor Green
Write-Host "Token file: $TokenFile (paste its content into the side panel; do not share it)"

if (-not $NoBrowser) {
  # Branded Google Chrome 137+ ignores --load-extension, so the launcher uses Playwright's Chromium.
  # In your everyday Chrome, load the extension once via chrome://extensions > Developer mode > Load unpacked > extension folder.
  & $Py (Join-Path $Root "scripts\launch_browser.py")
}
Write-Host "Press Ctrl+C to stop the backend."
Wait-Process -Id $backend.Id
