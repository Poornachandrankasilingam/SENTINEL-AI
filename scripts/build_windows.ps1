param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== 1. Building React + TypeScript Frontend ==="
Set-Location "$Root\desktop"
& npm.cmd run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }

Write-Host "=== 2. Building Python Backend Sidecar (PyInstaller) ==="
Set-Location $Root
$BinDir = "$Root\desktop\src-tauri\binaries"
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

& "$Root\.venv\Scripts\pyinstaller.exe" `
    --noconfirm `
    --onefile `
    --name "sentinel-backend" `
    --distpath "$BinDir" `
    --workpath "$Root\.build\pyinstaller" `
    --specpath "$Root\.build" `
    --hidden-import "aiosqlite" `
    --hidden-import "uvicorn.logging" `
    --hidden-import "uvicorn.loops.auto" `
    --hidden-import "uvicorn.protocols.http.auto" `
    --hidden-import "uvicorn.protocols.websockets.auto" `
    --hidden-import "uvicorn.lifespan.on" `
    "$Root\backend\sidecar_entry.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller sidecar build failed." }

# Tauri expects target-tripled binary name or adjacent executable in bundle resources
$TargetExe = "$BinDir\sentinel-backend-x86_64-pc-windows-msvc.exe"
Copy-Item "$BinDir\sentinel-backend.exe" $TargetExe -Force
Write-Host "Built sidecar binary at $TargetExe"

if ($SkipInstaller) {
    Write-Host "Skipping Tauri installer step as requested (-SkipInstaller)."
    exit 0
}

Write-Host "=== 3. Checking MSVC Linker & Building Tauri 2 Windows Installer ==="
$env:PATH = "$env:USERPROFILE\.cargo\bin;" + $env:PATH
$vsWhere = "C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vsWhere) -and -not (Get-Command link.exe -ErrorAction SilentlyContinue)) {
    Write-Warning "MSVC C++ Build Tools (link.exe) not found. Install Visual Studio 2022 Build Tools with 'Desktop development with C++' to produce the NSIS/MSI installer."
    exit 2
}

Set-Location "$Root\desktop"
& npm.cmd run tauri build
if ($LASTEXITCODE -ne 0) { throw "Tauri Windows bundle build failed." }
Write-Host "Tauri Windows executable and installer built under desktop/src-tauri/target/release/bundle/."
