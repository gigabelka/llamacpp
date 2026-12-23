# Runs the calculator's model checks and the CDP viewport/screenshot checks.
# Usage: powershell -ExecutionPolicy Bypass -File basalt\bench\verify-calculator.ps1
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$basalt = Split-Path -Parent $here
$repo = Split-Path -Parent $basalt
$html = Join-Path $basalt "qwen38-flash-next-config-calculator.html"
if (-not (Test-Path $html)) { Write-Error "Missing $html"; exit 1 }
$size = (Get-Item $html).Length
Write-Host ("HTML: {0} ({1:N1} KB)" -f $html, ($size / 1KB))

node (Join-Path $here "verify-calculator.mjs")
if ($LASTEXITCODE -ne 0) { Write-Error "Model checks failed"; exit 1 }

node (Join-Path $here "verify-calculator-cdp.mjs")
if ($LASTEXITCODE -ne 0) { Write-Error "Viewport checks failed"; exit 1 }

node (Join-Path $here "verify-calculator-v2.mjs")
if ($LASTEXITCODE -ne 0) { Write-Error "V2 model checks failed"; exit 1 }

node (Join-Path $here "verify-calculator-v2-cdp.mjs")
if ($LASTEXITCODE -ne 0) { Write-Error "V2 viewport checks failed"; exit 1 }

Write-Host "All calculator checks passed. Screenshots and DOM: $repo\logs\calc-verify"
