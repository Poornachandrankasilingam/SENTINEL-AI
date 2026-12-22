"""Live verification script for sidecar entrypoint, throughput benchmark, and optional Locust execution."""

from __future__ import annotations

import argparse
import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


async def run_async_load_probe(base_url: str, headers: dict[str, str], app_key: str) -> dict[str, float]:
    """Run 60 telemetry ingestion & dashboard reads with bounded concurrency against live sidecar."""
    start = time.perf_counter()
    sem = asyncio.Semaphore(10)
    async with httpx.AsyncClient(base_url=base_url, timeout=20.0) as client:
        async def _ingest_one(idx: int) -> int:
            async with sem:
                r = await client.post(
                    "/events/ingest",
                    headers={"X-Sentinel-App-Key": app_key},
                    json={
                        "provider": "ollama",
                        "model_name": "llama3.2",
                        "status": "success",
                        "latency_ms": 95.0 + idx,
                        "prompt_tokens": 50,
                        "completion_tokens": 25,
                    },
                )
                return r.status_code

        async def _read_overview() -> int:
            async with sem:
                r = await client.get("/dashboard/overview", headers=headers)
                return r.status_code

        tasks = [_ingest_one(i) for i in range(40)] + [_read_overview() for _ in range(20)]
        statuses = await asyncio.gather(*tasks)

    elapsed = round(time.perf_counter() - start, 3)
    if any(code != 200 for code in statuses):
        raise RuntimeError(f"Load probe saw non-200 status codes: {statuses}")
    return {"requests": float(len(statuses)), "elapsed_s": elapsed, "rps": round(len(statuses) / max(elapsed, 0.001), 2)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["python", "exe"], default="python")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    exe = root / "desktop" / "src-tauri" / "binaries" / "sentinel-backend.exe"
    if args.mode == "exe":
        if not exe.exists():
            raise FileNotFoundError(f"Compiled sidecar executable not found: {exe}")
        cmd_prefix = [str(exe)]
    else:
        cmd_prefix = [sys.executable, str(root / "backend" / "sidecar_entry.py")]

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])

    token = "compiled-sidecar-ipc-token"
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        env.update(
            {
                "SENTINEL_IPC_TOKEN": token,
                "SENTINEL_REQUIRE_IPC_TOKEN": "true",
                "SENTINEL_DATA_DIR": tmp,
                "SENTINEL_MASTER_KEY": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
                "SENTINEL_JWT_SECRET_KEY": "sidecar-exe-jwt-secret-key-at-least-32-chars",
            }
        )

        proc = subprocess.Popen(
            [*cmd_prefix, "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(root),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            base = f"http://127.0.0.1:{port}/api/v1"
            for _ in range(60):
                try:
                    resp = httpx.get(f"{base}/health", timeout=1.0)
                    if resp.status_code == 200:
                        break
                except Exception:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Sidecar did not respond within startup timeout")

            headers = {"X-Sentinel-Token": token}
            reg = httpx.post(
                f"{base}/auth/setup",
                headers=headers,
                json={
                    "username": "exe_admin",
                    "full_name": "Sidecar Admin",
                    "password": "SidecarPassword!2026",
                },
            )
            assert reg.status_code == 200, reg.text
            jwt_tok = reg.json()["access_token"]
            auth_headers = {**headers, "Authorization": f"Bearer {jwt_tok}"}

            # Register an app & connector for concurrent ingestion benchmark
            app_resp = httpx.post(
                f"{base}/applications",
                headers=auth_headers,
                json={"name": "Load Test App", "environment": "local", "app_type": "llm_service"},
            )
            assert app_resp.status_code == 201, app_resp.text
            app_id = app_resp.json()["id"]

            conn_resp = httpx.post(
                f"{base}/applications/{app_id}/connect",
                headers=auth_headers,
                json={"provider": "ollama", "integration_method": "sdk_python", "test_on_connect": False},
            )
            assert conn_resp.status_code == 200, conn_resp.text
            app_key = conn_resp.json()["sdk_ingestion_key"]

            bench = asyncio.run(run_async_load_probe(base, auth_headers, app_key))

            ov = httpx.get(f"{base}/dashboard/overview", headers=auth_headers)
            assert ov.status_code == 200, ov.text
            assert ov.json()["total_monitored_requests"] == 40
            assert len(ov.json()["agent_status_summary"]) == 5

            sd = httpx.post(f"{base}/system/shutdown", headers=headers, timeout=3.0)
            assert sd.status_code == 200, sd.text
            proc.wait(timeout=10)
            print(
                f"SIDECAR_LOAD_OK mode={args.mode} port={port} "
                f"requests={int(bench['requests'])} elapsed_s={bench['elapsed_s']} rps={bench['rps']} "
                f"exe_exists={exe.exists()}"
            )
        finally:
            if proc.poll() is None:
                try:
                    httpx.post(
                        f"http://127.0.0.1:{port}/api/v1/system/shutdown",
                        headers={"X-Sentinel-Token": token},
                        timeout=1.5,
                    )
                    proc.wait(timeout=5)
                except Exception:
                    proc.terminate()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    main()
