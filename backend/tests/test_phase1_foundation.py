"""Phase 1 tests: database schema, Alembic migrations, encryption vault, auth/RBAC, IPC, and backup/restore."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect

from backend.core.config import Settings
from backend.database.session import get_db_manager
from backend.main import create_app
from backend.security.crypto import CredentialVault


@pytest.fixture
def phase1_settings(tmp_path: Path) -> Settings:
    """Create isolated per-test Settings using temporary SQLite database and keys."""
    db_file = (tmp_path / "sentinel_test.db").as_posix()
    return Settings(
        environment="test",
        data_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{db_file}",
        ipc_token="test-ipc-secret-token-0123456789",
        require_ipc_token=True,
        jwt_secret_key="test-jwt-secret-key-at-least-32-chars-long",
        master_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    )


@pytest.fixture
async def phase1_client(phase1_settings: Settings):
    """Yield initialized FastAPI app + httpx AsyncClient with explicit lifespan."""
    app = create_app(settings_override=phase1_settings)
    # Manually run lifespan startup/shutdown cleanly around test
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
            yield client, phase1_settings


def test_alembic_upgrade_and_tables_exist(tmp_path: Path) -> None:
    """Verify Alembic migrations create all 15 required tables plus audit_runs."""
    db_file = tmp_path / "alembic_check.db"
    sync_url = f"sqlite:///{db_file.as_posix()}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", sync_url)
    command.upgrade(alembic_cfg, "head")

    from sqlalchemy import create_engine

    engine = create_engine(sync_url)
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    engine.dispose()

    expected_tables = {
        "users",
        "applications",
        "integrations",
        "models",
        "monitoring_events",
        "agents",
        "agent_runs",
        "threats",
        "audit_runs",
        "vulnerabilities",
        "incidents",
        "approvals",
        "security_policies",
        "response_actions",
        "audit_logs",
        "reports",
    }
    missing = expected_tables - table_names
    assert not missing, f"Missing expected tables: {missing}"


def test_credential_vault_round_trip(phase1_settings: Settings) -> None:
    """Verify Fernet encryption protects secrets and round-trips cleanly."""
    from cryptography.fernet import Fernet

    phase1_settings.master_key = Fernet.generate_key().decode("utf-8")
    vault = CredentialVault(phase1_settings)

    secret = "sk-test-sensitive-api-key-9999"
    encrypted = vault.encrypt_str(secret)
    assert encrypted != secret
    assert secret not in encrypted
    assert vault.decrypt_str(encrypted) == secret

    payload = {"api_key": secret, "org": "sentinel-lab"}
    encrypted_json = vault.encrypt_json(payload)
    assert vault.decrypt_json(encrypted_json) == payload


async def test_ipc_token_enforcement(phase1_client) -> None:
    """Ensure protected local API routes reject calls lacking valid X-Sentinel-Token."""
    client, settings = phase1_client

    # Health endpoint remains accessible for Tauri sidecar readiness probes
    health_resp = await client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    # Auth status without IPC token must fail
    no_ipc = await client.get("/api/v1/auth/status")
    assert no_ipc.status_code == 401
    assert no_ipc.json()["error_code"] == "AUTHENTICATION_FAILED"

    # Auth status with valid IPC token succeeds
    with_ipc = await client.get(
        "/api/v1/auth/status",
        headers={"X-Sentinel-Token": settings.ipc_token},
    )
    assert with_ipc.status_code == 200
    assert with_ipc.json()["initialized"] is False


async def test_admin_setup_login_rbac_and_backup_restore(phase1_client) -> None:
    """Verify initial admin setup, login, RBAC enforcement, real dashboard metrics, and backup/restore."""
    client, settings = phase1_client
    ipc_headers = {"X-Sentinel-Token": settings.ipc_token}

    # 1. Setup initial admin
    setup_resp = await client.post(
        "/api/v1/auth/setup",
        headers=ipc_headers,
        json={
            "username": "secadmin",
            "full_name": "Security Administrator",
            "email": "admin@sentinel.local",
            "password": "StrongAdminPassword!2026",
        },
    )
    assert setup_resp.status_code == 200
    admin_data = setup_resp.json()
    admin_token = admin_data["access_token"]
    assert admin_data["user"]["role"] == "admin"

    # 2. Second setup attempt must be blocked with 409 Conflict
    second_setup = await client.post(
        "/api/v1/auth/setup",
        headers=ipc_headers,
        json={
            "username": "attacker",
            "full_name": "Unauthorized",
            "password": "AnotherStrongPassword!2026",
        },
    )
    assert second_setup.status_code == 409

    # 3. Login with wrong password fails, correct password succeeds
    bad_login = await client.post(
        "/api/v1/auth/login",
        headers=ipc_headers,
        json={"username": "secadmin", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    good_login = await client.post(
        "/api/v1/auth/login",
        headers=ipc_headers,
        json={"username": "secadmin", "password": "StrongAdminPassword!2026"},
    )
    assert good_login.status_code == 200
    admin_headers = {**ipc_headers, "Authorization": f"Bearer {admin_token}"}

    # 4. System status & Dashboard overview return real DB state (5 core agents, 0 fake apps/threats)
    status_resp = await client.get("/api/v1/system/status", headers=admin_headers)
    assert status_resp.status_code == 200
    sys_status = status_resp.json()
    assert sys_status["database_connected"] is True
    assert sys_status["encryption_ready"] is True
    assert sys_status["registered_agents"] == 5

    overview_resp = await client.get("/api/v1/dashboard/overview", headers=admin_headers)
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    assert overview["total_applications"] == 0
    assert overview["detected_threats"] == 0
    assert len(overview["agent_status_summary"]) == 5

    # 5. Create viewer user and verify RBAC restricts admin endpoints
    create_viewer = await client.post(
        "/api/v1/auth/users",
        headers=admin_headers,
        json={
            "username": "socviewer",
            "full_name": "SOC Viewer",
            "password": "ViewerPassword!2026",
            "role": "viewer",
        },
    )
    assert create_viewer.status_code == 200

    viewer_login = await client.post(
        "/api/v1/auth/login",
        headers=ipc_headers,
        json={"username": "socviewer", "password": "ViewerPassword!2026"},
    )
    viewer_token = viewer_login.json()["access_token"]
    viewer_headers = {**ipc_headers, "Authorization": f"Bearer {viewer_token}"}

    forbidden_users = await client.get("/api/v1/auth/users", headers=viewer_headers)
    assert forbidden_users.status_code == 403

    forbidden_backup = await client.post(
        "/api/v1/system/backup",
        headers=viewer_headers,
        json={"label": "unauthorized"},
    )
    assert forbidden_backup.status_code == 403

    # 6. Admin backup & restore works cleanly
    backup_resp = await client.post(
        "/api/v1/system/backup",
        headers=admin_headers,
        json={"label": "phase1-test"},
    )
    assert backup_resp.status_code == 200
    manifest = backup_resp.json()
    assert manifest["size_bytes"] > 0
    assert len(manifest["sha256"]) == 64

    list_resp = await client.get("/api/v1/system/backups", headers=admin_headers)
    assert list_resp.status_code == 200
    assert any(b["filename"] == manifest["filename"] for b in list_resp.json())

    restore_resp = await client.post(
        "/api/v1/system/restore",
        headers=admin_headers,
        json={"filename": manifest["filename"]},
    )
    assert restore_resp.status_code == 200
    assert restore_resp.json()["restored_from"] == manifest["filename"]
