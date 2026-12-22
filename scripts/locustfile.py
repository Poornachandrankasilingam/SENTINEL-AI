"""Locust performance test script for SENTINEL AI event ingestion & dashboard APIs."""

from __future__ import annotations

import os
from locust import HttpUser, between, task


class SentinelMonitoringUser(HttpUser):
    """Simulates SDK telemetry ingestion and console dashboard polling."""

    wait_time = between(0.2, 1.0)

    def on_start(self) -> None:
        self.app_key = os.environ.get("SENTINEL_TEST_APP_KEY", "")
        self.ipc_token = os.environ.get("SENTINEL_IPC_TOKEN", "")
        self.jwt_token = os.environ.get("SENTINEL_JWT_TOKEN", "")

    @task(4)
    def ingest_event(self) -> None:
        if not self.app_key:
            self.client.get("/api/v1/health")
            return
        self.client.post(
            "/api/v1/events/ingest",
            headers={"X-Sentinel-App-Key": self.app_key},
            json={
                "provider": "ollama",
                "model_name": "llama3.2",
                "status": "success",
                "latency_ms": 120.5,
                "prompt_tokens": 64,
                "completion_tokens": 32,
            },
        )

    @task(1)
    def poll_dashboard(self) -> None:
        if not self.jwt_token:
            return
        self.client.get(
            "/api/v1/dashboard/overview",
            headers={
                "X-Sentinel-Token": self.ipc_token,
                "Authorization": f"Bearer {self.jwt_token}",
            },
        )
