"""Phase 2 tests: application registration, cloud/local connectors, SDK event ingestion, and authorized proxy."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend.core.config import Settings
from backend.database.session import get_db_manager
from backend.integrations.connectors import get_connector
from backend.main import create_app
from backend.models.entities import Integration, MonitoringEvent
from sdk.python.sentinel_ai_sdk import SentinelClient, SentinelEvent


@pytest.fixture
def phase2_settings(tmp_path: Path) -> Settings:
    db_file = (tmp_path / "sentinel_phase2.db").as_posix()
    return Settings(
        environment="test",
        data_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{db_file}",
        ipc_token="phase2-ipc-token-0123456789abcdef",
        require_ipc_token=True,
        jwt_secret_key="phase2-jwt-secret-key-at-least-32-chars",
        master_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    )


@pytest.fixture
async def phase2_client(phase2_settings: Settings):
    app = create_app(settings_override=phase2_settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
            ipc = {"X-Sentinel-Token": phase2_settings.ipc_token}
            setup = await client.post(
                "/api/v1/auth/setup",
                headers=ipc,
                json={
                    "username": "secadmin",
                    "full_name": "Security Admin",
                    "password": "Phase2StrongPassword!2026",
                },
            )
            assert setup.status_code == 200
            token = setup.json()["access_token"]
            yield client, {**ipc, "Authorization": f"Bearer {token}"}, app


async def test_cloud_and_local_connector_probes_and_ssrf_protection() -> None:
    """Verify cloud (OpenAI/Gemini) and local (Ollama) connector checks and SSRF metadata blocking."""
    async def mock_transport_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            assert request.headers.get("authorization") == "Bearer sk-mock-openai"
            return httpx.Response(200, json={"data": [{"id": "gpt-4o-mini"}, {"id": "gpt-4.1"}]})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_transport_handler)) as mock_http:
        openai_res = await get_connector("openai").test_connection(
            "https://api.openai.com",
            {"api_key": "sk-mock-openai"},
            {},
            http_client=mock_http,
        )
        assert openai_res.reachable is True
        assert "gpt-4o-mini" in openai_res.discovered_models

        ollama_res = await get_connector("ollama").test_connection(
            "http://127.0.0.1:11434",
            {},
            {},
            http_client=mock_http,
        )
        assert ollama_res.reachable is True
        assert "llama3.2:latest" in ollama_res.discovered_models

    # SSRF guard blocks cloud metadata endpoints
    with pytest.raises(Exception):
        get_connector("custom").resolve_endpoint("http://169.254.169.254/latest/meta-data")


async def test_application_lifecycle_integration_and_sdk_ingestion(phase2_client) -> None:
    """Verify app CRUD, integration connect/disable/enable/key-rotation, privacy redaction, and Python SDK ingestion."""
    client, headers, _ = phase2_client

    # 1. Register AI application
    create_app_resp = await client.post(
        "/api/v1/applications",
        headers=headers,
        json={
            "name": "Enterprise Support Copilot",
            "environment": "local",
            "app_type": "rag_pipeline",
            "risk_tier": "high",
            "store_raw_prompts": False,
            "is_authorized_for_audit": True,
        },
    )
    assert create_app_resp.status_code == 201
    app_data = create_app_resp.json()
    app_id = app_data["id"]

    # 2. Connect Ollama local integration + cloud OpenAI integration (without probing live internet)
    conn_resp = await client.post(
        f"/api/v1/applications/{app_id}/connect",
        headers=headers,
        json={
            "provider": "ollama",
            "integration_method": "sdk_python",
            "endpoint_url": "http://127.0.0.1:11434",
            "default_model": "llama3.2",
            "test_on_connect": False,
        },
    )
    assert conn_resp.status_code == 200
    conn_body = conn_resp.json()
    integration_id = conn_body["integration"]["id"]
    sdk_key = conn_body["sdk_ingestion_key"]
    assert sdk_key.startswith("sai_live_")

    cloud_conn = await client.post(
        f"/api/v1/applications/{app_id}/connect",
        headers=headers,
        json={
            "provider": "openai",
            "integration_method": "proxy",
            "api_key": "sk-secret-value-never-exposed-123456",
            "default_model": "gpt-4o-mini",
            "proxy_authorized": False,
            "test_on_connect": False,
        },
    )
    assert cloud_conn.status_code == 200
    cloud_id = cloud_conn.json()["integration"]["id"]
    assert "sk-secret-value" not in cloud_conn.text
    assert cloud_conn.json()["integration"]["has_credentials"] is True

    # 3. Verify encrypted storage in DB (never plaintext)
    async with get_db_manager().session_factory() as session:
        row = (await session.execute(select(Integration).where(Integration.id == cloud_id))).scalar_one()
        assert row.encrypted_credentials is not None
        assert "sk-secret-value" not in row.encrypted_credentials

    # 4. Ingest event via Python SDK key (without user JWT!) and verify PII/prompt redaction
    ingest_resp = await client.post(
        "/api/v1/events/ingest",
        headers={"X-Sentinel-App-Key": sdk_key},
        json={
            "provider": "ollama",
            "model_name": "llama3.2",
            "status": "success",
            "latency_ms": 185.4,
            "prompt_tokens": 90,
            "completion_tokens": 35,
            "prompt_text": "Customer user@example.com passed token sk-testsecretkey99999999",
        },
    )
    assert ingest_resp.status_code == 200
    ingest_data = ingest_resp.json()
    assert ingest_data["ingested_count"] == 1
    assert ingest_data["application_id"] == app_id

    # Verify stored event has redacted preview and no encrypted raw prompt when store_raw_prompts=False
    event_detail = await client.get(f"/api/v1/events/{ingest_data['event_ids'][0]}", headers=headers)
    assert event_detail.status_code == 200
    ev = event_detail.json()
    assert ev["total_tokens"] == 125
    assert "user@example.com" not in (ev["sanitized_preview"] or "")
    assert "sk-testsecretkey" not in (ev["sanitized_preview"] or "")

    async with get_db_manager().session_factory() as session:
        ev_row = (await session.execute(select(MonitoringEvent).where(MonitoringEvent.id == ev["id"]))).scalar_one()
        assert ev_row.encrypted_payload is None

    # 5. Unauthorized proxy call must be rejected with 403
    unauth_proxy = await client.post(
        f"/api/v1/proxy/{cloud_id}/invoke",
        headers=headers,
        json={"model_name": "gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert unauth_proxy.status_code == 403

    # 6. Disabling integration blocks SDK ingestion; rotating key invalidates old key
    disable_resp = await client.post(f"/api/v1/integrations/{integration_id}/disable", headers=headers)
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_enabled"] is False

    blocked_ingest = await client.post(
        "/api/v1/events/ingest",
        headers={"X-Sentinel-App-Key": sdk_key},
        json={"provider": "ollama", "model_name": "llama3.2", "latency_ms": 10},
    )
    assert blocked_ingest.status_code == 401

    await client.post(f"/api/v1/integrations/{integration_id}/enable", headers=headers)
    rot_resp = await client.post(f"/api/v1/integrations/{integration_id}/rotate-key", headers=headers)
    assert rot_resp.status_code == 200
    new_sdk_key = rot_resp.json()["sdk_ingestion_key"]
    assert new_sdk_key != sdk_key

    old_key_rejected = await client.post(
        "/api/v1/events/ingest",
        headers={"X-Sentinel-App-Key": sdk_key},
        json={"provider": "ollama", "model_name": "llama3.2", "latency_ms": 10},
    )
    assert old_key_rejected.status_code == 401

    # 7. Test official SentinelClient from sdk/python against mock transport bridging FastAPI
    def sync_forward(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ingested_count": 1, "event_ids": ["e1"], "application_id": app_id})

    sdk = SentinelClient(app_key=new_sdk_key, transport=httpx.MockTransport(sync_forward))
    sdk_res = sdk.trace_call(
        provider="ollama",
        model_name="llama3.2",
        fn=lambda: "ok",
    )
    assert sdk_res == "ok"

    # 8. Dashboard overview reflects real counts
    overview = (await client.get("/api/v1/dashboard/overview", headers=headers)).json()
    assert overview["total_applications"] == 1
    assert overview["total_monitored_requests"] == 1
    assert overview["active_models"] >= 2
