$ErrorActionPreference = "Stop"
$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $scriptRoot
Set-Location $projectRoot

$url = "http://127.0.0.1:8000/app/"
$listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue

if ($listener) {
    Write-Host ""
    Write-Host "The project server is already running." -ForegroundColor Green
    Write-Host "Opening $url"
    Start-Process $url
    Write-Host ""
    Write-Host "You can close this window. The existing server will keep running."
    Read-Host "Press Enter to exit"
    exit 0
}

$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Python environment was not found: $python"
}

Write-Host "Starting the project server..." -ForegroundColor Cyan
$server = Start-Process `
    -FilePath $python `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkingDirectory $projectRoot `
    -NoNewWindow `
    -PassThru

Start-Sleep -Seconds 3
Start-Process $url

Write-Host ""
Write-Host "Workbench: $url" -ForegroundColor Green
Write-Host "Swagger:   http://127.0.0.1:8000/docs"
Write-Host ""
Write-Host "Press Enter to stop the server."
Read-Host | Out-Null

if (-not $server.HasExited) {
    Stop-Process -Id $server.Id -Force
}
