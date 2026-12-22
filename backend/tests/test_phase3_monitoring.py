"""Phase 3 tests: Monitoring calculations, usage time-series, and Agent 01 anomaly alerting."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.core.config import Settings
from backend.database.base import utc_now
from backend.main import create_app


@pytest.fixture
def phase3_settings(tmp_path: Path) -> Settings:
    db_file = (tmp_path / "sentinel_phase3.db").as_posix()
    return Settings(
        environment="test",
        data_dir=tmp_path,
        database_url=f"sqlite+aiosqlite:///{db_file}",
        ipc_token="phase3-ipc-token-0123456789abcdef",
        require_ipc_token=True,
        jwt_secret_key="phase3-jwt-secret-key-at-least-32-chars",
        master_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    )


@pytest.fixture
async def phase3_client(phase3_settings: Settings):
    app = create_app(settings_override=phase3_settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
            ipc = {"X-Sentinel-Token": phase3_settings.ipc_token}
            setup = await client.post(
                "/api/v1/auth/setup",
                headers=ipc,
                json={
                    "username": "secadmin",
                    "full_name": "Security Admin",
                    "password": "Phase3StrongPassword!2026",
                },
            )
            token = setup.json()["access_token"]
            yield client, {**ipc, "Authorization": f"Bearer {token}"}


async def test_monitoring_metrics_timeseries_and_agent01_alerts(phase3_client) -> None:
    """Verify metrics overview, usage buckets, and Agent 01 latency/error/token alerts."""
    client, headers = phase3_client

    app_resp = await client.post(
        "/api/v1/applications",
        headers=headers,
        json={"name": "Latency Test App", "environment": "local", "app_type": "llm_service"},
    )
    app_id = app_resp.json()["id"]

    conn_resp = await client.post(
        f"/api/v1/applications/{app_id}/connect",
        headers=headers,
        json={
            "provider": "vllm",
            "integration_method": "sdk_python",
            "endpoint_url": "http://127.0.0.1:8000",
            "default_model": "qwen2.5-7b",
            "test_on_connect": False,
        },
    )
    sdk_key = conn_resp.json()["sdk_ingestion_key"]

    now = utc_now()
    batch = {
        "events": [
            {
                "provider": "vllm",
                "model_name": "qwen2.5-7b",
                "status": "success",
                "latency_ms": 5100.0,
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "timestamp": (now - timedelta(minutes=10)).isoformat(),
            },
            {
                "provider": "vllm",
                "model_name": "qwen2.5-7b",
                "status": "error",
                "status_code": 500,
                "latency_ms": 4800.0,
                "prompt_tokens": 200,
                "completion_tokens": 0,
                "error_message": "Upstream timeout",
                "timestamp": (now - timedelta(minutes=5)).isoformat(),
            },
            {
                "provider": "vllm",
                "model_name": "qwen2.5-7b",
                "status": "success",
                "latency_ms": 4900.0,
                "prompt_tokens": 16000,
                "completion_tokens": 500,
                "timestamp": now.isoformat(),
            },
        ]
    }
    ingest = await client.post(
        "/api/v1/events/ingest/batch",
        headers={"X-Sentinel-App-Key": sdk_key},
        json=batch,
    )
    assert ingest.status_code == 200
    assert ingest.json()["ingested_count"] == 3

    overview_resp = await client.get(f"/api/v1/metrics/overview?application_id={app_id}", headers=headers)
    assert overview_resp.status_code == 200
    ov = overview_resp.json()
    assert ov["total_requests"] == 3
    assert ov["error_requests"] == 1
    assert ov["total_tokens"] == 16850
    assert ov["avg_latency_ms"] > 4500
    assert len(ov["provider_breakdown"]) == 1
    assert ov["application_health"][0]["health_status"] == "degraded"

    usage_resp = await client.get(f"/api/v1/metrics/usage?application_id={app_id}&interval=hour", headers=headers)
    assert usage_resp.status_code == 200
    assert len(usage_resp.json()["series"]) >= 1

    eval_resp = await client.post(f"/api/v1/metrics/evaluate?application_id={app_id}", headers=headers)
    assert eval_resp.status_code == 200
    output = eval_resp.json()["output"]
    alert_types = {a["alert_type"] for a in output["alerts"]}
    assert "high_latency" in alert_types
    assert "elevated_error_rate" in alert_types
    assert "token_consumption_spike" in alert_types
