# SENTINEL AI — Troubleshooting Guide

## 1. Sidecar Connection Unavailable on Launch
- **Symptom**: Desktop UI displays `Local Sidecar Connection Unavailable`.
- **Checks**:
  1. Click **Retry Backend Connection** in the UI to invoke Tauri's `restart_backend` command.
  2. Inspect local backend logs at `%LOCALAPPDATA%\SENTINEL AI\logs\sentinel-backend.log`.
  3. On Windows systems enforcing **Smart App Control / Windows Defender Application Control (WDAC)**, unsigned PyInstaller sidecar executables (`sentinel-backend.exe`) trigger `WinError 4551`. Sign the release sidecar executable with an Authenticode certificate before commercial distribution, or run using the signed `.venv\Scripts\python.exe` sidecar fallback in local environments.

## 2. `npm.ps1 cannot be loaded because running scripts is disabled`
- Windows PowerShell restricted execution policy blocks `.ps1` shims.
- **Fix**: Always run `npm.cmd` (already used across `scripts/`), or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 3. Tauri Build Error: `linker link.exe not found`
- **Symptom**: `cargo check` or `npm.cmd run tauri build` fails with `error: linker 'link.exe' not found`.
- **Fix**: Install **Visual Studio 2022 Build Tools** with the **Desktop development with C++** workload (MSVC v143 + Windows SDK), then reopen your shell.

## 4. `X-Sentinel-Token` / Authentication Errors (HTTP 401)
- Every local API call (except `GET /api/v1/health` and SDK `X-Sentinel-App-Key` event ingestion) requires the per-launch `X-Sentinel-Token` header provided automatically by Tauri IPC.
- In standalone browser dev mode (`scripts/run_dev.ps1`), ensure `SENTINEL_IPC_TOKEN` matches `VITE_IPC_TOKEN`.

## 5. Offline Local AI Monitoring (Ollama / LM Studio / vLLM)
- Ensure your local model server is bound to `127.0.0.1` (`http://127.0.0.1:11434` for Ollama, `http://127.0.0.1:1234` for LM Studio, `http://127.0.0.1:8000` for vLLM).
- Plain `http://` is permitted only for localhost/loopback addresses; remote integrations require `https://`.

## 6. Database Backup & Recovery
- Hot SQLite backups with SHA-256 verification manifests are stored under `%LOCALAPPDATA%\SENTINEL AI\backups\`.
- Use **Settings → Create Backup** / **Restore** (Administrator role required).
