# Replay the next data day against the local database. Exits non-zero and logs on failure,
# so Windows Task Scheduler shows the run as failed.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$log = Join-Path $root 'data\daily.log'
docker compose up -d --wait
if ($LASTEXITCODE -ne 0) { Add-Content $log "$(Get-Date -Format s) FAILED: database did not start"; exit 1 }
& "$root\.venv\Scripts\python.exe" -m salespulse.cli run-daily *>> $log
if ($LASTEXITCODE -ne 0) { Add-Content $log "$(Get-Date -Format s) FAILED"; exit 1 }
Add-Content $log "$(Get-Date -Format s) ok"
