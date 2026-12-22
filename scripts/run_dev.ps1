param(
    [int]$BackendPort = 8765,
    [string]$IpcToken = "dev-local-sentinel-token"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$env:SENTINEL_HOST = "127.0.0.1"
$env:SENTINEL_PORT = "$BackendPort"
$env:SENTINEL_IPC_TOKEN = $IpcToken
$env:SENTINEL_REQUIRE_IPC_TOKEN = "true"
$env:VITE_API_BASE_URL = "http://127.0.0.1:$BackendPort"
$env:VITE_IPC_TOKEN = $IpcToken

Write-Host "Starting SENTINEL AI backend on http://127.0.0.1:$BackendPort..."
$backend = Start-Process -FilePath "$Root\.venv\Scripts\python.exe" -ArgumentList @("-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "$BackendPort") -PassThru -NoNewWindow

try {
    Set-Location "$Root\desktop"
    Write-Host "Starting SENTINEL AI frontend dev server on http://127.0.0.1:1420..."
    & npm.cmd run dev
}
finally {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force
    }
}
