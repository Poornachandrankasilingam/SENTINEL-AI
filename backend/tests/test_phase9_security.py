"""Phase 9 security verification: demo-mode isolation, header hardening, path traversal guards, and RBAC matrix."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.core.config import Settings
from backend.main import create_app


def _make_settings(tmp_path: Path, *, demo_mode: bool) -> Settings:
    db_file = (tmp_path / f"sentinel_p9_{demo_mode}.db").as_posix()
    return Settings(
        environment="test",
        data_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{db_file}",
        ipc_token="phase9-ipc-token-0123456789abcdef",
        require_ipc_token=True,
        jwt_secret_key="phase9-jwt-secret-key-at-least-32-chars",
        master_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        demo_mode=demo_mode,
    )


async def test_demo_seeding_blocked_in_production_and_allowed_when_explicit(tmp_path: Path) -> None:
    """Ensure sample/demo seeding is strictly blocked unless SENTINEL_DEMO_MODE=true."""
    prod_settings = _make_settings(tmp_path / "prod", demo_mode=False)
    prod_app = create_app(settings_override=prod_settings)
    async with prod_app.router.lifespan_context(prod_app):
        async with AsyncClient(transport=ASGITransport(app=prod_app), base_url="http://127.0.0.1:8765") as client:
            ipc = {"X-Sentinel-Token": prod_settings.ipc_token}
            setup = await client.post(
                "/api/v1/auth/setup",
                headers=ipc,
                json={"username": "adminp", "full_name": "Admin Prod", "password": "ProdPassword!2026"},
            )
            headers = {**ipc, "Authorization": f"Bearer {setup.json()['access_token']}"}
            blocked = await client.post("/api/v1/system/demo/seed", headers=headers)
            assert blocked.status_code == 403

    demo_settings = _make_settings(tmp_path / "demo", demo_mode=True)
    demo_app = create_app(settings_override=demo_settings)
    async with demo_app.router.lifespan_context(demo_app):
        async with AsyncClient(transport=ASGITransport(app=demo_app), base_url="http://127.0.0.1:8765") as client:
            ipc = {"X-Sentinel-Token": demo_settings.ipc_token}
            setup = await client.post(
                "/api/v1/auth/setup",
                headers=ipc,
                json={"username": "admind", "full_name": "Admin Demo", "password": "DemoPassword!2026"},
            )
            headers = {**ipc, "Authorization": f"Bearer {setup.json()['access_token']}"}
            seeded = await client.post("/api/v1/system/demo/seed", headers=headers)
            assert seeded.status_code == 200
            assert seeded.json()["is_demo"] is True

            ov = (await client.get("/api/v1/dashboard/overview", headers=headers)).json()
            assert ov["demo_mode"] is True
            assert ov["total_applications"] == 1
            assert ov["detected_threats"] >= 1


async def test_security_headers_and_restore_traversal_guard(tmp_path: Path) -> None:
    """Verify security response headers and backup filename path-traversal rejection."""
    settings = _make_settings(tmp_path / "sec", demo_mode=False)
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8765") as client:
            health = await client.get("/api/v1/health")
            assert health.headers.get("x-content-type-options") == "nosniff"
            assert health.headers.get("x-frame-options") == "DENY"
            assert "no-store" in health.headers.get("cache-control", "")

            ipc = {"X-Sentinel-Token": settings.ipc_token}
            setup = await client.post(
                "/api/v1/auth/setup",
                headers=ipc,
                json={"username": "secadm", "full_name": "Sec Admin", "password": "SecPassword!2026"},
            )
            headers = {**ipc, "Authorization": f"Bearer {setup.json()['access_token']}"}
            traversal = await client.post(
                "/api/v1/system/restore",
                headers=headers,
                json={"filename": "../../evil.db"},
            )
            assert traversal.status_code == 400
            assert traversal.json()["error_code"] == "INVALID_BACKUP_NAME"
