"""Phase 5 tests: Authorized security auditing (Agent 03), vulnerability lifecycle, and adapter safety."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.core.config import Settings
from backend.main import create_app


@pytest.fixture
def phase5_settings(tmp_path: Path) -> Settings:
    db_file = (tmp_path / "sentinel_phase5.db").as_posix()
    return Settings(
        environment="test",
        data_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{db_file}",
        ipc_token="phase5-ipc-token-0123456789abcdef",
        require_ipc_token=True,
        jwt_secret_key="phase5-jwt-secret-key-at-least-32-chars",
        master_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    )


@pytest.fixture
async def phase5_client(phase5_settings: Settings):
    app = create_app(settings_override=phase5_settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
            ipc = {"X-Sentinel-Token": phase5_settings.ipc_token}
            setup = await client.post(
                "/api/v1/auth/setup",
                headers=ipc,
                json={
                    "username": "secadmin",
                    "full_name": "Security Admin",
                    "password": "Phase5StrongPassword!2026",
                },
            )
            token = setup.json()["access_token"]
            yield client, {**ipc, "Authorization": f"Bearer {token}"}


async def test_authorized_vs_unauthorized_audit_and_vulnerability_lifecycle(phase5_client) -> None:
    """Verify Agent 03 blocks unauthorized targets and finds posture risks on authorized targets."""
    client, headers = phase5_client

    # 1. Unauthorized app must be rejected with 403
    unauth_app = await client.post(
        "/api/v1/applications",
        headers=headers,
        json={
            "name": "External Unregistered Target",
            "environment": "production",
            "is_authorized_for_audit": False,
        },
    )
    unauth_id = unauth_app.json()["id"]

    rejected = await client.post(
        "/api/v1/audits/start",
        headers=headers,
        json={"application_id": unauth_id, "scan_profile": "standard"},
    )
    assert rejected.status_code == 403

    # 2. Authorized app with raw prompt capture & unconfigured cloud connector yields structured findings
    auth_app = await client.post(
        "/api/v1/applications",
        headers=headers,
        json={
            "name": "Internal Support Bot",
            "environment": "production",
            "risk_tier": "high",
            "store_raw_prompts": True,
            "is_authorized_for_audit": True,
        },
    )
    auth_id = auth_app.json()["id"]

    await client.post(
        f"/api/v1/applications/{auth_id}/connect",
        headers=headers,
        json={
            "provider": "openai",
            "integration_method": "proxy",
            "proxy_authorized": False,
            "test_on_connect": False,
        },
    )

    audit_resp = await client.post(
        "/api/v1/audits/start",
        headers=headers,
        json={"application_id": auth_id, "scan_profile": "standard"},
    )
    assert audit_resp.status_code == 200
    body = audit_resp.json()
    assert body["audit_run"]["status"] == "completed"
    assert len(body["findings"]) >= 3

    rule_ids = {f["rule_id"] for f in body["findings"]}
    assert "AUD-PRIV-001" in rule_ids
    assert "AUD-AUTH-003" in rule_ids
    assert "AUD-PERM-005" in rule_ids

    # 3. Verify vulnerability status update to resolved
    vuln_id = body["findings"][0]["id"]
    resolved = await client.patch(
        f"/api/v1/vulnerabilities/{vuln_id}",
        headers=headers,
        json={"status": "resolved", "remediation_note": "Disabled raw prompt logging."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_at"] is not None

    # 4. Scan history & filtered queries
    audits = (await client.get(f"/api/v1/audits?application_id={auth_id}", headers=headers)).json()
    assert len(audits) == 1
