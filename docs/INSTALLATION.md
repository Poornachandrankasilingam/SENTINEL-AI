# SENTINEL AI — Installation & Windows Deployment Guide

## Prerequisites

### End-User Desktop Installation (Windows 10 / 11)
- Windows 10 (1903+) or Windows 11 (x64)
- Microsoft Edge WebView2 Runtime (pre-installed on Windows 11 and modern Windows 10)
- No manual Python server startup is required once packaged with the sidecar installer.

### Developer & Build Environment
1. **Python 3.12+** (`winget install Python.Python.3.12`)
2. **Node.js 20+ & npm** (`winget install OpenJS.NodeJS.LTS`)
3. **Rust Toolchain** (`winget install Rustlang.Rustup`, then `rustup default stable`)
4. **Microsoft Visual Studio 2022 Build Tools** (required only for compiling the Rust/Tauri native `.exe`, `.msi`, and NSIS installers):
   - Select the **"Desktop development with C++"** workload (MSVC `link.exe` + Windows 10/11 SDK).

---

## Development Setup

```powershell
# 1. Create and activate local Python virtual environment
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe" install -e sdk/python --no-deps

# 2. Initialize / verify database schema via Alembic
$env:SENTINEL_DATABASE_URL = "sqlite+aiosqlite:///./sentinel.db"
.\.venv\Scripts\alembic.exe upgrade head

# 3. Install desktop UI dependencies
cd desktop
npm.cmd install
npm.cmd run build
```

## Running in Development Mode

```powershell
# Starts authenticated FastAPI sidecar on 127.0.0.1:8765 and React UI on 127.0.0.1:1420
powershell -ExecutionPolicy Bypass -File .\scripts\run_dev.ps1
```

## Packaging for Windows 10/11

```powershell
# Builds frontend dist, compiles sentinel-backend.exe via PyInstaller, and creates Windows MSI/NSIS installer
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

Output locations:
- Sidecar executable: `desktop/src-tauri/binaries/sentinel-backend.exe`
- Desktop executable & installer (when MSVC Build Tools are present):
  - `desktop/src-tauri/target/release/sentinel-ai-desktop.exe`
  - `desktop/src-tauri/target/release/bundle/nsis/SENTINEL AI_0.1.0_x64-setup.exe`
  - `desktop/src-tauri/target/release/bundle/msi/SENTINEL AI_0.1.0_x64_en-US.msi`

## PostgreSQL Migration (Optional Enterprise Backend)

Set `SENTINEL_DATABASE_URL="postgresql+asyncpg://sentinel:<password>@127.0.0.1:5432/sentinel_ai"` (see `docker/docker-compose.yml`), then run `alembic upgrade head`.
