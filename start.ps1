# One command to run SalesPulse locally: database, health check, then the dashboard.
#   -CheckOnly  run the checks and stop
#   -Test       also run the test suite
param([switch]$CheckOnly, [switch]$Test)

Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

function Stop-WithMessage($message) { Write-Host "FAILED: $message" -ForegroundColor Red; exit 1 }
function Test-Docker { cmd /c "docker info >nul 2>&1"; return $LASTEXITCODE -eq 0 }

if (-not (Test-Path $py)) { Stop-WithMessage 'No .venv found. Follow the Setup section in README.md.' }
if (-not (Test-Path '.env')) { Stop-WithMessage 'No .env found. Run: python scripts/make_env.py' }

Write-Host "`n== 1. Database" -ForegroundColor Cyan
if (-not (Test-Docker)) {
    $desktop = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $desktop)) { Stop-WithMessage 'Docker is not running and Docker Desktop was not found.' }
    Write-Host 'Starting Docker Desktop (can take a minute)...'
    Start-Process $desktop
    foreach ($i in 1..60) { Start-Sleep 3; if (Test-Docker) { break } }
    if (-not (Test-Docker)) { Stop-WithMessage 'Docker did not start in time.' }
}
docker compose up -d --wait
if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'The database container did not start.' }

Write-Host "`n== 2. Data" -ForegroundColor Cyan
Write-Host 'Dataset: UCI Online Retail II (UK online gift retailer, CC BY 4.0)'
& $py -m salespulse.cli status
if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Could not read the database. See Setup in README.md.' }

Write-Host "`n== 3. Latest week" -ForegroundColor Cyan
& $py -m salespulse.cli summary

if ($Test) {
    Write-Host "`n== 4. Tests" -ForegroundColor Cyan
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Some tests failed.' }
}

if ($CheckOnly) { Write-Host "`nAll checks passed." -ForegroundColor Green; exit 0 }

if (Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue) {
    try { $healthy = (Invoke-WebRequest 'http://127.0.0.1:8501/_stcore/health' -UseBasicParsing -TimeoutSec 5).Content -eq 'ok' }
    catch { $healthy = $false }
    if (-not $healthy) { Stop-WithMessage 'Port 8501 is used by another program. Close it and try again.' }
    Write-Host "`nA dashboard is already running. Opening http://127.0.0.1:8501" -ForegroundColor Green
    Start-Process 'http://127.0.0.1:8501'
    exit 0
}

Write-Host "`nDashboard: http://localhost:8501   (Ctrl+C here to stop)" -ForegroundColor Green
& $py -m streamlit run app/streamlit_app.py --server.port 8501 --server.showEmailPrompt false
